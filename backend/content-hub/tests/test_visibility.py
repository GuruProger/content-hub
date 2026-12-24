from uuid import uuid4

import pytest
from sqlalchemy import update

from api.auth.auth_utils import decode_jwt
from core.models import User
from core.models.user import AccountStatus

PASSWORD = "VisibilityPass123!"


async def _register(async_client, prefix: str) -> tuple[int, str]:
    suffix = uuid4().hex[:10]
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


def _headers(token: str) -> dict[str, str]:
    return {"Authorization": f"Bearer {token}"}


async def _create_article(
    async_client,
    user_id: int,
    token: str,
    *,
    title: str,
    tags: list[str] | None = None,
    published: bool = True,
) -> dict:
    response = await async_client.post(
        "/api/v1/articles/",
        headers=_headers(token),
        json={
            "title": title,
            "content": f"Visibility body for {title}.",
            "user_id": user_id,
            "is_published": published,
            "tags": tags or [],
        },
    )
    assert response.status_code == 201, response.text
    return response.json()


async def _create_comment(
    async_client,
    user_id: int,
    token: str,
    *,
    article_id: int,
    content: str,
) -> dict:
    response = await async_client.post(
        "/api/v1/comments/",
        headers=_headers(token),
        json={
            "content": content,
            "article_id": article_id,
            "user_id": user_id,
        },
    )
    assert response.status_code == 201, response.text
    return response.json()


async def _set_status(get_async_session, user_id: int, status: AccountStatus) -> None:
    async with get_async_session as session:
        await session.execute(
            update(User).where(User.id == user_id).values(status=status)
        )
        await session.commit()


@pytest.mark.asyncio
async def test_banned_and_deleted_authors_articles_hidden_from_public_surfaces(
    async_client, get_async_session
):
    owner_id, owner_token = await _register(async_client, "visown")
    banned_id, banned_token = await _register(async_client, "visban")
    deleted_id, deleted_token = await _register(async_client, "visdel")

    suffix = uuid4().hex[:8]
    shared_tag = f"000vis{suffix}"
    banned_only_tag = f"000visb{suffix}"
    deleted_only_tag = f"000visd{suffix}"
    active_title = f"Active visibility story {suffix}"
    banned_title = f"Banned visibility story {suffix}"
    deleted_title = f"Deleted visibility story {suffix}"

    active_article = await _create_article(
        async_client,
        owner_id,
        owner_token,
        title=active_title,
        tags=[shared_tag],
    )
    banned_article = await _create_article(
        async_client,
        banned_id,
        banned_token,
        title=banned_title,
        tags=[shared_tag, banned_only_tag],
    )
    deleted_article = await _create_article(
        async_client,
        deleted_id,
        deleted_token,
        title=deleted_title,
        tags=[shared_tag, deleted_only_tag],
    )

    bookmark = await async_client.post(
        "/api/v1/bookmarks/",
        headers=_headers(owner_token),
        json={"article_id": banned_article["id"], "user_id": owner_id},
    )
    assert bookmark.status_code == 201, bookmark.text
    like = await async_client.post(
        "/api/v1/like_articles/",
        headers=_headers(owner_token),
        json={"article_id": banned_article["id"], "user_id": owner_id},
    )
    assert like.status_code == 201, like.text

    await _set_status(get_async_session, banned_id, AccountStatus.BANNED)
    deleted = await async_client.delete(
        f"/api/v1/users/{deleted_id}", headers=_headers(deleted_token)
    )
    assert deleted.status_code == 204, deleted.text

    # Direct article reads.
    for hidden_id in (banned_article["id"], deleted_article["id"]):
        hidden = await async_client.get(f"/api/v1/articles/{hidden_id}")
        assert hidden.status_code == 404, hidden.text
        assert hidden.json()["detail"] == "Article not found"

    active = await async_client.get(f"/api/v1/articles/{active_article['id']}")
    assert active.status_code == 200, active.text
    assert active.json()["id"] == active_article["id"]

    # Suggested: search and tag filters must not leak hidden authors' stories.
    for title in (banned_title, deleted_title):
        search = await async_client.get(
            "/api/v1/articles/suggested/", params={"q": title}
        )
        assert search.status_code == 200, search.text
        assert search.json()["total"] == 0, search.text

    search_active = await async_client.get(
        "/api/v1/articles/suggested/", params={"q": active_title}
    )
    assert search_active.status_code == 200, search_active.text
    assert [item["id"] for item in search_active.json()["items"]] == [
        active_article["id"]
    ]

    for tag in (banned_only_tag, deleted_only_tag):
        tagged = await async_client.get(
            "/api/v1/articles/suggested/", params={"tags": tag}
        )
        assert tagged.status_code == 200, tagged.text
        assert tagged.json()["total"] == 0, tagged.text

    shared = await async_client.get(
        "/api/v1/articles/suggested/", params={"tags": shared_tag}
    )
    assert shared.status_code == 200, shared.text
    assert [item["id"] for item in shared.json()["items"]] == [
        active_article["id"]
    ]

    # Public user article listing for hidden authors is empty.
    for user_id in (banned_id, deleted_id):
        listed = await async_client.get(f"/api/v1/articles/user/{user_id}")
        assert listed.status_code == 200, listed.text
        assert listed.json()["total"] == 0, listed.text
        assert listed.json()["items"] == []

    # Related articles exclude hidden authors and hidden targets are 404.
    related = await async_client.get(
        f"/api/v1/articles/{active_article['id']}/related", params={"limit": 10}
    )
    assert related.status_code == 200, related.text
    related_ids = {item["id"] for item in related.json()["items"]}
    assert banned_article["id"] not in related_ids
    assert deleted_article["id"] not in related_ids
    assert related.json()["total"] == 0, related.text

    for hidden_id in (banned_article["id"], deleted_article["id"]):
        hidden_related = await async_client.get(
            f"/api/v1/articles/{hidden_id}/related"
        )
        assert hidden_related.status_code == 404, hidden_related.text
        assert hidden_related.json()["detail"] == "Article not found"

    # Feed surfaces.
    for user_id in (banned_id, deleted_id):
        feed = await async_client.get("/feed.xml", params={"user_id": user_id})
        assert feed.status_code == 200, feed.text
        assert banned_title not in feed.text
        assert deleted_title not in feed.text
        assert active_title not in feed.text

    shared_feed = await async_client.get("/feed.xml", params={"tag": shared_tag})
    assert shared_feed.status_code == 200, shared_feed.text
    assert active_title in shared_feed.text
    assert banned_title not in shared_feed.text
    assert deleted_title not in shared_feed.text

    # Sitemap entries.
    sitemap = await async_client.get("/sitemap.xml")
    assert sitemap.status_code == 200, sitemap.text
    assert f"/articles/{active_article['id']}" in sitemap.text
    assert f"/articles/{banned_article['id']}" not in sitemap.text
    assert f"/articles/{deleted_article['id']}" not in sitemap.text

    # Tags listing and counts.
    tags = await async_client.get("/api/v1/tags/", params={"limit": 100})
    assert tags.status_code == 200, tags.text
    tag_names = {item["name"]: item for item in tags.json()["items"]}
    assert banned_only_tag not in tag_names
    assert deleted_only_tag not in tag_names
    assert shared_tag in tag_names
    assert tag_names[shared_tag]["article_count"] == 1

    # Bookmarks and likes listings exclude hidden articles.
    bookmarks = await async_client.get(
        "/api/v1/bookmarks/", headers=_headers(owner_token)
    )
    assert bookmarks.status_code == 200, bookmarks.text
    assert bookmarks.json()["total"] == 0, bookmarks.text

    owner_likes = await async_client.get(
        f"/api/v1/like_articles/user/{owner_id}"
    )
    assert owner_likes.status_code == 200, owner_likes.text
    assert owner_likes.json()["total"] == 0, owner_likes.text


@pytest.mark.asyncio
async def test_banned_and_deleted_authors_comments_hidden_and_not_counted(
    async_client, get_async_session
):
    owner_id, owner_token = await _register(async_client, "viscomown")
    banned_id, banned_token = await _register(async_client, "viscomban")
    deleted_id, deleted_token = await _register(async_client, "viscomdel")

    suffix = uuid4().hex[:8]
    article = await _create_article(
        async_client,
        owner_id,
        owner_token,
        title=f"Comment visibility story {suffix}",
    )
    active_comment = await _create_comment(
        async_client,
        owner_id,
        owner_token,
        article_id=article["id"],
        content=f"Active comment {suffix}",
    )
    banned_comment = await _create_comment(
        async_client,
        banned_id,
        banned_token,
        article_id=article["id"],
        content=f"Banned comment {suffix}",
    )
    deleted_comment = await _create_comment(
        async_client,
        deleted_id,
        deleted_token,
        article_id=article["id"],
        content=f"Deleted comment {suffix}",
    )

    comment_like = await async_client.post(
        "/api/v1/like_comments/",
        headers=_headers(owner_token),
        json={"comment_id": banned_comment["id"], "user_id": owner_id},
    )
    assert comment_like.status_code == 201, comment_like.text

    await _set_status(get_async_session, banned_id, AccountStatus.BANNED)
    deleted = await async_client.delete(
        f"/api/v1/users/{deleted_id}", headers=_headers(deleted_token)
    )
    assert deleted.status_code == 204, deleted.text

    # Article comment list exposes only active authors' comments.
    listed = await async_client.get(
        f"/api/v1/comments/article/{article['id']}"
    )
    assert listed.status_code == 200, listed.text
    assert listed.json()["total"] == 1, listed.text
    assert [item["id"] for item in listed.json()["items"]] == [
        active_comment["id"]
    ]

    # Single comment read returns 404 for hidden authors.
    for hidden_comment_id in (banned_comment["id"], deleted_comment["id"]):
        detail = await async_client.get(f"/api/v1/comments/{hidden_comment_id}")
        assert detail.status_code == 404, detail.text
        assert detail.json()["detail"] == "Comment not found"

    # By-user comment listings are empty for hidden authors.
    for user_id in (banned_id, deleted_id):
        by_user = await async_client.get(f"/api/v1/comments/user/{user_id}")
        assert by_user.status_code == 200, by_user.text
        assert by_user.json()["total"] == 0, by_user.text

    # Comment likes on hidden comments are invisible.
    like_detail = await async_client.get(
        f"/api/v1/like_comments/{banned_comment['id']}/{owner_id}"
    )
    assert like_detail.status_code == 404, like_detail.text
    assert like_detail.json()["detail"] == "Like not found"

    like_list = await async_client.get(
        f"/api/v1/like_comments/comment/{banned_comment['id']}"
    )
    assert like_list.status_code == 404, like_list.text
    assert like_list.json()["detail"] == "Comment not found"

    user_like_list = await async_client.get(
        f"/api/v1/like_comments/user/{owner_id}"
    )
    assert user_like_list.status_code == 200, user_like_list.text
    assert user_like_list.json()["total"] == 0, user_like_list.text

    # Comment counts exclude hidden comments in article details and previews.
    article_response = await async_client.get(f"/api/v1/articles/{article['id']}")
    assert article_response.status_code == 200, article_response.text
    assert article_response.json()["comment_count"] == 1

    preview = await async_client.get(
        "/api/v1/articles/suggested/",
        params={"q": f"Comment visibility story {suffix}"},
    )
    assert preview.status_code == 200, preview.text
    assert preview.json()["items"][0]["comment_count"] == 1
