from typing import Annotated

from pydantic import EmailStr, Field, StringConstraints

USERNAME_MIN_LENGTH = 2
USERNAME_MAX_LENGTH = 50
PASSWORD_MIN_LENGTH = 8
PASSWORD_MAX_LENGTH = 30
EMAIL_MAX_LENGTH = 50
BIO_MAX_LENGTH = 1000

Username = Annotated[
    str,
    StringConstraints(
        min_length=USERNAME_MIN_LENGTH,
        max_length=USERNAME_MAX_LENGTH,
    ),
]
Password = Annotated[
    str,
    StringConstraints(
        min_length=PASSWORD_MIN_LENGTH,
        max_length=PASSWORD_MAX_LENGTH,
    ),
]
Email = Annotated[EmailStr, Field(max_length=EMAIL_MAX_LENGTH)]
