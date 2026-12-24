from uuid import uuid4

import pytest
from sqlalchemy import update

from api.auth.auth_utils import decode_jwt
from core.models import User
from core.models.user import AccountStatus

USERS_URL = "/api/v1/users/"
ARTICLES_URL = "/api/v1/articles/"
PASSWORD = "WritersPass123!"


async def _register(async_client, username: str, *, bio: str | None = None) -> tuple[int, str]:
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
    user_id = int(decode_jwt(token)["sub"])
    if bio is not None:
        updated = await async_client.patch(
            f"{USERS_URL}{user_id}",
            headers={"Authorization": f"Bearer {token}"},
            data={"bio": bio},
        )
        assert updated.status_code == 200, updated.text
    return user_id, token


async def _create_article(
    async_client,
    user_id: int,
    token: str,
    *,
    title: str,
    published: bool,
) -> None:
    response = await async_client.post(
        ARTICLES_URL,
        headers={"Authorization": f"Bearer {token}"},
        json={
            "title": title,
            "content": "Writer directory test article content.",
            "user_id": user_id,
            "is_published": published,
            "tags": [],
        },
    )
    assert response.status_code == 201, response.text


@pytest.mark.asyncio
async def test_writers_directory_counts_ordering_and_visibility(
    async_client, get_async_session
):
    prefix = f"wr{uuid4().hex[:10]}"
    alpha_id, alpha_token = await _register(async_client, f"{prefix}a")
    beta_id, beta_token = await _register(
        async_client, f"{prefix}b", bio=f"Bio marker {prefix}"
    )
    gamma_id, gamma_token = await _register(async_client, f"{prefix}c")
    delta_id, delta_token = await _register(async_client, f"{prefix}d")
    epsilon_id, epsilon_token = await _register(async_client, f"{prefix}e")

    await _create_article(
        async_client, alpha_id, alpha_token, title=f"Writer A1 {prefix}", published=True
    )
    await _create_article(
        async_client, alpha_id, alpha_token, title=f"Writer A2 {prefix}", published=True
    )
    await _create_article(
        async_client, alpha_id, alpha_token, title=f"Writer A3 {prefix}", published=False
    )
    await _create_article(
        async_client, beta_id, beta_token, title=f"Writer B1 {prefix}", published=True
    )
    await _create_article(
        async_client, beta_id, beta_token, title=f"Writer B2 {prefix}", published=False
    )
    await _create_article(
        async_client, delta_id, delta_token, title=f"Writer D1 {prefix}", published=True
    )
    await _create_article(
        async_client, epsilon_id, epsilon_token, title=f"Writer E1 {prefix}", published=True
    )

    deleted = await async_client.delete(
        f"{USERS_URL}{delta_id}",
        headers={"Authorization": f"Bearer {delta_token}"},
    )
    assert deleted.status_code == 204, deleted.text

    async with get_async_session as session:
        await session.execute(
            update(User)
            .where(User.id == epsilon_id)
            .values(status=AccountStatus.BANNED)
        )
        await session.commit()

    first = await async_client.get(
        USERS_URL, params={"q": prefix, "limit": 2, "offset": 0}
    )
    assert first.status_code == 200, first.text
    body = first.json()
    assert body["total"] == 3
    assert body["limit"] == 2
    assert body["offset"] == 0
    assert [item["username"] for item in body["items"]] == [
        f"{prefix}a",
        f"{prefix}b",
    ]
    alpha, beta = body["items"]
    assert alpha["id"] == alpha_id
    assert alpha["published_article_count"] == 2
    assert beta["id"] == beta_id
    assert beta["published_article_count"] == 1
    assert beta["bio"] == f"Bio marker {prefix}"
    assert set(alpha) == {
        "id",
        "username",
        "bio",
        "created_at",
        "published_article_count",
    }
    assert "avatar" not in alpha
    assert not {"email", "is_admin", "status"} & set(alpha)

    second = await async_client.get(
        USERS_URL, params={"q": prefix, "limit": 2, "offset": 2}
    )
    assert second.status_code == 200, second.text
    second_body = second.json()
    assert second_body["total"] == 3
    assert [item["username"] for item in second_body["items"]] == [f"{prefix}c"]
    assert second_body["items"][0]["id"] == gamma_id
    assert second_body["items"][0]["published_article_count"] == 0

    by_bio = await async_client.get(
        USERS_URL, params={"q": f"BIO MARKER {prefix}".upper(), "limit": 10}
    )
    assert by_bio.status_code == 200, by_bio.text
    by_bio_body = by_bio.json()
    assert by_bio_body["total"] == 1
    assert [item["id"] for item in by_bio_body["items"]] == [beta_id]

    escaped = await async_client.get(USERS_URL, params={"q": f"{prefix}%", "limit": 10})
    assert escaped.status_code == 200, escaped.text
    assert escaped.json()["total"] == 0

    # Blank q is ignored: same total and page as no q (the test database can
    # hold more than 100 users, so compare the whole page instead of expecting
    # specific zero-count writers on the first page).
    all_plain = await async_client.get(USERS_URL, params={"limit": 100})
    all_blank = await async_client.get(USERS_URL, params={"limit": 100, "q": "   "})
    assert all_plain.status_code == 200, all_plain.text
    assert all_blank.status_code == 200, all_blank.text
    assert all_plain.json()["total"] == all_blank.json()["total"]
    assert all_plain.json()["total"] >= 3
    assert all_plain.json()["items"] == all_blank.json()["items"]
    assert alpha_id not in {delta_id, epsilon_id}
    assert gamma_id not in {delta_id, epsilon_id}


@pytest.mark.asyncio
async def test_writers_directory_validation(async_client):
    for params in (
        {"limit": 0},
        {"limit": 101},
        {"offset": -1},
        {"q": "x" * 201},
    ):
        response = await async_client.get(USERS_URL, params=params)
        assert response.status_code == 422, (params, response.text)
