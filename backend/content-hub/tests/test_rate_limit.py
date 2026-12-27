from uuid import uuid4

import pytest

from api.auth.auth_utils import hash_password
from core.config import settings
from core.models.user import User
from core.rate_limit import InMemoryRateLimiter, rate_limiter


async def _create_user(get_async_session, password: str = "test_password") -> tuple[int, str]:
    suffix = uuid4().hex[:8]
    username = f"rl_{suffix}"
    async with get_async_session as session:
        user = User(
            username=username,
            email=f"{username}@example.com",
            password=hash_password(password),
        )
        session.add(user)
        await session.commit()
        await session.refresh(user)
        return user.id, user.username


async def _login(async_client, username: str, password: str = "test_password"):
    return await async_client.post(
        "/jwt/login/",
        data={"username": username, "password": password},
    )


async def _create_article(async_client, user_id: int, access_token: str) -> int:
    response = await async_client.post(
        "/api/v1/articles/",
        json={
            "title": f"Rate limit article {uuid4().hex[:8]}",
            "content": "Article body content for rate limiting tests",
            "user_id": user_id,
            "is_published": True,
        },
        headers={"Authorization": f"Bearer {access_token}"},
    )
    assert response.status_code == 201, response.text
    return int(response.json()["id"])


def _enable_login_limit(monkeypatch, limit: int) -> None:
    monkeypatch.setattr(settings, "rate_limit_enabled", True)
    monkeypatch.setattr(settings, "rate_limit_login_per_minute", limit)


def test_limiter_window_and_key_independence(monkeypatch):
    clock = {"now": 1000.0}
    monkeypatch.setattr("core.rate_limit.time.monotonic", lambda: clock["now"])

    limiter = InMemoryRateLimiter()
    assert limiter.check("login:1.2.3.4", limit=2) == (True, 0)
    clock["now"] = 1001.0
    assert limiter.check("login:1.2.3.4", limit=2) == (True, 0)

    allowed, retry_after = limiter.check("login:1.2.3.4", limit=2)
    assert allowed is False
    assert retry_after == 59

    # A different identity has an independent bucket.
    assert limiter.check("login:5.6.7.8", limit=2) == (True, 0)

    # After the 60-second window slides past the first event, one slot frees up.
    clock["now"] = 1060.5
    assert limiter.check("login:1.2.3.4", limit=2) == (True, 0)


def test_limiter_retry_after_is_always_at_least_one(monkeypatch):
    clock = {"now": 10.0}
    monkeypatch.setattr("core.rate_limit.time.monotonic", lambda: clock["now"])

    limiter = InMemoryRateLimiter()
    assert limiter.check("register:ip", limit=1) == (True, 0)
    clock["now"] = 69.9
    allowed, retry_after = limiter.check("register:ip", limit=1)
    assert allowed is False
    assert retry_after == 1


def test_limiter_reset_and_prune(monkeypatch):
    clock = {"now": 100.0}
    monkeypatch.setattr("core.rate_limit.time.monotonic", lambda: clock["now"])

    limiter = InMemoryRateLimiter(max_keys=2)
    assert limiter.check("a:1", limit=5) == (True, 0)
    clock["now"] = 161.0
    assert limiter.check("b:2", limit=5) == (True, 0)
    assert limiter.check("c:3", limit=5) == (True, 0)

    limiter.reset()
    assert limiter.check("a:1", limit=1) == (True, 0)


@pytest.mark.asyncio
async def test_login_is_rate_limited_with_retry_after(
    async_client, get_async_session, monkeypatch
):
    _user_id, username = await _create_user(get_async_session)
    _enable_login_limit(monkeypatch, 2)

    first = await _login(async_client, username, password="wrong_password")
    assert first.status_code == 401, first.text
    second = await _login(async_client, username, password="wrong_password")
    assert second.status_code == 401, second.text

    blocked = await _login(async_client, username)
    assert blocked.status_code == 429, blocked.text
    assert blocked.json()["detail"] == "Too many requests"
    retry_after = blocked.headers.get("Retry-After")
    assert retry_after is not None
    assert 1 <= int(retry_after) <= 60


@pytest.mark.asyncio
async def test_register_is_rate_limited(async_client, monkeypatch):
    monkeypatch.setattr(settings, "rate_limit_enabled", True)
    monkeypatch.setattr(settings, "rate_limit_register_per_minute", 1)
    suffix = uuid4().hex[:8]

    first = await async_client.post(
        "/jwt/register/",
        json={
            "username": f"rl_reg_{suffix}",
            "email": f"rl_reg_{suffix}@example.com",
            "password": "secure_password",
        },
    )
    assert first.status_code == 201, first.text

    blocked = await async_client.post(
        "/jwt/register/",
        json={
            "username": f"rl_reg_b_{suffix}",
            "email": f"rl_reg_b_{suffix}@example.com",
            "password": "secure_password",
        },
    )
    assert blocked.status_code == 429, blocked.text
    assert blocked.json()["detail"] == "Too many requests"
    assert 1 <= int(blocked.headers["Retry-After"]) <= 60


@pytest.mark.asyncio
async def test_rate_limit_disabled_skips_checks(async_client, get_async_session, monkeypatch):
    _user_id, username = await _create_user(get_async_session)
    monkeypatch.setattr(settings, "rate_limit_enabled", False)
    monkeypatch.setattr(settings, "rate_limit_login_per_minute", 1)

    for _ in range(3):
        response = await _login(async_client, username, password="wrong_password")
        assert response.status_code == 401, response.text


@pytest.mark.asyncio
async def test_comment_creation_is_rate_limited_per_user(
    async_client, get_async_session, monkeypatch
):
    user_a_id, username_a = await _create_user(get_async_session)
    user_b_id, username_b = await _create_user(get_async_session)

    token_a = (await _login(async_client, username_a)).json()["access_token"]
    token_b = (await _login(async_client, username_b)).json()["access_token"]
    article_id = await _create_article(async_client, user_a_id, token_a)

    monkeypatch.setattr(settings, "rate_limit_enabled", True)
    monkeypatch.setattr(settings, "rate_limit_comment_per_minute", 1)

    payload = {"content": "A rate limited comment", "article_id": article_id}
    first = await async_client.post(
        "/api/v1/comments/",
        json={**payload, "user_id": user_a_id},
        headers={"Authorization": f"Bearer {token_a}"},
    )
    assert first.status_code == 201, first.text

    blocked = await async_client.post(
        "/api/v1/comments/",
        json={**payload, "content": "Second comment", "user_id": user_a_id},
        headers={"Authorization": f"Bearer {token_a}"},
    )
    assert blocked.status_code == 429, blocked.text
    assert blocked.json()["detail"] == "Too many requests"
    assert 1 <= int(blocked.headers["Retry-After"]) <= 60

    # Another user is not affected by user A's bucket.
    other = await async_client.post(
        "/api/v1/comments/",
        json={**payload, "content": "Comment from user B", "user_id": user_b_id},
        headers={"Authorization": f"Bearer {token_b}"},
    )
    assert other.status_code == 201, other.text


@pytest.mark.asyncio
async def test_comment_rate_limit_ignores_rejected_ownership(
    async_client, get_async_session, monkeypatch
):
    user_a_id, username_a = await _create_user(get_async_session)
    user_b_id, _username_b = await _create_user(get_async_session)

    token_a = (await _login(async_client, username_a)).json()["access_token"]
    article_id = await _create_article(async_client, user_a_id, token_a)

    monkeypatch.setattr(settings, "rate_limit_enabled", True)
    monkeypatch.setattr(settings, "rate_limit_comment_per_minute", 1)

    rejected = await async_client.post(
        "/api/v1/comments/",
        json={"content": "Impersonated", "article_id": article_id, "user_id": user_b_id},
        headers={"Authorization": f"Bearer {token_a}"},
    )
    assert rejected.status_code == 403, rejected.text

    valid = await async_client.post(
        "/api/v1/comments/",
        json={"content": "Legit comment", "article_id": article_id, "user_id": user_a_id},
        headers={"Authorization": f"Bearer {token_a}"},
    )
    assert valid.status_code == 201, valid.text


@pytest.fixture(autouse=True)
def _clear_limiter():
    rate_limiter.reset()
    yield
    rate_limiter.reset()
