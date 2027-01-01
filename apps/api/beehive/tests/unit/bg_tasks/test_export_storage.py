# Copyright (c) 2023-present Plane Software, Inc. and contributors
# SPDX-License-Identifier: AGPL-3.0-only
# See the LICENSE file for details.

"""Exports, their clean-up and the bucket commands use the storage the owner configured, never another one."""

# Python imports
import io
from types import SimpleNamespace
from unittest.mock import MagicMock
from urllib.parse import urlsplit

# Third party imports
import pytest
from botocore.awsrequest import AWSResponse

# Django imports
from django.core.management import call_command

# Module imports
from beehive.bgtasks import export_task, exporter_expired_task
from beehive.db.management.commands.update_bucket import Command as UpdateBucket
from beehive.settings.storage import S3Storage

pytestmark = pytest.mark.unit

OWN = "http://own-storage:9000"
# USE_MINIO, AWS_REGION, AWS_S3_ENDPOINT_URL, host that is contacted
SETUPS = [
    pytest.param(True, "", OWN, "own-storage", id="default"),
    pytest.param(False, "", OWN, "own-storage", id="own endpoint without region"),
    pytest.param(False, "us-east-1", OWN, "own-storage", id="own endpoint with region"),
    pytest.param(False, "eu-central-1", None, "exports.s3.eu-central-1.amazonaws.com", id="amazon"),
]


@pytest.fixture
def requests(monkeypatch):
    """The requests boto3 would send, as (method, host, path)"""
    sent = []

    def send(session, request):
        url = urlsplit(request.url)
        sent.append((request.method, url.hostname, url.path))
        return AWSResponse(request.url, 200, {}, SimpleNamespace(stream=lambda *args, **kwargs: iter([b""])))

    monkeypatch.setattr("botocore.httpsession.URLLib3Session.send", send)
    return sent


@pytest.fixture
def configure(settings, monkeypatch):
    def configure(use_minio, region, endpoint):
        settings.USE_MINIO = use_minio
        settings.AWS_REGION = region
        settings.AWS_S3_ENDPOINT_URL = endpoint
        settings.AWS_ACCESS_KEY_ID = "key"
        settings.AWS_SECRET_ACCESS_KEY = "secret"
        settings.AWS_STORAGE_BUCKET_NAME = "exports"
        settings.AWS_S3_URL_PROTOCOL = "https:"
        settings.AWS_S3_CUSTOM_DOMAIN = "beehive.example.com/uploads"
        # S3Storage and the bucket name of the commands come from the environment
        monkeypatch.delenv("MINIO_ENDPOINT_URL", raising=False)
        monkeypatch.setenv("USE_MINIO", str(int(use_minio)))
        monkeypatch.setenv("AWS_REGION", region)
        monkeypatch.setenv("AWS_S3_ENDPOINT_URL", endpoint or "")
        monkeypatch.setenv("AWS_ACCESS_KEY_ID", "key")
        monkeypatch.setenv("AWS_SECRET_ACCESS_KEY", "secret")
        monkeypatch.setenv("AWS_S3_BUCKET_NAME", "exports")

    return configure


@pytest.fixture
def history(monkeypatch):
    """Stands in for the exports in the database; `expired(rows)` sets the (key, id) of the old ones"""
    model = MagicMock()
    monkeypatch.setattr(exporter_expired_task, "ExporterHistory", model)
    monkeypatch.setattr(export_task, "ExporterHistory", model)
    model.expired = lambda rows: setattr(model.objects.filter.return_value.values_list, "return_value", rows)
    return model


@pytest.mark.parametrize("use_minio, region, endpoint, host", SETUPS)
def test_clean_up_deletes_where_the_export_was_uploaded(
    configure, history, requests, use_minio, region, endpoint, host
):
    configure(use_minio, region, endpoint)
    export_task.upload_to_s3(io.BytesIO(b"zip"), "workspace", "token", "slug")
    export = history.objects.get.return_value
    history.expired([(export.key, "id")])
    exporter_expired_task.delete_old_s3_link()

    (put, put_host, put_path), (delete, delete_host, delete_path) = requests
    assert (put, delete) == ("PUT", "DELETE")
    assert put_host == delete_host == host
    assert put_path == delete_path
    # boto3 signs Amazon links for the address without a region
    link_host = "beehive.example.com" if use_minio else host.replace(".eu-central-1", "")
    assert urlsplit(export.url).hostname == link_host
    history.objects.filter.return_value.update.assert_called_once_with(url=None)


@pytest.mark.parametrize("use_minio, region, endpoint, host", SETUPS)
def test_uploaded_files_and_bucket_commands_use_the_same_storage(
    configure, requests, use_minio, region, endpoint, host
):
    configure(use_minio, region, endpoint)
    call_command("create_bucket", stdout=io.StringIO())
    UpdateBucket().get_s3_client().head_bucket(Bucket="exports")
    S3Storage().s3_client.head_bucket(Bucket="exports")
    assert [(method, sent_to) for method, sent_to, _ in requests] == [("HEAD", host)] * 3


def test_amazon_without_a_region_is_an_error(configure, history, requests):
    configure(False, "", None)
    history.expired([("file.zip", "id")])
    with pytest.raises(ValueError, match="Invalid endpoint"):
        exporter_expired_task.delete_old_s3_link()
    assert requests == []
    history.objects.filter.return_value.update.assert_not_called()


@pytest.mark.parametrize("rows", [[], [(None, "id")]])
def test_nothing_to_delete_needs_no_client(configure, history, monkeypatch, rows):
    configure(False, "", None)
    client = MagicMock()
    monkeypatch.setattr("boto3.client", client)
    history.expired(rows)
    exporter_expired_task.delete_old_s3_link()
    client.assert_not_called()
