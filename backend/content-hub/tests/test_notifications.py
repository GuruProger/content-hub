from uuid import uuid4

import pytest
from sqlalchemy import update
from sqlalchemy.ext.asyncio import AsyncSession

from api.auth.auth_utils import decode_jwt
from core.models import User
from core.models.user import AccountStatus

NOTIFICATIONS_URL = "/api/v1/notifications/"
ARTICLES_URL = "/api/v1/articles/"
COMMENTS_URL = "/api/v1/comments/"
LIKE_ARTICLES_URL = "/api/v1/like_articles/"
LIKE_COMMENTS_URL = "/api/v1/like_comments/"
FOLLOWS_URL = "/api/v1/follows/"


async def _register(async_client, prefix: str = "notify") -> tuple[int, str]:
    suffix = uuid4().hex[:10]
    response = await async_client.post(
        "/jwt/register/",
        json={
            "username": f"{prefix}_{suffix}",
            "email": f"{prefix}_{suffix}@example.com",
            "password": "NotifyPass123!",
        },
    )
    assert response.status_code == 201, response.text
    token = response.json()["access_token"]
    return int(decode_jwt(token)["sub"]), token


def _headers(token: str) -> dict[str, str]:
    return {"Authorization": f"Bearer {token}"}


async def _create_article(async_client, author_id: int, token: str, title: str) -> dict:
    response = await async_client.post(
        ARTICLES_URL,
        headers=_headers(token),
        json={
            "title": title,
            "content": f"{title} body content",
            "user_id": author_id,
            "is_published": True,
            "tags": [],
        },
    )
    assert response.status_code == 201, response.text
    return response.json()


async def _create_comment(
    async_client, article_id: int, user_id: int, token: str, content: str
) -> dict:
    response = await async_client.post(
        COMMENTS_URL,
        headers=_headers(token),
        json={"article_id": article_id, "user_id": user_id, "content": content},
    )
    assert response.status_code == 201, response.text
    return response.json()


async def _notifications(async_client, token: str, **params) -> dict:
    response = await async_client.get(
        NOTIFICATIONS_URL, headers=_headers(token), params=params or None
    )
    assert response.status_code == 200, response.text
    return response.json()


async def _unread_count(async_client, token: str) -> int:
    response = await async_client.get(f"{NOTIFICATIONS_URL}unread-count", headers=_headers(token))
    assert response.status_code == 200, response.text
    return response.json()["count"]


@pytest.mark.asyncio
async def test_notifications_created_for_targets_and_deduplicated(async_client):
    author_id, author_token = await _register(async_client, "author")
    reader_id, reader_token = await _register(async_client, "reader")
    article = await _create_article(async_client, author_id, author_token, "Notify me story")
    article_id = article["id"]

    # Comment on the author's article notifies the author.
    reader_comment = await _create_comment(
        async_client, article_id, reader_id, reader_token, "  Great   story!\nThanks  "
    )
    listing = await _notifications(async_client, author_token)
    assert listing["total"] == 1
    notification = listing["items"][0]
    assert notification["type"] == "comment"
    assert notification["actor"] == {
        "id": reader_id,
        "username": reader_comment["author"]["username"],
    }
    assert notification["article_id"] == article_id
    assert notification["article_title"] == "Notify me story"
    assert notification["comment_id"] == reader_comment["id"]
    assert notification["comment_excerpt"] == "Great story! Thanks"
    assert notification["read_at"] is None
    assert await _unread_count(async_client, author_token) == 1

    # Commenting on your own article never notifies yourself.
    author_comment = await _create_comment(
        async_client, article_id, author_id, author_token, "Author reply on own story"
    )
    assert (await _notifications(async_client, author_token))["total"] == 1
    assert (await _notifications(async_client, reader_token))["total"] == 0

    # Liking an article notifies once even across unlike/re-like cycles.
    like = await async_client.post(
        LIKE_ARTICLES_URL,
        headers=_headers(reader_token),
        json={"article_id": article_id, "user_id": reader_id},
    )
    assert like.status_code == 201, like.text
    unlike = await async_client.delete(
        f"{LIKE_ARTICLES_URL}{article_id}/{reader_id}", headers=_headers(reader_token)
    )
    assert unlike.status_code == 204
    relike = await async_client.post(
        LIKE_ARTICLES_URL,
        headers=_headers(reader_token),
        json={"article_id": article_id, "user_id": reader_id},
    )
    assert relike.status_code == 201
    # Author self-like does not notify.
    self_like = await async_client.post(
        LIKE_ARTICLES_URL,
        headers=_headers(author_token),
        json={"article_id": article_id, "user_id": author_id},
    )
    assert self_like.status_code == 201

    listing = await _notifications(async_client, author_token)
    assert listing["total"] == 2
    like_item = next(item for item in listing["items"] if item["type"] == "like_article")
    assert like_item["actor"]["id"] == reader_id
    assert like_item["comment_id"] is None
    assert listing["items"][0]["created_at"] >= listing["items"][1]["created_at"]

    # Liking the author's comment notifies the comment author once.
    like_comment = await async_client.post(
        LIKE_COMMENTS_URL,
        headers=_headers(reader_token),
        json={"comment_id": author_comment["id"], "user_id": reader_id},
    )
    assert like_comment.status_code == 201, like_comment.text
    like_comment_again = await async_client.delete(
        f"{LIKE_COMMENTS_URL}{author_comment['id']}/{reader_id}",
        headers=_headers(reader_token),
    )
    assert like_comment_again.status_code == 204
    re_like_comment = await async_client.post(
        LIKE_COMMENTS_URL,
        headers=_headers(reader_token),
        json={"comment_id": author_comment["id"], "user_id": reader_id},
    )
    assert re_like_comment.status_code == 201
    # Self-like on own comment does not notify.
    await async_client.post(
        LIKE_COMMENTS_URL,
        headers=_headers(author_token),
        json={"comment_id": author_comment["id"], "user_id": author_id},
    )

    listing = await _notifications(async_client, author_token)
    assert listing["total"] == 3
    like_comment_item = next(item for item in listing["items"] if item["type"] == "like_comment")
    assert like_comment_item["comment_id"] == author_comment["id"]
    assert like_comment_item["article_id"] == article_id

    # Follow notifies once even after unfollow/follow.
    follow = await async_client.post(f"{FOLLOWS_URL}{author_id}", headers=_headers(reader_token))
    assert follow.status_code == 201
    unfollow = await async_client.delete(
        f"{FOLLOWS_URL}{author_id}", headers=_headers(reader_token)
    )
    assert unfollow.status_code == 204
    refollow = await async_client.post(f"{FOLLOWS_URL}{author_id}", headers=_headers(reader_token))
    assert refollow.status_code == 201
    listing = await _notifications(async_client, author_token)
    assert listing["total"] == 4
    follow_item = next(item for item in listing["items"] if item["type"] == "follow")
    assert follow_item["actor"]["id"] == reader_id
    assert follow_item["article_id"] is None
    assert follow_item["comment_id"] is None
    assert await _unread_count(async_client, author_token) == 4


@pytest.mark.asyncio
async def test_notification_read_actions_pagination_and_auth(async_client):
    author_id, author_token = await _register(async_client, "reader_owner")
    first_id, first_token = await _register(async_client, "fan")
    second_id, second_token = await _register(async_client, "fan2")
    article = await _create_article(async_client, author_id, author_token, "Read actions story")
    article_id = article["id"]

    await _create_comment(async_client, article_id, first_id, first_token, "First comment")
    await _create_comment(async_client, article_id, second_id, second_token, "Second comment")

    anonymous = await async_client.get(NOTIFICATIONS_URL)
    assert anonymous.status_code == 403
    anonymous_count = await async_client.get(f"{NOTIFICATIONS_URL}unread-count")
    assert anonymous_count.status_code == 403

    listing = await _notifications(async_client, author_token)
    assert listing["total"] == 2
    assert listing["limit"] == 20
    first_id_notification = listing["items"][0]["id"]
    second_id_notification = listing["items"][1]["id"]

    paged = await _notifications(async_client, author_token, limit=1, offset=1)
    assert paged["total"] == 2
    assert [item["id"] for item in paged["items"]] == [second_id_notification]

    mark = await async_client.patch(
        f"{NOTIFICATIONS_URL}{first_id_notification}/read", headers=_headers(author_token)
    )
    assert mark.status_code == 200, mark.text
    assert mark.json()["read_at"] is not None
    repeat = await async_client.patch(
        f"{NOTIFICATIONS_URL}{first_id_notification}/read", headers=_headers(author_token)
    )
    assert repeat.status_code == 200
    assert repeat.json()["read_at"] == mark.json()["read_at"]
    assert await _unread_count(async_client, author_token) == 1

    unread_only = await _notifications(async_client, author_token, unread=True)
    assert [item["id"] for item in unread_only["items"]] == [second_id_notification]

    foreign = await async_client.patch(
        f"{NOTIFICATIONS_URL}{second_id_notification}/read", headers=_headers(first_token)
    )
    assert foreign.status_code == 404
    assert foreign.json()["detail"] == "Notification not found"

    read_all = await async_client.post(
        f"{NOTIFICATIONS_URL}read-all", headers=_headers(author_token)
    )
    assert read_all.status_code == 200
    assert read_all.json() == {"updated": 1}
    assert await _unread_count(async_client, author_token) == 0
    after = await _notifications(async_client, author_token)
    assert all(item["read_at"] is not None for item in after["items"])
    empty_read_all = await async_client.post(
        f"{NOTIFICATIONS_URL}read-all", headers=_headers(author_token)
    )
    assert empty_read_all.json() == {"updated": 0}


@pytest.mark.asyncio
async def test_notifications_hide_inactive_actors(async_client, get_async_session: AsyncSession):
    author_id, author_token = await _register(async_client, "hidden_author")
    actor_id, actor_token = await _register(async_client, "hidden_actor")
    article = await _create_article(async_client, author_id, author_token, "Hidden actors story")
    article_id = article["id"]

    await _create_comment(async_client, article_id, actor_id, actor_token, "Soon hidden")
    await async_client.post(
        LIKE_ARTICLES_URL,
        headers=_headers(actor_token),
        json={"article_id": article_id, "user_id": actor_id},
    )
    assert await _unread_count(async_client, author_token) == 2

    await get_async_session.execute(
        update(User).where(User.id == actor_id).values(status=AccountStatus.BANNED)
    )
    await get_async_session.commit()

    listing = await _notifications(async_client, author_token)
    assert listing["total"] == 0
    assert await _unread_count(async_client, author_token) == 0

    await get_async_session.execute(
        update(User).where(User.id == actor_id).values(status=AccountStatus.DELETED)
    )
    await get_async_session.commit()
    listing = await _notifications(async_client, author_token)
    assert listing["total"] == 0
