from pydantic import BaseModel, Field


class TagSummarySchema(BaseModel):
    """Tag with the number of published articles it is attached to."""

    id: int
    name: str
    article_count: int = Field(ge=0)
