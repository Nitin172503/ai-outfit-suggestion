from datetime import datetime
from typing import Annotated, Literal

from pydantic import AfterValidator, BaseModel, ConfigDict, Field, computed_field

from app.services.color_engine import normalize_hex

Category = Literal["unknown", "top", "bottom", "dress", "outerwear", "shoes", "accessory", "bag"]
Pattern = Literal["solid", "striped", "plaid", "floral", "graphic", "textured", "other"]
HexColor = Annotated[str, AfterValidator(normalize_hex)]


class WardrobeItemOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    category: str
    primary_color: str
    secondary_colors: list[str]
    pattern: str
    description: str
    classified: bool
    upload_source: str
    created_at: datetime

    # Photos are served from an authenticated endpoint (see routes/wardrobe.py).
    @computed_field  # type: ignore[prop-decorator]
    @property
    def image_url(self) -> str:
        return f"/api/wardrobe/{self.id}/image"

    @computed_field  # type: ignore[prop-decorator]
    @property
    def thumb_url(self) -> str:
        return f"/api/wardrobe/{self.id}/image?size=thumb"


class WardrobeUploadResult(BaseModel):
    created: list[WardrobeItemOut]
    skipped: list[str]


class WardrobeItemUpdate(BaseModel):
    category: Category | None = None
    primary_color: HexColor | None = None
    secondary_colors: list[HexColor] | None = Field(default=None, max_length=5)
    pattern: Pattern | None = None
    description: str | None = Field(default=None, max_length=300)
