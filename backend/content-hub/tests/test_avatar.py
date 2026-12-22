import base64
import os
from io import BytesIO
from uuid import uuid4

import pytest
from PIL import Image

from api.auth.auth_utils import decode_jwt


async def _register_user(async_client):
    suffix = uuid4().hex[:8]
    data = {
        "username": f"avatar_user_{suffix}",
        "email": f"avatar_{suffix}@example.com",
        "password": "test_password123",
    }
    response = await async_client.post("/jwt/register/", json=data)
    assert response.status_code == 201, response.text
    token = response.json()["access_token"]
    user_id = int(decode_jwt(token)["sub"])
    return user_id, token


def _image_bytes(
    fmt: str,
    size: tuple[int, int] = (32, 32),
    mode: str = "RGB",
    color=(255, 0, 0),
) -> bytes:
    buffer = BytesIO()
    Image.new(mode, size, color).save(buffer, format=fmt)
    return buffer.getvalue()


async def _patch_avatar(async_client, user_id: int, token: str, data: bytes, content_type: str):
    return await async_client.patch(
        f"/api/v1/users/{user_id}",
        files=[("avatar", ("avatar", data, content_type))],
        headers={"Authorization": f"Bearer {token}"},
    )


@pytest.mark.asyncio
@pytest.mark.parametrize(
    "fmt,content_type,mode",
    [
        ("JPEG", "image/jpeg", "RGB"),
        ("PNG", "image/png", "RGBA"),
    ],
)
async def test_valid_avatar_is_accepted_and_reencoded(
    async_client, fmt, content_type, mode
):
    user_id, token = await _register_user(async_client)
    data = _image_bytes(fmt, mode=mode)
    response = await _patch_avatar(
        async_client, user_id, token, data, content_type
    )
    assert response.status_code == 200, response.text
    assert response.json()["avatar"] is True

    get_response = await async_client.get(f"/api/v1/users/{user_id}")
    assert get_response.status_code == 200
    encoded = get_response.json()["avatar"]
    assert isinstance(encoded, str) and encoded
    stored = base64.b64decode(encoded)
    with Image.open(BytesIO(stored)) as img:
        img.verify()
    with Image.open(BytesIO(stored)) as img:
        assert img.format in {"JPEG", "PNG"}


@pytest.mark.asyncio
async def test_avatar_non_image_bytes_with_image_content_type_returns_415(
    async_client,
):
    user_id, token = await _register_user(async_client)
    response = await _patch_avatar(
        async_client, user_id, token, b"not-an-image", "image/png"
    )
    assert response.status_code == 415, response.text


@pytest.mark.asyncio
async def test_avatar_text_content_type_returns_400(async_client):
    user_id, token = await _register_user(async_client)
    response = await _patch_avatar(
        async_client, user_id, token, b"plain text", "text/plain"
    )
    assert response.status_code == 400, response.text


@pytest.mark.asyncio
async def test_avatar_too_large_returns_413(async_client):
    user_id, token = await _register_user(async_client)
    oversized = b"x" * (5 * 1024 * 1024 + 1)
    response = await _patch_avatar(
        async_client, user_id, token, oversized, "image/png"
    )
    assert response.status_code == 413, response.text


@pytest.mark.asyncio
async def test_avatar_too_wide_returns_400(async_client):
    user_id, token = await _register_user(async_client)
    data = _image_bytes("PNG", size=(2001, 1))
    response = await _patch_avatar(
        async_client, user_id, token, data, "image/png"
    )
    assert response.status_code == 400, response.text


@pytest.mark.asyncio
async def test_avatar_bmp_returns_415(async_client):
    user_id, token = await _register_user(async_client)
    data = _image_bytes("BMP")
    response = await _patch_avatar(
        async_client, user_id, token, data, "image/bmp"
    )
    assert response.status_code == 415, response.text

    spoofed = await _patch_avatar(
        async_client, user_id, token, data, "image/png"
    )
    assert spoofed.status_code == 415, spoofed.text


@pytest.mark.asyncio
async def test_avatar_decompression_bomb_returns_400(
    async_client, monkeypatch
):
    user_id, token = await _register_user(async_client)
    monkeypatch.setattr(Image, "MAX_IMAGE_PIXELS", 10)
    data = _image_bytes("PNG", size=(100, 100))
    response = await _patch_avatar(
        async_client, user_id, token, data, "image/png"
    )
    assert response.status_code == 400, response.text


@pytest.mark.asyncio
async def test_avatar_exif_orientation_is_applied(async_client):
    user_id, token = await _register_user(async_client)
    image = Image.new("RGB", (40, 20), (255, 0, 0))
    image.paste(Image.new("RGB", (40, 10), (0, 0, 255)), (0, 10))
    exif = Image.Exif()
    exif[0x0112] = 6  # Rotate 90 degrees clockwise for display.
    buffer = BytesIO()
    image.save(buffer, format="JPEG", exif=exif.tobytes())

    response = await _patch_avatar(
        async_client, user_id, token, buffer.getvalue(), "image/jpeg"
    )
    assert response.status_code == 200, response.text

    get_response = await async_client.get(f"/api/v1/users/{user_id}")
    assert get_response.status_code == 200
    stored = base64.b64decode(get_response.json()["avatar"])
    with Image.open(BytesIO(stored)) as stored_img:
        assert stored_img.size == (20, 40)
        left = stored_img.getpixel((0, 20))
        right = stored_img.getpixel((19, 20))
        assert isinstance(left, tuple)
        assert isinstance(right, tuple)
        assert left[2] > left[0]
        assert right[0] > right[2]


def _noise_image_bytes(fmt: str, size: tuple[int, int], mode: str) -> bytes:
    channels = 4 if mode == "RGBA" else 3
    raw = os.urandom(size[0] * size[1] * channels)
    image = Image.frombytes(mode, size, raw)
    buffer = BytesIO()
    if fmt == "WEBP":
        image.save(buffer, format=fmt, quality=20)
    else:
        image.save(buffer, format=fmt)
    return buffer.getvalue()


@pytest.mark.asyncio
async def test_avatar_oversized_reencode_falls_back_to_jpeg(async_client):
    user_id, token = await _register_user(async_client)
    data = _noise_image_bytes("WEBP", (1600, 1600), "RGB")
    assert len(data) <= 5 * 1024 * 1024

    response = await _patch_avatar(
        async_client, user_id, token, data, "image/webp"
    )
    assert response.status_code == 200, response.text

    get_response = await async_client.get(f"/api/v1/users/{user_id}")
    assert get_response.status_code == 200
    stored = base64.b64decode(get_response.json()["avatar"])
    assert len(stored) <= 5 * 1024 * 1024
    with Image.open(BytesIO(stored)) as img:
        assert img.format == "JPEG"


@pytest.mark.asyncio
async def test_avatar_oversized_alpha_reencode_returns_400(async_client):
    user_id, token = await _register_user(async_client)
    data = _noise_image_bytes("WEBP", (1600, 1600), "RGBA")
    assert len(data) <= 5 * 1024 * 1024

    response = await _patch_avatar(
        async_client, user_id, token, data, "image/webp"
    )
    assert response.status_code == 400, response.text
    assert response.json() == {"detail": "Avatar file is too large"}
