"""Cross-cutting HTTP contract checks (routing, path parameters, redirects).

Endpoint-specific behaviour lives in the per-resource test modules; the cases
here cover conventions shared by several routers.
"""

import pytest

USERS_URL = "/api/v1/users"
ARTICLES_URL = "/api/v1/articles"
COMMENTS_URL = "/api/v1/comments"
LIKE_ARTICLES_URL = "/api/v1/like_articles"
LIKE_COMMENTS_URL = "/api/v1/like_comments"


@pytest.mark.asyncio
@pytest.mark.parametrize(
    "url",
    [
        f"{USERS_URL}/abc",
        f"{ARTICLES_URL}/user/abc",
    ],
)
async def test_typed_path_params_return_422(async_client, url):
    """Routes declared with a plain `int` annotation reject bad input with 422."""
    response = await async_client.get(url)
    assert response.status_code == 422, response.text


@pytest.mark.asyncio
@pytest.mark.parametrize(
    "url",
    [
        f"{COMMENTS_URL}/abc",
        f"{COMMENTS_URL}/article/abc",
        f"{COMMENTS_URL}/user/abc",
        f"{ARTICLES_URL}/abc",
        f"{LIKE_ARTICLES_URL}/abc/1",
        f"{LIKE_COMMENTS_URL}/abc/1",
    ],
)
async def test_int_converter_routes_return_404(async_client, url):
    """Routes declared with `:int` never match a non-integer segment."""
    response = await async_client.get(url)
    assert response.status_code == 404, response.text


@pytest.mark.asyncio
@pytest.mark.parametrize(
    "url",
    [
        f"{ARTICLES_URL}/suggested/?q=bad%00query",
        f"{ARTICLES_URL}/suggested/?tags=bad%00tag",
        "/feed.xml?tag=bad%00tag",
        f"{USERS_URL}/?q=bad%00writer",
    ],
)
async def test_query_filters_reject_percent_encoded_nul_bytes(async_client, url):
    """NUL bytes in query filters return 422 instead of a database error."""
    response = await async_client.get(url)
    assert response.status_code == 422, (url, response.text)
