import asyncio
from typing import cast

import pytest
from sqlalchemy.ext.asyncio import AsyncSession

from scripts import create_admin as create_admin_module
from scripts.create_admin import InvalidAdminDataError, create_admin_user


def test_create_admin_validation_error_omits_password():
    secret = "s3cr3t"
    with pytest.raises(InvalidAdminDataError) as exc_info:
        asyncio.run(
            create_admin_user(
                cast(AsyncSession, object()),
                "admin",
                "admin@example.com",
                secret,
            )
        )

    message = str(exc_info.value)
    assert "password" in message
    assert secret not in message
    assert "input_value" not in message


@pytest.mark.asyncio
async def test_admin_cli_error_output_omits_invalid_password(monkeypatch, capsys):
    secret = "s3cr3t"
    monkeypatch.setenv("ADMIN_PASSWORD", secret)

    exit_code = await create_admin_module.main(
        ["--username", "admin_cli", "--email", "admin_cli@example.com"]
    )

    assert exit_code == 1
    captured = capsys.readouterr()
    assert "password" in captured.err
    assert secret not in captured.err
    assert "input_value" not in captured.err
