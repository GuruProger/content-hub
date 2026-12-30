from datetime import datetime

from pydantic import BaseModel, ConfigDict


class FollowOutSchema(BaseModel):
    """Follow relationship returned after follow/unfollow operations."""

    model_config = ConfigDict(from_attributes=True)

    follower_id: int
    following_id: int
    created_at: datetime
