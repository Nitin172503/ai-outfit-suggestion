import io
import zipfile

from PIL import Image

from tests.conftest import make_jpeg, make_zip


def upload(client, headers, name="shirt.jpg", data=None, ctype="image/jpeg"):
    return client.post("/api/wardrobe/upload", headers=headers, files={"file": (name, make_jpeg() if data is None else data, ctype)})


def test_upload_detects_color_and_serves_private_image(client, auth):
    r = upload(client, auth, data=make_jpeg((200, 20, 20)))
    assert r.status_code == 201
    item = r.json()["created"][0]
    assert item["category"] == "unknown" and item["classified"] is False
    assert item["primary_color"].startswith("#") and int(item["primary_color"][1:3], 16) > 150

    img = client.get(item["image_url"], headers=auth)
    assert img.status_code == 200 and img.headers["content-type"] == "image/jpeg"
    assert "private" in img.headers["cache-control"]
    thumb = client.get(item["thumb_url"], headers=auth)
    assert thumb.status_code == 200 and len(thumb.content) <= len(img.content)


def test_images_require_auth_and_ownership(client, register):
    owner, other = register("owner@example.com"), register("other@example.com")
    item = upload(client, owner).json()["created"][0]
    assert client.get(item["image_url"]).status_code == 401
    assert client.get(item["image_url"], headers=other).status_code == 404


def test_upload_rejects_non_image(client, auth):
    r = upload(client, auth, name="evil.jpg", data=b"this is not an image")
    assert r.status_code == 400


def test_upload_rejects_empty_and_oversize(client, auth, monkeypatch):
    assert upload(client, auth, data=b"").status_code in (400, 422)
    from app.core.config import get_settings

    monkeypatch.setattr(get_settings(), "max_upload_mb", 0)
    assert upload(client, auth).status_code == 413


def test_zip_upload_skips_junk_and_flattens_paths(client, auth):
    z = make_zip(
        {
            "closet/shirt.jpg": make_jpeg(),
            "../../escape.png": make_jpeg((9, 9, 9)),
            "notes.txt": b"hello",
            "__MACOSX/._shirt.jpg": b"junk",
            "broken.jpg": b"not really a jpeg",
        }
    )
    r = upload(client, auth, name="closet.zip", data=z, ctype="application/zip")
    assert r.status_code == 201
    body = r.json()
    assert len(body["created"]) == 2
    assert all(i["upload_source"] == "zip" for i in body["created"])
    assert set(body["skipped"]) == {"notes.txt", "__MACOSX/._shirt.jpg", "broken.jpg"}


def test_zip_detected_by_content_not_filename(client, auth):
    z = make_zip({"a.jpg": make_jpeg()})
    r = upload(client, auth, name="photos.dat", data=z, ctype="application/octet-stream")
    assert r.status_code == 201 and len(r.json()["created"]) == 1


def test_zip_with_no_usable_images_rejected(client, auth):
    z = make_zip({"readme.txt": b"nothing here"})
    assert upload(client, auth, name="x.zip", data=z, ctype="application/zip").status_code == 400


def test_zip_entry_count_limit(client, auth, monkeypatch):
    from app.core.config import get_settings

    monkeypatch.setattr(get_settings(), "max_zip_entries", 2)
    z = make_zip({f"{i}.jpg": make_jpeg() for i in range(3)})
    assert upload(client, auth, name="x.zip", data=z, ctype="application/zip").status_code == 400


def test_zip_uncompressed_total_limit_blocks_zip_bomb(client, auth, monkeypatch):
    from app.core.config import get_settings

    monkeypatch.setattr(get_settings(), "max_zip_uncompressed_mb", 0)
    buf = io.BytesIO()
    with zipfile.ZipFile(buf, "w", zipfile.ZIP_DEFLATED) as zf:
        zf.writestr("big.jpg", b"\0" * 2_000_000)  # compresses to almost nothing
    r = upload(client, auth, name="bomb.zip", data=buf.getvalue(), ctype="application/zip")
    assert r.status_code == 400 and not client.get("/api/wardrobe/", headers=auth).json()


def test_oversized_pixel_dimensions_rejected(client, auth, monkeypatch):
    from app.core.config import get_settings

    monkeypatch.setattr(get_settings(), "max_image_pixels", 100)
    assert upload(client, auth, data=make_jpeg(size=(64, 64))).status_code == 400


def test_exif_rotation_is_applied(client, auth):
    img = Image.new("RGB", (80, 40), (10, 10, 200))
    exif = Image.Exif()
    exif[0x0112] = 6  # "rotate 90° to display"
    buf = io.BytesIO()
    img.save(buf, "JPEG", exif=exif)
    item = upload(client, auth, data=buf.getvalue()).json()["created"][0]
    stored = Image.open(io.BytesIO(client.get(item["image_url"], headers=auth).content))
    assert stored.size[1] > stored.size[0]  # landscape upload came out portrait


def test_transparent_png_flattens_to_white_not_black(client, auth):
    img = Image.new("RGBA", (60, 60), (0, 0, 0, 0))
    buf = io.BytesIO()
    img.save(buf, "PNG")
    item = upload(client, auth, name="cutout.png", data=buf.getvalue(), ctype="image/png").json()["created"][0]
    stored = Image.open(io.BytesIO(client.get(item["image_url"], headers=auth).content)).convert("RGB")
    assert min(stored.getpixel((30, 30))) > 240


def test_list_is_per_user_and_newest_first(client, register):
    a, b = register("a@example.com"), register("b@example.com")
    first = upload(client, a).json()["created"][0]["id"]
    second = upload(client, a).json()["created"][0]["id"]
    upload(client, b)
    ids = [i["id"] for i in client.get("/api/wardrobe/", headers=a).json()]
    assert ids == [second, first]


def test_patch_classifies_and_validates(client, auth):
    item = upload(client, auth).json()["created"][0]
    r = client.patch(f"/api/wardrobe/{item['id']}", headers=auth, json={"category": "top", "primary_color": "#abc", "description": "Navy tee"})
    assert r.status_code == 200
    assert r.json()["category"] == "top" and r.json()["classified"] is True
    assert r.json()["primary_color"] == "#AABBCC"  # normalized

    for bad in ({"category": "spaceship"}, {"primary_color": "javascript:alert(1)"}, {"pattern": "neon"}, {"secondary_colors": ["red"]}):
        assert client.patch(f"/api/wardrobe/{item['id']}", headers=auth, json=bad).status_code == 422, bad


def test_cannot_patch_or_delete_someone_elses_item(client, register):
    owner, other = register("o@example.com"), register("x@example.com")
    item = upload(client, owner).json()["created"][0]
    assert client.patch(f"/api/wardrobe/{item['id']}", headers=other, json={"category": "top"}).status_code == 404
    assert client.delete(f"/api/wardrobe/{item['id']}", headers=other).status_code == 404


def test_wardrobe_item_cap(client, auth, monkeypatch):
    from app.core.config import get_settings

    monkeypatch.setattr(get_settings(), "max_items_per_user", 1)
    assert upload(client, auth).status_code == 201
    assert upload(client, auth).status_code == 409
