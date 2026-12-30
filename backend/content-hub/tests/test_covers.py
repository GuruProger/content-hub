import base64
from io import BytesIO
from uuid import uuid4

import pytest
from PIL import Image

from api.auth.auth_utils import decode_jwt

ARTICLES_URL = "/api/v1/articles/"


def _headers(token: str) -> dict[str, str]:
    return {"Authorization": f"Bearer {token}"}


async def _register(async_client, prefix: str = "cover") -> tuple[int, str]:
    suffix = uuid4().hex[:10]
    response = await async_client.post(
        "/jwt/register/",
        json={
            "username": f"{prefix}_{suffix}",
            "email": f"{prefix}_{suffix}@example.com",
            "password": "CoverPass123!",
        },
    )
    assert response.status_code == 201, response.text
    token = response.json()["access_token"]
    return int(decode_jwt(token)["sub"]), token


async def _create_article(
    async_client,
    author_id: int,
    token: str,
    title: str,
    *,
    published: bool = True,
) -> dict:
    response = await async_client.post(
        ARTICLES_URL,
        headers=_headers(token),
        json={
            "title": title,
            "content": f"{title} body content",
            "user_id": author_id,
            "is_published": published,
            "tags": [],
        },
    )
    assert response.status_code == 201, response.text
    return response.json()


def _image_bytes(
    fmt: str,
    size: tuple[int, int] = (32, 32),
    mode: str = "RGB",
    color=(255, 0, 0),
    **save_kwargs,
) -> bytes:
    buffer = BytesIO()
    Image.new(mode, size, color).save(buffer, format=fmt, **save_kwargs)
    return buffer.getvalue()


async def _put_cover(
    async_client,
    article_id: int,
    token: str,
    data: bytes,
    content_type: str = "image/png",
    *,
    field: str = "cover",
):
    return await async_client.put(
        f"{ARTICLES_URL}{article_id}/cover",
        files=[(field, ("cover", data, content_type))],
        headers=_headers(token),
    )


async def _delete_cover(async_client, article_id: int, token: str):
    return await async_client.delete(f"{ARTICLES_URL}{article_id}/cover", headers=_headers(token))


@pytest.mark.asyncio
async def test_cover_upload_responses_preview_and_delete(async_client):
    owner_id, owner_token = await _register(async_client, "cover_owner")
    other_id, other_token = await _register(async_client, "cover_other")
    title = f"Cover story {uuid4().hex[:8]}"
    article = await _create_article(async_client, owner_id, owner_token, title)
    article_id = article["id"]
    assert article["cover"] is None

    # Published stories without a cover omit the field from preview payloads.
    preview = await async_client.get(ARTICLES_URL + "suggested/", params={"q": title})
    assert preview.status_code == 200, preview.text
    assert preview.json()["items"][0].get("cover") is None
    assert "cover" not in preview.json()["items"][0]

    png = _image_bytes("PNG", mode="RGBA", color=(10, 120, 230, 255))
    uploaded = await _put_cover(async_client, article_id, owner_token, png, "image/png")
    assert uploaded.status_code == 200, uploaded.text
    uploaded_payload = uploaded.json()
    cover = uploaded_payload["cover"]
    assert isinstance(cover, str) and cover
    stored = base64.b64decode(cover)
    with Image.open(BytesIO(stored)) as image:
        assert image.format == "PNG"
        assert image.size == (32, 32)

    fetched = await async_client.get(f"{ARTICLES_URL}{article_id}")
    assert fetched.status_code == 200
    assert fetched.json()["cover"] == cover

    preview_after = await async_client.get(ARTICLES_URL + "suggested/", params={"q": title})
    assert preview_after.status_code == 200
    assert preview_after.json()["items"][0]["cover"] == cover

    user_articles = await async_client.get(f"{ARTICLES_URL}user/{owner_id}")
    assert user_articles.status_code == 200
    assert user_articles.json()["items"][0]["cover"] == cover

    # Replacing the cover overwrites it with a newly processed image.
    jpeg = _image_bytes("JPEG", size=(20, 10), mode="RGB", color=(0, 255, 0))
    replaced = await _put_cover(async_client, article_id, owner_token, jpeg, "image/jpeg")
    assert replaced.status_code == 200, replaced.text
    replaced_cover = replaced.json()["cover"]
    assert isinstance(replaced_cover, str) and replaced_cover != cover
    with Image.open(BytesIO(base64.b64decode(replaced_cover))) as image:
        assert image.format == "JPEG"
        assert image.size == (20, 10)

    # Other readers still see the cover, but cannot change or remove it.
    anonymous = await async_client.get(f"{ARTICLES_URL}{article_id}")
    assert anonymous.json()["cover"] == replaced_cover
    foreign_put = await _put_cover(async_client, article_id, other_token, png, "image/png")
    assert foreign_put.status_code == 403
    assert foreign_put.json()["detail"] == "No access."
    foreign_delete = await _delete_cover(async_client, article_id, other_token)
    assert foreign_delete.status_code == 403
    assert foreign_delete.json()["detail"] == "No access."

    deleted = await _delete_cover(async_client, article_id, owner_token)
    assert deleted.status_code == 200, deleted.text
    assert deleted.json()["cover"] is None
    assert (await async_client.get(f"{ARTICLES_URL}{article_id}")).json()["cover"] is None

    preview_without_cover = await async_client.get(
        ARTICLES_URL + "suggested/", params={"q": title}
    )
    assert "cover" not in preview_without_cover.json()["items"][0]

    # Deleting an already missing cover is idempotent.
    deleted_again = await _delete_cover(async_client, article_id, owner_token)
    assert deleted_again.status_code == 200
    assert deleted_again.json()["cover"] is None

    # The cover is also removed when a later upload fails validation.
    failed = await _put_cover(async_client, article_id, owner_token, b"bad", "image/png")
    assert failed.status_code == 415
    assert (await async_client.get(f"{ARTICLES_URL}{article_id}")).json()["cover"] is None

    # The URL must use the documented multipart field name.
    wrong_field = await _put_cover(
        async_client, article_id, owner_token, png, "image/png", field="image"
    )
    assert wrong_field.status_code == 422


@pytest.mark.asyncio
async def test_cover_upload_rejects_invalid_images_and_unauthorized(async_client, monkeypatch):
    owner_id, owner_token = await _register(async_client, "cover_valid_owner")
    other_id, other_token = await _register(async_client, "cover_valid_other")
    title = f"Cover validation {uuid4().hex[:8]}"
    article = await _create_article(async_client, owner_id, owner_token, title)
    article_id = article["id"]
    draft = await _create_article(
        async_client, owner_id, owner_token, f"Draft {title}", published=False
    )

    anonymous = await _put_cover(
        async_client, article_id, "invalid", _image_bytes("PNG"), "image/png"
    )
    assert anonymous.status_code in {401, 403}

    missing = await _put_cover(async_client, 999999, owner_token, _image_bytes("PNG"), "image/png")
    assert missing.status_code == 404
    assert missing.json()["detail"] == "Article not found"

    hidden_draft = await _put_cover(
        async_client, draft["id"], other_token, _image_bytes("PNG"), "image/png"
    )
    assert hidden_draft.status_code == 404
    assert hidden_draft.json()["detail"] == "Article not found"

    missing_delete = await _delete_cover(async_client, 999999, owner_token)
    assert missing_delete.status_code == 404
    assert missing_delete.json()["detail"] == "Article not found"

    non_image = await _put_cover(
        async_client, article_id, owner_token, b"plain text", "text/plain"
    )
    assert non_image.status_code == 400
    assert non_image.json()["detail"] == {"loc": "cover", "msg": "File must be an image"}

    invalid_png = await _put_cover(
        async_client, article_id, owner_token, b"not-an-image", "image/png"
    )
    assert invalid_png.status_code == 415
    assert invalid_png.json()["detail"] == {
        "loc": "cover",
        "msg": "Uploaded file is not a valid image",
    }

    bmp = await _put_cover(async_client, article_id, owner_token, _image_bytes("BMP"), "image/png")
    assert bmp.status_code == 415
    assert bmp.json()["detail"] == {"loc": "cover", "msg": "Unsupported image format"}

    too_large = await _put_cover(
        async_client, article_id, owner_token, b"x" * (5 * 1024 * 1024 + 1), "image/png"
    )
    assert too_large.status_code == 413
    assert too_large.json()["detail"]["loc"] == "cover"
    assert "5MB" in too_large.json()["detail"]["msg"]

    too_wide = await _put_cover(
        async_client,
        article_id,
        owner_token,
        _image_bytes("PNG", size=(2001, 1)),
        "image/png",
    )
    assert too_wide.status_code == 400
    assert too_wide.json()["detail"] == {
        "loc": "cover",
        "msg": "Image dimensions exceed maximum allowed 2000x2000",
    }

    monkeypatch.setattr(Image, "MAX_IMAGE_PIXELS", 10)
    bomb = await _put_cover(
        async_client,
        article_id,
        owner_token,
        _image_bytes("PNG", size=(100, 100)),
        "image/png",
    )
    assert bomb.status_code == 400
    assert bomb.json()["detail"] == {"loc": "cover", "msg": "Image dimensions are too large"}


@pytest.mark.asyncio
async def test_cover_applies_exif_orientation_and_accepts_webp_gif(async_client):
    owner_id, owner_token = await _register(async_client, "cover_exif_owner")
    article = await _create_article(
        async_client, owner_id, owner_token, f"EXIF story {uuid4().hex[:8]}"
    )
    article_id = article["id"]

    image = Image.new("RGB", (40, 20), (255, 0, 0))
    image.paste(Image.new("RGB", (40, 10), (0, 0, 255)), (0, 10))
    exif = Image.Exif()
    exif[0x0112] = 6  # Rotate 90 degrees clockwise for display.
    buffer = BytesIO()
    image.save(buffer, format="JPEG", exif=exif.tobytes())

    response = await _put_cover(
        async_client, article_id, owner_token, buffer.getvalue(), "image/jpeg"
    )
    assert response.status_code == 200, response.text
    stored = base64.b64decode(response.json()["cover"])
    with Image.open(BytesIO(stored)) as stored_image:
        assert stored_image.size == (20, 40)
        left = stored_image.getpixel((0, 20))
        right = stored_image.getpixel((19, 20))
        assert isinstance(left, tuple) and isinstance(right, tuple)
        assert left[2] > left[0]
        assert right[0] > right[2]

    for fmt, content_type in (("WEBP", "image/webp"), ("GIF", "image/gif")):
        uploaded = await _put_cover(
            async_client,
            article_id,
            owner_token,
            _image_bytes(fmt, mode="RGB"),
            content_type,
        )
        assert uploaded.status_code == 200, uploaded.text
        assert isinstance(uploaded.json()["cover"], str)
