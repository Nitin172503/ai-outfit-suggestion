"""store wardrobe images in the database; normalize emails

Revision ID: b7e1c4a9d2f0
Revises: 3175bb3b9ec0
Create Date: 2026-10-03

Moves photos from local disk (lost on most hosts' redeploys, and served from
a public URL) into the database behind an authenticated endpoint. Photos
still on disk are backfilled; rows whose file is gone can't be recovered and
are removed along with any outfit left with no garments. Also lowercases
emails so "A@x.com" and "a@x.com" can no longer be two accounts. (If both
spellings already exist as separate accounts, the mixed-case one is left
untouched rather than guessed at — it will no longer match logins, which
are case-insensitive — so check for such pairs before upgrading a live DB.)
"""
import io
import os

import sqlalchemy as sa
from alembic import op

revision = "b7e1c4a9d2f0"
down_revision = "3175bb3b9ec0"
branch_labels = None
depends_on = None


def _backfill(conn) -> None:
    from PIL import Image, ImageOps

    rows = conn.execute(sa.text("SELECT id, image_path FROM wardrobe_items")).fetchall()
    for item_id, path in rows:
        if not path or not os.path.isfile(path):
            continue
        try:
            img = ImageOps.exif_transpose(Image.open(path)).convert("RGB")
        except Exception:  # unreadable file: leave NULL so the row is cleaned up below
            continue
        full, thumb = io.BytesIO(), io.BytesIO()
        big = img.copy()
        big.thumbnail((1600, 1600))
        big.save(full, "JPEG", quality=88)
        small = img.copy()
        small.thumbnail((480, 480))
        small.save(thumb, "JPEG", quality=80)
        conn.execute(
            sa.text("UPDATE wardrobe_items SET image_data = :f, thumb_data = :t WHERE id = :i"),
            {"f": full.getvalue(), "t": thumb.getvalue(), "i": item_id},
        )


def upgrade() -> None:
    op.add_column("wardrobe_items", sa.Column("image_data", sa.LargeBinary(), nullable=True))
    op.add_column("wardrobe_items", sa.Column("thumb_data", sa.LargeBinary(), nullable=True))
    conn = op.get_bind()
    _backfill(conn)

    conn.execute(sa.text("DELETE FROM outfit_items WHERE wardrobe_item_id IN (SELECT id FROM wardrobe_items WHERE image_data IS NULL)"))
    conn.execute(sa.text("DELETE FROM wardrobe_items WHERE image_data IS NULL"))
    conn.execute(sa.text("DELETE FROM outfits WHERE id NOT IN (SELECT DISTINCT outfit_id FROM outfit_items)"))

    op.alter_column("wardrobe_items", "image_data", nullable=False)
    op.alter_column("wardrobe_items", "thumb_data", nullable=False)
    op.drop_column("wardrobe_items", "image_path")
    op.create_index("ix_wardrobe_items_created_at", "wardrobe_items", ["created_at"])

    # Lowercase emails, but never collide with an existing lowercase twin.
    conn.execute(
        sa.text(
            "UPDATE users u SET email = lower(email) "
            "WHERE email <> lower(email) AND NOT EXISTS (SELECT 1 FROM users o WHERE o.email = lower(u.email))"
        )
    )


def downgrade() -> None:
    raise NotImplementedError("Image storage migration is one-way: photos now live only in the database.")
