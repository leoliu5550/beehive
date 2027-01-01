# Docker Buildx Bake definition for Beehive's production images.
#
# Used by `.github/workflows/publish-docker-images.yml` to build and publish all
# six images to GHCR with shared multi-target stages and BuildKit registry cache,
# when a version tag is pushed or the workflow is started by hand.
#
# Inspect the resolved build plan locally:
#   docker buildx bake --print

variable "REGISTRY" {
  default = "ghcr.io/leoliu5550"
}

variable "TAG" {
  default = "latest"
}

# The workflow pushes by digest and adds the tags afterwards. A name with a tag cannot be pushed by digest.
variable "PUSH_BY_DIGEST" {
  default = "false"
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

function "image" {
  params = [name]
  result = PUSH_BY_DIGEST == "true" ? "${REGISTRY}/beehive-${name}" : "${REGISTRY}/beehive-${name}:${TAG}"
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
  tags     = [image("web")]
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
  tags     = [image("admin")]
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
  tags     = [image("space")]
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
  tags     = [image("live")]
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
  tags       = [image("api")]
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
  tags       = [image("proxy")]
  cache-from = [
    "type=registry,ref=${REGISTRY}/beehive-cache:proxy-${CACHE_ARCH}",
  ]
  cache-to = PUSH_CACHE == "true" ? [
    "type=registry,ref=${REGISTRY}/beehive-cache:proxy-${CACHE_ARCH},mode=max,image-manifest=true,oci-mediatypes=true",
  ] : []
}
