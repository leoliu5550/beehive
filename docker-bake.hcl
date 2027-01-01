# Docker Buildx Bake definition for Beehive's production images.
#
# Used by `.github/workflows/publish-docker-images.yml` to build and publish all
# six images to GHCR with shared multi-target stages and BuildKit registry cache.
#
# Inspect the resolved build plan locally:
#   docker buildx bake --print

variable "REGISTRY" {
  default = "ghcr.io/leoliu5550"
}

variable "TAG" {
  default = "latest"
}

variable "CACHE_ARCH" {
  default = "amd64"
}

variable "PUSH_CACHE" {
  default = "false"
}

variable "APP_VERSION" {
  default = ""
}

variable "VITE_SOURCE_CODE_URL" {
  default = ""
}

variable "SOURCE_URL" {
  default = "https://github.com/leoliu5550/beehive"
}

variable "REVISION" {
  default = ""
}

group "default" {
  targets = ["web", "admin", "space", "live", "api", "proxy"]
}

group "apps" {
  targets = ["web", "admin", "space", "live"]
}

group "backend" {
  targets = ["api", "proxy"]
}

target "_common" {
  labels = {
    "org.opencontainers.image.source"   = SOURCE_URL
    "org.opencontainers.image.licenses" = "AGPL-3.0-only"
    "org.opencontainers.image.revision" = REVISION
  }
}

target "_apps-common" {
  inherits   = ["_common"]
  context    = "."
  dockerfile = "Dockerfile.apps"
  args = {
    VITE_SOURCE_CODE_URL = VITE_SOURCE_CODE_URL
  }
}

target "web" {
  inherits = ["_apps-common"]
  target   = "web"
  tags     = ["${REGISTRY}/beehive-web:${TAG}"]
  cache-from = [
    "type=registry,ref=${REGISTRY}/beehive-cache:web-${CACHE_ARCH}",
  ]
  cache-to = PUSH_CACHE == "true" ? [
    "type=registry,ref=${REGISTRY}/beehive-cache:web-${CACHE_ARCH},mode=max,image-manifest=true,oci-mediatypes=true",
  ] : []
}

target "admin" {
  inherits = ["_apps-common"]
  target   = "admin"
  tags     = ["${REGISTRY}/beehive-admin:${TAG}"]
  cache-from = [
    "type=registry,ref=${REGISTRY}/beehive-cache:admin-${CACHE_ARCH}",
    "type=registry,ref=${REGISTRY}/beehive-cache:web-${CACHE_ARCH}",
  ]
  cache-to = PUSH_CACHE == "true" ? [
    "type=registry,ref=${REGISTRY}/beehive-cache:admin-${CACHE_ARCH},mode=max,image-manifest=true,oci-mediatypes=true",
  ] : []
}

target "space" {
  inherits = ["_apps-common"]
  target   = "space"
  tags     = ["${REGISTRY}/beehive-space:${TAG}"]
  cache-from = [
    "type=registry,ref=${REGISTRY}/beehive-cache:space-${CACHE_ARCH}",
    "type=registry,ref=${REGISTRY}/beehive-cache:web-${CACHE_ARCH}",
  ]
  cache-to = PUSH_CACHE == "true" ? [
    "type=registry,ref=${REGISTRY}/beehive-cache:space-${CACHE_ARCH},mode=max,image-manifest=true,oci-mediatypes=true",
  ] : []
}

target "live" {
  inherits = ["_apps-common"]
  target   = "live"
  tags     = ["${REGISTRY}/beehive-live:${TAG}"]
  cache-from = [
    "type=registry,ref=${REGISTRY}/beehive-cache:live-${CACHE_ARCH}",
    "type=registry,ref=${REGISTRY}/beehive-cache:web-${CACHE_ARCH}",
  ]
  cache-to = PUSH_CACHE == "true" ? [
    "type=registry,ref=${REGISTRY}/beehive-cache:live-${CACHE_ARCH},mode=max,image-manifest=true,oci-mediatypes=true",
  ] : []
}

target "api" {
  inherits   = ["_common"]
  context    = "./apps/api"
  dockerfile = "Dockerfile.api"
  tags       = ["${REGISTRY}/beehive-api:${TAG}"]
  args = {
    APP_VERSION = APP_VERSION
  }
  cache-from = [
    "type=registry,ref=${REGISTRY}/beehive-cache:api-${CACHE_ARCH}",
  ]
  cache-to = PUSH_CACHE == "true" ? [
    "type=registry,ref=${REGISTRY}/beehive-cache:api-${CACHE_ARCH},mode=max,image-manifest=true,oci-mediatypes=true",
  ] : []
}

target "proxy" {
  inherits   = ["_common"]
  context    = "./apps/proxy"
  dockerfile = "Dockerfile.ce"
  tags       = ["${REGISTRY}/beehive-proxy:${TAG}"]
  cache-from = [
    "type=registry,ref=${REGISTRY}/beehive-cache:proxy-${CACHE_ARCH}",
  ]
  cache-to = PUSH_CACHE == "true" ? [
    "type=registry,ref=${REGISTRY}/beehive-cache:proxy-${CACHE_ARCH},mode=max,image-manifest=true,oci-mediatypes=true",
  ] : []
}
