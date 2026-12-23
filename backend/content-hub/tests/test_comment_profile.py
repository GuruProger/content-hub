from uuid import uuid4

import pytest

from api.auth.auth_utils import decode_jwt

ARTICLES_URL = "/api/v1/articles/"
COMMENTS_URL = "/api/v1/comments/"


async def _register(async_client, prefix: str = "cprof") -> tuple[int, str]:
    suffix = uuid4().hex[:10]
    response = await async_client.post(
        "/jwt/register/",
        json={
            "username": f"{prefix}_{suffix}",
            "email": f"{prefix}_{suffix}@example.com",
            "password": "ProfilePass123!",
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
    is_published: bool = True,
) -> dict:
    response = await async_client.post(
        ARTICLES_URL,
        headers={"Authorization": f"Bearer {token}"},
        json={
            "title": title,
            "content": f"Body for {title}.",
            "user_id": user_id,
            "is_published": is_published,
            "tags": [],
        },
    )
    assert response.status_code == 201, response.text
    return response.json()


async def _create_comment(
    async_client,
    user_id: int,
    token: str,
    article_id: int,
    content: str,
) -> dict:
    response = await async_client.post(
        COMMENTS_URL,
        headers={"Authorization": f"Bearer {token}"},
        json={
            "content": content,
            "article_id": article_id,
            "user_id": user_id,
        },
    )
    assert response.status_code == 201, response.text
    return response.json()


@pytest.mark.asyncio
async def test_comment_responses_include_live_article_title(async_client):
    alice_id, alice_token = await _register(async_client, "title")
    suffix = uuid4().hex[:10]
    title = f"Story title {suffix}"
    article = await _create_article(
        async_client, alice_id, alice_token, title=title
    )
    article_id = article["id"]

    created = await _create_comment(
        async_client, alice_id, alice_token, article_id, "First thought"
    )
    assert created["article_title"] == title
    comment_id = created["id"]

    single = await async_client.get(f"{COMMENTS_URL}{comment_id}")
    assert single.status_code == 200
    assert single.json()["article_title"] == title

    listed = await async_client.get(f"{COMMENTS_URL}article/{article_id}")
    assert listed.status_code == 200
    item = next(c for c in listed.json()["items"] if c["id"] == comment_id)
    assert item["article_title"] == title

    updated = await async_client.put(
        f"{COMMENTS_URL}{comment_id}",
        headers={"Authorization": f"Bearer {alice_token}"},
        json={"content": "Revised thought"},
    )
    assert updated.status_code == 200, updated.text
    assert updated.json()["article_title"] == title

    new_title = f"Renamed story {suffix}"
    patch = await async_client.patch(
        f"{ARTICLES_URL}{article_id}",
        headers={"Authorization": f"Bearer {alice_token}"},
        json={"title": new_title},
    )
    assert patch.status_code == 200, patch.text

    after_rename = await async_client.get(f"{COMMENTS_URL}{comment_id}")
    assert after_rename.status_code == 200
    assert after_rename.json()["article_title"] == new_title


@pytest.mark.asyncio
async def test_user_comments_include_titles_and_draft_visibility(async_client):
    alice_id, alice_token = await _register(async_client, "author")
    bob_id, bob_token = await _register(async_client, "reader")
    suffix = uuid4().hex[:10]
    published_title = f"Published story {suffix}"
    draft_title = f"Draft story {suffix}"
    published = await _create_article(
        async_client, alice_id, alice_token, title=published_title
    )
    draft = await _create_article(
        async_client,
        alice_id,
        alice_token,
        title=draft_title,
        is_published=False,
    )

    bob_comment = await _create_comment(
        async_client, bob_id, bob_token, published["id"], "Reader comment"
    )
    await _create_comment(
        async_client, alice_id, alice_token, published["id"], "Author first"
    )
    await _create_comment(
        async_client, alice_id, alice_token, published["id"], "Author second"
    )
    draft_comment = await _create_comment(
        async_client, alice_id, alice_token, draft["id"], "Note on my draft"
    )

    bob_page = await async_client.get(f"{COMMENTS_URL}user/{bob_id}")
    assert bob_page.status_code == 200
    bob_payload = bob_page.json()
    assert bob_payload["total"] == 1
    assert bob_payload["items"][0]["id"] == bob_comment["id"]
    assert bob_payload["items"][0]["article_title"] == published_title

    anon_alice = await async_client.get(
        f"{COMMENTS_URL}user/{alice_id}",
        params={"order": "desc", "limit": 2, "offset": 0},
    )
    assert anon_alice.status_code == 200
    anon_payload = anon_alice.json()
    assert anon_payload["total"] == 2
    assert [item["content"] for item in anon_payload["items"]] == [
        "Author second",
        "Author first",
    ]
    assert all(
        item["article_title"] == published_title
        for item in anon_payload["items"]
    )
    assert all(
        item["id"] != draft_comment["id"] for item in anon_payload["items"]
    )

    owner_alice = await async_client.get(
        f"{COMMENTS_URL}user/{alice_id}",
        headers={"Authorization": f"Bearer {alice_token}"},
        params={"order": "desc", "limit": 100},
    )
    assert owner_alice.status_code == 200
    owner_payload = owner_alice.json()
    assert owner_payload["total"] == 3
    draft_item = next(
        item
        for item in owner_payload["items"]
        if item["id"] == draft_comment["id"]
    )
    assert draft_item["article_title"] == draft_title

    missing = await async_client.get(f"{COMMENTS_URL}user/999999999")
    assert missing.status_code == 200
    assert missing.json()["total"] == 0
    assert missing.json()["items"] == []
