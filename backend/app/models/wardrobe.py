from datetime import datetime

from sqlalchemy import DateTime, ForeignKey, JSON, LargeBinary, String
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.db.session import Base


class WardrobeItem(Base):
    __tablename__ = "wardrobe_items"

    id: Mapped[int] = mapped_column(primary_key=True)
    user_id: Mapped[int] = mapped_column(ForeignKey("users.id"), index=True, nullable=False)

    # Image bytes live in the database (processed JPEGs: full size + thumbnail)
    # so the app has no dependency on a persistent disk, and deleting a row or
    # account deletes the photo with it. deferred=True keeps list queries from
    # dragging every photo into memory.
    image_data: Mapped[bytes] = mapped_column(LargeBinary, deferred=True, nullable=False)
    thumb_data: Mapped[bytes] = mapped_column(LargeBinary, deferred=True, nullable=False)

    category: Mapped[str] = mapped_column(String(50), default="unknown")
    primary_color: Mapped[str] = mapped_column(String(20), default="")
    secondary_colors: Mapped[list] = mapped_column(JSON, default=list)
    pattern: Mapped[str] = mapped_column(String(50), default="solid")
    description: Mapped[str] = mapped_column(String(1000), default="")
    classified: Mapped[bool] = mapped_column(default=False)
    upload_source: Mapped[str] = mapped_column(String(10), default="jpg")
    created_at: Mapped[datetime] = mapped_column(DateTime, default=datetime.utcnow, index=True)

    owner: Mapped["User"] = relationship(back_populates="wardrobe_items")
    outfit_links: Mapped[list["OutfitItem"]] = relationship(back_populates="wardrobe_item", cascade="all, delete-orphan")
