"""Merchant logo upload must validate content and URL, not store raw bytes.

An uploaded file reaches ``Merchant.logo`` (an ``ImageField``) and is served by
the web server from ``/media/merchant_logos/``. If the view stores the raw
bytes without validation, an admin can persist an SVG/HTML payload that the
same origin later serves as ``image/svg+xml`` -> stored XSS. The ``logo_url``
alternative must be an http(s) URL, never ``javascript:``/``data:``.
"""

import io

import pytest
from django.core.files.uploadedfile import SimpleUploadedFile
from django.test import override_settings
from PIL import Image

from apps.catalog.tests.factories import MerchantFactory
from apps.tenancy.tests.helpers import tenant_client

pytestmark = pytest.mark.django_db

URL = "/api/v1/merchant/logo/"

# Kept in sync with the view's cap: a file one byte over must be rejected.
MAX_LOGO_BYTES = 5 * 1024 * 1024


@pytest.fixture(autouse=True)
def _isolated_media_root(tmp_path):
    """Never write uploaded test files into the repository's media/ folder."""
    with override_settings(MEDIA_ROOT=str(tmp_path)):
        yield


def _admin_client():
    merchant = MerchantFactory()
    return merchant, tenant_client(merchant, role="ADMIN")


def _png_bytes(width=8, height=8) -> bytes:
    buf = io.BytesIO()
    Image.new("RGB", (width, height), (10, 20, 30)).save(buf, format="PNG")
    return buf.getvalue()


def _upload(client, name, content, content_type):
    upload = SimpleUploadedFile(name, content, content_type=content_type)
    return client.post(URL, {"logo": upload}, format="multipart")


def test_accepts_valid_png_and_clears_logo_url():
    merchant, client = _admin_client()
    merchant.logo_url = "https://cdn.example.com/old.png"
    merchant.save(update_fields=["logo_url"])

    response = _upload(client, "logo.png", _png_bytes(), "image/png")

    assert response.status_code == 200, response.data
    merchant.refresh_from_db()
    assert merchant.logo
    assert merchant.logo_url == ""


def test_rejects_svg_upload():
    merchant, client = _admin_client()
    svg = b'<svg xmlns="http://www.w3.org/2000/svg"><script>alert(1)</script></svg>'

    response = _upload(client, "logo.svg", svg, "image/svg+xml")

    assert response.status_code == 400, response.data
    merchant.refresh_from_db()
    assert not merchant.logo


def test_rejects_html_masquerading_as_png():
    merchant, client = _admin_client()
    html = b"<html><body><script>alert(1)</script></body></html>"

    response = _upload(client, "logo.png", html, "image/png")

    assert response.status_code == 400, response.data
    merchant.refresh_from_db()
    assert not merchant.logo


def test_rejects_oversized_file():
    merchant, client = _admin_client()
    oversized = b"\x00" * (MAX_LOGO_BYTES + 1)

    response = _upload(client, "big.png", oversized, "image/png")

    assert response.status_code == 400, response.data
    merchant.refresh_from_db()
    assert not merchant.logo


def test_rejects_javascript_logo_url():
    merchant, client = _admin_client()

    response = client.post(URL, {"logo_url": "javascript:alert(1)"}, format="json")

    assert response.status_code == 400, response.data
    merchant.refresh_from_db()
    assert not merchant.logo_url


def test_rejects_ftp_logo_url():
    merchant, client = _admin_client()

    response = client.post(URL, {"logo_url": "ftp://example.com/logo.png"}, format="json")

    assert response.status_code == 400, response.data
    merchant.refresh_from_db()
    assert not merchant.logo_url


def test_accepts_https_logo_url_and_clears_logo_file():
    merchant, client = _admin_client()
    assert _upload(client, "logo.png", _png_bytes(), "image/png").status_code == 200

    response = client.post(
        URL, {"logo_url": "https://cdn.example.com/logo.png"}, format="json"
    )

    assert response.status_code == 200, response.data
    merchant.refresh_from_db()
    assert merchant.logo_url == "https://cdn.example.com/logo.png"
    assert not merchant.logo


def test_requires_file_or_url():
    merchant, client = _admin_client()

    response = client.post(URL, {}, format="json")

    assert response.status_code == 400, response.data
