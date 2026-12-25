from typing import Any, AsyncGenerator
from uuid import uuid4

import pytest
import pytest_asyncio
from sqlalchemy.ext.asyncio import AsyncSession

from api.auth.auth_utils import encode_jwt, hash_password
from core.models.article import Article
from core.models.comment import Comment
from core.models.user import User


@pytest_asyncio.fixture(scope="function")
async def setup_test_user(get_async_session: AsyncSession) -> AsyncGenerator[User, Any]:
    suffix = uuid4().hex[:8]
    hashed_password = hash_password("test_password")
    user = User(
        username=f"like_comment_user_{suffix}",
        password=hashed_password,
        email=f"like_comment_user_{suffix}@example.com",
    )
    async with get_async_session as session:
        session.add(user)
        await session.commit()
        await session.refresh(user)
    yield user
    async with get_async_session as session:
        await session.delete(user)
        await session.commit()


@pytest_asyncio.fixture(scope="function")
async def setup_second_user(get_async_session: AsyncSession) -> AsyncGenerator[User, Any]:
    suffix = uuid4().hex[:8]
    hashed_password = hash_password("test_password")
    user = User(
        username=f"like_comment_user2_{suffix}",
        password=hashed_password,
        email=f"like_comment_user2_{suffix}@example.com",
    )
    async with get_async_session as session:
        session.add(user)
        await session.commit()
        await session.refresh(user)
    yield user
    async with get_async_session as session:
        await session.delete(user)
        await session.commit()


@pytest_asyncio.fixture(scope="function")
async def setup_test_article(
    get_async_session: AsyncSession, setup_test_user: User
) -> AsyncGenerator[Article, Any]:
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


@pytest_asyncio.fixture(scope="function")
async def setup_test_comment(
    get_async_session: AsyncSession, setup_test_user: User, setup_test_article: Article
) -> AsyncGenerator[Comment, Any]:
    comment = Comment(
        content="Test Comment", user_id=setup_test_user.id, article_id=setup_test_article.id
    )
    async with get_async_session as session:
        session.add(comment)
        await session.commit()
        await session.refresh(comment)
    yield comment
    async with get_async_session as session:
        await session.delete(comment)
        await session.commit()


@pytest_asyncio.fixture()
async def authorized_client(async_client, setup_test_user):
    jwt_payload = {
        "sub": str(setup_test_user.id),
        "ver": setup_test_user.token_version,
        "username": setup_test_user.username,
        "email": setup_test_user.email,
    }
    token = encode_jwt(jwt_payload)
    async_client.headers = {**async_client.headers, "Authorization": f"Bearer {token}"}
    return async_client


@pytest.mark.asyncio
async def test_create_like(authorized_client, setup_test_user, setup_test_comment):
    payload = {"comment_id": setup_test_comment.id, "user_id": setup_test_user.id}
    response = await authorized_client.post("/api/v1/like_comments/", json=payload)
    assert response.status_code == 201
    data = response.json()
    assert data["comment_id"] == payload["comment_id"]
    assert data["user_id"] == payload["user_id"]
    assert data["created_at"]


@pytest.mark.asyncio
async def test_get_like(authorized_client, setup_test_user, setup_test_comment):
    payload = {"comment_id": setup_test_comment.id, "user_id": setup_test_user.id}
    await authorized_client.post("/api/v1/like_comments/", json=payload)
    response = await authorized_client.get(
        f"/api/v1/like_comments/{payload['comment_id']}/{payload['user_id']}"
    )
    assert response.status_code == 200
    data = response.json()
    assert data["comment_id"] == payload["comment_id"]
    assert data["user_id"] == payload["user_id"]


@pytest.mark.asyncio
async def test_create_duplicate_like(authorized_client, setup_test_user, setup_test_comment):
    payload = {"comment_id": setup_test_comment.id, "user_id": setup_test_user.id}
    await authorized_client.post("/api/v1/like_comments/", json=payload)
    response = await authorized_client.post("/api/v1/like_comments/", json=payload)
    assert response.status_code == 400
    assert response.json()["detail"] == "Like already exists"


@pytest.mark.asyncio
async def test_get_like_not_found(authorized_client):
    response = await authorized_client.get("/api/v1/like_comments/12345/54321")
    assert response.status_code == 404
    assert response.json()["detail"] == "Like not found"


@pytest.mark.asyncio
async def test_delete_like(authorized_client, setup_test_user, setup_test_comment):
    payload = {"comment_id": setup_test_comment.id, "user_id": setup_test_user.id}
    await authorized_client.post("/api/v1/like_comments/", json=payload)
    delete_resp = await authorized_client.delete(
        f"/api/v1/like_comments/{payload['comment_id']}/{payload['user_id']}"
    )
    assert delete_resp.status_code == 204
    get_resp = await authorized_client.get(
        f"/api/v1/like_comments/{payload['comment_id']}/{payload['user_id']}"
    )
    assert get_resp.status_code == 404


@pytest.mark.asyncio
async def test_delete_like_not_found(authorized_client, setup_test_user):
    response = await authorized_client.delete(f"/api/v1/like_comments/8888/{setup_test_user.id}")
    assert response.status_code == 404
    assert response.json()["detail"] == "Like not found"


@pytest.mark.asyncio
async def test_list_likes_by_comment(
    authorized_client, setup_test_user, setup_second_user, setup_test_comment
):
    payload1 = {"comment_id": setup_test_comment.id, "user_id": setup_test_user.id}
    payload2 = {"comment_id": setup_test_comment.id, "user_id": setup_second_user.id}

    await authorized_client.post("/api/v1/like_comments/", json=payload1)

    token2 = encode_jwt(
        {
            "sub": str(setup_second_user.id),
            "ver": setup_second_user.token_version,
            "username": setup_second_user.username,
            "email": setup_second_user.email,
        }
    )
    headers2 = {"Authorization": f"Bearer {token2}"}
    await authorized_client.post("/api/v1/like_comments/", json=payload2, headers=headers2)

    list_resp = await authorized_client.get(
        f"/api/v1/like_comments/comment/{setup_test_comment.id}"
    )
    assert list_resp.status_code == 200
    payload = list_resp.json()
    assert payload["total"] == 2
    user_ids = {like["user_id"] for like in payload["items"]}
    assert setup_test_user.id in user_ids
    assert setup_second_user.id in user_ids


@pytest.mark.asyncio
async def test_list_likes_by_user(
    authorized_client, setup_test_user, get_async_session, setup_test_article
):
    comment1 = Comment(
        content="Comment 1", user_id=setup_test_user.id, article_id=setup_test_article.id
    )
    comment2 = Comment(
        content="Comment 2", user_id=setup_test_user.id, article_id=setup_test_article.id
    )
    async with get_async_session as session:
        session.add_all([comment1, comment2])
        await session.commit()
        await session.refresh(comment1)
        await session.refresh(comment2)

    payload1 = {"comment_id": comment1.id, "user_id": setup_test_user.id}
    payload2 = {"comment_id": comment2.id, "user_id": setup_test_user.id}
    await authorized_client.post("/api/v1/like_comments/", json=payload1)
    await authorized_client.post("/api/v1/like_comments/", json=payload2)

    list_resp = await authorized_client.get(f"/api/v1/like_comments/user/{setup_test_user.id}")
    assert list_resp.status_code == 200
    payload = list_resp.json()
    assert payload["total"] == 2
    comment_ids = {like["comment_id"] for like in payload["items"]}
    assert comment1.id in comment_ids
    assert comment2.id in comment_ids

    async with get_async_session as session:
        await session.delete(comment1)
        await session.delete(comment2)
        await session.commit()


@pytest.mark.asyncio
async def test_create_like_unknown_comment_returns_404(authorized_client, setup_test_user):
    response = await authorized_client.post(
        "/api/v1/like_comments/",
        json={"comment_id": 999999, "user_id": setup_test_user.id},
    )
    assert response.status_code == 404, response.text
    assert response.json()["detail"] == "Comment not found"


@pytest.mark.asyncio
async def test_like_comment_list_pagination_sorting_and_validation(
    async_client, setup_test_comment, setup_test_user, setup_second_user
):
    token1 = encode_jwt(
        {
            "sub": str(setup_test_user.id),
            "ver": setup_test_user.token_version,
            "username": setup_test_user.username,
            "email": setup_test_user.email,
        }
    )
    token2 = encode_jwt(
        {
            "sub": str(setup_second_user.id),
            "ver": setup_second_user.token_version,
            "username": setup_second_user.username,
            "email": setup_second_user.email,
        }
    )
    headers1 = {"Authorization": f"Bearer {token1}"}
    headers2 = {"Authorization": f"Bearer {token2}"}
    for user_id, headers in (
        (setup_test_user.id, headers1),
        (setup_second_user.id, headers2),
    ):
        resp = await async_client.post(
            "/api/v1/like_comments/",
            json={"comment_id": setup_test_comment.id, "user_id": user_id},
            headers=headers,
        )
        assert resp.status_code == 201, resp.text

    page = await async_client.get(
        f"/api/v1/like_comments/comment/{setup_test_comment.id}?limit=1&offset=1"
    )
    assert page.status_code == 200
    payload = page.json()
    assert payload["total"] == 2
    assert payload["limit"] == 1
    assert payload["offset"] == 1
    assert len(payload["items"]) == 1

    desc = await async_client.get(
        f"/api/v1/like_comments/comment/{setup_test_comment.id}?order=desc&limit=100"
    )
    asc = await async_client.get(
        f"/api/v1/like_comments/comment/{setup_test_comment.id}?order=asc&limit=100"
    )
    desc_users = [i["user_id"] for i in desc.json()["items"]]
    asc_users = [i["user_id"] for i in asc.json()["items"]]
    assert desc_users == list(reversed(asc_users))

    by_user = await async_client.get(f"/api/v1/like_comments/user/{setup_test_user.id}?limit=100")
    assert by_user.status_code == 200
    assert by_user.json()["total"] == 1

    beyond = await async_client.get(
        f"/api/v1/like_comments/comment/{setup_test_comment.id}?limit=1&offset=10"
    )
    assert beyond.json()["items"] == []
    assert beyond.json()["total"] == 2

    invalid_urls = [
        f"/api/v1/like_comments/comment/{setup_test_comment.id}?limit=0",
        f"/api/v1/like_comments/comment/{setup_test_comment.id}?limit=101",
        f"/api/v1/like_comments/comment/{setup_test_comment.id}?offset=-1",
        f"/api/v1/like_comments/comment/{setup_test_comment.id}?sort_by=unknown",
        f"/api/v1/like_comments/comment/{setup_test_comment.id}?order=up",
        f"/api/v1/like_comments/user/{setup_test_user.id}?limit=0",
        f"/api/v1/like_comments/user/{setup_test_user.id}?sort_by=unknown",
    ]
    for url in invalid_urls:
        resp = await async_client.get(url)
        assert resp.status_code == 422, f"{url} returned {resp.status_code}: {resp.text}"


@pytest.mark.asyncio
async def test_delete_foreign_like_on_missing_comment_returns_403(
    authorized_client, setup_second_user
):
    response = await authorized_client.delete(f"/api/v1/like_comments/8888/{setup_second_user.id}")
    assert response.status_code == 403, response.text
    assert response.json()["detail"] == "No access."


@pytest.mark.asyncio
async def test_like_comment_manager_maps_integrity_errors(
    get_async_session, setup_test_comment, setup_test_user
):
    from fastapi import HTTPException

    from crud.like_comment import LikeCommentManager

    manager = LikeCommentManager(get_async_session)
    await manager.create_like(setup_test_comment.id, setup_test_user.id)

    with pytest.raises(HTTPException) as duplicate:
        await manager.create_like(setup_test_comment.id, setup_test_user.id)
    assert duplicate.value.status_code == 400
    assert duplicate.value.detail == "Like already exists"

    with pytest.raises(HTTPException) as unknown:
        await manager.create_like(999999, setup_test_user.id)
    assert unknown.value.status_code == 404
    assert unknown.value.detail == "Related object not found"


@pytest.mark.asyncio
async def test_delete_like_twice_raises_404_not_stale_data(
    get_async_session, setup_test_comment, setup_test_user
):
    from fastapi import HTTPException

    from crud.like_comment import LikeCommentManager

    manager = LikeCommentManager(get_async_session)
    await manager.create_like(setup_test_comment.id, setup_test_user.id)

    await manager.delete_like(setup_test_comment.id, setup_test_user.id)

    with pytest.raises(HTTPException) as exc_info:
        await manager.delete_like(setup_test_comment.id, setup_test_user.id)
    assert exc_info.value.status_code == 404
    assert exc_info.value.detail == "Like not found"


@pytest.mark.asyncio
async def test_create_like_for_foreign_user_returns_403(
    authorized_client, setup_test_comment, setup_second_user
):
    """Comment likes must be created for the authenticated user only."""
    response = await authorized_client.post(
        "/api/v1/like_comments/",
        json={"comment_id": setup_test_comment.id, "user_id": setup_second_user.id},
    )
    assert response.status_code == 403, response.text
    assert response.json()["detail"] == "No access."

    missing = await authorized_client.get(
        f"/api/v1/like_comments/{setup_test_comment.id}/{setup_second_user.id}"
    )
    assert missing.status_code == 404, missing.text
    assert missing.json()["detail"] == "Like not found"
