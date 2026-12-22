from pathlib import Path
from uuid import uuid4

import pytest
import pytest_asyncio

from api.auth import auth_utils
from api.auth.auth_config import get_current_auth_user
from api.auth.auth_utils import decode_jwt
from core.models import User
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
    async def test_delete_user(self, async_client, user_data: dict):
        """Soft delete anonymizes identity, revokes tokens and is idempotent."""
        user_id = await self._create_user(async_client, user_data)
        token = await _login_user(async_client, user_data["username"], user_data["password"])
        headers = {"Authorization": f"Bearer {token}"}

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
        assert get_response.status_code == 200, get_response.text
        deleted = get_response.json()
        assert deleted["username"].startswith("deleted_")
        assert "status" not in deleted

        reregister = await async_client.post(
            "/jwt/register/",
            json={
                "username": user_data["username"],
                "email": user_data["email"],
                "password": user_data["password"],
            },
        )
        assert reregister.status_code == 201, reregister.text
