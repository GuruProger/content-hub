from uuid import uuid4

import pytest

from api.auth.auth_utils import decode_jwt

ARTICLES_URL = "/api/v1/articles/"
COMMENTS_URL = "/api/v1/comments/"
PASSWORD = "CommentCountPass123!"


async def _register(async_client, prefix: str) -> tuple[int, str]:
    suffix = uuid4().hex[:8]
    username = f"{prefix}_{suffix}"
    response = await async_client.post(
        "/jwt/register/",
        json={
            "username": username,
            "email": f"{username}@example.com",
            "password": PASSWORD,
        },
    )
    assert response.status_code == 201, response.text
    token = response.json()["access_token"]
    return int(decode_jwt(token)["sub"]), token


async def _create_article(
    async_client,
    user_id: int,
    token: str,
    *,
    title: str,
    tags: list[str],
) -> dict:
    response = await async_client.post(
        ARTICLES_URL,
        headers={"Authorization": f"Bearer {token}"},
        json={
            "title": title,
            "content": f"Body for {title}.",
            "user_id": user_id,
            "is_published": True,
            "tags": tags,
        },
    )
    assert response.status_code == 201, response.text
    return response.json()


async def _create_comment(
    async_client, user_id: int, token: str, article_id: int, content: str
) -> dict:
    response = await async_client.post(
        COMMENTS_URL,
        headers={"Authorization": f"Bearer {token}"},
        json={"content": content, "article_id": article_id, "user_id": user_id},
    )
    assert response.status_code == 201, response.text
    return response.json()


@pytest.mark.asyncio
async def test_article_responses_include_comment_counts(async_client):
    suffix = uuid4().hex[:8]
    marker = f"ccmark{suffix}"
    shared_tag = f"cctag{suffix}"
    author_id, author_token = await _register(async_client, "ccauthor")
    commenter_id, commenter_token = await _register(async_client, "ccommenter")

    first = await _create_article(
        async_client,
        author_id,
        author_token,
        title=f"{marker} first",
        tags=[shared_tag],
    )
    second = await _create_article(
        async_client,
        author_id,
        author_token,
        title=f"{marker} second",
        tags=[shared_tag],
    )
    assert first["comment_count"] == 0
    assert second["comment_count"] == 0

    comment_one = await _create_comment(
        async_client, commenter_id, commenter_token, first["id"], "First note."
    )
    comment_two = await _create_comment(
        async_client, author_id, author_token, first["id"], "Second note."
    )

    single = await async_client.get(f"{ARTICLES_URL}{first['id']}")
    assert single.status_code == 200, single.text
    assert single.json()["comment_count"] == 2

    empty_single = await async_client.get(f"{ARTICLES_URL}{second['id']}")
    assert empty_single.status_code == 200, empty_single.text
    assert empty_single.json()["comment_count"] == 0

    suggested = await async_client.get(
        f"{ARTICLES_URL}suggested/", params={"q": marker, "limit": 10}
    )
    assert suggested.status_code == 200, suggested.text
    previews = {item["id"]: item for item in suggested.json()["items"]}
    assert previews[first["id"]]["comment_count"] == 2
    assert previews[second["id"]]["comment_count"] == 0

    by_author = await async_client.get(
        f"{ARTICLES_URL}user/{author_id}", params={"limit": 10}
    )
    assert by_author.status_code == 200, by_author.text
    author_items = {item["id"]: item for item in by_author.json()["items"]}
    assert author_items[first["id"]]["comment_count"] == 2
    assert author_items[second["id"]]["comment_count"] == 0

    related = await async_client.get(f"{ARTICLES_URL}{second['id']}/related")
    assert related.status_code == 200, related.text
    related_items = {item["id"]: item for item in related.json()["items"]}
    assert related_items[first["id"]]["comment_count"] == 2

    deleted = await async_client.delete(
        f"{COMMENTS_URL}{comment_one['id']}",
        headers={"Authorization": f"Bearer {commenter_token}"},
    )
    assert deleted.status_code == 204, deleted.text
    after_delete = await async_client.get(f"{ARTICLES_URL}{first['id']}")
    assert after_delete.status_code == 200, after_delete.text
    assert after_delete.json()["comment_count"] == 1

    # Unpublished drafts exposed to their owner still report counts consistently.
    draft = await async_client.post(
        ARTICLES_URL,
        headers={"Authorization": f"Bearer {author_token}"},
        json={
            "title": f"{marker} draft",
            "content": "Draft body.",
            "user_id": author_id,
            "is_published": False,
            "tags": [],
        },
    )
    assert draft.status_code == 201, draft.text
    assert draft.json()["comment_count"] == 0
    assert comment_two["id"]
