from datetime import datetime

from pydantic import BaseModel, ConfigDict, Field, field_validator

from app.schemas.wardrobe import WardrobeItemOut


class SuggestionRequest(BaseModel):
    occasion: str = Field(default="casual", max_length=60)
    # Restrict the pool to these wardrobe items (None = whole wardrobe).
    item_ids: list[int] | None = Field(default=None, max_length=200)
    # Only return outfits that include this item ("build around my blazer").
    anchor_item_id: int | None = None
    # Different seeds break score ties differently, so "shuffle" gives variety.
    seed: int | None = None


class SuggestedOutfit(BaseModel):
    name: str
    item_ids: list[int]
    color_harmony: str
    harmony_score: float
    match_score: float
    rationale: str


class SuggestionResponse(BaseModel):
    suggestions: list[SuggestedOutfit]
    hints: list[str] = []


class OutfitCreate(BaseModel):
    name: str = Field(default="Untitled outfit", min_length=1, max_length=120)
    occasion: str = Field(default="", max_length=100)
    item_ids: list[int] = Field(min_length=1, max_length=10)
    color_harmony: str = Field(default="", max_length=50)
    rationale: str = Field(default="", max_length=2000)
    library_id: int | None = None

    @field_validator("item_ids")
    @classmethod
    def unique_ids(cls, v: list[int]) -> list[int]:
        if len(set(v)) != len(v):
            raise ValueError("item_ids must not contain duplicates")
        return v


class OutfitOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    name: str
    occasion: str
    color_harmony: str
    rationale: str
    library_id: int | None
    created_at: datetime
    items: list[WardrobeItemOut]


class OutfitUpdate(BaseModel):
    name: str | None = Field(default=None, min_length=1, max_length=120)
    # Distinguish "leave library alone" (field omitted) from "remove from
    # library" (explicit null) via model_fields_set in the route.
    library_id: int | None = None
