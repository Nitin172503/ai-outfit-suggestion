from fastapi import APIRouter, Depends, HTTPException, Query, Response, UploadFile, status
from sqlalchemy import func
from sqlalchemy.orm import Session, undefer

from app.api.deps import get_current_user, get_writable_user
from app.core.config import get_settings
from app.db.session import get_db
from app.models.outfit import Outfit, OutfitItem
from app.models.user import User
from app.models.wardrobe import WardrobeItem
from app.schemas.wardrobe import WardrobeItemOut, WardrobeItemUpdate, WardrobeUploadResult
from app.services import color_engine, uploads
from app.services.images import ProcessedImage

router = APIRouter(prefix="/wardrobe", tags=["wardrobe"])


def _get_owned(db: Session, item_id: int, user: User) -> WardrobeItem:
    item = db.query(WardrobeItem).filter(WardrobeItem.id == item_id, WardrobeItem.user_id == user.id).first()
    if not item:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Wardrobe item not found")
    return item


def _new_item(user: User, processed: ProcessedImage, source: str) -> WardrobeItem:
    item = WardrobeItem(
        user_id=user.id,
        image_data=processed.full,
        thumb_data=processed.thumb,
        upload_source=source,
    )
    colors = color_engine.extract_dominant_colors_from_bytes(processed.full, num_colors=3)
    item.primary_color = colors[0]
    item.secondary_colors = colors[1:]
    return item


@router.post("/upload", response_model=WardrobeUploadResult, status_code=status.HTTP_201_CREATED)
def upload(file: UploadFile, db: Session = Depends(get_db), current_user: User = Depends(get_writable_user)):
    settings = get_settings()
    existing = db.query(func.count(WardrobeItem.id)).filter(WardrobeItem.user_id == current_user.id).scalar() or 0
    room = settings.max_items_per_user - existing
    if room <= 0:
        raise HTTPException(status.HTTP_409_CONFLICT, f"Wardrobe is full ({settings.max_items_per_user} items)")

    raw = uploads.read_limited(file, settings.max_upload_mb * 1024 * 1024)
    skipped: list[str] = []
    if uploads.is_zip(raw):
        images, skipped = uploads.process_zip(raw)
        source = "zip"
        if len(images) > room:
            skipped += [f"(wardrobe limit reached: {len(images) - room} image(s) not added)"]
            images = images[:room]
        if not images:
            raise HTTPException(status.HTTP_400_BAD_REQUEST, "No usable images found in the zip")
    else:
        images = [uploads.process_single(raw, file.filename or "upload")]
        source = "jpg"

    created = [_new_item(current_user, p, source) for p in images]
    db.add_all(created)
    db.commit()
    for item in created:
        db.refresh(item)
    return WardrobeUploadResult(created=[WardrobeItemOut.model_validate(i) for i in created], skipped=skipped)


@router.get("/", response_model=list[WardrobeItemOut])
def list_items(db: Session = Depends(get_db), current_user: User = Depends(get_current_user)):
    items = (
        db.query(WardrobeItem)
        .filter(WardrobeItem.user_id == current_user.id)
        .order_by(WardrobeItem.created_at.desc(), WardrobeItem.id.desc())
        .all()
    )
    return [WardrobeItemOut.model_validate(i) for i in items]


@router.get("/{item_id}/image")
def get_image(
    item_id: int,
    size: str = Query("full", pattern="^(full|thumb)$"),
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    item = (
        db.query(WardrobeItem)
        .options(undefer(WardrobeItem.image_data), undefer(WardrobeItem.thumb_data))
        .filter(WardrobeItem.id == item_id, WardrobeItem.user_id == current_user.id)
        .first()
    )
    if not item:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Wardrobe item not found")
    data = item.thumb_data if size == "thumb" else item.image_data
    # Photos never change after upload, so the browser may cache them — but
    # only privately: these are one user's photos, not shareable by proxies.
    return Response(content=data, media_type="image/jpeg", headers={"Cache-Control": "private, max-age=86400"})


@router.patch("/{item_id}", response_model=WardrobeItemOut)
def update_item(
    item_id: int,
    payload: WardrobeItemUpdate,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_writable_user),
):
    item = _get_owned(db, item_id, current_user)
    updates = payload.model_dump(exclude_unset=True, exclude_none=True)
    for field, value in updates.items():
        setattr(item, field, value)
    if updates:
        item.classified = True  # a manual edit finalizes the classification
    db.commit()
    db.refresh(item)
    return WardrobeItemOut.model_validate(item)


@router.delete("/{item_id}", status_code=status.HTTP_204_NO_CONTENT)
def delete_item(item_id: int, db: Session = Depends(get_db), current_user: User = Depends(get_writable_user)):
    item = _get_owned(db, item_id, current_user)
    affected = [row[0] for row in db.query(OutfitItem.outfit_id).filter(OutfitItem.wardrobe_item_id == item.id).all()]
    db.delete(item)
    db.flush()
    # An outfit that just lost its last garment is meaningless — drop it too.
    # (Outfits that still have other pieces simply become smaller.)
    for outfit_id in affected:
        remaining = db.query(func.count(OutfitItem.wardrobe_item_id)).filter(OutfitItem.outfit_id == outfit_id).scalar()
        if not remaining:
            outfit = db.get(Outfit, outfit_id)
            if outfit:
                db.delete(outfit)
    db.commit()
    return Response(status_code=status.HTTP_204_NO_CONTENT)
