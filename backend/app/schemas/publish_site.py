"""Response schemas for explicit GitHub Pages publication."""

from datetime import datetime

from pydantic import BaseModel, ConfigDict


class PublishToSiteRead(BaseModel):
    model_config = ConfigDict(extra="forbid")

    published_at: datetime
    uploaded_files: int
    site_url: str
