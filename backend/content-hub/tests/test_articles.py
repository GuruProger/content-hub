from datetime import datetime, timedelta
from uuid import uuid4

import pytest
import pytest_asyncio

from api.auth.auth_utils import decode_jwt

BASE_URL = "/api/v1/articles/"  # Base URL for article API endpoints


async def _login_user(async_client, username: str, password: str) -> str:
    """Authenticate user and return access token."""
    response = await async_client.post(
        "/jwt/login/", data={"username": username, "password": password}
    )
    assert response.status_code == 200, f"Login failed: {response.text}"
    return response.json()["access_token"]


@pytest_asyncio.fixture(scope="function")
async def test_user_id(async_client, test_user_data):
    """Create a test user and return the user ID."""
    response = await async_client.post(
        "/jwt/register/",
        json=test_user_data,
    )
    assert response.status_code == 201, response.text
    return int(decode_jwt(response.json()["access_token"])["sub"])


@pytest_asyncio.fixture(scope="function")
async def test_user_data():
    """Generate user data for testing."""
    return {
        "username": f"test_user_{uuid4().hex[:8]}",
        "email": f"test_{uuid4().hex[:8]}@example.com",
        "password": "test_password123",
    }


@pytest_asyncio.fixture(scope="function")
async def auth_token(async_client, test_user_data):
    """Get authentication token for test user."""
    return await _login_user(
        async_client, test_user_data["username"], test_user_data["password"]
    )


@pytest_asyncio.fixture(scope="function")
async def article_data():
    """Generate random article data for testing."""
    return {
        "title": f"Test Article {uuid4().hex[:8]}",
        "content": f"This is a test article content {uuid4().hex}",
        "is_published": True,
        "tags": ["test", "article", "api"],
    }


# Test class for Article API endpoints
class TestArticleAPI:
    """
    Test suite for Article API endpoints.

    This class contains tests for all CRUD operations on article resources,
    including creation, retrieval, updating, and deletion of articles.
    It also includes tests for related functionality like getting user articles
    and suggested articles.
    """

    @staticmethod
    async def _create_article(async_client, user_id, article_data, auth_token):
        """Helper method to create an article and return its ID."""
        create_data = article_data.copy()
        create_data["user_id"] = user_id

        headers = {"Authorization": f"Bearer {auth_token}"}

        response = await async_client.post(
            BASE_URL,
            json=create_data,
            headers=headers,
        )
        assert response.status_code == 201
        return response.json()["id"]

    @pytest.mark.asyncio
    async def test_create_article(
        self, async_client, test_user_id, article_data, auth_token
    ):
        """
        Test creating an article.
        Verifies that the article is created successfully with all fields.
        """
        # Prepare article data with user ID
        create_data = article_data.copy()
        create_data["user_id"] = test_user_id

        headers = {"Authorization": f"Bearer {auth_token}"}

        # Send POST request to create article
        response = await async_client.post(
            BASE_URL,
            json=create_data,
            headers=headers,
        )

        # Verify successful creation
        assert response.status_code == 201
        response_data = response.json()

        # Verify response fields match input data
        assert response_data["title"] == create_data["title"]
        assert response_data["content"] == create_data["content"]
        assert response_data["user_id"] == test_user_id
        assert response_data["is_published"] == create_data["is_published"]

        # Check that tags were created
        assert len(response_data["tags"]) == len(create_data["tags"])
        tag_names = [tag["name"] for tag in response_data["tags"]]
        for tag_name in create_data["tags"]:
            assert tag_name in tag_names

    @pytest.mark.asyncio
    async def test_get_article(
        self, async_client, test_user_id, article_data, auth_token
    ):
        """
        Test retrieving an article by ID.
        Creates an article and then verifies it can be retrieved with correct data.
        """
        # First create an article
        article_id = await self._create_article(
            async_client, test_user_id, article_data, auth_token
        )

        # Then retrieve it (GET requests may not require authentication)
        response = await async_client.get(f"{BASE_URL}{article_id}")

        # Verify successful retrieval
        assert response.status_code == 200
        response_data = response.json()

        # Verify response data matches what was created
        assert response_data["id"] == article_id
        assert response_data["title"] == article_data["title"]
        assert response_data["content"] == article_data["content"]
        assert response_data["user_id"] == test_user_id

        # Check tags
        tag_names = [tag["name"] for tag in response_data["tags"]]
        for tag_name in article_data["tags"]:
            assert tag_name in tag_names

    @pytest.mark.asyncio
    async def test_get_nonexistent_article(self, async_client):
        """
        Test retrieving a non-existent article.
        Verifies the API returns a 404 error.
        """
        # Use an ID that shouldn't exist
        nonexistent_id = 99999
        response = await async_client.get(f"{BASE_URL}{nonexistent_id}")

        # Verify not found error
        assert response.status_code == 404
        assert "detail" in response.json()

    @pytest.mark.asyncio
    async def test_update_article(
        self, async_client, test_user_id, article_data, auth_token
    ):
        """
        Test updating an article.
        Creates an article, updates it, and verifies the changes.
        """
        # First create an article
        article_id = await self._create_article(
            async_client, test_user_id, article_data, auth_token
        )

        # Prepare update data
        update_data = {
            "title": "Updated Article Title",
            "content": "This content has been updated",
            "is_published": False,
            "tags": ["updated", "tags"],
        }

        headers = {"Authorization": f"Bearer {auth_token}"}

        # Send update request
        response = await async_client.patch(
            f"{BASE_URL}{article_id}",
            json=update_data,
            headers=headers,
        )

        # Verify successful update
        assert response.status_code == 200
        response_data = response.json()

        # Verify updated fields
        assert response_data["title"] == update_data["title"]
        assert response_data["content"] == update_data["content"]
        assert response_data["is_published"] == update_data["is_published"]

        # Check updated tags
        tag_names = [tag["name"] for tag in response_data["tags"]]
        assert set(tag_names) == set(update_data["tags"])

        # Verify original tags were removed
        for tag in article_data["tags"]:
            if tag not in update_data["tags"]:
                assert tag not in tag_names

    @pytest.mark.asyncio
    async def test_update_nonexistent_article(
        self, async_client, test_user_id, auth_token
    ):
        """
        Test updating a non-existent article.
        Verifies the API returns a 404 error.
        """
        nonexistent_id = 99999
        update_data = {"title": "Update Non-existent Article"}

        headers = {"Authorization": f"Bearer {auth_token}"}

        response = await async_client.patch(
            f"{BASE_URL}{nonexistent_id}",
            json=update_data,
            headers=headers,
        )

        assert response.status_code == 404
        assert "detail" in response.json()

    @pytest.mark.asyncio
    async def test_delete_article(
        self, async_client, test_user_id, article_data, auth_token
    ):
        """
        Test deleting an article.
        Creates an article, deletes it, and verifies it cannot be retrieved afterward.
        """
        # First create an article
        article_id = await self._create_article(
            async_client, test_user_id, article_data, auth_token
        )

        headers = {"Authorization": f"Bearer {auth_token}"}

        # Delete the article
        response = await async_client.delete(f"{BASE_URL}{article_id}", headers=headers)
        assert response.status_code == 204

        # Try to get the deleted article
        get_response = await async_client.get(f"{BASE_URL}{article_id}")
        assert get_response.status_code == 404

    @pytest.mark.asyncio
    async def test_delete_nonexistent_article(
        self, async_client, test_user_id, auth_token
    ):
        """
        Test deleting a non-existent article.
        Verifies the API returns a 404 error.
        """
        nonexistent_id = 99999
        headers = {"Authorization": f"Bearer {auth_token}"}

        response = await async_client.delete(
            f"{BASE_URL}{nonexistent_id}", headers=headers
        )

        assert response.status_code == 404
        assert "detail" in response.json()

    @pytest.mark.asyncio
    async def test_get_user_articles(
        self, async_client, test_user_id, article_data, auth_token
    ):
        """
        Test retrieving all articles for a user.
        Creates multiple articles for a user and verifies they are all retrieved.
        """
        # Create several articles for the user
        article_count = 3
        article_ids = []

        for i in range(article_count):
            data = article_data.copy()
            data["title"] = f"User Article {i}"
            data["tags"] = [f"tag{i}", "common"]

            article_id = await self._create_article(
                async_client, test_user_id, data, auth_token
            )
            article_ids.append(article_id)

        # Get all articles for the user
        response = await async_client.get(f"{BASE_URL}user/{test_user_id}")

        # Verify successful retrieval
        assert response.status_code == 200
        response_data = response.json()
        assert response_data["limit"] == 20
        assert response_data["offset"] == 0
        assert response_data["total"] >= article_count
        articles = response_data["items"]

        # Verify all created articles are returned
        returned_ids = [article["id"] for article in articles]
        for article_id in article_ids:
            assert article_id in returned_ids
        assert len(articles) >= article_count

    @pytest.mark.asyncio
    async def test_get_suggested_articles(
        self, async_client, test_user_id, article_data, auth_token
    ):
        """
        Test retrieving suggested articles.
        Creates articles and verifies the suggested endpoint returns articles.
        """
        # Create test articles
        article_count = 5
        created_contents = set()
        for i in range(article_count):
            data = article_data.copy()
            data["title"] = f"Suggested Article {i}"
            # Store all created contents for verification
            created_contents.add(data["content"])
            await self._create_article(async_client, test_user_id, data, auth_token)

        # Get suggested articles (without content)
        response = await async_client.get(
            f"{BASE_URL}suggested/?limit=3&user_id={test_user_id}"
        )
        assert response.status_code == 200
        response_data = response.json()
        assert response_data["limit"] == 3
        assert response_data["offset"] == 0
        items = response_data["items"]
        assert len(items) <= 3
        for article in items:
            assert "id" in article
            assert "title" in article
            assert "user_id" in article
            assert "tags" in article
            assert "content" not in article

        # Test include_content=True
        response = await async_client.get(
            f"{BASE_URL}suggested/?limit=2&include_content=true&user_id={test_user_id}"
        )
        assert response.status_code == 200
        response_data = response.json()
        for article in response_data["items"]:
            assert "content" in article
            assert article["content"] is not None
            # Verify content exists in created articles
            assert article["content"] in created_contents

    @pytest.mark.asyncio
    async def test_suggested_articles_user_id_filter(
        self, async_client, test_user_id, article_data, auth_token
    ):
        """
        Test suggested articles endpoint with user_id filter.
        """
        # Create articles for two different users
        # First user
        for i in range(2):
            data = article_data.copy()
            data["title"] = f"User1 Article {i}"
            await self._create_article(async_client, test_user_id, data, auth_token)

        # Second user
        user2_data = {
            "username": f"user2_{uuid4().hex[:8]}",
            "email": f"user2_{uuid4().hex[:8]}@example.com",
            "password": "test_password123",
        }
        user2_resp = await async_client.post("/jwt/register/", json=user2_data)
        assert user2_resp.status_code == 201, user2_resp.text
        user2_token = user2_resp.json()["access_token"]
        user2_id = int(decode_jwt(user2_token)["sub"])

        for i in range(2):
            data = article_data.copy()
            data["title"] = f"User2 Article {i}"
            await self._create_article(async_client, user2_id, data, user2_token)

        # Get articles only for the first user
        response = await async_client.get(
            f"{BASE_URL}suggested/?user_id={test_user_id}&limit=10"
        )
        assert response.status_code == 200
        articles = response.json()["items"]
        assert articles  # There should be at least one result
        for article in articles:
            assert article["user_id"] == test_user_id

        # Get articles only for the second user
        response = await async_client.get(
            f"{BASE_URL}suggested/?user_id={user2_id}&limit=10"
        )
        assert response.status_code == 200
        articles = response.json()["items"]
        assert articles
        for article in articles:
            assert article["user_id"] == user2_id

    @pytest.mark.asyncio
    async def test_invalid_article_data(self, async_client, test_user_id, auth_token):
        """
        Test creating an article with invalid data.
        Verifies that API validates input correctly.
        """
        headers = {"Authorization": f"Bearer {auth_token}"}

        # Missing required fields
        invalid_data = {
            "user_id": test_user_id,
            # Missing title and content
        }

        response = await async_client.post(
            BASE_URL,
            json=invalid_data,
            headers=headers,
        )

        assert response.status_code == 422
        assert "detail" in response.json()

        # Title too long
        invalid_data = {
            "title": "x" * 300,  # Exceeds 255 character limit
            "content": "Valid content",
            "user_id": test_user_id,
        }

        response = await async_client.post(
            BASE_URL,
            json=invalid_data,
            headers=headers,
        )

        assert response.status_code == 422
        assert "detail" in response.json()

    @pytest.mark.asyncio
    async def test_suggested_articles_with_filters(
        self, async_client, test_user_id, article_data, auth_token
    ):
        """
        Test retrieving suggested articles with tag and date filters.
        """
        # Create articles with different tags and dates
        for i in range(3):
            data = article_data.copy()
            data["title"] = f"Programming Article {i}"
            data["tags"] = (
                ["programming", "python"]
                if i % 2 == 0
                else ["programming", "javascript"]
            )
            await self._create_article(async_client, test_user_id, data, auth_token)

        # Get today's date in yyyy-mm-dd format
        today = datetime.now().strftime("%Y-%m-%d")
        yesterday = (datetime.now() - timedelta(days=1)).strftime("%Y-%m-%d")

        # Test with tag filter
        response = await async_client.get(f"{BASE_URL}suggested/?tags=python")
        assert response.status_code == 200
        python_articles = response.json()["items"]

        # All returned articles should have python tag
        for article in python_articles:
            tag_names = [tag["name"] for tag in article["tags"]]
            assert "python" in tag_names

        # Test with date filter
        response = await async_client.get(
            f"{BASE_URL}suggested/?start_date={yesterday}&end_date={today}"
        )
        assert response.status_code == 200
        date_filtered_articles = response.json()["items"]

        # Should return articles created between yesterday and today
        assert len(date_filtered_articles) > 0

        # Test with both tag and date filters
        response = await async_client.get(
            f"{BASE_URL}suggested/?tags=programming&start_date={yesterday}&end_date={today}"
        )
        assert response.status_code == 200
        filtered_articles = response.json()["items"]

        # All returned articles should have programming tag and be created between dates
        for article in filtered_articles:
            tag_names = [tag["name"] for tag in article["tags"]]
            assert "programming" in tag_names

        # Проверка include_content с фильтрами
        response = await async_client.get(
            f"{BASE_URL}suggested/?tags=python&include_content=true"
        )
        assert response.status_code == 200
        for article in response.json()["items"]:
            assert "content" in article
            assert article["content"] is not None
            tag_names = [tag["name"] for tag in article["tags"]]
            assert "python" in tag_names

    @pytest.mark.asyncio
    async def test_suggested_articles_invalid_date_format(self, async_client):
        """
        Test handling of invalid date formats in suggested articles endpoint.
        """
        # Test invalid date format
        response = await async_client.get(f"{BASE_URL}suggested/?start_date=01.01.2023")
        assert response.status_code == 422  # Unprocessable Entity

        response = await async_client.get(f"{BASE_URL}suggested/?end_date=01/01/2023")
        assert response.status_code == 422  # Unprocessable Entity

        # Test valid format
        today = datetime.now().strftime("%Y-%m-%d")
        response = await async_client.get(f"{BASE_URL}suggested/?start_date={today}")
        assert response.status_code == 200  # Should work with valid format

    @pytest.mark.asyncio
    async def test_client_rating_is_ignored(
        self, async_client, test_user_id, article_data, auth_token
    ):
        headers = {"Authorization": f"Bearer {auth_token}"}
        create_data = {**article_data, "user_id": test_user_id, "rating": 5.0}
        create_resp = await async_client.post(BASE_URL, json=create_data, headers=headers)
        assert create_resp.status_code == 201, create_resp.text
        created = create_resp.json()
        assert created["rating"] == 0.0

        article_id = created["id"]
        patch_resp = await async_client.patch(
            f"{BASE_URL}{article_id}", json={"rating": 4.5}, headers=headers
        )
        assert patch_resp.status_code == 200, patch_resp.text
        assert patch_resp.json()["rating"] == 0.0

    @pytest.mark.asyncio
    async def test_delete_article_removes_unused_tags(
        self, async_client, test_user_id, article_data, auth_token, get_async_session
    ):
        from sqlalchemy import select

        from core.models import Tag

        unique_tag = f"unique-tag-{uuid4().hex[:10]}"
        data = {**article_data, "tags": [unique_tag]}
        article_id = await self._create_article(
            async_client, test_user_id, data, auth_token
        )
        headers = {"Authorization": f"Bearer {auth_token}"}
        delete_resp = await async_client.delete(f"{BASE_URL}{article_id}", headers=headers)
        assert delete_resp.status_code == 204

        async with get_async_session as session:
            result = await session.execute(select(Tag).where(Tag.name == unique_tag))
            assert result.scalar_one_or_none() is None

    @pytest.mark.asyncio
    async def test_drafts_hidden_from_public_endpoints(
        self, async_client, test_user_id, article_data, auth_token
    ):
        headers = {"Authorization": f"Bearer {auth_token}"}
        draft_data = {**article_data, "is_published": False}
        published_data = {**article_data, "is_published": True}
        draft_resp = await async_client.post(
            BASE_URL, json={**draft_data, "user_id": test_user_id}, headers=headers
        )
        assert draft_resp.status_code == 201, draft_resp.text
        draft_id = draft_resp.json()["id"]
        published_id = await self._create_article(
            async_client, test_user_id, published_data, auth_token
        )

        get_draft = await async_client.get(f"{BASE_URL}{draft_id}")
        assert get_draft.status_code == 404
        get_published = await async_client.get(f"{BASE_URL}{published_id}")
        assert get_published.status_code == 200

        user_list = await async_client.get(f"{BASE_URL}user/{test_user_id}?limit=100")
        assert user_list.status_code == 200
        user_items = user_list.json()
        if isinstance(user_items, dict):
            user_items = user_items["items"]
        user_ids = {item["id"] for item in user_items}
        assert published_id in user_ids
        assert draft_id not in user_ids

        suggested = await async_client.get(
            f"{BASE_URL}suggested/?user_id={test_user_id}&limit=100"
        )
        assert suggested.status_code == 200
        suggested_data = suggested.json()
        if isinstance(suggested_data, dict):
            suggested_data = suggested_data["items"]
        suggested_ids = {item["id"] for item in suggested_data}
        assert published_id in suggested_ids
        assert draft_id not in suggested_ids

        patch_draft = await async_client.patch(
            f"{BASE_URL}{draft_id}", json={"title": "Updated draft"}, headers=headers
        )
        assert patch_draft.status_code == 200, patch_draft.text

    @pytest.mark.asyncio
    async def test_suggested_without_trailing_slash(self, async_client):
        response = await async_client.get(
            f"{BASE_URL}suggested", follow_redirects=True
        )
        assert response.status_code == 200

    @pytest.mark.asyncio
    async def test_suggested_without_trailing_slash_redirects_307(self, async_client):
        """The slashless URL must answer with a redirect to the canonical path."""
        response = await async_client.get(
            f"{BASE_URL}suggested", follow_redirects=False
        )
        assert response.status_code == 307, response.text
        location = response.headers["Location"]
        assert location.endswith("/api/v1/articles/suggested/"), location


async def _create_user_with_token(async_client, prefix: str = "second") -> tuple[int, str, str]:
    data = {
        "username": f"{prefix}_{uuid4().hex[:8]}",
        "email": f"{prefix}_{uuid4().hex[:8]}@example.com",
        "password": "test_password123",
    }
    resp = await async_client.post("/jwt/register/", json=data)
    assert resp.status_code == 201, resp.text
    token = resp.json()["access_token"]
    user_id = int(decode_jwt(token)["sub"])
    return user_id, data["username"], token


@pytest.mark.asyncio
async def test_article_response_includes_author_and_like_stats(
    async_client, test_user_id, test_user_data, article_data, auth_token
):
    headers = {"Authorization": f"Bearer {auth_token}"}
    create_resp = await async_client.post(
        BASE_URL,
        json={**article_data, "user_id": test_user_id},
        headers=headers,
    )
    assert create_resp.status_code == 201, create_resp.text
    created = create_resp.json()
    assert created["author"] == {
        "id": test_user_id,
        "username": test_user_data["username"],
    }
    assert created["like_count"] == 0
    assert created["is_liked"] is False
    article_id = created["id"]

    second_id, _, second_token = await _create_user_with_token(async_client)
    like_resp = await async_client.post(
        "/api/v1/like_articles/",
        json={"article_id": article_id, "user_id": second_id},
        headers={"Authorization": f"Bearer {second_token}"},
    )
    assert like_resp.status_code == 201, like_resp.text

    anon_get = await async_client.get(f"{BASE_URL}{article_id}")
    assert anon_get.status_code == 200
    anon_data = anon_get.json()
    assert anon_data["author"]["id"] == test_user_id
    assert anon_data["like_count"] == 1
    assert anon_data["is_liked"] is False

    liker_get = await async_client.get(
        f"{BASE_URL}{article_id}",
        headers={"Authorization": f"Bearer {second_token}"},
    )
    assert liker_get.status_code == 200
    assert liker_get.json()["like_count"] == 1
    assert liker_get.json()["is_liked"] is True

    author_get = await async_client.get(f"{BASE_URL}{article_id}", headers=headers)
    assert author_get.status_code == 200
    assert author_get.json()["like_count"] == 1
    assert author_get.json()["is_liked"] is False

    user_list = await async_client.get(
        f"{BASE_URL}user/{test_user_id}",
        headers={"Authorization": f"Bearer {second_token}"},
    )
    assert user_list.status_code == 200
    item = next(i for i in user_list.json()["items"] if i["id"] == article_id)
    assert item["author"]["id"] == test_user_id
    assert item["like_count"] == 1
    assert item["is_liked"] is True

    suggested = await async_client.get(
        f"{BASE_URL}suggested/?user_id={test_user_id}&limit=100",
        headers={"Authorization": f"Bearer {second_token}"},
    )
    assert suggested.status_code == 200
    suggested_item = next(
        i for i in suggested.json()["items"] if i["id"] == article_id
    )
    assert suggested_item["like_count"] == 1
    assert suggested_item["is_liked"] is True

    patch_resp = await async_client.patch(
        f"{BASE_URL}{article_id}",
        json={"title": "Updated with stats"},
        headers=headers,
    )
    assert patch_resp.status_code == 200
    patched = patch_resp.json()
    assert patched["author"]["id"] == test_user_id
    assert patched["like_count"] == 1
    assert patched["is_liked"] is False


@pytest.mark.asyncio
async def test_article_draft_visibility_and_published_filter(
    async_client, test_user_id, article_data, auth_token
):
    headers = {"Authorization": f"Bearer {auth_token}"}
    draft_resp = await async_client.post(
        BASE_URL,
        json={**article_data, "user_id": test_user_id, "is_published": False},
        headers=headers,
    )
    assert draft_resp.status_code == 201, draft_resp.text
    draft_id = draft_resp.json()["id"]
    published_id = await TestArticleAPI._create_article(
        async_client, test_user_id, {**article_data, "is_published": True}, auth_token
    )

    second_id, _, second_token = await _create_user_with_token(async_client)
    second_headers = {"Authorization": f"Bearer {second_token}"}

    assert (await async_client.get(f"{BASE_URL}{draft_id}")).status_code == 404
    assert (
        await async_client.get(f"{BASE_URL}{draft_id}", headers=second_headers)
    ).status_code == 404
    owner_get = await async_client.get(f"{BASE_URL}{draft_id}", headers=headers)
    assert owner_get.status_code == 200, owner_get.text
    assert owner_get.json()["id"] == draft_id
    assert (await async_client.get(f"{BASE_URL}{published_id}")).status_code == 200

    anon_user_list = await async_client.get(
        f"{BASE_URL}user/{test_user_id}?limit=100"
    )
    assert anon_user_list.status_code == 200
    anon_payload = anon_user_list.json()
    assert {i["id"] for i in anon_payload["items"]} == {published_id}
    assert anon_payload["total"] == 1

    forbidden = await async_client.get(
        f"{BASE_URL}user/{test_user_id}?published=false", headers=second_headers
    )
    assert forbidden.status_code == 403
    assert forbidden.json()["detail"] == "No access."
    anon_forbidden = await async_client.get(
        f"{BASE_URL}user/{test_user_id}?published=false"
    )
    assert anon_forbidden.status_code == 403

    owner_all = await async_client.get(
        f"{BASE_URL}user/{test_user_id}?limit=100", headers=headers
    )
    assert owner_all.status_code == 200
    assert owner_all.json()["total"] == 2
    assert {i["id"] for i in owner_all.json()["items"]} == {draft_id, published_id}

    owner_published = await async_client.get(
        f"{BASE_URL}user/{test_user_id}?published=true", headers=headers
    )
    assert owner_published.json()["total"] == 1
    assert owner_published.json()["items"][0]["id"] == published_id

    owner_drafts = await async_client.get(
        f"{BASE_URL}user/{test_user_id}?published=false", headers=headers
    )
    assert owner_drafts.json()["total"] == 1
    assert owner_drafts.json()["items"][0]["id"] == draft_id

    suggested = await async_client.get(
        f"{BASE_URL}suggested/?user_id={test_user_id}&limit=100", headers=headers
    )
    assert suggested.status_code == 200
    suggested_ids = {i["id"] for i in suggested.json()["items"]}
    assert published_id in suggested_ids
    assert draft_id not in suggested_ids


@pytest.mark.asyncio
async def test_public_article_endpoints_reject_invalid_bearer(
    async_client, test_user_id, article_data, auth_token
):
    article_id = await TestArticleAPI._create_article(
        async_client, test_user_id, article_data, auth_token
    )
    bad_headers = {"Authorization": "Bearer not-a-jwt"}
    resp = await async_client.get(f"{BASE_URL}{article_id}", headers=bad_headers)
    assert resp.status_code == 401
    assert resp.json()["detail"] == "Invalid token"

    suggested = await async_client.get(
        f"{BASE_URL}suggested/?user_id={test_user_id}", headers=bad_headers
    )
    assert suggested.status_code == 401
    assert suggested.json()["detail"] == "Invalid token"

    malformed = {"Authorization": "Basic dXNlcjpwYXNz"}
    malformed_resp = await async_client.get(
        f"{BASE_URL}{article_id}", headers=malformed
    )
    assert malformed_resp.status_code == 401
    assert malformed_resp.json()["detail"] == "Invalid token"


@pytest.mark.asyncio
async def test_article_pagination_sorting_and_validation(
    async_client, test_user_id, article_data, auth_token
):
    article_ids = []
    for i in range(4):
        data = {**article_data, "title": f"Pagination {uuid4().hex[:8]}-{i}"}
        article_ids.append(
            await TestArticleAPI._create_article(
                async_client, test_user_id, data, auth_token
            )
        )

    page = await async_client.get(
        f"{BASE_URL}user/{test_user_id}?limit=2&offset=1&sort_by=created_at&order=asc"
    )
    assert page.status_code == 200
    payload = page.json()
    assert payload["total"] == 4
    assert payload["limit"] == 2
    assert payload["offset"] == 1
    assert len(payload["items"]) == 2
    assert [i["id"] for i in payload["items"]] == sorted(article_ids)[1:3]

    desc_all = await async_client.get(
        f"{BASE_URL}user/{test_user_id}?limit=100&sort_by=created_at&order=desc"
    )
    assert [i["id"] for i in desc_all.json()["items"]] == sorted(
        article_ids, reverse=True
    )

    rating_desc = await async_client.get(
        f"{BASE_URL}user/{test_user_id}?limit=100&sort_by=rating&order=desc"
    )
    assert rating_desc.status_code == 200
    assert [i["id"] for i in rating_desc.json()["items"]] == sorted(
        article_ids, reverse=True
    )

    updated = await async_client.get(
        f"{BASE_URL}user/{test_user_id}?limit=100&sort_by=updated_at&order=asc"
    )
    assert updated.status_code == 200
    assert set(i["id"] for i in updated.json()["items"]) == set(article_ids)

    beyond = await async_client.get(
        f"{BASE_URL}user/{test_user_id}?limit=2&offset=10"
    )
    assert beyond.status_code == 200
    assert beyond.json()["items"] == []
    assert beyond.json()["total"] == 4

    invalid_urls = [
        f"{BASE_URL}user/{test_user_id}?limit=0",
        f"{BASE_URL}user/{test_user_id}?limit=101",
        f"{BASE_URL}user/{test_user_id}?offset=-1",
        f"{BASE_URL}user/{test_user_id}?sort_by=unknown",
        f"{BASE_URL}user/{test_user_id}?order=up",
        f"{BASE_URL}suggested/?limit=0",
        f"{BASE_URL}suggested/?limit=101",
        f"{BASE_URL}suggested/?offset=-1",
        f"{BASE_URL}suggested/?sort_by=unknown",
        f"{BASE_URL}suggested/?order=up",
    ]
    for url in invalid_urls:
        resp = await async_client.get(url)
        assert resp.status_code == 422, f"{url} returned {resp.status_code}: {resp.text}"


@pytest.mark.asyncio
async def test_preview_omits_content_key_unless_requested(
    async_client, test_user_id, article_data, auth_token
):
    created = await async_client.post(
        BASE_URL,
        json={**article_data, "user_id": test_user_id},
        headers={"Authorization": f"Bearer {auth_token}"},
    )
    assert created.status_code == 201, created.text
    article_id = created.json()["id"]

    for url in (
        f"{BASE_URL}suggested/?user_id={test_user_id}&limit=100",
        f"{BASE_URL}user/{test_user_id}?limit=100",
    ):
        response = await async_client.get(url)
        assert response.status_code == 200, response.text
        item = next(i for i in response.json()["items"] if i["id"] == article_id)
        assert "content" not in item

    with_content = await async_client.get(
        f"{BASE_URL}suggested/?user_id={test_user_id}&limit=100&include_content=true"
    )
    assert with_content.status_code == 200, with_content.text
    item = next(i for i in with_content.json()["items"] if i["id"] == article_id)
    assert item["content"] == article_data["content"]


@pytest.mark.asyncio
@pytest.mark.parametrize("field", ["title", "content", "is_published", "tags"])
async def test_patch_article_rejects_explicit_null(
    async_client, test_user_id, article_data, auth_token, field
):
    article_id = await TestArticleAPI._create_article(
        async_client, test_user_id, article_data, auth_token
    )
    response = await async_client.patch(
        f"{BASE_URL}{article_id}",
        json={field: None},
        headers={"Authorization": f"Bearer {auth_token}"},
    )
    assert response.status_code == 422, response.text


@pytest.mark.asyncio
async def test_article_content_and_title_length_limits(
    async_client, test_user_id, auth_token
):
    headers = {"Authorization": f"Bearer {auth_token}"}
    base = {
        "title": f"Limits {uuid4().hex[:8]}",
        "content": "valid content",
        "user_id": test_user_id,
        "is_published": True,
    }
    for overrides in (
        {"title": ""},
        {"title": "x" * 256},
        {"content": ""},
        {"content": "x" * 100001},
    ):
        response = await async_client.post(
            BASE_URL, json={**base, **overrides}, headers=headers
        )
        assert response.status_code == 422, f"{overrides.keys()} {response.text}"

    created = await async_client.post(
        BASE_URL,
        json={**base, "title": "x" * 255, "content": "y" * 100000},
        headers=headers,
    )
    assert created.status_code == 201, created.text
    article_id = created.json()["id"]

    for overrides in (
        {"title": ""},
        {"title": "x" * 256},
        {"content": ""},
        {"content": "x" * 100001},
    ):
        response = await async_client.patch(
            f"{BASE_URL}{article_id}", json=overrides, headers=headers
        )
        assert response.status_code == 422, f"{overrides.keys()} {response.text}"


@pytest.mark.asyncio
async def test_article_tags_normalized_and_deduplicated(
    async_client, test_user_id, article_data, auth_token
):
    suffix = uuid4().hex[:8]
    mixed = f"MixedCase{suffix}"
    data = {
        **article_data,
        "tags": [f"  {mixed}  ", mixed.lower(), "  PYTHON  ", "python"],
    }
    response = await async_client.post(
        BASE_URL,
        json={**data, "user_id": test_user_id},
        headers={"Authorization": f"Bearer {auth_token}"},
    )
    assert response.status_code == 201, response.text
    names = [tag["name"] for tag in response.json()["tags"]]
    assert set(names) == {mixed.lower(), "python"}
    assert len(names) == 2
    assert len(set(names)) == 2


@pytest.mark.asyncio
@pytest.mark.parametrize(
    "tags",
    [
        ["x" * 51],
        ["   "],
        [""],
        [f"tag{i}" for i in range(21)],
    ],
)
async def test_article_tags_validation_errors(
    async_client, test_user_id, article_data, auth_token, tags
):
    response = await async_client.post(
        BASE_URL,
        json={**article_data, "user_id": test_user_id, "tags": tags},
        headers={"Authorization": f"Bearer {auth_token}"},
    )
    assert response.status_code == 400, response.text
    assert response.json()["detail"] == "Validation error"


@pytest.mark.asyncio
async def test_patch_article_tags_order_and_orphan_cleanup(
    async_client,
    test_user_id,
    article_data,
    auth_token,
    get_async_session,
):
    from sqlalchemy import select

    from core.models import Tag

    headers = {"Authorization": f"Bearer {auth_token}"}
    suffix = uuid4().hex[:8]
    first = f"z{uuid4().hex[:8]}"
    second = f"a{uuid4().hex[:8]}"
    article_id = await TestArticleAPI._create_article(
        async_client,
        test_user_id,
        {**article_data, "tags": [first, second]},
        auth_token,
    )

    third = f"m{suffix}"
    fourth = f"b{suffix}"
    patch = await async_client.patch(
        f"{BASE_URL}{article_id}",
        json={"tags": [f"  {third} ", fourth.upper(), third]},
        headers=headers,
    )
    assert patch.status_code == 200, patch.text
    names = [tag["name"] for tag in patch.json()["tags"]]
    assert names == [third, fourth]

    for old_name in (first, second):
        result = await get_async_session.execute(
            select(Tag).where(Tag.name == old_name)
        )
        assert result.scalar_one_or_none() is None
    for new_name in (third, fourth):
        result = await get_async_session.execute(
            select(Tag).where(Tag.name == new_name)
        )
        assert result.scalar_one_or_none() is not None

    cleared = await async_client.patch(
        f"{BASE_URL}{article_id}", json={"tags": []}, headers=headers
    )
    assert cleared.status_code == 200, cleared.text
    assert cleared.json()["tags"] == []
    for new_name in (third, fourth):
        result = await get_async_session.execute(
            select(Tag).where(Tag.name == new_name)
        )
        assert result.scalar_one_or_none() is None


@pytest.mark.asyncio
async def test_shared_tag_lives_until_last_article_is_deleted(
    async_client, test_user_id, article_data, auth_token, get_async_session
):
    from sqlalchemy import select

    from core.models import Tag

    headers = {"Authorization": f"Bearer {auth_token}"}
    shared_tag = f"shared-{uuid4().hex[:8]}"

    first_id = await TestArticleAPI._create_article(
        async_client,
        test_user_id,
        {**article_data, "title": f"Shared A {uuid4().hex[:8]}", "tags": [shared_tag]},
        auth_token,
    )
    second_id = await TestArticleAPI._create_article(
        async_client,
        test_user_id,
        {**article_data, "title": f"Shared B {uuid4().hex[:8]}", "tags": [shared_tag]},
        auth_token,
    )

    delete_first = await async_client.delete(
        f"{BASE_URL}{first_id}", headers=headers
    )
    assert delete_first.status_code == 204
    result = await get_async_session.execute(select(Tag).where(Tag.name == shared_tag))
    assert result.scalar_one_or_none() is not None

    delete_second = await async_client.delete(
        f"{BASE_URL}{second_id}", headers=headers
    )
    assert delete_second.status_code == 204
    result = await get_async_session.execute(select(Tag).where(Tag.name == shared_tag))
    assert result.scalar_one_or_none() is None


@pytest.mark.asyncio
async def test_article_tag_order_persisted_on_create_and_patch(
    async_client, test_user_id, article_data, auth_token
):
    headers = {"Authorization": f"Bearer {auth_token}"}
    suffix = uuid4().hex[:8]
    tag_a = f"a-order-{suffix}"
    tag_b = f"b-order-{suffix}"

    created = await async_client.post(
        BASE_URL,
        json={**article_data, "user_id": test_user_id, "tags": [tag_b, tag_a]},
        headers=headers,
    )
    assert created.status_code == 201, created.text
    created_data = created.json()
    assert [tag["name"] for tag in created_data["tags"]] == [tag_b, tag_a]
    article_id = created_data["id"]

    reordered = await async_client.patch(
        f"{BASE_URL}{article_id}",
        json={"tags": [tag_a, tag_b]},
        headers=headers,
    )
    assert reordered.status_code == 200, reordered.text
    assert [tag["name"] for tag in reordered.json()["tags"]] == [tag_a, tag_b]

    # The new order is persisted, not only echoed by the PATCH response.
    fetched = await async_client.get(f"{BASE_URL}{article_id}")
    assert fetched.status_code == 200, fetched.text
    assert [tag["name"] for tag in fetched.json()["tags"]] == [tag_a, tag_b]


@pytest.mark.asyncio
async def test_suggested_end_date_includes_sub_second_last_row(
    async_client, test_user_id, get_async_session
):
    from core.models import Article

    unique = uuid4().hex[:8]
    late_evening = datetime(2024, 3, 15, 23, 59, 59, 500000)
    article = Article(
        title=f"Boundary article {unique}",
        content=f"Boundary content {unique}",
        user_id=test_user_id,
        is_published=True,
        created_at=late_evening,
        updated_at=late_evening,
    )
    get_async_session.add(article)
    await get_async_session.commit()
    article_id = article.id

    included = await async_client.get(
        f"{BASE_URL}suggested/?user_id={test_user_id}&end_date=2024-03-15&limit=100"
    )
    assert included.status_code == 200, included.text
    assert article_id in {item["id"] for item in included.json()["items"]}

    excluded = await async_client.get(
        f"{BASE_URL}suggested/?user_id={test_user_id}&end_date=2024-03-14&limit=100"
    )
    assert excluded.status_code == 200, excluded.text
    assert article_id not in {item["id"] for item in excluded.json()["items"]}


@pytest.mark.asyncio
async def test_suggested_end_date_out_of_range_returns_422(async_client):
    """9999-12-31 cannot be incremented by one day, so it is rejected."""
    rejected = await async_client.get(f"{BASE_URL}suggested/?end_date=9999-12-31")
    assert rejected.status_code == 422, rejected.text
    detail = rejected.json()["detail"]
    assert isinstance(detail, str)
    assert "end_date" in detail
    assert "9999-12-30" in detail

    accepted = await async_client.get(f"{BASE_URL}suggested/?end_date=9999-12-30")
    assert accepted.status_code == 200, accepted.text


@pytest.mark.asyncio
async def test_patch_article_tags_refreshes_updated_at(
    async_client, test_user_id, article_data, auth_token, get_async_session
):
    """Changing tags (even tags-only) refreshes updated_at; same tags do not."""
    import xml.etree.ElementTree as ET

    from sqlalchemy import update

    from core.config import settings
    from core.models import Article

    headers = {"Authorization": f"Bearer {auth_token}"}
    suffix = uuid4().hex[:8]
    tag_a = f"a-updated-{suffix}"
    tag_b = f"b-updated-{suffix}"
    tag_c = f"c-updated-{suffix}"

    created = await async_client.post(
        BASE_URL,
        json={
            **article_data,
            "user_id": test_user_id,
            "is_published": True,
            "tags": [tag_a, tag_b],
        },
        headers=headers,
    )
    assert created.status_code == 201, created.text
    article_id = created.json()["id"]
    old_timestamp = datetime(2020, 1, 2, 3, 4, 5)

    async with get_async_session as session:
        await session.execute(
            update(Article)
            .where(Article.id == article_id)
            .values(updated_at=old_timestamp)
        )
        await session.commit()

    same = await async_client.patch(
        f"{BASE_URL}{article_id}",
        json={"tags": [tag_a, tag_b]},
        headers=headers,
    )
    assert same.status_code == 200, same.text
    assert datetime.fromisoformat(same.json()["updated_at"]) == old_timestamp

    reordered = await async_client.patch(
        f"{BASE_URL}{article_id}",
        json={"tags": [tag_b, tag_a]},
        headers=headers,
    )
    assert reordered.status_code == 200, reordered.text
    reordered_at = datetime.fromisoformat(reordered.json()["updated_at"])
    assert reordered_at > old_timestamp
    assert [tag["name"] for tag in reordered.json()["tags"]] == [tag_b, tag_a]

    expected_lastmod = reordered_at.replace(microsecond=0).isoformat() + "Z"
    sitemap = await async_client.get("/sitemap.xml")
    assert sitemap.status_code == 200, sitemap.text
    namespace = "{http://www.sitemaps.org/schemas/sitemap/0.9}"
    root = ET.fromstring(sitemap.content)
    article_loc = f"{settings.site_url}/articles/{article_id}"
    matching_urls = [
        url
        for url in root.findall(f"{namespace}url")
        if url.findtext(f"{namespace}loc") == article_loc
    ]
    assert len(matching_urls) == 1
    assert matching_urls[0].findtext(f"{namespace}lastmod") == expected_lastmod

    async with get_async_session as session:
        await session.execute(
            update(Article)
            .where(Article.id == article_id)
            .values(updated_at=old_timestamp)
        )
        await session.commit()
    added = await async_client.patch(
        f"{BASE_URL}{article_id}",
        json={"tags": [tag_b, tag_a, tag_c]},
        headers=headers,
    )
    assert added.status_code == 200, added.text
    assert datetime.fromisoformat(added.json()["updated_at"]) > old_timestamp
    assert [tag["name"] for tag in added.json()["tags"]] == [tag_b, tag_a, tag_c]


@pytest.mark.asyncio
async def test_pagination_offset_upper_bound(async_client, test_user_id):
    endpoints = [
        f"{BASE_URL}user/{test_user_id}",
        f"{BASE_URL}suggested/",
    ]
    for endpoint in endpoints:
        too_large = await async_client.get(f"{endpoint}?offset=1000001")
        assert too_large.status_code == 422, (
            f"{endpoint} returned {too_large.status_code}: {too_large.text}"
        )

        at_bound = await async_client.get(f"{endpoint}?offset=1000000")
        assert at_bound.status_code == 200, at_bound.text


@pytest.mark.asyncio
@pytest.mark.parametrize("field", ["title", "content"])
async def test_whitespace_only_title_and_content_rejected(
    async_client, test_user_id, article_data, auth_token, field
):
    headers = {"Authorization": f"Bearer {auth_token}"}

    for blank in ("   ", "\t\n "):
        create = await async_client.post(
            BASE_URL,
            json={**article_data, "user_id": test_user_id, field: blank},
            headers=headers,
        )
        assert create.status_code == 422, f"{field}={blank!r}: {create.text}"

    article_id = await TestArticleAPI._create_article(
        async_client, test_user_id, article_data, auth_token
    )
    for blank in ("   ", "\t\n "):
        patch = await async_client.patch(
            f"{BASE_URL}{article_id}",
            json={field: blank},
            headers=headers,
        )
        assert patch.status_code == 422, f"{field}={blank!r}: {patch.text}"


@pytest.mark.asyncio
async def test_existing_tag_row_reused_on_create(
    async_client, test_user_id, article_data, auth_token, get_async_session
):
    from sqlalchemy import func, select

    from core.models import Tag

    tag_name = f"reuse-{uuid4().hex[:8]}"
    first_id = await TestArticleAPI._create_article(
        async_client,
        test_user_id,
        {**article_data, "tags": [tag_name]},
        auth_token,
    )
    second_id = await TestArticleAPI._create_article(
        async_client,
        test_user_id,
        {**article_data, "title": f"Reuse second {uuid4().hex[:8]}", "tags": [tag_name]},
        auth_token,
    )

    tag_count = (
        await get_async_session.execute(
            select(func.count()).select_from(Tag).where(Tag.name == tag_name)
        )
    ).scalar_one()
    assert tag_count == 1

    tag_id = (
        await get_async_session.execute(select(Tag.id).where(Tag.name == tag_name))
    ).scalar_one()
    for article_id in (first_id, second_id):
        fetched = await async_client.get(f"{BASE_URL}{article_id}")
        assert fetched.status_code == 200, fetched.text
        assert [tag["id"] for tag in fetched.json()["tags"]] == [tag_id]


@pytest.mark.asyncio
async def test_create_article_for_foreign_user_returns_403(
    async_client, test_user_id, article_data, auth_token
):
    """Creating an article on behalf of another user is forbidden."""
    _, _, other_token = await _create_user_with_token(async_client, prefix="other")
    other_headers = {"Authorization": f"Bearer {other_token}"}

    response = await async_client.post(
        BASE_URL,
        json={**article_data, "user_id": test_user_id},
        headers=other_headers,
    )
    assert response.status_code == 403, response.text
    assert response.json()["detail"] == "No access."

    # Nothing was persisted for the target user.
    owner_list = await async_client.get(
        f"{BASE_URL}user/{test_user_id}",
        headers={"Authorization": f"Bearer {auth_token}"},
    )
    assert owner_list.status_code == 200, owner_list.text
    assert owner_list.json()["total"] == 0


@pytest.mark.asyncio
async def test_update_and_delete_foreign_article_returns_403(
    async_client, test_user_id, article_data, auth_token
):
    """Only the author may PATCH or DELETE an article."""
    article_id = await TestArticleAPI._create_article(
        async_client, test_user_id, article_data, auth_token
    )
    _, _, other_token = await _create_user_with_token(async_client, prefix="other")
    other_headers = {"Authorization": f"Bearer {other_token}"}

    patch_response = await async_client.patch(
        f"{BASE_URL}{article_id}",
        json={"title": "Hijacked title"},
        headers=other_headers,
    )
    assert patch_response.status_code == 403, patch_response.text
    assert patch_response.json()["detail"] == "No access."

    delete_response = await async_client.delete(
        f"{BASE_URL}{article_id}",
        headers=other_headers,
    )
    assert delete_response.status_code == 403, delete_response.text
    assert delete_response.json()["detail"] == "No access."

    # The article survived both rejected requests unchanged.
    get_response = await async_client.get(f"{BASE_URL}{article_id}", headers=other_headers)
    assert get_response.status_code == 200, get_response.text
    assert get_response.json()["title"] == article_data["title"]
    assert get_response.json()["user_id"] == test_user_id


@pytest.mark.asyncio
async def test_article_inputs_reject_xml_invalid_control_characters(
    async_client, test_user_id, article_data, auth_token
):
    """Control characters forbidden by XML 1.0 are rejected with 422."""
    from core.schemas.validation import validate_xml_text

    headers = {"Authorization": f"Bearer {auth_token}"}
    invalid_chars = ("\x01", "\x07", "\x0b", "\x0c", "\x1f", "\ufffe", "\uffff")

    for invalid in invalid_chars:
        for field in ("title", "content"):
            response = await async_client.post(
                BASE_URL,
                json={
                    **article_data,
                    "user_id": test_user_id,
                    field: f"Valid prefix {invalid} suffix",
                },
                headers=headers,
            )
            assert response.status_code == 422, (
                field,
                repr(invalid),
                response.text,
            )

        tag_response = await async_client.post(
            BASE_URL,
            json={
                **article_data,
                "user_id": test_user_id,
                "tags": [f"bad{invalid}tag"],
            },
            headers=headers,
        )
        assert tag_response.status_code == 422, (repr(invalid), tag_response.text)

    article_id = await TestArticleAPI._create_article(
        async_client, test_user_id, article_data, auth_token
    )
    for invalid in invalid_chars:
        for field in ("title", "content"):
            patch_response = await async_client.patch(
                f"{BASE_URL}{article_id}",
                json={field: f"Updated {invalid} value"},
                headers=headers,
            )
            assert patch_response.status_code == 422, (
                field,
                repr(invalid),
                patch_response.text,
            )
        tag_patch = await async_client.patch(
            f"{BASE_URL}{article_id}",
            json={"tags": [f"bad{invalid}tag"]},
            headers=headers,
        )
        assert tag_patch.status_code == 422, (repr(invalid), tag_patch.text)

    # Surrogates are rejected by the shared helper as well.
    for surrogate in ("\ud800", "\udfff"):
        with pytest.raises(ValueError):
            validate_xml_text(f"text{surrogate}", "Test")


@pytest.mark.asyncio
async def test_article_inputs_accept_xml_valid_whitespace_and_unicode(
    async_client, test_user_id, article_data, auth_token
):
    """Tab/newline/carriage return and Unicode/emoji remain valid."""
    headers = {"Authorization": f"Bearer {auth_token}"}
    suffix = uuid4().hex[:8]
    title = f"Tab\tNewline\nCarriage\rEmoji 🚀 {suffix}"
    content = f"Body\twith\nwhitespace\rand 🎉 emoji {suffix}."
    tags = [f"emoji-🚀-{suffix}", f"line\tbreak-{suffix}"]

    created = await async_client.post(
        BASE_URL,
        json={
            **article_data,
            "user_id": test_user_id,
            "title": title,
            "content": content,
            "tags": tags,
        },
        headers=headers,
    )
    assert created.status_code == 201, created.text
    created_data = created.json()
    assert created_data["title"] == title
    assert created_data["content"] == content
    assert [tag["name"] for tag in created_data["tags"]] == [
        tag.lower() for tag in tags
    ]

    updated_title = f"Updated\tTitle\nWith\rUnicode 🚀 {suffix}"
    patched = await async_client.patch(
        f"{BASE_URL}{created_data['id']}",
        json={"title": updated_title, "tags": tags},
        headers=headers,
    )
    assert patched.status_code == 200, patched.text
    assert patched.json()["title"] == updated_title
    assert [tag["name"] for tag in patched.json()["tags"]] == [
        tag.lower() for tag in tags
    ]


@pytest.mark.asyncio
async def test_article_inputs_reject_nul_bytes(
    async_client, test_user_id, article_data, auth_token
):
    """NUL bytes in title, content, or tag names are rejected with 422."""
    headers = {"Authorization": f"Bearer {auth_token}"}
    for field in ("title", "content"):
        response = await async_client.post(
            BASE_URL,
            json={
                **article_data,
                "user_id": test_user_id,
                field: f"bad\x00{field}",
            },
            headers=headers,
        )
        assert response.status_code == 422, (field, response.text)

    tag_response = await async_client.post(
        BASE_URL,
        json={
            **article_data,
            "user_id": test_user_id,
            "tags": ["bad\x00tag"],
        },
        headers=headers,
    )
    assert tag_response.status_code == 422, tag_response.text

    article_id = await TestArticleAPI._create_article(
        async_client, test_user_id, article_data, auth_token
    )
    for field in ("title", "content"):
        patch_response = await async_client.patch(
            f"{BASE_URL}{article_id}",
            json={field: f"bad\x00{field}"},
            headers=headers,
        )
        assert patch_response.status_code == 422, (field, patch_response.text)

    tag_patch = await async_client.patch(
        f"{BASE_URL}{article_id}",
        json={"tags": ["bad\x00tag"]},
        headers=headers,
    )
    assert tag_patch.status_code == 422, tag_patch.text
