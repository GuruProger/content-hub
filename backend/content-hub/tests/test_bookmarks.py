from uuid import uuid4

import pytest

from api.auth.auth_utils import decode_jwt

ARTICLES_URL = "/api/v1/articles/"
BOOKMARKS_URL = "/api/v1/bookmarks/"


async def _create_user(async_client, prefix: str = "bookmark") -> tuple[int, str]:
    suffix = uuid4().hex[:10]
    response = await async_client.post(
        "/jwt/register/",
        json={
            "username": f"{prefix}_{suffix}",
            "email": f"{prefix}_{suffix}@example.com",
            "password": "BookmarkPass123!",
        },
    )
    assert response.status_code == 201, response.text
    token = response.json()["access_token"]
    user_id = int(decode_jwt(token)["sub"])
    return user_id, token


def _headers(token: str) -> dict[str, str]:
    return {"Authorization": f"Bearer {token}"}


async def _create_article(
    async_client,
    user_id: int,
    token: str,
    *,
    title: str,
    content: str = "Bookmark test content.",
    tags: list[str] | None = None,
    is_published: bool = True,
) -> dict:
    response = await async_client.post(
        ARTICLES_URL,
        headers=_headers(token),
        json={
            "title": title,
            "content": content,
            "user_id": user_id,
            "is_published": is_published,
            "tags": tags or [],
        },
    )
    assert response.status_code == 201, response.text
    return response.json()


async def _save(
    async_client,
    article_id: int,
    user_id: int,
    token: str,
) -> dict:
    response = await async_client.post(
        BOOKMARKS_URL,
        headers=_headers(token),
        json={"article_id": article_id, "user_id": user_id},
    )
    assert response.status_code == 201, response.text
    return response.json()


@pytest.mark.asyncio
async def test_bookmark_create_duplicate_delete_and_saved_flags(async_client):
    author_id, author_token = await _create_user(async_client, "author")
    reader_id, reader_token = await _create_user(async_client, "reader")
    article = await _create_article(
        async_client, author_id, author_token, title="A story to save"
    )
    article_id = article["id"]

    created = await _save(async_client, article_id, reader_id, reader_token)
    assert created["article_id"] == article_id
    assert created["user_id"] == reader_id
    assert isinstance(created["created_at"], str)

    duplicate = await async_client.post(
        BOOKMARKS_URL,
        headers=_headers(reader_token),
        json={"article_id": article_id, "user_id": reader_id},
    )
    assert duplicate.status_code == 400
    assert duplicate.json() == {"detail": "Bookmark already exists"}

    listed = await async_client.get(BOOKMARKS_URL, headers=_headers(reader_token))
    assert listed.status_code == 200, listed.text
    payload = listed.json()
    assert payload["total"] == 1
    assert [item["id"] for item in payload["items"]] == [article_id]
    assert payload["items"][0]["is_saved"] is True
    assert "content" not in payload["items"][0]

    reader_article = await async_client.get(
        f"{ARTICLES_URL}{article_id}", headers=_headers(reader_token)
    )
    assert reader_article.status_code == 200
    assert reader_article.json()["is_saved"] is True

    anonymous_article = await async_client.get(f"{ARTICLES_URL}{article_id}")
    assert anonymous_article.status_code == 200
    assert anonymous_article.json()["is_saved"] is False

    author_article = await async_client.get(
        f"{ARTICLES_URL}{article_id}", headers=_headers(author_token)
    )
    assert author_article.json()["is_saved"] is False

    reader_suggested = await async_client.get(
        f"{ARTICLES_URL}suggested/", headers=_headers(reader_token)
    )
    reader_items = {
        item["id"]: item for item in reader_suggested.json()["items"]
    }
    assert reader_items[article_id]["is_saved"] is True

    anonymous_suggested = await async_client.get(f"{ARTICLES_URL}suggested/")
    anonymous_items = {
        item["id"]: item for item in anonymous_suggested.json()["items"]
    }
    assert anonymous_items[article_id]["is_saved"] is False

    author_list = await async_client.get(
        f"{ARTICLES_URL}user/{author_id}", headers=_headers(reader_token)
    )
    author_items = {item["id"]: item for item in author_list.json()["items"]}
    assert author_items[article_id]["is_saved"] is True

    deleted = await async_client.delete(
        f"{BOOKMARKS_URL}{article_id}", headers=_headers(reader_token)
    )
    assert deleted.status_code == 204
    assert deleted.content == b""

    missing = await async_client.delete(
        f"{BOOKMARKS_URL}{article_id}", headers=_headers(reader_token)
    )
    assert missing.status_code == 404
    assert missing.json() == {"detail": "Bookmark not found"}

    relisted = await async_client.get(BOOKMARKS_URL, headers=_headers(reader_token))
    assert relisted.json()["total"] == 0
    assert relisted.json()["items"] == []

    after_delete_article = await async_client.get(
        f"{ARTICLES_URL}{article_id}", headers=_headers(reader_token)
    )
    assert after_delete_article.json()["is_saved"] is False


@pytest.mark.asyncio
async def test_bookmark_ownership_visibility_and_auth(async_client):
    author_id, author_token = await _create_user(async_client, "owner")
    reader_id, reader_token = await _create_user(async_client, "visitor")

    draft = await _create_article(
        async_client,
        author_id,
        author_token,
        title="Private draft",
        is_published=False,
    )
    published = await _create_article(
        async_client, author_id, author_token, title="Public story"
    )

    missing_auth = await async_client.post(
        BOOKMARKS_URL,
        json={"article_id": published["id"], "user_id": reader_id},
    )
    assert missing_auth.status_code == 403
    assert missing_auth.json() == {"detail": "Not authenticated"}

    wrong_user = await async_client.post(
        BOOKMARKS_URL,
        headers=_headers(reader_token),
        json={"article_id": published["id"], "user_id": author_id},
    )
    assert wrong_user.status_code == 403
    assert wrong_user.json() == {"detail": "No access."}

    hidden_draft = await async_client.post(
        BOOKMARKS_URL,
        headers=_headers(reader_token),
        json={"article_id": draft["id"], "user_id": reader_id},
    )
    assert hidden_draft.status_code == 404
    assert hidden_draft.json() == {"detail": "Article not found"}

    missing_article = await async_client.post(
        BOOKMARKS_URL,
        headers=_headers(reader_token),
        json={"article_id": 999_999_999, "user_id": reader_id},
    )
    assert missing_article.status_code == 404
    assert missing_article.json() == {"detail": "Article not found"}

    anonymous_list = await async_client.get(BOOKMARKS_URL)
    assert anonymous_list.status_code == 403
    assert anonymous_list.json() == {"detail": "Not authenticated"}

    anonymous_delete = await async_client.delete(f"{BOOKMARKS_URL}{published['id']}")
    assert anonymous_delete.status_code == 403
    assert anonymous_delete.json() == {"detail": "Not authenticated"}

    await _save(async_client, published["id"], author_id, author_token)

    other_delete = await async_client.delete(
        f"{BOOKMARKS_URL}{published['id']}", headers=_headers(reader_token)
    )
    assert other_delete.status_code == 404
    assert other_delete.json() == {"detail": "Bookmark not found"}

    author_list = await async_client.get(BOOKMARKS_URL, headers=_headers(author_token))
    assert author_list.status_code == 200
    assert author_list.json()["total"] == 1

    reader_list = await async_client.get(BOOKMARKS_URL, headers=_headers(reader_token))
    assert reader_list.json()["total"] == 0


@pytest.mark.asyncio
async def test_bookmark_list_order_pagination_and_visibility(async_client):
    author_id, author_token = await _create_user(async_client, "lister")
    reader_id, reader_token = await _create_user(async_client, "saver")

    first = await _create_article(async_client, author_id, author_token, title="First")
    second = await _create_article(async_client, author_id, author_token, title="Second")
    third = await _create_article(async_client, author_id, author_token, title="Third")
    await _create_article(
        async_client,
        author_id,
        author_token,
        title="Secret draft",
        is_published=False,
    )
    reader_draft = await _create_article(
        async_client,
        reader_id,
        reader_token,
        title="Reader draft",
        is_published=False,
    )

    await _save(async_client, first["id"], reader_id, reader_token)
    await _save(async_client, second["id"], reader_id, reader_token)
    await _save(async_client, third["id"], reader_id, reader_token)
    await _save(async_client, reader_draft["id"], reader_id, reader_token)

    expected = [reader_draft["id"], third["id"], second["id"], first["id"]]

    page_one = await async_client.get(
        BOOKMARKS_URL,
        headers=_headers(reader_token),
        params={"limit": 2, "offset": 0},
    )
    assert page_one.status_code == 200
    assert page_one.json()["total"] == 4
    assert [item["id"] for item in page_one.json()["items"]] == expected[:2]

    page_two = await async_client.get(
        BOOKMARKS_URL,
        headers=_headers(reader_token),
        params={"limit": 2, "offset": 2},
    )
    assert page_two.status_code == 200
    assert page_two.json()["total"] == 4
    assert [item["id"] for item in page_two.json()["items"]] == expected[2:]
    assert all(item["is_saved"] is True for item in page_two.json()["items"])

    author_list = await async_client.get(BOOKMARKS_URL, headers=_headers(author_token))
    assert author_list.json()["total"] == 0

    # Unpublishing an article hides it from the reader's saved list.
    unpublish = await async_client.patch(
        f"{ARTICLES_URL}{third['id']}",
        headers=_headers(author_token),
        json={"is_published": False},
    )
    assert unpublish.status_code == 200

    hidden_list = await async_client.get(BOOKMARKS_URL, headers=_headers(reader_token))
    assert hidden_list.json()["total"] == 3
    assert third["id"] not in [
        item["id"] for item in hidden_list.json()["items"]
    ]

    # Deleting a bookmark for an invisible article reports 404, not 500/204.
    hidden_delete = await async_client.delete(
        f"{BOOKMARKS_URL}{third['id']}", headers=_headers(reader_token)
    )
    assert hidden_delete.status_code == 404
    assert hidden_delete.json() == {"detail": "Bookmark not found"}

    invalid_limit = await async_client.get(
        BOOKMARKS_URL,
        headers=_headers(reader_token),
        params={"limit": 101},
    )
    assert invalid_limit.status_code == 422


@pytest.mark.asyncio
async def test_bookmark_removed_when_article_is_deleted(async_client):
    author_id, author_token = await _create_user(async_client, "deleter")
    reader_id, reader_token = await _create_user(async_client, "collector")
    article = await _create_article(
        async_client, author_id, author_token, title="Will vanish"
    )
    await _save(async_client, article["id"], reader_id, reader_token)

    before = await async_client.get(BOOKMARKS_URL, headers=_headers(reader_token))
    assert before.json()["total"] == 1

    delete_article = await async_client.delete(
        f"{ARTICLES_URL}{article['id']}", headers=_headers(author_token)
    )
    assert delete_article.status_code == 204

    after = await async_client.get(BOOKMARKS_URL, headers=_headers(reader_token))
    assert after.status_code == 200
    assert after.json()["total"] == 0
    assert after.json()["items"] == []
