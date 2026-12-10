from fastapi import APIRouter, Depends, HTTPException, Response, status
from sqlalchemy import func
from sqlalchemy.orm import Session

from app.api.deps import get_current_user, get_writable_user
from app.db.session import get_db
from app.models.library import Library
from app.models.outfit import Outfit
from app.models.user import User
from app.schemas.library import LibraryCreate, LibraryOut

router = APIRouter(prefix="/libraries", tags=["libraries"])

MAX_LIBRARIES_PER_USER = 100


def _out(library: Library, count: int) -> LibraryOut:
    out = LibraryOut.model_validate(library)
    out.outfit_count = count
    return out


@router.post("/", response_model=LibraryOut, status_code=status.HTTP_201_CREATED)
def create_library(payload: LibraryCreate, db: Session = Depends(get_db), current_user: User = Depends(get_writable_user)):
    existing = db.query(Library).filter(Library.user_id == current_user.id).all()
    if len(existing) >= MAX_LIBRARIES_PER_USER:
        raise HTTPException(status.HTTP_409_CONFLICT, f"You can have at most {MAX_LIBRARIES_PER_USER} libraries")
    if any(lib.name.lower() == payload.name.lower() for lib in existing):
        raise HTTPException(status.HTTP_409_CONFLICT, "You already have a library with that name")
    library = Library(user_id=current_user.id, name=payload.name, description=payload.description)
    db.add(library)
    db.commit()
    db.refresh(library)
    return _out(library, 0)


@router.get("/", response_model=list[LibraryOut])
def list_libraries(db: Session = Depends(get_db), current_user: User = Depends(get_current_user)):
    libraries = db.query(Library).filter(Library.user_id == current_user.id).order_by(Library.created_at.desc(), Library.id.desc()).all()
    counts = dict(
        db.query(Outfit.library_id, func.count(Outfit.id))
        .filter(Outfit.user_id == current_user.id, Outfit.library_id.isnot(None))
        .group_by(Outfit.library_id)
        .all()
    )
    return [_out(lib, counts.get(lib.id, 0)) for lib in libraries]


@router.delete("/{library_id}", status_code=status.HTTP_204_NO_CONTENT)
def delete_library(library_id: int, db: Session = Depends(get_db), current_user: User = Depends(get_writable_user)):
    library = db.query(Library).filter(Library.id == library_id, Library.user_id == current_user.id).first()
    if not library:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Library not found")
    # Outfits survive their library — they just become unfiled.
    db.query(Outfit).filter(Outfit.library_id == library.id).update({"library_id": None})
    db.delete(library)
    db.commit()
    return Response(status_code=status.HTTP_204_NO_CONTENT)
