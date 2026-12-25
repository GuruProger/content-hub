from datetime import datetime
from uuid import uuid4

import pytest
from sqlalchemy import update

from api.auth.auth_utils import decode_jwt
from core.models.article import Article

ARTICLES_URL = "/api/v1/articles/"
PASSWORD = "RelatedPass123!"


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
    is_published: bool = True,
) -> dict:
    response = await async_client.post(
        ARTICLES_URL,
        headers={"Authorization": f"Bearer {token}"},
        json={
            "title": title,
            "content": f"Related story body for {title}.",
            "user_id": user_id,
            "is_published": is_published,
            "tags": tags,
        },
    )
    assert response.status_code == 201, response.text
    return response.json()


async def _set_created_at(session_maker, article_id: int, moment: datetime) -> None:
    async with session_maker as session:
        await session.execute(
            update(Article).where(Article.id == article_id).values(created_at=moment)
        )
        await session.commit()


@pytest.mark.asyncio
async def test_related_articles_ranked_by_shared_tags_and_recency(async_client, get_async_session):
    suffix = uuid4().hex[:6]
    tag_a = f"ra{suffix}"
    tag_b = f"rb{suffix}"
    tag_c = f"rc{suffix}"
    author_id, author_token = await _register(async_client, "relaut")
    viewer_id, viewer_token = await _register(async_client, "relview")

    target = await _create_article(
        async_client,
        author_id,
        author_token,
        title=f"Target {suffix}",
        tags=[tag_a, tag_b],
    )
    exact_new = await _create_article(
        async_client,
        author_id,
        author_token,
        title=f"Exact new {suffix}",
        tags=[tag_a, tag_b],
    )
    exact_old = await _create_article(
        async_client,
        author_id,
        author_token,
        title=f"Exact old {suffix}",
        tags=[tag_b, tag_a],
    )
    single_new = await _create_article(
        async_client,
        author_id,
        author_token,
        title=f"Single new {suffix}",
        tags=[tag_a],
    )
    single_old = await _create_article(
        async_client,
        author_id,
        author_token,
        title=f"Single old {suffix}",
        tags=[tag_b],
    )
    draft_candidate = await _create_article(
        async_client,
        author_id,
        author_token,
        title=f"Draft candidate {suffix}",
        tags=[tag_a, tag_b],
        is_published=False,
    )
    unrelated = await _create_article(
        async_client,
        author_id,
        author_token,
        title=f"Unrelated {suffix}",
        tags=[tag_c],
    )

    await _set_created_at(get_async_session, exact_new["id"], datetime(2026, 2, 2, 12, 0))
    await _set_created_at(get_async_session, exact_old["id"], datetime(2026, 1, 1, 12, 0))
    await _set_created_at(get_async_session, single_new["id"], datetime(2026, 2, 3, 12, 0))
    await _set_created_at(get_async_session, single_old["id"], datetime(2026, 1, 2, 12, 0))
    await _set_created_at(get_async_session, draft_candidate["id"], datetime(2026, 3, 1, 12, 0))
    await _set_created_at(get_async_session, unrelated["id"], datetime(2026, 3, 2, 12, 0))

    like = await async_client.post(
        "/api/v1/like_articles/",
        headers={"Authorization": f"Bearer {viewer_token}"},
        json={"article_id": single_new["id"], "user_id": viewer_id},
    )
    assert like.status_code == 201, like.text
    bookmark = await async_client.post(
        "/api/v1/bookmarks/",
        headers={"Authorization": f"Bearer {viewer_token}"},
        json={"article_id": exact_new["id"], "user_id": viewer_id},
    )
    assert bookmark.status_code == 201, bookmark.text

    viewer_resp = await async_client.get(
        f"{ARTICLES_URL}{target['id']}/related",
        headers={"Authorization": f"Bearer {viewer_token}"},
        params={"limit": 10},
    )
    assert viewer_resp.status_code == 200, viewer_resp.text
    body = viewer_resp.json()
    assert body["total"] == 4
    assert body["limit"] == 10
    assert body["offset"] == 0
    expected_ids = [
        exact_new["id"],
        exact_old["id"],
        single_new["id"],
        single_old["id"],
    ]
    assert [item["id"] for item in body["items"]] == expected_ids
    assert target["id"] not in expected_ids
    assert draft_candidate["id"] not in expected_ids
    assert unrelated["id"] not in expected_ids

    items_by_id = {item["id"]: item for item in body["items"]}
    for item in body["items"]:
        assert "content" not in item
        assert item["author"] == {"id": author_id, "username": item["author"]["username"]}
        assert [tag["name"] for tag in item["tags"]]
        assert item["is_published"] is True
    assert items_by_id[single_new["id"]]["like_count"] == 1
    assert items_by_id[single_new["id"]]["is_liked"] is True
    assert items_by_id[single_new["id"]]["is_saved"] is False
    assert items_by_id[exact_new["id"]]["is_saved"] is True
    assert items_by_id[exact_new["id"]]["is_liked"] is False
    assert items_by_id[exact_old["id"]]["like_count"] == 0
    assert items_by_id[exact_old["id"]]["is_saved"] is False

    anon_resp = await async_client.get(
        f"{ARTICLES_URL}{target['id']}/related", params={"limit": 10}
    )
    assert anon_resp.status_code == 200, anon_resp.text
    anon_items = {item["id"]: item for item in anon_resp.json()["items"]}
    assert anon_items[single_new["id"]]["like_count"] == 1
    assert anon_items[single_new["id"]]["is_liked"] is False
    assert anon_items[exact_new["id"]]["is_saved"] is False

    limited = await async_client.get(f"{ARTICLES_URL}{target['id']}/related", params={"limit": 2})
    assert limited.status_code == 200, limited.text
    limited_body = limited.json()
    assert limited_body["total"] == 4
    assert [item["id"] for item in limited_body["items"]] == expected_ids[:2]

    default_limit = await async_client.get(f"{ARTICLES_URL}{target['id']}/related")
    assert default_limit.status_code == 200, default_limit.text
    assert default_limit.json()["limit"] == 4
    assert [item["id"] for item in default_limit.json()["items"]] == expected_ids


@pytest.mark.asyncio
async def test_related_articles_visibility_and_validation(async_client):
    suffix = uuid4().hex[:6]
    tag = f"rv{suffix}"
    owner_id, owner_token = await _register(async_client, "relown")
    other_id, other_token = await _register(async_client, "reloth")

    published = await _create_article(
        async_client,
        owner_id,
        owner_token,
        title=f"Published peer {suffix}",
        tags=[tag],
    )
    draft_target = await _create_article(
        async_client,
        owner_id,
        owner_token,
        title=f"Draft target {suffix}",
        tags=[tag],
        is_published=False,
    )
    other_draft = await _create_article(
        async_client,
        other_id,
        other_token,
        title=f"Other draft {suffix}",
        tags=[tag],
        is_published=False,
    )
    untagged = await _create_article(
        async_client,
        owner_id,
        owner_token,
        title=f"Untagged {suffix}",
        tags=[],
    )

    anon_draft = await async_client.get(f"{ARTICLES_URL}{draft_target['id']}/related")
    assert anon_draft.status_code == 404, anon_draft.text
    assert anon_draft.json()["detail"] == "Article not found"

    other_draft_resp = await async_client.get(
        f"{ARTICLES_URL}{draft_target['id']}/related",
        headers={"Authorization": f"Bearer {other_token}"},
    )
    assert other_draft_resp.status_code == 404, other_draft_resp.text

    owner_draft = await async_client.get(
        f"{ARTICLES_URL}{draft_target['id']}/related",
        headers={"Authorization": f"Bearer {owner_token}"},
    )
    assert owner_draft.status_code == 200, owner_draft.text
    owner_items = owner_draft.json()["items"]
    owner_ids = [item["id"] for item in owner_items]
    assert published["id"] in owner_ids
    assert other_draft["id"] not in owner_ids
    assert draft_target["id"] not in owner_ids

    untagged_resp = await async_client.get(f"{ARTICLES_URL}{untagged['id']}/related")
    assert untagged_resp.status_code == 200, untagged_resp.text
    assert untagged_resp.json()["total"] == 0
    assert untagged_resp.json()["items"] == []

    missing = await async_client.get(f"{ARTICLES_URL}999999999/related")
    assert missing.status_code == 404, missing.text

    for value in ("0", "11", "abc"):
        invalid = await async_client.get(
            f"{ARTICLES_URL}{untagged['id']}/related", params={"limit": value}
        )
        assert invalid.status_code == 422, (value, invalid.text)

    bad_token = await async_client.get(
        f"{ARTICLES_URL}{published['id']}/related",
        headers={"Authorization": "Bearer not-a-token"},
    )
    assert bad_token.status_code == 401, bad_token.text

    post_resp = await async_client.post(f"{ARTICLES_URL}{published['id']}/related")
    assert post_resp.status_code == 405, post_resp.text
