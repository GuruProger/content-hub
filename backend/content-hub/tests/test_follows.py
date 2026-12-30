from uuid import uuid4

import pytest
from sqlalchemy import update
from sqlalchemy.ext.asyncio import AsyncSession

from api.auth.auth_utils import decode_jwt
from core.models import User
from core.models.user import AccountStatus

FOLLOWS_URL = "/api/v1/follows/"
ARTICLES_URL = "/api/v1/articles/"
USERS_URL = "/api/v1/users/"


async def _register(async_client, prefix: str = "follow") -> tuple[int, str]:
    suffix = uuid4().hex[:10]
    response = await async_client.post(
        "/jwt/register/",
        json={
            "username": f"{prefix}_{suffix}",
            "email": f"{prefix}_{suffix}@example.com",
            "password": "FollowPass123!",
        },
    )
    assert response.status_code == 201, response.text
    token = response.json()["access_token"]
    return int(decode_jwt(token)["sub"]), token


def _headers(token: str) -> dict[str, str]:
    return {"Authorization": f"Bearer {token}"}


async def _article(
    async_client,
    author_id: int,
    token: str,
    *,
    title: str,
    is_published: bool = True,
) -> dict:
    response = await async_client.post(
        ARTICLES_URL,
        headers=_headers(token),
        json={
            "title": title,
            "content": f"{title} content body",
            "user_id": author_id,
            "is_published": is_published,
            "tags": [],
        },
    )
    assert response.status_code == 201, response.text
    return response.json()


@pytest.mark.asyncio
async def test_follow_unfollow_and_profile_counts(async_client):
    author_id, author_token = await _register(async_client, "author")
    reader_id, reader_token = await _register(async_client, "reader")

    anonymous = await async_client.post(f"{FOLLOWS_URL}{author_id}")
    assert anonymous.status_code == 403
    assert anonymous.json() == {"detail": "Not authenticated"}

    self_follow = await async_client.post(
        f"{FOLLOWS_URL}{reader_id}", headers=_headers(reader_token)
    )
    assert self_follow.status_code == 400
    assert self_follow.json()["detail"] == "You cannot follow yourself"

    missing = await async_client.post(f"{FOLLOWS_URL}999999", headers=_headers(reader_token))
    assert missing.status_code == 404
    assert missing.json()["detail"] == "User not found"

    created = await async_client.post(f"{FOLLOWS_URL}{author_id}", headers=_headers(reader_token))
    assert created.status_code == 201, created.text
    body = created.json()
    assert body["follower_id"] == reader_id
    assert body["following_id"] == author_id
    assert isinstance(body["created_at"], str)

    duplicate = await async_client.post(
        f"{FOLLOWS_URL}{author_id}", headers=_headers(reader_token)
    )
    assert duplicate.status_code == 400
    assert duplicate.json()["detail"] == "Already following"

    author_profile = await async_client.get(f"{USERS_URL}{author_id}")
    assert author_profile.status_code == 200
    assert author_profile.json()["followers_count"] == 1
    assert author_profile.json()["following_count"] == 0
    assert author_profile.json()["is_following"] is False

    viewed_profile = await async_client.get(
        f"{USERS_URL}{author_id}", headers=_headers(reader_token)
    )
    assert viewed_profile.status_code == 200
    assert viewed_profile.json()["followers_count"] == 1
    assert viewed_profile.json()["is_following"] is True

    reader_profile = await async_client.get(
        f"{USERS_URL}{reader_id}", headers=_headers(reader_token)
    )
    assert reader_profile.json()["following_count"] == 1

    writers = await async_client.get(USERS_URL, headers=_headers(reader_token))
    assert writers.status_code == 200
    listed = {item["id"]: item for item in writers.json()["items"]}
    assert listed[author_id]["followers_count"] == 1
    assert listed[author_id]["is_following"] is True
    assert listed[reader_id]["is_following"] is False

    anonymous_writers = await async_client.get(USERS_URL)
    listed_anon = {item["id"]: item for item in anonymous_writers.json()["items"]}
    assert listed_anon[author_id]["is_following"] is False

    deleted = await async_client.delete(
        f"{FOLLOWS_URL}{author_id}", headers=_headers(reader_token)
    )
    assert deleted.status_code == 204
    again = await async_client.delete(f"{FOLLOWS_URL}{author_id}", headers=_headers(reader_token))
    assert again.status_code == 404
    assert again.json()["detail"] == "Follow not found"

    after = await async_client.get(f"{USERS_URL}{author_id}")
    assert after.json()["followers_count"] == 0

    # author_token must still be valid for the follow list helper below.
    assert author_token


@pytest.mark.asyncio
async def test_follow_lists_and_pagination(async_client):
    owner_id, owner_token = await _register(async_client, "owner")
    first_id, first_token = await _register(async_client, "first")
    second_id, _ = await _register(async_client, "second")

    assert (
        await async_client.post(f"{FOLLOWS_URL}{first_id}", headers=_headers(owner_token))
    ).status_code == 201
    assert (
        await async_client.post(f"{FOLLOWS_URL}{second_id}", headers=_headers(owner_token))
    ).status_code == 201
    assert (
        await async_client.post(f"{FOLLOWS_URL}{owner_id}", headers=_headers(first_token))
    ).status_code == 201

    following = await async_client.get(f"{FOLLOWS_URL}following/", headers=_headers(owner_token))
    assert following.status_code == 200, following.text
    body = following.json()
    assert body["total"] == 2
    assert [item["id"] for item in body["items"]] == [second_id, first_id]
    assert set(body["items"][0]) == {
        "id",
        "username",
        "bio",
        "created_at",
        "published_article_count",
        "followers_count",
        "is_following",
    }

    followers = await async_client.get(f"{FOLLOWS_URL}followers/", headers=_headers(owner_token))
    assert followers.status_code == 200
    assert [item["id"] for item in followers.json()["items"]] == [first_id]

    paged = await async_client.get(
        f"{FOLLOWS_URL}following/", params={"limit": 1, "offset": 1}, headers=_headers(owner_token)
    )
    assert paged.status_code == 200
    assert paged.json()["total"] == 2
    assert [item["id"] for item in paged.json()["items"]] == [first_id]

    public_following = await async_client.get(f"{FOLLOWS_URL}user/{owner_id}/following/")
    assert public_following.status_code == 200
    assert public_following.json()["total"] == 2
    assert all(item["is_following"] is False for item in public_following.json()["items"])

    assert (
        await async_client.post(f"{FOLLOWS_URL}{second_id}", headers=_headers(first_token))
    ).status_code == 201
    public_with_viewer = await async_client.get(
        f"{FOLLOWS_URL}user/{owner_id}/following/", headers=_headers(first_token)
    )
    assert {item["id"]: item["is_following"] for item in public_with_viewer.json()["items"]} == {
        first_id: False,
        second_id: True,
    }

    public_followers = await async_client.get(f"{FOLLOWS_URL}user/{owner_id}/followers/")
    assert public_followers.status_code == 200
    assert [item["id"] for item in public_followers.json()["items"]] == [first_id]

    missing_user = await async_client.get(f"{FOLLOWS_URL}user/999999/followers/")
    assert missing_user.status_code == 404

    unauth = await async_client.get(f"{FOLLOWS_URL}following/")
    assert unauth.status_code == 403


@pytest.mark.asyncio
async def test_following_articles_feed_and_inactive_users(
    async_client, get_async_session: AsyncSession
):
    reader_id, reader_token = await _register(async_client, "feedreader")
    followed_id, followed_token = await _register(async_client, "followed")
    other_id, other_token = await _register(async_client, "other")
    banned_id, banned_token = await _register(async_client, "banned")

    await _article(async_client, followed_id, followed_token, title="Followed published")
    await _article(
        async_client, followed_id, followed_token, title="Followed draft", is_published=False
    )
    await _article(async_client, other_id, other_token, title="Other published")
    await _article(async_client, banned_id, banned_token, title="Banned published")

    for target in (followed_id, other_id, banned_id):
        response = await async_client.post(
            f"{FOLLOWS_URL}{target}", headers=_headers(reader_token)
        )
        assert response.status_code == 201

    await get_async_session.execute(
        update(User).where(User.id == banned_id).values(status=AccountStatus.BANNED)
    )
    await get_async_session.commit()

    feed = await async_client.get(f"{ARTICLES_URL}following/", headers=_headers(reader_token))
    assert feed.status_code == 200, feed.text
    body = feed.json()
    assert body["total"] == 2
    titles = {item["title"] for item in body["items"]}
    assert titles == {"Followed published", "Other published"}
    assert "content" not in body["items"][0]

    followed_only = await async_client.get(
        f"{ARTICLES_URL}following/",
        params={"limit": 1, "offset": 0},
        headers=_headers(reader_token),
    )
    assert followed_only.status_code == 200
    assert followed_only.json()["total"] == 2
    assert len(followed_only.json()["items"]) == 1

    anonymous = await async_client.get(f"{ARTICLES_URL}following/")
    assert anonymous.status_code == 403

    # Banned target cannot be followed, and lists hide inactive accounts.
    fresh_id, fresh_token = await _register(async_client, "fresh")
    banned_follow = await async_client.post(
        f"{FOLLOWS_URL}{banned_id}", headers=_headers(fresh_token)
    )
    assert banned_follow.status_code == 404

    following = await async_client.get(f"{FOLLOWS_URL}following/", headers=_headers(reader_token))
    assert {item["id"] for item in following.json()["items"]} == {followed_id, other_id}
    assert reader_id > 0 and fresh_id > 0
