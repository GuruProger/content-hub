from uuid import uuid4

import pytest
from sqlalchemy import func, select, update
from sqlalchemy.ext.asyncio import AsyncSession

from api.auth.auth_utils import decode_jwt
from core.models import Comment, User
from core.models.user import AccountStatus

ARTICLES_URL = "/api/v1/articles/"
COMMENTS_URL = "/api/v1/comments/"
NOTIFICATIONS_URL = "/api/v1/notifications/"


def _headers(token: str) -> dict[str, str]:
    return {"Authorization": f"Bearer {token}"}


async def _register(async_client, prefix: str = "reply") -> tuple[int, str]:
    suffix = uuid4().hex[:10]
    response = await async_client.post(
        "/jwt/register/",
        json={
            "username": f"{prefix}_{suffix}",
            "email": f"{prefix}_{suffix}@example.com",
            "password": "ReplyPass123!",
        },
    )
    assert response.status_code == 201, response.text
    token = response.json()["access_token"]
    return int(decode_jwt(token)["sub"]), token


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
    async_client,
    article_id: int,
    user_id: int,
    token: str,
    content: str,
    *,
    parent_id: int | None = None,
) -> dict:
    payload: dict = {"article_id": article_id, "user_id": user_id, "content": content}
    if parent_id is not None:
        payload["parent_id"] = parent_id
    response = await async_client.post(COMMENTS_URL, headers=_headers(token), json=payload)
    assert response.status_code == 201, response.text
    return response.json()


async def _post_reply(
    async_client,
    article_id: int,
    user_id: int,
    token: str,
    content: str,
    parent_id: int | None,
):
    return await async_client.post(
        COMMENTS_URL,
        headers=_headers(token),
        json={
            "article_id": article_id,
            "user_id": user_id,
            "content": content,
            "parent_id": parent_id,
        },
    )


async def _article_comments(async_client, article_id: int, **params) -> dict:
    response = await async_client.get(f"{COMMENTS_URL}article/{article_id}", params=params or None)
    assert response.status_code == 200, response.text
    return response.json()


async def _notifications(async_client, token: str) -> dict:
    response = await async_client.get(NOTIFICATIONS_URL, headers=_headers(token))
    assert response.status_code == 200, response.text
    return response.json()


@pytest.mark.asyncio
async def test_reply_creation_nested_listing_and_notifications(async_client):
    author_id, author_token = await _register(async_client, "reply_author")
    commenter_id, commenter_token = await _register(async_client, "reply_commenter")
    replier_id, replier_token = await _register(async_client, "reply_replier")
    article = await _create_article(async_client, author_id, author_token, "Reply story")
    article_id = article["id"]

    root = await _create_comment(
        async_client, article_id, commenter_id, commenter_token, "Root question"
    )
    assert root["parent_id"] is None
    assert root["reply_count"] == 0
    assert root["replies"] == []

    reply = await _create_comment(
        async_client,
        article_id,
        replier_id,
        replier_token,
        "First answer",
        parent_id=root["id"],
    )
    assert reply["parent_id"] == root["id"]
    assert reply["replies"] == []
    assert reply["author"]["id"] == replier_id

    listing = await _article_comments(async_client, article_id)
    assert listing["total"] == 1
    assert [item["id"] for item in listing["items"]] == [root["id"]]
    thread = listing["items"][0]
    assert thread["reply_count"] == 1
    assert [item["id"] for item in thread["replies"]] == [reply["id"]]
    assert thread["replies"][0]["parent_id"] == root["id"]

    fetched_root = await async_client.get(f"{COMMENTS_URL}{root['id']}")
    assert fetched_root.status_code == 200
    assert [item["id"] for item in fetched_root.json()["replies"]] == [reply["id"]]
    fetched_reply = await async_client.get(f"{COMMENTS_URL}{reply['id']}")
    assert fetched_reply.status_code == 200
    assert fetched_reply.json()["parent_id"] == root["id"]
    assert fetched_reply.json()["replies"] == []

    author_listing = await _notifications(async_client, author_token)
    assert author_listing["total"] == 2
    reply_comment_notification = next(
        item
        for item in author_listing["items"]
        if item["comment_id"] == reply["id"] and item["type"] == "comment"
    )
    assert reply_comment_notification["actor"]["id"] == replier_id

    commenter_listing = await _notifications(async_client, commenter_token)
    assert commenter_listing["total"] == 1
    reply_notification = commenter_listing["items"][0]
    assert reply_notification["type"] == "reply"
    assert reply_notification["comment_id"] == reply["id"]
    assert reply_notification["comment_excerpt"] == "First answer"
    assert reply_notification["article_id"] == article_id
    assert reply_notification["actor"]["id"] == replier_id

    # The article author replying to the root notifies only the root author.
    await _create_comment(
        async_client,
        article_id,
        author_id,
        author_token,
        "Author reply",
        parent_id=root["id"],
    )
    commenter_after_author = await _notifications(async_client, commenter_token)
    assert commenter_after_author["total"] == 2
    author_after = await _notifications(async_client, author_token)
    assert author_after["total"] == 2

    # A root author replying to their own comment does not notify themselves.
    before_self = await _notifications(async_client, commenter_token)
    await _create_comment(
        async_client,
        article_id,
        commenter_id,
        commenter_token,
        "Self follow-up",
        parent_id=root["id"],
    )
    after_self = await _notifications(async_client, commenter_token)
    assert after_self["total"] == before_self["total"]
    # The article author is still notified about the new comment on their story.
    author_after_self = await _notifications(async_client, author_token)
    assert author_after_self["total"] == 3


@pytest.mark.asyncio
async def test_replies_ordering_pagination_and_inactive_author(
    async_client, get_async_session: AsyncSession
):
    author_id, author_token = await _register(async_client, "order_author")
    first_id, first_token = await _register(async_client, "order_first")
    second_id, second_token = await _register(async_client, "order_second")
    article = await _create_article(async_client, author_id, author_token, "Ordering story")
    article_id = article["id"]

    root_a = await _create_comment(async_client, article_id, first_id, first_token, "Root A")
    root_b = await _create_comment(async_client, article_id, first_id, first_token, "Root B")
    reply_one = await _create_comment(
        async_client, article_id, second_id, second_token, "Reply one", parent_id=root_a["id"]
    )
    reply_two = await _create_comment(
        async_client, article_id, first_id, first_token, "Reply two", parent_id=root_a["id"]
    )

    page = await _article_comments(async_client, article_id, limit=1, offset=0)
    assert page["total"] == 2
    assert len(page["items"]) == 1
    assert page["items"][0]["id"] == root_a["id"]
    assert page["items"][0]["reply_count"] == 2
    assert [reply["id"] for reply in page["items"][0]["replies"]] == [
        reply_one["id"],
        reply_two["id"],
    ]

    second_page = await _article_comments(async_client, article_id, limit=1, offset=1)
    assert second_page["total"] == 2
    assert [item["id"] for item in second_page["items"]] == [root_b["id"]]
    assert second_page["items"][0]["replies"] == []

    profile = await async_client.get(f"{COMMENTS_URL}user/{first_id}", params={"limit": 100})
    assert profile.status_code == 200
    assert profile.json()["total"] == 3

    await get_async_session.execute(
        update(User).where(User.id == second_id).values(status=AccountStatus.BANNED)
    )
    await get_async_session.commit()
    filtered = await _article_comments(async_client, article_id, limit=10)
    thread = next(item for item in filtered["items"] if item["id"] == root_a["id"])
    assert [reply["id"] for reply in thread["replies"]] == [reply_two["id"]]
    assert thread["reply_count"] == 1


@pytest.mark.asyncio
async def test_reply_validation_errors(async_client, get_async_session: AsyncSession):
    author_id, author_token = await _register(async_client, "valid_author")
    other_id, other_token = await _register(async_client, "valid_other")
    article = await _create_article(async_client, author_id, author_token, "Validation story")
    other_article = await _create_article(async_client, author_id, author_token, "Other story")
    article_id = article["id"]
    other_article_id = other_article["id"]

    root = await _create_comment(async_client, article_id, author_id, author_token, "Root")
    root_other_article = await _create_comment(
        async_client, other_article_id, author_id, author_token, "Other root"
    )
    reply = await _create_comment(
        async_client,
        article_id,
        author_id,
        author_token,
        "Reply",
        parent_id=root["id"],
    )

    missing = await _post_reply(
        async_client, article_id, other_id, other_token, "Missing parent", 999999
    )
    assert missing.status_code == 404, missing.text
    assert missing.json()["detail"] == "Parent comment not found"

    cross_article = await _post_reply(
        async_client,
        article_id,
        other_id,
        other_token,
        "Cross article",
        root_other_article["id"],
    )
    assert cross_article.status_code == 422, cross_article.text
    assert cross_article.json()["detail"] == "Parent comment must belong to the same article"

    nested = await _post_reply(
        async_client, article_id, other_id, other_token, "Nested reply", reply["id"]
    )
    assert nested.status_code == 422, nested.text
    assert nested.json()["detail"] == "Replies can only be one level deep"

    hidden_root = await _create_comment(
        async_client, article_id, other_id, other_token, "Root to hide"
    )
    await get_async_session.execute(
        update(User).where(User.id == other_id).values(status=AccountStatus.BANNED)
    )
    await get_async_session.commit()
    hidden_parent = await _post_reply(
        async_client, article_id, author_id, author_token, "Hidden parent", hidden_root["id"]
    )
    assert hidden_parent.status_code == 404, hidden_parent.text
    assert hidden_parent.json()["detail"] == "Parent comment not found"


@pytest.mark.asyncio
async def test_reply_cascade_delete_and_single_reply_delete(
    async_client, get_async_session: AsyncSession
):
    author_id, author_token = await _register(async_client, "delete_author")
    replier_id, replier_token = await _register(async_client, "delete_replier")
    article = await _create_article(async_client, author_id, author_token, "Delete story")
    article_id = article["id"]

    root = await _create_comment(async_client, article_id, author_id, author_token, "Delete root")
    reply = await _create_comment(
        async_client,
        article_id,
        replier_id,
        replier_token,
        "Delete reply",
        parent_id=root["id"],
    )
    second_root = await _create_comment(
        async_client, article_id, author_id, author_token, "Second root"
    )
    second_reply = await _create_comment(
        async_client,
        article_id,
        replier_id,
        replier_token,
        "Single reply",
        parent_id=second_root["id"],
    )

    delete_reply = await async_client.delete(
        f"{COMMENTS_URL}{second_reply['id']}", headers=_headers(replier_token)
    )
    assert delete_reply.status_code == 204, delete_reply.text
    root_after_reply_delete = await async_client.get(f"{COMMENTS_URL}{second_root['id']}")
    assert root_after_reply_delete.status_code == 200
    assert root_after_reply_delete.json()["reply_count"] == 0
    assert root_after_reply_delete.json()["replies"] == []

    delete_root = await async_client.delete(
        f"{COMMENTS_URL}{root['id']}", headers=_headers(author_token)
    )
    assert delete_root.status_code == 204, delete_root.text
    missing_reply = await async_client.get(f"{COMMENTS_URL}{reply['id']}")
    assert missing_reply.status_code == 404
    remaining = (
        await get_async_session.execute(
            select(func.count(Comment.id)).where(
                Comment.id.in_([root["id"], reply["id"], second_reply["id"]])
            )
        )
    ).scalar_one()
    assert remaining == 0
    listing = await _article_comments(async_client, article_id)
    assert listing["total"] == 1
    assert [item["id"] for item in listing["items"]] == [second_root["id"]]
