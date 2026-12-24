import pytest

from core.config import ensure_test_database_isolated, settings


def test_equal_urls_raise():
    url = "postgresql+asyncpg://user:password@localhost:5432/content-hub"
    with pytest.raises(
        RuntimeError,
        match="Refusing to run tests against the application database",
    ) as exc_info:
        ensure_test_database_isolated(url, url)

    message = str(exc_info.value)
    assert "localhost:5432/content-hub" in message
    assert "TEST_POSTGRES_DB=content-hub-test" in message
    assert "password" not in message


def test_driver_scheme_variants_with_same_target_raise():
    app_url = "postgresql+asyncpg://user:password@localhost:5432/content-hub"
    test_url = "postgresql://other:secret@localhost:5432/content-hub"
    with pytest.raises(
        RuntimeError,
        match="Refusing to run tests against the application database",
    ):
        ensure_test_database_isolated(app_url, test_url)


@pytest.mark.parametrize(
    ("app_host", "test_host"),
    [
        ("localhost", "LOCALHOST"),
        ("localhost", "127.0.0.1"),
        ("127.0.0.1", "[::1]"),
        ("[::1]", "::1"),
        ("[::1]", "localhost"),
        ("[0:0:0:0:0:0:0:1]", "::1"),
        ("127.0.0.1", "127.0.0.42"),
        ("localhost", "0.0.0.0"),
        ("localhost", "::"),
    ],
)
def test_loopback_alias_variants_with_same_target_raise(
    app_host: str, test_host: str
):
    def _url(host: str) -> str:
        if ":" in host and not host.startswith("["):
            host = f"[{host}]"
        return f"postgresql+asyncpg://user:password@{host}:5432/content-hub"

    with pytest.raises(
        RuntimeError,
        match="Refusing to run tests against the application database",
    ):
        ensure_test_database_isolated(_url(app_host), _url(test_host))


@pytest.mark.parametrize(
    ("test_host", "test_port", "test_database"),
    [
        ("127.0.0.1", 5432, "content-hub-test"),
        ("localhost", 55432, "content-hub"),
        ("[::1]", 55432, "content-hub"),
    ],
)
def test_distinct_test_target_passes_across_loopback_aliases(
    test_host: str, test_port: int, test_database: str
):
    host = (
        f"[{test_host}]"
        if ":" in test_host and not test_host.startswith("[")
        else test_host
    )
    ensure_test_database_isolated(
        "postgresql+asyncpg://user:password@localhost:5432/content-hub",
        (
            f"postgresql+asyncpg://user:password@{host}:{test_port}/"
            f"{test_database}"
        ),
    )


def test_different_database_passes():
    ensure_test_database_isolated(
        "postgresql+asyncpg://user:password@localhost:5432/content-hub",
        "postgresql+asyncpg://user:password@localhost:5432/content-hub-test",
    )


def test_missing_test_url_raises():
    with pytest.raises(
        RuntimeError,
        match=r"TEST_POSTGRES_\* environment variables are required",
    ) as exc_info:
        ensure_test_database_isolated(
            "postgresql+asyncpg://user:password@localhost:5432/content-hub",
            None,
        )

    assert "TEST_POSTGRES_DB=content-hub-test" in str(exc_info.value)


def test_configured_test_database_is_isolated():
    db = settings.db
    if db.test_url_configured is None:
        pytest.skip("TEST_POSTGRES_* is not configured")

    ensure_test_database_isolated(str(db.url), str(db.test_url_configured))
