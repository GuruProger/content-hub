from typing import Any, AsyncGenerator
from uuid import uuid4

import pytest
import pytest_asyncio
from sqlalchemy import update
from sqlalchemy.ext.asyncio import AsyncSession

from api.auth.auth_utils import encode_jwt, hash_password
from core.models.article import Article
from core.models.comment import Comment
from core.models.user import AccountStatus, User


def _auth_headers(user: User) -> dict[str, str]:
    token = encode_jwt(
        {
            "sub": str(user.id),
            "ver": user.token_version,
        }
    )
    return {"Authorization": f"Bearer {token}"}


async def _new_user(get_async_session, prefix: str) -> User:
    suffix = uuid4().hex[:8]
    username = f"{prefix}_{suffix}"
    user = User(
        username=username,
        email=f"{username}@example.com",
        password=hash_password("test_password"),
    )
    async with get_async_session as session:
        session.add(user)
        await session.commit()
        await session.refresh(user)
    return user


@pytest_asyncio.fixture()
async def owner_user(get_async_session: AsyncSession) -> AsyncGenerator[User, Any]:
    user = await _new_user(get_async_session, "draft_owner")
    yield user
    async with get_async_session as session:
        user = await session.get(User, user.id)
        if user is not None:
            await session.delete(user)
            await session.commit()


@pytest_asyncio.fixture()
async def other_user(get_async_session: AsyncSession) -> AsyncGenerator[User, Any]:
    user = await _new_user(get_async_session, "draft_other")
    yield user
    async with get_async_session as session:
        user = await session.get(User, user.id)
        if user is not None:
            await session.delete(user)
            await session.commit()


@pytest_asyncio.fixture()
async def draft_article(
    get_async_session: AsyncSession, owner_user: User
) -> AsyncGenerator[Article, Any]:
    async with get_async_session as session:
        article = Article(
            title="Draft article",
            content="Draft content",
            user_id=owner_user.id,
            is_published=False,
        )
        session.add(article)
        await session.commit()
        await session.refresh(article)
    yield article


@pytest_asyncio.fixture()
async def published_article(
    get_async_session: AsyncSession, owner_user: User
) -> AsyncGenerator[Article, Any]:
    async with get_async_session as session:
        article = Article(
            title="Published article",
            content="Published content",
            user_id=owner_user.id,
            is_published=True,
        )
        session.add(article)
        await session.commit()
        await session.refresh(article)
    yield article


@pytest_asyncio.fixture()
async def draft_comment(
    get_async_session: AsyncSession, draft_article: Article, owner_user: User
) -> AsyncGenerator[Comment, Any]:
    async with get_async_session as session:
        comment = Comment(
            content="Draft comment",
            article_id=draft_article.id,
            user_id=owner_user.id,
        )
        session.add(comment)
        await session.commit()
        await session.refresh(comment)
    yield comment


@pytest_asyncio.fixture()
async def published_comment(
    get_async_session: AsyncSession, published_article: Article, owner_user: User
) -> AsyncGenerator[Comment, Any]:
    async with get_async_session as session:
        comment = Comment(
            content="Published comment",
            article_id=published_article.id,
            user_id=owner_user.id,
        )
        session.add(comment)
        await session.commit()
        await session.refresh(comment)
    yield comment


@pytest.mark.asyncio
async def test_anonymous_cannot_see_draft_comments(
    async_client, owner_user, draft_article, draft_comment, published_comment
):
    list_response = await async_client.get(
        f"/api/v1/comments/article/{draft_article.id}"
    )
    assert list_response.status_code == 404, list_response.text
    assert list_response.json()["detail"] == "Article not found"

    detail_response = await async_client.get(
        f"/api/v1/comments/{draft_comment.id}"
    )
    assert detail_response.status_code == 404, detail_response.text
    assert detail_response.json()["detail"] == "Comment not found"

    user_response = await async_client.get(
        f"/api/v1/comments/user/{owner_user.id}"
    )
    assert user_response.status_code == 200, user_response.text
    data = user_response.json()
    assert data["total"] == 1
    assert [item["id"] for item in data["items"]] == [published_comment.id]


@pytest.mark.asyncio
async def test_other_user_cannot_read_or_write_draft_comments(
    async_client,
    owner_user,
    other_user,
    draft_article,
    draft_comment,
    published_comment,
):
    headers = _auth_headers(other_user)

    list_response = await async_client.get(
        f"/api/v1/comments/article/{draft_article.id}", headers=headers
    )
    assert list_response.status_code == 404, list_response.text
    assert list_response.json()["detail"] == "Article not found"

    detail_response = await async_client.get(
        f"/api/v1/comments/{draft_comment.id}", headers=headers
    )
    assert detail_response.status_code == 404, detail_response.text
    assert detail_response.json()["detail"] == "Comment not found"

    user_response = await async_client.get(
        f"/api/v1/comments/user/{owner_user.id}", headers=headers
    )
    assert user_response.status_code == 200, user_response.text
    assert [item["id"] for item in user_response.json()["items"]] == [
        published_comment.id
    ]

    create_response = await async_client.post(
        "/api/v1/comments/",
        json={
            "content": "Sneaky comment",
            "article_id": draft_article.id,
            "user_id": other_user.id,
        },
        headers=headers,
    )
    assert create_response.status_code == 404, create_response.text
    assert create_response.json()["detail"] == "Article not found"

    update_response = await async_client.put(
        f"/api/v1/comments/{draft_comment.id}",
        json={"content": "Tampered"},
        headers=headers,
    )
    assert update_response.status_code == 404, update_response.text
    assert update_response.json()["detail"] == "Comment not found"

    delete_response = await async_client.delete(
        f"/api/v1/comments/{draft_comment.id}", headers=headers
    )
    assert delete_response.status_code == 404, delete_response.text
    assert delete_response.json()["detail"] == "Comment not found"


@pytest.mark.asyncio
async def test_owner_can_read_and_write_draft_comments(
    async_client, owner_user, draft_article, draft_comment
):
    headers = _auth_headers(owner_user)

    list_response = await async_client.get(
        f"/api/v1/comments/article/{draft_article.id}", headers=headers
    )
    assert list_response.status_code == 200, list_response.text
    assert list_response.json()["total"] == 1

    detail_response = await async_client.get(
        f"/api/v1/comments/{draft_comment.id}", headers=headers
    )
    assert detail_response.status_code == 200, detail_response.text
    assert detail_response.json()["id"] == draft_comment.id

    create_response = await async_client.post(
        "/api/v1/comments/",
        json={
            "content": "Owner comment",
            "article_id": draft_article.id,
            "user_id": owner_user.id,
        },
        headers=headers,
    )
    assert create_response.status_code == 201, create_response.text
    comment_id = create_response.json()["id"]

    update_response = await async_client.put(
        f"/api/v1/comments/{comment_id}",
        json={"content": "Updated owner comment"},
        headers=headers,
    )
    assert update_response.status_code == 200, update_response.text
    assert update_response.json()["content"] == "Updated owner comment"

    delete_response = await async_client.delete(
        f"/api/v1/comments/{comment_id}", headers=headers
    )
    assert delete_response.status_code == 204, delete_response.text


@pytest.mark.asyncio
async def test_foreign_draft_update_and_delete_hidden_as_404(
    async_client,
    owner_user,
    other_user,
    draft_article,
    published_article,
):
    other_headers = _auth_headers(other_user)

    foreign_draft_patch = await async_client.patch(
        f"/api/v1/articles/{draft_article.id}",
        json={"title": "Hacked draft"},
        headers=other_headers,
    )
    assert foreign_draft_patch.status_code == 404, foreign_draft_patch.text
    assert foreign_draft_patch.json()["detail"] == "Article not found"

    foreign_draft_delete = await async_client.delete(
        f"/api/v1/articles/{draft_article.id}", headers=other_headers
    )
    assert foreign_draft_delete.status_code == 404, foreign_draft_delete.text
    assert foreign_draft_delete.json()["detail"] == "Article not found"

    foreign_published_patch = await async_client.patch(
        f"/api/v1/articles/{published_article.id}",
        json={"title": "Hacked published"},
        headers=other_headers,
    )
    assert foreign_published_patch.status_code == 403, foreign_published_patch.text
    assert foreign_published_patch.json()["detail"] == "No access."

    foreign_published_delete = await async_client.delete(
        f"/api/v1/articles/{published_article.id}", headers=other_headers
    )
    assert foreign_published_delete.status_code == 403, foreign_published_delete.text
    assert foreign_published_delete.json()["detail"] == "No access."

    for method in ("patch", "delete"):
        missing = await getattr(async_client, method)(
            "/api/v1/articles/999999999",
            **({"json": {"title": "Missing"}} if method == "patch" else {}),
            headers=other_headers,
        )
        assert missing.status_code == 404, missing.text
        assert missing.json()["detail"] == "Article not found"

    owner_headers = _auth_headers(owner_user)
    owner_patch = await async_client.patch(
        f"/api/v1/articles/{draft_article.id}",
        json={"title": "Owner updated draft"},
        headers=owner_headers,
    )
    assert owner_patch.status_code == 200, owner_patch.text
    assert owner_patch.json()["title"] == "Owner updated draft"

    owner_delete = await async_client.delete(
        f"/api/v1/articles/{draft_article.id}", headers=owner_headers
    )
    assert owner_delete.status_code == 204, owner_delete.text


@pytest.mark.asyncio
async def test_article_by_banned_author_update_and_delete_return_404(
    async_client,
    get_async_session,
    owner_user,
    other_user,
    published_article,
):
    async with get_async_session as session:
        await session.execute(
            update(User)
            .where(User.id == owner_user.id)
            .values(status=AccountStatus.BANNED)
        )
        await session.commit()

    other_headers = _auth_headers(other_user)

    patch_response = await async_client.patch(
        f"/api/v1/articles/{published_article.id}",
        json={"title": "Hacked banned author article"},
        headers=other_headers,
    )
    assert patch_response.status_code == 404, patch_response.text
    assert patch_response.json()["detail"] == "Article not found"

    delete_response = await async_client.delete(
        f"/api/v1/articles/{published_article.id}", headers=other_headers
    )
    assert delete_response.status_code == 404, delete_response.text
    assert delete_response.json()["detail"] == "Article not found"


@pytest.mark.asyncio
async def test_like_articles_respect_draft_visibility(
    async_client, owner_user, other_user, draft_article, published_article
):
    owner_headers = _auth_headers(owner_user)
    other_headers = _auth_headers(other_user)

    other_like = await async_client.post(
        "/api/v1/like_articles/",
        json={"article_id": draft_article.id, "user_id": other_user.id},
        headers=other_headers,
    )
    assert other_like.status_code == 404, other_like.text
    assert other_like.json()["detail"] == "Article not found"

    owner_like = await async_client.post(
        "/api/v1/like_articles/",
        json={"article_id": draft_article.id, "user_id": owner_user.id},
        headers=owner_headers,
    )
    assert owner_like.status_code == 201, owner_like.text

    anon_get = await async_client.get(
        f"/api/v1/like_articles/{draft_article.id}/{owner_user.id}"
    )
    assert anon_get.status_code == 404, anon_get.text
    assert anon_get.json()["detail"] == "Like not found"

    other_get = await async_client.get(
        f"/api/v1/like_articles/{draft_article.id}/{owner_user.id}",
        headers=other_headers,
    )
    assert other_get.status_code == 404, other_get.text
    assert other_get.json()["detail"] == "Like not found"

    owner_get = await async_client.get(
        f"/api/v1/like_articles/{draft_article.id}/{owner_user.id}",
        headers=owner_headers,
    )
    assert owner_get.status_code == 200, owner_get.text
    assert owner_get.json()["article_id"] == draft_article.id

    other_list = await async_client.get(
        f"/api/v1/like_articles/article/{draft_article.id}",
        headers=other_headers,
    )
    assert other_list.status_code == 404, other_list.text
    assert other_list.json()["detail"] == "Article not found"

    owner_list = await async_client.get(
        f"/api/v1/like_articles/article/{draft_article.id}",
        headers=owner_headers,
    )
    assert owner_list.status_code == 200, owner_list.text
    assert owner_list.json()["total"] == 1

    anon_user_list = await async_client.get(
        f"/api/v1/like_articles/user/{owner_user.id}"
    )
    assert anon_user_list.status_code == 200, anon_user_list.text
    assert anon_user_list.json()["total"] == 0

    owner_user_list = await async_client.get(
        f"/api/v1/like_articles/user/{owner_user.id}", headers=owner_headers
    )
    assert owner_user_list.status_code == 200, owner_user_list.text
    assert owner_user_list.json()["total"] == 1

    published_like = await async_client.post(
        "/api/v1/like_articles/",
        json={"article_id": published_article.id, "user_id": other_user.id},
        headers=other_headers,
    )
    assert published_like.status_code == 201, published_like.text
    anon_published_list = await async_client.get(
        f"/api/v1/like_articles/user/{other_user.id}"
    )
    assert anon_published_list.status_code == 200, anon_published_list.text
    assert anon_published_list.json()["total"] == 1

    other_delete = await async_client.delete(
        f"/api/v1/like_articles/{draft_article.id}/{owner_user.id}",
        headers=other_headers,
    )
    assert other_delete.status_code == 403, other_delete.text
    assert other_delete.json()["detail"] == "No access."

    owner_delete = await async_client.delete(
        f"/api/v1/like_articles/{draft_article.id}/{owner_user.id}",
        headers=owner_headers,
    )
    assert owner_delete.status_code == 204, owner_delete.text


@pytest.mark.asyncio
async def test_like_comments_respect_draft_visibility(
    async_client,
    owner_user,
    other_user,
    draft_comment,
    published_comment,
):
    owner_headers = _auth_headers(owner_user)
    other_headers = _auth_headers(other_user)

    other_like = await async_client.post(
        "/api/v1/like_comments/",
        json={"comment_id": draft_comment.id, "user_id": other_user.id},
        headers=other_headers,
    )
    assert other_like.status_code == 404, other_like.text
    assert other_like.json()["detail"] == "Comment not found"

    owner_like = await async_client.post(
        "/api/v1/like_comments/",
        json={"comment_id": draft_comment.id, "user_id": owner_user.id},
        headers=owner_headers,
    )
    assert owner_like.status_code == 201, owner_like.text

    anon_get = await async_client.get(
        f"/api/v1/like_comments/{draft_comment.id}/{owner_user.id}"
    )
    assert anon_get.status_code == 404, anon_get.text
    assert anon_get.json()["detail"] == "Like not found"

    other_get = await async_client.get(
        f"/api/v1/like_comments/{draft_comment.id}/{owner_user.id}",
        headers=other_headers,
    )
    assert other_get.status_code == 404, other_get.text
    assert other_get.json()["detail"] == "Like not found"

    owner_get = await async_client.get(
        f"/api/v1/like_comments/{draft_comment.id}/{owner_user.id}",
        headers=owner_headers,
    )
    assert owner_get.status_code == 200, owner_get.text
    assert owner_get.json()["comment_id"] == draft_comment.id

    anon_comment_list = await async_client.get(
        f"/api/v1/like_comments/comment/{draft_comment.id}"
    )
    assert anon_comment_list.status_code == 404, anon_comment_list.text
    assert anon_comment_list.json()["detail"] == "Comment not found"

    other_comment_list = await async_client.get(
        f"/api/v1/like_comments/comment/{draft_comment.id}",
        headers=other_headers,
    )
    assert other_comment_list.status_code == 404, other_comment_list.text
    assert other_comment_list.json()["detail"] == "Comment not found"

    owner_comment_list = await async_client.get(
        f"/api/v1/like_comments/comment/{draft_comment.id}",
        headers=owner_headers,
    )
    assert owner_comment_list.status_code == 200, owner_comment_list.text
    assert owner_comment_list.json()["total"] == 1

    anon_user_list = await async_client.get(
        f"/api/v1/like_comments/user/{owner_user.id}"
    )
    assert anon_user_list.status_code == 200, anon_user_list.text
    assert anon_user_list.json()["total"] == 0

    owner_user_list = await async_client.get(
        f"/api/v1/like_comments/user/{owner_user.id}", headers=owner_headers
    )
    assert owner_user_list.status_code == 200, owner_user_list.text
    assert owner_user_list.json()["total"] == 1

    published_like = await async_client.post(
        "/api/v1/like_comments/",
        json={"comment_id": published_comment.id, "user_id": other_user.id},
        headers=other_headers,
    )
    assert published_like.status_code == 201, published_like.text
    anon_published_list = await async_client.get(
        f"/api/v1/like_comments/user/{other_user.id}"
    )
    assert anon_published_list.status_code == 200, anon_published_list.text
    assert anon_published_list.json()["total"] == 1

    other_delete = await async_client.delete(
        f"/api/v1/like_comments/{draft_comment.id}/{owner_user.id}",
        headers=other_headers,
    )
    assert other_delete.status_code == 403, other_delete.text
    assert other_delete.json()["detail"] == "No access."

    owner_delete = await async_client.delete(
        f"/api/v1/like_comments/{draft_comment.id}/{owner_user.id}",
        headers=owner_headers,
    )
    assert owner_delete.status_code == 204, owner_delete.text
