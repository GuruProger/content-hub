from uuid import uuid4

import pytest

from api.auth.auth_utils import decode_jwt

ARTICLES_URL = "/api/v1/articles/"
SUGGESTED_URL = f"{ARTICLES_URL}suggested/"


async def _create_user(async_client) -> tuple[int, str]:
    suffix = uuid4().hex[:10]
    response = await async_client.post(
        "/jwt/register/",
        json={
            "username": f"disco_{suffix}",
            "email": f"disco_{suffix}@example.com",
            "password": "DiscoveryPass123!",
        },
    )
    assert response.status_code == 201, response.text
    token = response.json()["access_token"]
    user_id = int(decode_jwt(token)["sub"])
    return user_id, token


def _headers(token: str) -> dict[str, str]:
    return {"Authorization": f"Bearer {token}"}


async def _create_article(
    async_client,
    user_id: int,
    token: str,
    *,
    title: str,
    content: str = "Discovery test content.",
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


async def _like_article(async_client, article_id: int, user_id: int, token: str) -> None:
    response = await async_client.post(
        "/api/v1/like_articles/",
        headers=_headers(token),
        json={"article_id": article_id, "user_id": user_id},
    )
    assert response.status_code == 201, response.text


@pytest.mark.asyncio
async def test_suggested_search_matches_title_and_content_case_insensitively(
    async_client,
):
    user_id, token = await _create_user(async_client)
    token_word = f"SearchNeedle{uuid4().hex[:12]}"
    title_article = await _create_article(
        async_client,
        user_id,
        token,
        title=f"MiXeD {token_word} in title",
        content="Plain body without the term.",
    )
    content_article = await _create_article(
        async_client,
        user_id,
        token,
        title="Another story",
        content=f"Hidden in body: {token_word.lower()} appears here.",
    )
    unrelated = await _create_article(
        async_client,
        user_id,
        token,
        title="Unrelated story",
        content="Nothing to find here.",
    )

    response = await async_client.get(
        SUGGESTED_URL, params={"q": token_word.lower()}
    )
    assert response.status_code == 200, response.text
    ids = [item["id"] for item in response.json()["items"]]
    assert set(ids) == {title_article["id"], content_article["id"]}
    assert unrelated["id"] not in ids
    assert response.json()["total"] == 2


@pytest.mark.asyncio
async def test_suggested_search_escapes_like_wildcards(async_client):
    user_id, token = await _create_user(async_client)
    suffix = uuid4().hex[:10]
    literal_percent = await _create_article(
        async_client,
        user_id,
        token,
        title=f"100% {suffix}",
    )
    wildcard_percent = await _create_article(
        async_client,
        user_id,
        token,
        title=f"100x {suffix}",
    )
    literal_underscore = await _create_article(
        async_client,
        user_id,
        token,
        title=f"under_score {suffix}",
    )
    wildcard_underscore = await _create_article(
        async_client,
        user_id,
        token,
        title=f"underXscore {suffix}",
    )
    literal_backslash = await _create_article(
        async_client,
        user_id,
        token,
        title=f"path\\name {suffix}",
    )
    wildcard_backslash = await _create_article(
        async_client,
        user_id,
        token,
        title=f"pathname {suffix}",
    )

    percent_response = await async_client.get(
        SUGGESTED_URL, params={"q": f"100% {suffix}"}
    )
    assert percent_response.status_code == 200
    assert [
        item["id"] for item in percent_response.json()["items"]
    ] == [literal_percent["id"]]
    assert wildcard_percent["id"] not in [
        item["id"] for item in percent_response.json()["items"]
    ]

    underscore_response = await async_client.get(
        SUGGESTED_URL, params={"q": f"under_score {suffix}"}
    )
    assert [
        item["id"] for item in underscore_response.json()["items"]
    ] == [literal_underscore["id"]]
    assert wildcard_underscore["id"] not in [
        item["id"] for item in underscore_response.json()["items"]
    ]

    backslash_response = await async_client.get(
        SUGGESTED_URL, params={"q": f"path\\name {suffix}"}
    )
    assert [
        item["id"] for item in backslash_response.json()["items"]
    ] == [literal_backslash["id"]]
    assert wildcard_backslash["id"] not in [
        item["id"] for item in backslash_response.json()["items"]
    ]


@pytest.mark.asyncio
async def test_suggested_search_blank_is_ignored_and_long_is_rejected(async_client):
    baseline = await async_client.get(SUGGESTED_URL, params={"limit": 1})
    assert baseline.status_code == 200
    blank = await async_client.get(SUGGESTED_URL, params={"q": "   ", "limit": 1})
    assert blank.status_code == 200
    assert blank.json()["total"] == baseline.json()["total"]

    too_long = await async_client.get(SUGGESTED_URL, params={"q": "a" * 201})
    assert too_long.status_code == 422


@pytest.mark.asyncio
async def test_suggested_search_excludes_drafts_and_combines_with_tags(async_client):
    user_id, token = await _create_user(async_client)
    suffix = uuid4().hex[:10]
    tag = f"searchtag-{suffix}"
    published = await _create_article(
        async_client,
        user_id,
        token,
        title=f"Published {suffix}",
        tags=[tag],
    )
    draft = await _create_article(
        async_client,
        user_id,
        token,
        title=f"Published {suffix} draft",
        tags=[tag],
        is_published=False,
    )
    other_tag_article = await _create_article(
        async_client,
        user_id,
        token,
        title=f"Published {suffix} other",
        tags=[f"othertag-{suffix}"],
    )

    response = await async_client.get(
        SUGGESTED_URL, params={"q": suffix, "tags": tag}
    )
    assert response.status_code == 200
    ids = [item["id"] for item in response.json()["items"]]
    assert ids == [published["id"]]
    assert draft["id"] not in ids
    assert other_tag_article["id"] not in ids

    draft_response = await async_client.get(
        SUGGESTED_URL, params={"q": suffix, "tags": tag, "limit": 100}
    )
    assert all(item["id"] != draft["id"] for item in draft_response.json()["items"])


@pytest.mark.asyncio
async def test_suggested_tag_filters_are_validated_and_deduplicated(async_client):
    user_id, token = await _create_user(async_client)
    suffix = uuid4().hex[:10]
    mixed_case_tag = f"MixedTag-{suffix}"
    stored_tag = mixed_case_tag.lower()
    article = await _create_article(
        async_client,
        user_id,
        token,
        title=f"Tag validation {suffix}",
        tags=[stored_tag],
    )

    # Stored tags are lowercase; matching is case-sensitive against stored values.
    case_mismatch = await async_client.get(
        SUGGESTED_URL, params={"tags": mixed_case_tag, "q": suffix}
    )
    assert case_mismatch.status_code == 200, case_mismatch.text
    assert case_mismatch.json()["total"] == 0, case_mismatch.text

    padded = await async_client.get(
        SUGGESTED_URL, params={"tags": [f"  {stored_tag}  ", stored_tag], "q": suffix}
    )
    assert padded.status_code == 200, padded.text
    assert [item["id"] for item in padded.json()["items"]] == [article["id"]]

    for bad_tags in (
        [""],
        ["   "],
        ["x" * 51],
        [f"tag-{i}-{suffix}" for i in range(21)],
    ):
        response = await async_client.get(SUGGESTED_URL, params={"tags": bad_tags})
        assert response.status_code == 422, (bad_tags, response.text)

    max_tags = await async_client.get(
        SUGGESTED_URL, params={"tags": [f"tag-{i}-{suffix}" for i in range(20)]}
    )
    assert max_tags.status_code == 200, max_tags.text
    assert max_tags.json()["total"] == 0


@pytest.mark.asyncio
async def test_suggested_sort_by_like_count_desc_and_asc(async_client):
    author_id, author_token = await _create_user(async_client)
    fan1_id, fan1_token = await _create_user(async_client)
    fan2_id, fan2_token = await _create_user(async_client)
    suffix = uuid4().hex[:10]
    tag = f"likesort-{suffix}"

    zero = await _create_article(
        async_client, author_id, author_token, title=f"Zero {suffix}", tags=[tag]
    )
    one = await _create_article(
        async_client, author_id, author_token, title=f"One {suffix}", tags=[tag]
    )
    two = await _create_article(
        async_client, author_id, author_token, title=f"Two {suffix}", tags=[tag]
    )
    await _like_article(async_client, one["id"], fan1_id, fan1_token)
    await _like_article(async_client, two["id"], fan1_id, fan1_token)
    await _like_article(async_client, two["id"], fan2_id, fan2_token)

    desc = await async_client.get(
        SUGGESTED_URL,
        params={"tags": tag, "sort_by": "like_count", "order": "desc"},
    )
    assert desc.status_code == 200, desc.text
    assert [item["id"] for item in desc.json()["items"]] == [
        two["id"],
        one["id"],
        zero["id"],
    ]
    assert [item["like_count"] for item in desc.json()["items"]] == [2, 1, 0]

    asc = await async_client.get(
        SUGGESTED_URL,
        params={"tags": tag, "sort_by": "like_count", "order": "asc"},
    )
    assert asc.status_code == 200
    assert [item["id"] for item in asc.json()["items"]] == [
        zero["id"],
        one["id"],
        two["id"],
    ]

    user_response = await async_client.get(
        f"{ARTICLES_URL}user/{author_id}",
        params={"sort_by": "like_count", "order": "desc"},
    )
    assert user_response.status_code == 200
    assert [item["id"] for item in user_response.json()["items"]] == [
        two["id"],
        one["id"],
        zero["id"],
    ]
