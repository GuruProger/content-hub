from typing import Any, AsyncGenerator
from uuid import uuid4

import pytest
import pytest_asyncio
from fastapi import HTTPException
from sqlalchemy import func, select, text
from sqlalchemy.ext.asyncio import AsyncSession

from api.auth.auth_utils import decode_jwt, encode_jwt, hash_password
from core.models.article import Article
from core.models.comment import Comment
from core.models.like_article import LikeArticle
from core.models.like_comment import LikeComment
from core.models.user import User


@pytest_asyncio.fixture(scope="function")
async def setup_test_user(get_async_session: AsyncSession) -> AsyncGenerator[User, Any]:
    suffix = uuid4().hex[:8]
    hashed_password = hash_password("test_password")
    test_user = User(
        username=f"comment_user_{suffix}",
        password=hashed_password,
        email=f"comment_user_{suffix}@example.com"
    )
    async with get_async_session as session:
        session.add(test_user)
        await session.commit()
        await session.refresh(test_user)
    yield test_user
    async with get_async_session as session:
        await session.delete(test_user)
        await session.commit()


@pytest_asyncio.fixture(scope="function")
async def setup_test_article(get_async_session: AsyncSession, setup_test_user: User) -> AsyncGenerator[Article, Any]:
    article = Article(
        title="Test Article",
        content="Some test content",
        user_id=setup_test_user.id,
        is_published=True,
    )
    async with get_async_session as session:
        session.add(article)
        await session.commit()
        await session.refresh(article)
    yield article
    async with get_async_session as session:
        await session.delete(article)
        await session.commit()


@pytest_asyncio.fixture()
async def authorized_client(async_client, setup_test_user):
    jwt_payload = {
        "sub": str(setup_test_user.id),
        "ver": setup_test_user.token_version,
        "username": setup_test_user.username,
        "email": setup_test_user.email,
    }
    access_token = encode_jwt(jwt_payload)
    async_client.headers = {
        **async_client.headers,
        "Authorization": f"Bearer {access_token}"
    }
    return async_client


@pytest.mark.asyncio
async def test_get_comment(authorized_client, setup_test_user, setup_test_article):
    comment_data = {
        "content": "Test Comment",
        "article_id": setup_test_article.id,
        "user_id": setup_test_user.id
    }
    create_resp = await authorized_client.post("/api/v1/comments/", json=comment_data)
    assert create_resp.status_code == 201
    comment_id = create_resp.json()["id"]

    get_resp = await authorized_client.get(f"/api/v1/comments/{comment_id}")
    assert get_resp.status_code == 200
    assert get_resp.json()["id"] == comment_id


@pytest.mark.asyncio
async def test_update_comment(authorized_client, setup_test_user, setup_test_article):
    comment_data = {
        "content": "Initial Comment",
        "article_id": setup_test_article.id,
        "user_id": setup_test_user.id
    }
    create_resp = await authorized_client.post("/api/v1/comments/", json=comment_data)
    assert create_resp.status_code == 201
    comment_id = create_resp.json()["id"]

    update_data = {"content": "Updated Comment"}
    update_resp = await authorized_client.put(f"/api/v1/comments/{comment_id}", json=update_data)
    assert update_resp.status_code == 200
    assert update_resp.json()["content"] == "Updated Comment"


@pytest.mark.asyncio
async def test_delete_comment(authorized_client, setup_test_user, setup_test_article):
    comment_data = {
        "content": "To be deleted",
        "article_id": setup_test_article.id,
        "user_id": setup_test_user.id
    }
    create_resp = await authorized_client.post("/api/v1/comments/", json=comment_data)
    assert create_resp.status_code == 201
    comment_id = create_resp.json()["id"]

    delete_resp = await authorized_client.delete(f"/api/v1/comments/{comment_id}")
    assert delete_resp.status_code == 204

    get_resp = await authorized_client.get(f"/api/v1/comments/{comment_id}")
    assert get_resp.status_code == 404


@pytest.mark.asyncio
async def test_list_comments_by_article(authorized_client, setup_test_user, setup_test_article):
    for i in range(2):
        comment_data = {
            "content": f"Article Comment {i+1}",
            "article_id": setup_test_article.id,
            "user_id": setup_test_user.id
        }
        resp = await authorized_client.post("/api/v1/comments/", json=comment_data)
        assert resp.status_code == 201

    list_resp = await authorized_client.get(f"/api/v1/comments/article/{setup_test_article.id}")
    assert list_resp.status_code == 200
    payload = list_resp.json()
    assert payload["total"] == 2
    assert payload["limit"] == 20
    assert payload["offset"] == 0
    contents = {c["content"] for c in payload["items"]}
    assert "Article Comment 1" in contents
    assert "Article Comment 2" in contents


@pytest.mark.asyncio
async def test_list_comments_by_user(authorized_client, setup_test_user, setup_test_article):
    for i in range(2):
        comment_data = {
            "content": f"User Comment {i+1}",
            "article_id": setup_test_article.id,
            "user_id": setup_test_user.id
        }
        resp = await authorized_client.post("/api/v1/comments/", json=comment_data)
        assert resp.status_code == 201

    list_resp = await authorized_client.get(f"/api/v1/comments/user/{setup_test_user.id}")
    assert list_resp.status_code == 200
    payload = list_resp.json()
    assert payload["total"] == 2
    contents = {c["content"] for c in payload["items"]}
    assert "User Comment 1" in contents
    assert "User Comment 2" in contents


@pytest.mark.asyncio
async def test_update_and_delete_nonexistent_comment_return_404(authorized_client):
    update_resp = await authorized_client.put(
        "/api/v1/comments/999999", json={"content": "missing"}
    )
    assert update_resp.status_code == 404
    assert update_resp.json()["detail"] == "Comment not found"

    delete_resp = await authorized_client.delete("/api/v1/comments/999999")
    assert delete_resp.status_code == 404
    assert delete_resp.json()["detail"] == "Comment not found"


@pytest.mark.asyncio
async def test_create_comment_unknown_article_returns_404(
    authorized_client, setup_test_user
):
    response = await authorized_client.post(
        "/api/v1/comments/",
        json={
            "content": "Orphan comment",
            "article_id": 999999,
            "user_id": setup_test_user.id,
        },
    )
    assert response.status_code == 404, response.text
    assert response.json()["detail"] == "Article not found"


@pytest.mark.asyncio
async def test_update_and_delete_foreign_comment_returns_403(
    async_client, setup_test_user, setup_test_article
):
    owner_headers = {
        "Authorization": "Bearer "
        + encode_jwt(
            {
                "sub": str(setup_test_user.id),
                "ver": setup_test_user.token_version,
                "username": setup_test_user.username,
                "email": setup_test_user.email,
            }
        )
    }
    create_resp = await async_client.post(
        "/api/v1/comments/",
        json={
            "content": "Owned comment",
            "article_id": setup_test_article.id,
            "user_id": setup_test_user.id,
        },
        headers=owner_headers,
    )
    assert create_resp.status_code == 201, create_resp.text
    comment_id = create_resp.json()["id"]

    _, other_user_token = await _create_comment_user(async_client)
    other_headers = {"Authorization": f"Bearer {other_user_token}"}

    update_resp = await async_client.put(
        f"/api/v1/comments/{comment_id}",
        json={"content": "Hijacked"},
        headers=other_headers,
    )
    assert update_resp.status_code == 403, update_resp.text
    assert update_resp.json()["detail"] == "No access."

    delete_resp = await async_client.delete(
        f"/api/v1/comments/{comment_id}",
        headers=other_headers,
    )
    assert delete_resp.status_code == 403, delete_resp.text
    assert delete_resp.json()["detail"] == "No access."

    get_resp = await async_client.get(f"/api/v1/comments/{comment_id}")
    assert get_resp.status_code == 200
    assert get_resp.json()["content"] == "Owned comment"


async def _create_comment_user(async_client):
    username = f"comment_user_{uuid4().hex[:8]}"
    password = "test_password123"
    register_resp = await async_client.post(
        "/jwt/register/",
        json={
            "username": username,
            "email": f"{username}@example.com",
            "password": password,
        },
    )
    assert register_resp.status_code == 201, register_resp.text
    token = register_resp.json()["access_token"]
    user_id = int(decode_jwt(token)["sub"])
    return user_id, token


@pytest.mark.asyncio
async def test_comment_includes_author_and_like_stats(
    async_client, setup_test_user, setup_test_article
):
    headers1 = {
        "Authorization": "Bearer "
        + encode_jwt(
            {
                "sub": str(setup_test_user.id),
                "ver": setup_test_user.token_version,
                "username": setup_test_user.username,
                "email": setup_test_user.email,
            }
        )
    }
    create_resp = await async_client.post(
        "/api/v1/comments/",
        json={
            "content": "Comment with stats",
            "article_id": setup_test_article.id,
            "user_id": setup_test_user.id,
        },
        headers=headers1,
    )
    assert create_resp.status_code == 201, create_resp.text
    created = create_resp.json()
    assert created["author"] == {
        "id": setup_test_user.id,
        "username": setup_test_user.username,
    }
    assert created["like_count"] == 0
    assert created["is_liked"] is False
    comment_id = created["id"]

    second_id, second_token = await _create_comment_user(async_client)
    headers2 = {"Authorization": f"Bearer {second_token}"}
    like_resp = await async_client.post(
        "/api/v1/like_comments/",
        json={"comment_id": comment_id, "user_id": second_id},
        headers=headers2,
    )
    assert like_resp.status_code == 201, like_resp.text

    anon_get = await async_client.get(f"/api/v1/comments/{comment_id}")
    assert anon_get.status_code == 200
    anon_data = anon_get.json()
    assert anon_data["author"]["id"] == setup_test_user.id
    assert anon_data["like_count"] == 1
    assert anon_data["is_liked"] is False

    liker_get = await async_client.get(
        f"/api/v1/comments/{comment_id}", headers=headers2
    )
    assert liker_get.status_code == 200
    assert liker_get.json()["like_count"] == 1
    assert liker_get.json()["is_liked"] is True

    article_list = await async_client.get(
        f"/api/v1/comments/article/{setup_test_article.id}?offset=0&limit=100"
    )
    assert article_list.status_code == 200
    payload = article_list.json()
    item = next(c for c in payload["items"] if c["id"] == comment_id)
    assert item["author"]["username"] == setup_test_user.username
    assert item["like_count"] == 1

    article_list_auth = await async_client.get(
        f"/api/v1/comments/article/{setup_test_article.id}?limit=100",
        headers=headers2,
    )
    item_auth = next(c for c in article_list_auth.json()["items"] if c["id"] == comment_id)
    assert item_auth["is_liked"] is True

    update_resp = await async_client.put(
        f"/api/v1/comments/{comment_id}",
        json={"content": "Updated with stats"},
        headers=headers1,
    )
    assert update_resp.status_code == 200
    updated = update_resp.json()
    assert updated["author"]["id"] == setup_test_user.id
    assert updated["like_count"] == 1
    assert updated["is_liked"] is False


@pytest.mark.asyncio
async def test_comment_pagination_sorting_and_validation(
    async_client, setup_test_user, setup_test_article
):
    headers = {
        "Authorization": "Bearer "
        + encode_jwt(
            {
                "sub": str(setup_test_user.id),
                "ver": setup_test_user.token_version,
                "username": setup_test_user.username,
                "email": setup_test_user.email,
            }
        )
    }
    comment_ids = []
    for i in range(3):
        resp = await async_client.post(
            "/api/v1/comments/",
            json={
                "content": f"Sorted comment {i + 1}",
                "article_id": setup_test_article.id,
                "user_id": setup_test_user.id,
            },
            headers=headers,
        )
        assert resp.status_code == 201, resp.text
        comment_ids.append(resp.json()["id"])

    page = await async_client.get(
        f"/api/v1/comments/article/{setup_test_article.id}?limit=2&offset=1"
    )
    assert page.status_code == 200
    payload = page.json()
    assert payload["total"] == 3
    assert payload["limit"] == 2
    assert payload["offset"] == 1
    assert [c["id"] for c in payload["items"]] == sorted(comment_ids)[1:3]

    desc = await async_client.get(
        f"/api/v1/comments/article/{setup_test_article.id}?order=desc&limit=100"
    )
    assert [c["id"] for c in desc.json()["items"]] == sorted(
        comment_ids, reverse=True
    )

    by_user = await async_client.get(
        f"/api/v1/comments/user/{setup_test_user.id}?limit=100"
    )
    assert by_user.status_code == 200
    assert by_user.json()["total"] == 3

    beyond = await async_client.get(
        f"/api/v1/comments/article/{setup_test_article.id}?limit=2&offset=10"
    )
    assert beyond.json()["items"] == []
    assert beyond.json()["total"] == 3

    invalid_urls = [
        f"/api/v1/comments/article/{setup_test_article.id}?limit=0",
        f"/api/v1/comments/article/{setup_test_article.id}?limit=101",
        f"/api/v1/comments/article/{setup_test_article.id}?offset=-1",
        f"/api/v1/comments/article/{setup_test_article.id}?sort_by=unknown",
        f"/api/v1/comments/article/{setup_test_article.id}?order=up",
        f"/api/v1/comments/user/{setup_test_user.id}?limit=0",
        f"/api/v1/comments/user/{setup_test_user.id}?sort_by=unknown",
    ]
    for url in invalid_urls:
        resp = await async_client.get(url)
        assert resp.status_code == 422, f"{url} returned {resp.status_code}: {resp.text}"


@pytest.mark.asyncio
async def test_comment_list_rejects_invalid_bearer(
    async_client, setup_test_article
):
    resp = await async_client.get(
        f"/api/v1/comments/article/{setup_test_article.id}",
        headers={"Authorization": "Bearer not-a-jwt"},
    )
    assert resp.status_code == 401
    assert resp.json()["detail"] == "Invalid token"


@pytest.mark.asyncio
async def test_comment_manager_maps_fk_and_integrity_errors(
    get_async_session, setup_test_user
):
    from fastapi import HTTPException

    from crud.comment import CommentManager

    manager = CommentManager(get_async_session)
    with pytest.raises(HTTPException) as unknown:
        await manager.create_comment("Orphan", 999999, setup_test_user.id)
    assert unknown.value.status_code == 404
    assert unknown.value.detail == "Related object not found"


@pytest.mark.asyncio
@pytest.mark.parametrize("content", ["", "x" * 10001])
async def test_comment_content_length_limits(
    authorized_client, setup_test_user, setup_test_article, content
):
    response = await authorized_client.post(
        "/api/v1/comments/",
        json={
            "content": content,
            "article_id": setup_test_article.id,
            "user_id": setup_test_user.id,
        },
    )
    assert response.status_code == 422, response.text

    created = await authorized_client.post(
        "/api/v1/comments/",
        json={
            "content": "valid comment",
            "article_id": setup_test_article.id,
            "user_id": setup_test_user.id,
        },
    )
    assert created.status_code == 201, created.text
    comment_id = created.json()["id"]

    update = await authorized_client.put(
        f"/api/v1/comments/{comment_id}", json={"content": content}
    )
    assert update.status_code == 422, update.text


@pytest.mark.asyncio
async def test_comment_max_content_length_accepted(
    authorized_client, setup_test_user, setup_test_article
):
    content = "x" * 10000
    response = await authorized_client.post(
        "/api/v1/comments/",
        json={
            "content": content,
            "article_id": setup_test_article.id,
            "user_id": setup_test_user.id,
        },
    )
    assert response.status_code == 201, response.text
    assert response.json()["content"] == content


@pytest.mark.asyncio
@pytest.mark.parametrize(
    "content",
    ["   ", "\t\n\r ", "\u00a0\u2003", "before\x00after", "\x00"],
)
async def test_comment_content_rejects_blank_and_nul(
    authorized_client, setup_test_user, setup_test_article, content
):
    create_resp = await authorized_client.post(
        "/api/v1/comments/",
        json={
            "content": content,
            "article_id": setup_test_article.id,
            "user_id": setup_test_user.id,
        },
    )
    assert create_resp.status_code == 422, create_resp.text

    created = await authorized_client.post(
        "/api/v1/comments/",
        json={
            "content": "Valid comment",
            "article_id": setup_test_article.id,
            "user_id": setup_test_user.id,
        },
    )
    assert created.status_code == 201, created.text
    comment_id = created.json()["id"]

    update_resp = await authorized_client.put(
        f"/api/v1/comments/{comment_id}", json={"content": content}
    )
    assert update_resp.status_code == 422, update_resp.text

    stored = await authorized_client.get(f"/api/v1/comments/{comment_id}")
    assert stored.status_code == 200
    assert stored.json()["content"] == "Valid comment"


@pytest.mark.asyncio
async def test_comment_content_is_stored_without_stripping(
    authorized_client, setup_test_user, setup_test_article
):
    content = "  padded comment  "
    response = await authorized_client.post(
        "/api/v1/comments/",
        json={
            "content": content,
            "article_id": setup_test_article.id,
            "user_id": setup_test_user.id,
        },
    )
    assert response.status_code == 201, response.text
    assert response.json()["content"] == content

    comment_id = response.json()["id"]
    update_resp = await authorized_client.put(
        f"/api/v1/comments/{comment_id}", json={"content": "  updated  "}
    )
    assert update_resp.status_code == 200, update_resp.text
    assert update_resp.json()["content"] == "  updated  "


@pytest.mark.asyncio
async def test_delete_comment_manager_removes_like_comments(
    get_async_session, setup_test_user, setup_test_article
):
    async with get_async_session as session:
        comment = Comment(
            content="Comment to delete",
            article_id=setup_test_article.id,
            user_id=setup_test_user.id,
        )
        session.add(comment)
        await session.commit()
        await session.refresh(comment)
        comment_id = comment.id

        session.add(LikeComment(comment_id=comment_id, user_id=setup_test_user.id))
        await session.commit()

        await session.delete(comment)
        await session.commit()

    async with get_async_session as session:
        comment_count = (
            await session.execute(
                select(func.count())
                .select_from(Comment)
                .where(Comment.id == comment_id)
            )
        ).scalar_one()
        like_count = (
            await session.execute(
                select(func.count())
                .select_from(LikeComment)
                .where(LikeComment.comment_id == comment_id)
            )
        ).scalar_one()
    assert comment_count == 0
    assert like_count == 0


@pytest.mark.asyncio
async def test_delete_comment_endpoint_removes_likes(
    authorized_client, setup_test_user, setup_test_article
):
    create_resp = await authorized_client.post(
        "/api/v1/comments/",
        json={
            "content": "Comment with like",
            "article_id": setup_test_article.id,
            "user_id": setup_test_user.id,
        },
    )
    assert create_resp.status_code == 201, create_resp.text
    comment_id = create_resp.json()["id"]

    like_resp = await authorized_client.post(
        "/api/v1/like_comments/",
        json={"comment_id": comment_id, "user_id": setup_test_user.id},
    )
    assert like_resp.status_code == 201, like_resp.text

    delete_resp = await authorized_client.delete(f"/api/v1/comments/{comment_id}")
    assert delete_resp.status_code == 204, delete_resp.text

    like_get = await authorized_client.get(
        f"/api/v1/like_comments/{comment_id}/{setup_test_user.id}"
    )
    assert like_get.status_code == 404
    assert like_get.json()["detail"] == "Like not found"


@pytest.mark.asyncio
async def test_delete_comment_twice_raises_404_not_stale_data(
    get_async_session, setup_test_user, setup_test_article
):
    from crud.comment import CommentManager

    manager = CommentManager(get_async_session)
    comment = await manager.create_comment(
        "Double delete target", setup_test_article.id, setup_test_user.id
    )

    await manager.delete_comment(comment.id)

    with pytest.raises(HTTPException) as exc_info:
        await manager.delete_comment(comment.id)
    assert exc_info.value.status_code == 404
    assert exc_info.value.detail == "Comment not found"


@pytest.mark.asyncio
async def test_delete_article_removes_comments_and_likes(
    get_async_session, setup_test_user
):
    from crud.articles import delete_article

    async with get_async_session as session:
        article = Article(
            title="Cascade article",
            content="Cascade content",
            user_id=setup_test_user.id,
            is_published=True,
        )
        session.add(article)
        await session.commit()
        await session.refresh(article)
        article_id = article.id

        comment_ids: list[int] = []
        for index in range(2):
            comment = Comment(
                content=f"Cascade comment {index}",
                article_id=article_id,
                user_id=setup_test_user.id,
            )
            session.add(comment)
            await session.commit()
            await session.refresh(comment)
            comment_ids.append(comment.id)
            session.add(
                LikeComment(comment_id=comment.id, user_id=setup_test_user.id)
            )
            await session.commit()

        session.add(LikeArticle(article_id=article_id, user_id=setup_test_user.id))
        await session.commit()

        await delete_article(session, article_id, cleanup_unused_tags=False)

    async with get_async_session as session:
        article_count = (
            await session.execute(
                select(func.count()).select_from(Article).where(Article.id == article_id)
            )
        ).scalar_one()
        comment_count = (
            await session.execute(
                select(func.count())
                .select_from(Comment)
                .where(Comment.article_id == article_id)
            )
        ).scalar_one()
        comment_like_count = (
            await session.execute(
                select(func.count())
                .select_from(LikeComment)
                .where(LikeComment.comment_id.in_(comment_ids))
            )
        ).scalar_one()
        article_like_count = (
            await session.execute(
                select(func.count())
                .select_from(LikeArticle)
                .where(LikeArticle.article_id == article_id)
            )
        ).scalar_one()
    assert article_count == 0
    assert comment_count == 0
    assert comment_like_count == 0
    assert article_like_count == 0


@pytest.mark.asyncio
async def test_hot_query_indexes_exist(get_async_session):
    expected = {
        "ix_comment_article_id_created_at",
        "ix_comment_user_id_created_at",
        "ix_like_article_article_id_created_at",
        "ix_like_article_user_id_created_at",
        "ix_like_comment_comment_id_created_at",
        "ix_like_comment_user_id_created_at",
        "ix_article_published_created_at",
    }
    async with get_async_session as session:
        result = await session.execute(
            text("SELECT indexname FROM pg_indexes WHERE schemaname = 'public'")
        )
        indexes = {row[0] for row in result}
    assert expected <= indexes


@pytest.mark.asyncio
async def test_create_comment_for_foreign_user_returns_403(
    authorized_client, setup_test_user, setup_test_article
):
    """A user may not post a comment attributed to somebody else."""
    other_user_id, _ = await _create_comment_user(authorized_client)

    response = await authorized_client.post(
        "/api/v1/comments/",
        json={
            "content": "Impersonated comment",
            "article_id": setup_test_article.id,
            "user_id": other_user_id,
        },
    )
    assert response.status_code == 403, response.text
    assert response.json()["detail"] == "No access."

    listed = await authorized_client.get(
        f"/api/v1/comments/article/{setup_test_article.id}"
    )
    assert listed.status_code == 200, listed.text
    assert listed.json()["total"] == 0


@pytest.mark.asyncio
async def test_comment_manager_maps_duplicate_key_to_400(
    get_async_session, setup_test_user, setup_test_article, monkeypatch
):
    """A 23505 unique violation on insert maps to 400 "Comment already exists"."""
    from sqlalchemy.exc import IntegrityError

    from crud.comment import CommentManager

    class _PgError(Exception):
        sqlstate = "23505"

    async def failing_commit():
        raise IntegrityError(
            "INSERT INTO comment ...",
            {},
            _PgError("duplicate key value violates unique constraint"),
        )

    session = get_async_session
    monkeypatch.setattr(session, "commit", failing_commit)

    manager = CommentManager(session)
    with pytest.raises(HTTPException) as exc_info:
        await manager.create_comment(
            "Duplicate comment", setup_test_article.id, setup_test_user.id
        )
    assert exc_info.value.status_code == 400
    assert exc_info.value.detail == "Comment already exists"
