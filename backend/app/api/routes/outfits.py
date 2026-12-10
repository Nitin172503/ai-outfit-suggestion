from fastapi import APIRouter, Depends, HTTPException, Response, status
from sqlalchemy.orm import Session, joinedload, selectinload

from app.api.deps import get_current_user, get_writable_user
from app.db.session import get_db
from app.models.library import Library
from app.models.outfit import Outfit, OutfitItem
from app.models.user import User
from app.models.wardrobe import WardrobeItem
from app.schemas.outfit import OutfitCreate, OutfitOut, OutfitUpdate, SuggestionRequest, SuggestionResponse
from app.schemas.wardrobe import WardrobeItemOut
from app.services import suggestion_engine

router = APIRouter(prefix="/outfits", tags=["outfits"])

# Display order inside an outfit: head-to-toe, not insertion order.
_CATEGORY_ORDER = {"top": 0, "dress": 0, "bottom": 1, "outerwear": 2, "shoes": 3, "bag": 4, "accessory": 5}


def _outfit_out(outfit: Outfit) -> OutfitOut:
    items = sorted((link.wardrobe_item for link in outfit.item_links), key=lambda i: (_CATEGORY_ORDER.get(i.category, 9), i.id))
    return OutfitOut(
        id=outfit.id,
        name=outfit.name,
        occasion=outfit.occasion,
        color_harmony=outfit.color_harmony,
        rationale=outfit.rationale,
        library_id=outfit.library_id,
        created_at=outfit.created_at,
        items=[WardrobeItemOut.model_validate(i) for i in items],
    )


def _eager(query):
    return query.options(selectinload(Outfit.item_links).joinedload(OutfitItem.wardrobe_item))


def _owned_library(db: Session, library_id: int, user: User) -> Library:
    library = db.query(Library).filter(Library.id == library_id, Library.user_id == user.id).first()
    if not library:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Library not found")
    return library


@router.post("/suggest", response_model=SuggestionResponse)
def suggest(payload: SuggestionRequest, db: Session = Depends(get_db), current_user: User = Depends(get_current_user)):
    query = db.query(WardrobeItem).filter(WardrobeItem.user_id == current_user.id)
    if payload.item_ids:
        query = query.filter(WardrobeItem.id.in_(payload.item_ids))
    items = query.all()
    if len(items) < 2:
        raise HTTPException(status.HTTP_400_BAD_REQUEST, "Add at least 2 wardrobe items before requesting suggestions")

    suggestions, hints = suggestion_engine.generate_suggestions(
        [
            {
                "id": i.id,
                "category": i.category,
                "primary_color": i.primary_color,
                "pattern": i.pattern,
                "description": i.description,
            }
            for i in items
        ],
        occasion=payload.occasion,
        anchor_item_id=payload.anchor_item_id,
        seed=payload.seed,
    )
    return SuggestionResponse(suggestions=suggestions, hints=hints)


@router.post("/", response_model=OutfitOut, status_code=status.HTTP_201_CREATED)
def create_outfit(payload: OutfitCreate, db: Session = Depends(get_db), current_user: User = Depends(get_writable_user)):
    items = (
        db.query(WardrobeItem)
        .filter(WardrobeItem.id.in_(payload.item_ids), WardrobeItem.user_id == current_user.id)
        .all()
    )
    if len(items) != len(payload.item_ids):
        raise HTTPException(status.HTTP_400_BAD_REQUEST, "One or more wardrobe items are invalid")
    if payload.library_id is not None:
        _owned_library(db, payload.library_id, current_user)

    outfit = Outfit(
        user_id=current_user.id,
        name=payload.name.strip() or "Untitled outfit",
        occasion=payload.occasion.strip(),
        color_harmony=payload.color_harmony,
        rationale=payload.rationale,
        library_id=payload.library_id,
    )
    db.add(outfit)
    db.flush()
    for item in items:
        db.add(OutfitItem(outfit_id=outfit.id, wardrobe_item_id=item.id))
    db.commit()
    outfit = _eager(db.query(Outfit)).filter(Outfit.id == outfit.id).one()
    return _outfit_out(outfit)


@router.get("/", response_model=list[OutfitOut])
def list_outfits(
    library_id: int | None = None,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    query = _eager(db.query(Outfit)).filter(Outfit.user_id == current_user.id)
    if library_id is not None:
        query = query.filter(Outfit.library_id == library_id)
    outfits = query.order_by(Outfit.created_at.desc(), Outfit.id.desc()).all()
    return [_outfit_out(o) for o in outfits]


@router.patch("/{outfit_id}", response_model=OutfitOut)
def update_outfit(
    outfit_id: int,
    payload: OutfitUpdate,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_writable_user),
):
    outfit = _eager(db.query(Outfit)).filter(Outfit.id == outfit_id, Outfit.user_id == current_user.id).first()
    if not outfit:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Outfit not found")

    if "library_id" in payload.model_fields_set:
        if payload.library_id is not None:
            _owned_library(db, payload.library_id, current_user)
        outfit.library_id = payload.library_id  # explicit null = take it out of its library
    if payload.name is not None:
        outfit.name = payload.name.strip() or outfit.name

    db.commit()
    db.refresh(outfit)
    return _outfit_out(outfit)


@router.delete("/{outfit_id}", status_code=status.HTTP_204_NO_CONTENT)
def delete_outfit(outfit_id: int, db: Session = Depends(get_db), current_user: User = Depends(get_writable_user)):
    outfit = db.query(Outfit).filter(Outfit.id == outfit_id, Outfit.user_id == current_user.id).first()
    if not outfit:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Outfit not found")
    db.delete(outfit)
    db.commit()
    return Response(status_code=status.HTTP_204_NO_CONTENT)
