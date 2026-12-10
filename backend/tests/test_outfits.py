from tests.conftest import make_jpeg


def add_item(client, headers, category, color, description="", pattern="solid"):
    r = client.post("/api/wardrobe/upload", headers=headers, files={"file": ("x.jpg", make_jpeg(), "image/jpeg")})
    item_id = r.json()["created"][0]["id"]
    r = client.patch(
        f"/api/wardrobe/{item_id}",
        headers=headers,
        json={"category": category, "primary_color": color, "description": description, "pattern": pattern},
    )
    assert r.status_code == 200, r.text
    return item_id


def test_suggest_needs_two_items(client, auth):
    add_item(client, auth, "top", "#1B2A4A")
    assert client.post("/api/outfits/suggest", headers=auth, json={}).status_code == 400


def test_suggest_pairs_top_and_bottom_with_hints(client, auth):
    top = add_item(client, auth, "top", "#1B2A4A", "Navy tee")
    bottom = add_item(client, auth, "bottom", "#C19A6B", "Camel chinos")
    r = client.post("/api/outfits/suggest", headers=auth, json={"occasion": "casual"})
    assert r.status_code == 200
    body = r.json()
    assert body["suggestions"] and set(body["suggestions"][0]["item_ids"]) == {top, bottom}
    assert 0 < body["suggestions"][0]["match_score"] <= 1
    assert any("shoes" in h.lower() for h in body["hints"])  # tells the user what's missing


def test_suggest_reports_unclassified_items(client, auth):
    add_item(client, auth, "top", "#111111")
    add_item(client, auth, "bottom", "#222222")
    client.post("/api/wardrobe/upload", headers=auth, files={"file": ("x.jpg", make_jpeg(), "image/jpeg")})
    hints = client.post("/api/outfits/suggest", headers=auth, json={}).json()["hints"]
    assert any("category" in h for h in hints)


def test_suggest_never_leaks_other_users_items(client, register):
    a, b = register("a@example.com"), register("b@example.com")
    add_item(client, a, "top", "#111111")
    add_item(client, a, "bottom", "#222222")
    other_item = add_item(client, b, "top", "#333333")
    body = client.post("/api/outfits/suggest", headers=a, json={"item_ids": [other_item]})
    assert body.status_code == 400  # filtered pool has < 2 of *my* items


def test_create_outfit_validations(client, register):
    a, b = register("a@example.com"), register("b@example.com")
    mine = add_item(client, a, "top", "#111111")
    theirs = add_item(client, b, "top", "#111111")
    post = lambda **kw: client.post("/api/outfits/", headers=a, json=kw)  # noqa: E731
    assert post(item_ids=[mine, theirs]).status_code == 400
    assert post(item_ids=[]).status_code == 422
    assert post(item_ids=[mine, mine]).status_code == 422
    assert post(item_ids=[mine], library_id=9999).status_code == 404
    assert post(item_ids=[mine], name="").status_code == 422
    assert post(item_ids=[mine], name="Look").status_code == 201


def test_outfit_items_are_ordered_head_to_toe(client, auth):
    shoes = add_item(client, auth, "shoes", "#111111")
    bottom = add_item(client, auth, "bottom", "#222222")
    top = add_item(client, auth, "top", "#333333")
    r = client.post("/api/outfits/", headers=auth, json={"item_ids": [shoes, bottom, top]})
    assert [i["id"] for i in r.json()["items"]] == [top, bottom, shoes]


def test_library_lifecycle_and_unfile_on_delete(client, auth):
    item = add_item(client, auth, "top", "#111111")
    lib = client.post("/api/libraries/", headers=auth, json={"name": "  Work  "}).json()
    assert lib["name"] == "Work"
    assert client.post("/api/libraries/", headers=auth, json={"name": "work"}).status_code == 409
    assert client.post("/api/libraries/", headers=auth, json={"name": "   "}).status_code == 422

    outfit = client.post("/api/outfits/", headers=auth, json={"item_ids": [item], "library_id": lib["id"]}).json()
    assert client.get("/api/libraries/", headers=auth).json()[0]["outfit_count"] == 1
    assert len(client.get(f"/api/outfits/?library_id={lib['id']}", headers=auth).json()) == 1

    assert client.delete(f"/api/libraries/{lib['id']}", headers=auth).status_code == 204
    survivors = client.get("/api/outfits/", headers=auth).json()
    assert [o["id"] for o in survivors] == [outfit["id"]] and survivors[0]["library_id"] is None


def test_move_outfit_between_libraries_and_unfile(client, auth):
    item = add_item(client, auth, "top", "#111111")
    l1 = client.post("/api/libraries/", headers=auth, json={"name": "A"}).json()["id"]
    l2 = client.post("/api/libraries/", headers=auth, json={"name": "B"}).json()["id"]
    oid = client.post("/api/outfits/", headers=auth, json={"item_ids": [item], "library_id": l1}).json()["id"]

    assert client.patch(f"/api/outfits/{oid}", headers=auth, json={"library_id": l2}).json()["library_id"] == l2
    assert client.patch(f"/api/outfits/{oid}", headers=auth, json={"name": "Renamed"}).json()["library_id"] == l2  # omitted = untouched
    assert client.patch(f"/api/outfits/{oid}", headers=auth, json={"library_id": None}).json()["library_id"] is None


def test_cannot_use_someone_elses_library_or_outfit(client, register):
    a, b = register("a@example.com"), register("b@example.com")
    item = add_item(client, a, "top", "#111111")
    their_lib = client.post("/api/libraries/", headers=b, json={"name": "Theirs"}).json()["id"]
    assert client.post("/api/outfits/", headers=a, json={"item_ids": [item], "library_id": their_lib}).status_code == 404
    oid = client.post("/api/outfits/", headers=a, json={"item_ids": [item]}).json()["id"]
    assert client.delete(f"/api/outfits/{oid}", headers=b).status_code == 404
    assert client.delete(f"/api/libraries/{their_lib}", headers=a).status_code == 404


def test_deleting_garment_removes_outfits_left_empty_but_keeps_partial_ones(client, auth):
    top = add_item(client, auth, "top", "#111111")
    bottom = add_item(client, auth, "bottom", "#222222")
    solo = client.post("/api/outfits/", headers=auth, json={"item_ids": [top]}).json()["id"]
    pair = client.post("/api/outfits/", headers=auth, json={"item_ids": [top, bottom]}).json()["id"]

    assert client.delete(f"/api/wardrobe/{top}", headers=auth).status_code == 204
    left = {o["id"]: o for o in client.get("/api/outfits/", headers=auth).json()}
    assert solo not in left
    assert [i["id"] for i in left[pair]["items"]] == [bottom]


def test_colorbook_check_validates_input(client, auth):
    ok = client.post("/api/colorbook/check", headers=auth, json={"hexes": ["#1B2A4A", "#4A3B1B"]})
    assert ok.status_code == 200 and ok.json()["best_match"] == "complementary"
    assert client.post("/api/colorbook/check", headers=auth, json={"hexes": ["not-a-color", "#fff"]}).status_code == 422
    assert client.post("/api/colorbook/check", headers=auth, json={"hexes": []}).status_code == 422
    assert client.get("/api/colorbook/schemes").status_code == 200
