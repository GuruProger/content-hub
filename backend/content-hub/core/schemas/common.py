from pydantic import BaseModel


class AuthorBriefSchema(BaseModel):
    id: int
    username: str

    class Config:
        from_attributes = True
