from io import BytesIO
from pathlib import Path
from uuid import uuid4

import pytest
import pytest_asyncio
from fastapi import HTTPException, UploadFile

from api.auth import auth_utils
from api.auth.auth_config import get_current_auth_user
from api.auth.auth_utils import decode_jwt
from core.models import User
from core.models.user import AccountStatus
from core.schemas.user import UserUpdateSchema
from crud import users as users_crud
from main import app

BASE_URL = "/api/v1/users/"


@pytest_asyncio.fixture(scope="function")
async def user_data():
    """Generate random user data for testing purposes."""
    return {
        "username": f"test_user_{uuid4().hex[:8]}",
        "email": f"test_{uuid4().hex[:8]}@example.com",
        "bio": "Test bio",
        "password": "test_password123",
    }


@pytest_asyncio.fixture(scope="function")
async def avatar_file():
    """Provide a test avatar file from the test_data directory."""
    avatar_path = Path(__file__).parent / "test_data" / "avatar.jpg"
    assert avatar_path.exists(), f"Test avatar file not found at {avatar_path}"
    return avatar_path

async def _login_user(async_client, username: str, password: str) -> str:
    response = await async_client.post("/jwt/login/", data={"username": username, "password": password})
    assert response.status_code == 200, f"Login failed: {response.text}"
    return response.json()["access_token"]



class TestUserAPI:
    """
    Test suite for User API endpoints.

    This class contains tests for all CRUD operations on user resources,
    including creation, retrieval, updating, and deletion of users.
    It also includes tests for edge cases like duplicate users, missing fields,
    and non-existent user operations.
    """

    @staticmethod
    async def _create_user(async_client, user_data):
        """Register a user and return its id."""
        response = await async_client.post(
            "/jwt/register/",
            json={
                "username": user_data["username"],
                "email": user_data["email"],
                "password": user_data["password"],
            },
        )
        assert response.status_code == 201, response.text
        token = response.json()["access_token"]
        return int(decode_jwt(token)["sub"])

    @pytest.mark.asyncio
    async def test_register_and_public_profile_schema(
        self, async_client, user_data
    ):
        """Registration exposes only public fields and /me includes privileges."""
        user_id = await self._create_user(async_client, user_data)

        response = await async_client.get(f"{BASE_URL}{user_id}")
        assert response.status_code == 200, response.text
        response_data = response.json()
        assert response_data["id"] == user_id
        assert response_data["username"] == user_data["username"]
        assert response_data["rating"] == 0
        assert "email" not in response_data
        assert "is_admin" not in response_data
        assert "status" not in response_data

        login_response = await async_client.post(
            "/jwt/login/",
            data={
                "username": user_data["username"],
                "password": user_data["password"],
            },
        )
        assert login_response.status_code == 200, login_response.text
        me_response = await async_client.get(
            "/jwt/users/me/",
            headers={
                "Authorization": f"Bearer {login_response.json()['access_token']}"
            },
        )
        assert me_response.status_code == 200, me_response.text
        me = me_response.json()
        assert me["id"] == user_id
        assert me["username"] == user_data["username"]
        assert me["email"] == user_data["email"]
        assert me["is_admin"] is False
        assert "logged_in_at" in me

    @pytest.mark.asyncio
    async def test_register_duplicate_user(self, async_client, user_data):
        """Registering the same username/email twice returns 409."""
        first = await async_client.post("/jwt/register/", json=user_data)
        assert first.status_code == 201, first.text
        duplicate = await async_client.post("/jwt/register/", json=user_data)
        assert duplicate.status_code == 409, duplicate.text
        assert (
            duplicate.json()["detail"]
            == "Username or email already exists."
        )

    @pytest.mark.asyncio
    async def test_duplicate_users_endpoint_removed(self, async_client, user_data):
        """The old duplicate registration endpoint must not exist."""
        response = await async_client.post(
            BASE_URL,
            files=[
                ("username", (None, user_data["username"])),
                ("email", (None, user_data["email"])),
                ("password", (None, user_data["password"])),
            ],
        )
        assert response.status_code in (404, 405), response.text

    @pytest.mark.asyncio
    async def test_get_existing_user(self, async_client, user_data, avatar_file):
        """
        Test retrieving an existing user by ID.
        Verifies that the returned user data matches what was created.
        """

        # First create a user to test with
        user_id = await self._create_user(async_client, user_data)

        # Send GET request for the created user
        response = await async_client.get(f"{BASE_URL}{user_id}")
        assert response.status_code == 200

        # Verify response data matches created user
        response_data = response.json()
        assert response_data["id"] == user_id
        assert response_data["username"] == user_data["username"]
        assert "email" not in response_data

    @pytest.mark.asyncio
    async def test_get_nonexistent_user(self, async_client):
        """
        Test retrieving a non-existent user.
        Verifies that the API returns a 404 error.
        """

        # Use an ID that shouldn't exist
        nonexistent_id = 99999
        response = await async_client.get(f"{BASE_URL}{nonexistent_id}")
        assert response.status_code == 404
        assert "detail" in response.json()  # Error detail should be present

    @pytest.mark.asyncio
    async def test_update_user_text_fields(self, async_client, user_data: dict, avatar_file):
        """
        Test updating user's text fields (username, email, bio, password).
        """
        user_id = await self._create_user(async_client, user_data)
        token = await _login_user(async_client, user_data["username"], user_data["password"])
        headers = {"Authorization": f"Bearer {token}"}

        suffix = uuid4().hex[:8]
        new_data = {
            "username": f"updated_user_{suffix}",
            "email": f"updated_{suffix}@example.com",
            "bio": "Updated bio content",
            "password": "new_secure_password1",
            "current_password": user_data["password"],
        }

        response = await async_client.patch(
            f"{BASE_URL}{user_id}",
            data=new_data,
            headers=headers,
        )

        assert response.status_code == 200, f"Response: {response.text}"
        response_data = response.json()
        assert response_data["username"] == new_data["username"]
        assert "email" not in response_data
        assert response_data["bio"] == new_data["bio"]

    @pytest.mark.asyncio
    async def test_patch_text_preserves_avatar(self, async_client, user_data: dict, avatar_file):
        """Text-only PATCH must not corrupt stored avatar bytes."""
        user_id = await self._create_user(async_client, user_data)
        token = await _login_user(async_client, user_data["username"], user_data["password"])
        headers = {"Authorization": f"Bearer {token}"}
        with open(avatar_file, "rb") as avatar:
            seed_response = await async_client.patch(
                f"{BASE_URL}{user_id}",
                files=[("avatar", (avatar_file.name, avatar, "image/jpg"))],
                headers=headers,
            )
        assert seed_response.status_code == 200, seed_response.text

        get_before = await async_client.get(f"{BASE_URL}{user_id}")
        assert get_before.status_code == 200
        avatar_before = get_before.json()["avatar"]
        assert isinstance(avatar_before, str) and avatar_before

        patch_response = await async_client.patch(
            f"{BASE_URL}{user_id}",
            data={"bio": "Updated bio only"},
            headers=headers,
        )
        assert patch_response.status_code == 200, patch_response.text
        assert patch_response.json()["avatar"] is True

        get_after = await async_client.get(f"{BASE_URL}{user_id}")
        assert get_after.status_code == 200
        assert get_after.json()["avatar"] == avatar_before

    @pytest.mark.asyncio
    async def test_update_user_avatar(self, async_client, user_data: dict, avatar_file):
        """
        Test updating only the user's avatar.
        """
        user_id = await self._create_user(async_client, user_data)
        token = await _login_user(async_client, user_data["username"], user_data["password"])
        headers = {"Authorization": f"Bearer {token}"}

        with open(avatar_file, "rb") as new_avatar:
            response = await async_client.patch(
                f"{BASE_URL}{user_id}",
                files=[("avatar", (avatar_file.name, new_avatar, "image/jpg"))],
                headers=headers,
            )

        assert response.status_code == 200, f"Response: {response.text}"
        response_data = response.json()
        assert response_data.get("avatar") is True

    @pytest.mark.asyncio
    async def test_update_user_with_avatar_and_text(self, async_client, user_data: dict, avatar_file):
        """
        Test updating both text fields and avatar at the same time.
        """
        user_id = await self._create_user(async_client, user_data)
        token = await _login_user(async_client, user_data["username"], user_data["password"])
        headers = {"Authorization": f"Bearer {token}"}

        combo_username = f"combo_update_{uuid4().hex[:8]}"
        with open(avatar_file, "rb") as avatar:
            response = await async_client.patch(
                f"{BASE_URL}{user_id}",
                files=[
                    ("username", (None, combo_username)),
                    ("bio", (None, "Bio has changed")),
                    ("avatar", (avatar_file.name, avatar, "image/jpg")),
                ],
                headers=headers,
            )

        assert response.status_code == 200, f"Response: {response.text}"
        response_data = response.json()
        assert response_data["username"] == combo_username
        assert response_data["bio"] == "Bio has changed"
        assert response_data.get("avatar") is True

    @pytest.mark.asyncio
    async def test_update_nonexistent_user(self, async_client, avatar_file):
        """
        Test updating a non-existent user — should return 404.
        """
        nonexistent_id = 1234567

        fake_user = User(id=nonexistent_id, username="ghost_user", email="ghost@example.com")

        async def fake_get_current_auth_user():
            return fake_user

        app.dependency_overrides[get_current_auth_user] = fake_get_current_auth_user

        original = {}
        original["decode_jwt"] = auth_utils.decode_jwt
        auth_utils.decode_jwt = lambda token: {
            "sub": str(nonexistent_id),
            "ver": 0,
            "username": "ghost_user",
            "email": "ghost@example.com"
        }

        try:
            response = await async_client.patch(
                f"{BASE_URL}{nonexistent_id}",
                data={"username": "ghost_update"},
                headers={"Authorization": "Bearer du.ra.chok"},
            )
        finally:
            auth_utils.decode_jwt = original["decode_jwt"]
            app.dependency_overrides.pop(get_current_auth_user, None)
        assert response.status_code == 404, f"Response: {response.text}"

    @pytest.mark.asyncio
    async def test_update_user_invalid_password(self, async_client, user_data: dict, avatar_file):
        """
        Test updating with an invalid password (too short).
        """
        user_id = await self._create_user(async_client, user_data)
        token = await _login_user(async_client, user_data["username"], user_data["password"])
        headers = {"Authorization": f"Bearer {token}"}

        response = await async_client.patch(
            f"{BASE_URL}{user_id}",
            data={"password": "short"},
            headers=headers,
        )

        assert response.status_code == 422, f"Response: {response.text}"

    @pytest.mark.asyncio
    async def test_delete_user(self, async_client, user_data: dict, get_async_session):
        """Soft delete anonymizes identity, clears profile and is idempotent."""
        user_id = await self._create_user(async_client, user_data)
        token = await _login_user(async_client, user_data["username"], user_data["password"])
        headers = {"Authorization": f"Bearer {token}"}

        async with get_async_session as session:
            stored = await session.get(User, user_id)
            assert stored is not None
            stored.bio = "Private bio"
            stored.avatar = b"avatar-bytes"
            stored.rating = 42
            await session.commit()

        delete_response = await async_client.delete(
            f"{BASE_URL}{user_id}",
            headers=headers,
        )
        assert delete_response.status_code == 204, f"Response: {delete_response.text}"

        repeated_delete = await async_client.delete(
            f"{BASE_URL}{user_id}",
            headers=headers,
        )
        assert repeated_delete.status_code == 204, repeated_delete.text

        me_response = await async_client.get("/jwt/users/me/", headers=headers)
        assert me_response.status_code == 401, me_response.text

        login_response = await async_client.post(
            "/jwt/login/",
            data={
                "username": user_data["username"],
                "password": user_data["password"],
            },
        )
        assert login_response.status_code == 401, login_response.text

        get_response = await async_client.get(f"{BASE_URL}{user_id}")
        assert get_response.status_code == 404, get_response.text
        assert get_response.json()["detail"] == "User not found"

        async with get_async_session as session:
            deleted = await session.get(User, user_id)
            assert deleted is not None
            assert deleted.status == AccountStatus.DELETED
            assert deleted.username == f"deleted_{user_id}"
            assert deleted.email == f"deleted_{user_id}@deleted.invalid"
            assert deleted.bio is None
            assert deleted.avatar is None
            assert deleted.rating == 0
            assert deleted.token_version == 1

        reregister = await async_client.post(
            "/jwt/register/",
            json={
                "username": user_data["username"],
                "email": user_data["email"],
                "password": user_data["password"],
            },
        )
        assert reregister.status_code == 201, reregister.text

    @pytest.mark.asyncio
    async def test_delete_user_username_fallback_when_occupied(
        self, async_client, user_data: dict, get_async_session
    ):
        """Deleting falls back to a token-suffixed username when taken."""
        user_id = await self._create_user(async_client, user_data)
        token = await _login_user(async_client, user_data["username"], user_data["password"])
        headers = {"Authorization": f"Bearer {token}"}

        async with get_async_session as session:
            legacy = User(
                username=f"deleted_{user_id}",
                email=f"legacy_{uuid4().hex[:8]}@example.com",
                password=auth_utils.hash_password("legacy_password"),
                status=AccountStatus.ACTIVE,
            )
            session.add(legacy)
            await session.commit()
            await session.refresh(legacy)
            legacy_id = legacy.id

        try:
            delete_response = await async_client.delete(
                f"{BASE_URL}{user_id}", headers=headers
            )
            assert delete_response.status_code == 204, delete_response.text

            async with get_async_session as session:
                deleted = await session.get(User, user_id)
                assert deleted is not None
                assert deleted.status == AccountStatus.DELETED
                assert deleted.username.startswith(f"deleted_{user_id}_")
                assert deleted.username != f"deleted_{user_id}"

                legacy_stored = await session.get(User, legacy_id)
                assert legacy_stored is not None
                assert legacy_stored.username == f"deleted_{user_id}"
        finally:
            async with get_async_session as session:
                legacy_stored = await session.get(User, legacy_id)
                if legacy_stored is not None:
                    await session.delete(legacy_stored)
                    await session.commit()

    @pytest.mark.asyncio
    async def test_credential_change_requires_current_password(
        self, async_client, user_data: dict
    ):
        user_id = await self._create_user(async_client, user_data)
        token = await _login_user(async_client, user_data["username"], user_data["password"])
        headers = {"Authorization": f"Bearer {token}"}
        suffix = uuid4().hex[:8]

        missing_password = await async_client.patch(
            f"{BASE_URL}{user_id}",
            data={"password": "new_secure_password1"},
            headers=headers,
        )
        assert missing_password.status_code == 403, missing_password.text
        assert missing_password.json()["detail"] == "Invalid current password"

        missing_email = await async_client.patch(
            f"{BASE_URL}{user_id}",
            data={"email": f"changed_{suffix}@example.com"},
            headers=headers,
        )
        assert missing_email.status_code == 403, missing_email.text
        assert missing_email.json()["detail"] == "Invalid current password"

        wrong_password = await async_client.patch(
            f"{BASE_URL}{user_id}",
            data={
                "password": "new_secure_password1",
                "current_password": "definitely_wrong",
            },
            headers=headers,
        )
        assert wrong_password.status_code == 403, wrong_password.text
        assert wrong_password.json()["detail"] == "Invalid current password"

        wrong_email = await async_client.patch(
            f"{BASE_URL}{user_id}",
            data={
                "email": f"changed_{suffix}@example.com",
                "current_password": "definitely_wrong",
            },
            headers=headers,
        )
        assert wrong_email.status_code == 403, wrong_email.text
        assert wrong_email.json()["detail"] == "Invalid current password"

        bio_response = await async_client.patch(
            f"{BASE_URL}{user_id}",
            data={"bio": "No credential change"},
            headers=headers,
        )
        assert bio_response.status_code == 200, bio_response.text

        new_email = f"changed_{suffix}@example.com"
        email_response = await async_client.patch(
            f"{BASE_URL}{user_id}",
            data={
                "email": new_email,
                "current_password": user_data["password"],
            },
            headers=headers,
        )
        assert email_response.status_code == 200, email_response.text

        me_response = await async_client.get("/jwt/users/me/", headers=headers)
        assert me_response.status_code == 200, me_response.text
        assert me_response.json()["email"] == new_email

        password_response = await async_client.patch(
            f"{BASE_URL}{user_id}",
            data={
                "password": "brand_new_password",
                "current_password": user_data["password"],
            },
            headers=headers,
        )
        assert password_response.status_code == 200, password_response.text

        revoked_me = await async_client.get("/jwt/users/me/", headers=headers)
        assert revoked_me.status_code == 401, revoked_me.text

        new_login = await async_client.post(
            "/jwt/login/",
            data={"username": user_data["username"], "password": "brand_new_password"},
        )
        assert new_login.status_code == 200, new_login.text

    @pytest.mark.asyncio
    async def test_update_user_bcrypt_runs_in_threadpool(
        self, async_client, user_data: dict, monkeypatch
    ):
        from crud import users as users_crud

        calls: list[str] = []
        original = users_crud.run_in_threadpool

        async def spy(func, *args, **kwargs):
            calls.append(getattr(func, "__name__", repr(func)))
            return await original(func, *args, **kwargs)

        monkeypatch.setattr(users_crud, "run_in_threadpool", spy)

        user_id = await self._create_user(async_client, user_data)
        token = await _login_user(async_client, user_data["username"], user_data["password"])
        response = await async_client.patch(
            f"{BASE_URL}{user_id}",
            data={
                "password": "another_secure_password",
                "current_password": user_data["password"],
            },
            headers={"Authorization": f"Bearer {token}"},
        )
        assert response.status_code == 200, response.text
        assert "validate_password" in calls
        assert "hash_password" in calls

    @pytest.mark.asyncio
    async def test_update_and_delete_foreign_user_returns_403(
        self, async_client, user_data: dict
    ):
        """Only the owner may PATCH or DELETE a user profile."""
        owner_id = await self._create_user(async_client, user_data)

        suffix = uuid4().hex[:8]
        other_data = {
            "username": f"intruder_{suffix}",
            "email": f"intruder_{suffix}@example.com",
            "password": "test_password123",
        }
        await self._create_user(async_client, other_data)
        other_token = await _login_user(
            async_client, other_data["username"], other_data["password"]
        )
        other_headers = {"Authorization": f"Bearer {other_token}"}

        patch_response = await async_client.patch(
            f"{BASE_URL}{owner_id}",
            data={"bio": "Hijacked bio"},
            headers=other_headers,
        )
        assert patch_response.status_code == 403, patch_response.text
        assert patch_response.json()["detail"] == "No access."

        delete_response = await async_client.delete(
            f"{BASE_URL}{owner_id}",
            headers=other_headers,
        )
        assert delete_response.status_code == 403, delete_response.text
        assert delete_response.json()["detail"] == "No access."

        # The owner's profile must be untouched by both rejected requests.
        owner_response = await async_client.get(f"{BASE_URL}{owner_id}")
        assert owner_response.status_code == 200, owner_response.text
        owner = owner_response.json()
        assert owner["id"] == owner_id
        assert owner["username"] == user_data["username"]
        assert owner["bio"] is None

    @pytest.mark.asyncio
    async def test_update_user_duplicate_username_returns_409(
        self, async_client, user_data: dict
    ):
        """Renaming to an existing username returns a 409 field-level detail."""
        user_id = await self._create_user(async_client, user_data)
        token = await _login_user(
            async_client, user_data["username"], user_data["password"]
        )

        suffix = uuid4().hex[:8]
        taken_username = f"taken_name_{suffix}"
        await self._create_user(
            async_client,
            {
                "username": taken_username,
                "email": f"taken_{suffix}@example.com",
                "password": "test_password123",
            },
        )

        response = await async_client.patch(
            f"{BASE_URL}{user_id}",
            data={"username": taken_username},
            headers={"Authorization": f"Bearer {token}"},
        )
        assert response.status_code == 409, response.text
        detail = response.json()["detail"]
        assert isinstance(detail, dict), detail
        assert detail["loc"] == "username"

    @pytest.mark.asyncio
    async def test_update_user_duplicate_email_returns_409(
        self, async_client, user_data: dict
    ):
        """Changing to an existing email returns a 409 field-level detail."""
        user_id = await self._create_user(async_client, user_data)
        token = await _login_user(
            async_client, user_data["username"], user_data["password"]
        )

        suffix = uuid4().hex[:8]
        taken_email = f"taken_{suffix}@example.com"
        await self._create_user(
            async_client,
            {
                "username": f"taken_mail_{suffix}",
                "email": taken_email,
                "password": "test_password123",
            },
        )

        response = await async_client.patch(
            f"{BASE_URL}{user_id}",
            data={
                "email": taken_email,
                "current_password": user_data["password"],
            },
            headers={"Authorization": f"Bearer {token}"},
        )
        assert response.status_code == 409, response.text
        detail = response.json()["detail"]
        assert isinstance(detail, dict), detail
        assert detail["loc"] == "email"

    @pytest.mark.asyncio
    async def test_update_user_locks_row_and_rejects_inactive_account(
        self, async_client, user_data: dict, get_async_session
    ):
        user_id = await self._create_user(async_client, user_data)

        async with get_async_session as session:
            stored = await session.get(User, user_id)
            assert stored is not None
            stored.status = AccountStatus.BANNED
            await session.commit()

        async with get_async_session as session:
            with pytest.raises(HTTPException) as exc_info:
                await users_crud.update_user(
                    session=session,
                    user_id=user_id,
                    user_update=UserUpdateSchema(
                        username=None,
                        email=None,
                        bio="Blocked update",
                        password=None,
                    ),
                )
            assert exc_info.value.status_code == 403
            assert exc_info.value.detail == "No access."
            await session.rollback()

        async with get_async_session as session:
            stored = await session.get(User, user_id)
            assert stored is not None
            assert stored.bio is None

    @pytest.mark.asyncio
    async def test_update_user_processes_avatar_before_locking_row(
        self, async_client, user_data: dict, get_async_session, monkeypatch
    ):
        user_id = await self._create_user(async_client, user_data)
        events: list[str] = []
        original_get_user = users_crud.get_user_by_id

        async def recording_get_user(session, target_id, *, for_update=False):
            events.append(f"get:{for_update}")
            return await original_get_user(
                session, target_id, for_update=for_update
            )

        async def fake_process_avatar(upload):
            events.append("avatar")
            return b"processed-avatar"

        monkeypatch.setattr(users_crud, "get_user_by_id", recording_get_user)
        monkeypatch.setattr(users_crud, "process_avatar", fake_process_avatar)

        avatar = UploadFile(file=BytesIO(b"raw"), filename="avatar.png")
        async with get_async_session as session:
            updated = await users_crud.update_user(
                session=session,
                user_id=user_id,
                user_update=UserUpdateSchema(
                    username=None,
                    email=None,
                    bio=None,
                    password=None,
                ),
                avatar=avatar,
            )

        assert events == ["avatar", "get:True"]
        assert updated.avatar == b"processed-avatar"
