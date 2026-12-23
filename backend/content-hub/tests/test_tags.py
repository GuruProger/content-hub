from uuid import uuid4

import pytest

ARTICLES_URL = "/api/v1/articles/"
TAGS_URL = "/api/v1/tags/"


async def _create_user(async_client) -> tuple[int, str]:
    suffix = uuid4().hex[:10]
    response = await async_client.post(
        "/jwt/register/",
        json={
            "username": f"tags_{suffix}",
            "email": f"tags_{suffix}@example.com",
            "password": "TagsPass123!",
        },
    )
    assert response.status_code == 201, response.text
    token = response.json()["access_token"]
    from api.auth.auth_utils import decode_jwt

    return int(decode_jwt(token)["sub"]), token


def _headers(token: str) -> dict[str, str]:
    return {"Authorization": f"Bearer {token}"}


async def _create_article(
    async_client,
    user_id: int,
    token: str,
    *,
    title: str,
    content: str = "Tags test content.",
    tags: list[str] | None = None,
    is_published: bool = True,
) -> dict:
    response = await async_client.post(
        ARTICLES_URL,
        headers=_headers(token),
        json={
            "title": title,
            "content": content,
            "user_id": user_id,
            "is_published": is_published,
            "tags": tags or [],
        },
    )
    assert response.status_code == 201, response.text
    return response.json()


@pytest.mark.asyncio
async def test_tags_directory_lists_published_tags_with_counts_and_order(async_client):
    user_id, token = await _create_user(async_client)
    suffix = uuid4().hex[:10]
    most_tag = f"zzdisco-most-{suffix}"
    mid_tag = f"zzdisco-mid-{suffix}"
    low_tag = f"zzdisco-low-{suffix}"
    draft_only_tag = f"zzdisco-draft-{suffix}"

    await _create_article(
        async_client, user_id, token, title=f"One {suffix}", tags=[most_tag]
    )
    await _create_article(
        async_client, user_id, token, title=f"Two {suffix}", tags=[most_tag]
    )
    await _create_article(
        async_client,
        user_id,
        token,
        title=f"Three {suffix}",
        tags=[most_tag, mid_tag],
    )
    await _create_article(
        async_client, user_id, token, title=f"Four {suffix}", tags=[low_tag]
    )
    await _create_article(
        async_client,
        user_id,
        token,
        title=f"Five {suffix}",
        tags=[mid_tag],
    )
    await _create_article(
        async_client,
        user_id,
        token,
        title=f"Draft {suffix}",
        tags=[draft_only_tag, low_tag],
        is_published=False,
    )

    response = await async_client.get(TAGS_URL, params={"limit": 100})
    assert response.status_code == 200, response.text
    data = response.json()
    assert data["limit"] == 100
    assert data["offset"] == 0
    assert data["total"] >= 3
    by_name = {item["name"]: item for item in data["items"]}
    assert by_name[most_tag]["article_count"] == 3
    assert by_name[mid_tag]["article_count"] == 2
    assert by_name[low_tag]["article_count"] == 1
    assert draft_only_tag not in by_name
    assert all("id" in item and "name" in item for item in data["items"])

    # Global ordering: count desc, then name asc.
    ordered = [
        (-item["article_count"], item["name"]) for item in data["items"]
    ]
    assert ordered == sorted(ordered)
    names = [item["name"] for item in data["items"]]
    assert names.index(most_tag) < names.index(mid_tag) < names.index(low_tag)


@pytest.mark.asyncio
async def test_tags_directory_pagination(async_client):
    first = await async_client.get(TAGS_URL, params={"limit": 2, "offset": 0})
    assert first.status_code == 200
    first_data = first.json()
    assert len(first_data["items"]) <= 2
    assert first_data["limit"] == 2
    assert first_data["offset"] == 0

    second = await async_client.get(TAGS_URL, params={"limit": 2, "offset": 2})
    assert second.status_code == 200
    second_data = second.json()
    assert second_data["limit"] == 2
    assert second_data["offset"] == 2
    assert first_data["total"] == second_data["total"]
    if first_data["total"] > 2:
        assert [i["id"] for i in first_data["items"]] != [
            i["id"] for i in second_data["items"]
        ]

    bad_limit = await async_client.get(TAGS_URL, params={"limit": 0})
    assert bad_limit.status_code == 422
    bad_offset = await async_client.get(TAGS_URL, params={"offset": -1})
    assert bad_offset.status_code == 422
