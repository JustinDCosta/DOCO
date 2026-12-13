from doco import db, worker


def upload(client, text=b"hello", name="note.txt", **data):
    res = client.post("/api/documents", files={"files": (name, text, "text/plain")}, data=data)
    assert res.status_code == 201, res.text
    return res.json()[0]


def test_setup_only_happens_once(admin):
    again = admin.post("/api/setup", json={"name": "X", "username": "xx", "password": "12345678"})
    assert again.status_code == 409


def test_signed_out_visitors_get_nothing(client):
    assert client.get("/api/documents").status_code == 401


def read():
    while worker.run_once():
        pass


def total(client, query=""):
    return client.get(f"/api/documents?{query}").json()["total"]


def test_family_can_read_each_others_documents(admin, member):
    doc = upload(member)
    read()
    assert admin.get(f"/api/documents/{doc['id']}").status_code == 200
    assert admin.get(f"/api/documents/{doc['id']}/file").status_code == 200
    assert total(admin, "owner=2") == 1


def test_only_the_owner_can_change_a_document(admin, member):
    doc = upload(admin)
    read()
    assert member.patch(f"/api/documents/{doc['id']}", json={"title": "mine now"}).status_code == 403
    assert member.patch(f"/api/documents/{doc['id']}", json={"private": True}).status_code == 403
    assert member.delete(f"/api/documents/{doc['id']}").status_code == 403


def test_a_private_document_is_hidden_even_from_the_admin(admin, member):
    doc = upload(member, private="true")
    read()
    assert admin.get(f"/api/documents/{doc['id']}").status_code == 404
    assert admin.get(f"/api/documents/{doc['id']}/file").status_code == 404
    assert total(admin, "owner=2") == 0 and total(member) == 1


def test_a_private_folder_hides_what_is_in_it_now_and_later(admin, member):
    upload(member, b"one")
    read()
    assert member.put("/api/folders/other", json={"private": True}).status_code == 200
    later = upload(member, b"two", "later.txt")
    read()
    assert total(admin, "owner=2") == 0
    assert admin.get(f"/api/documents/{later['id']}").status_code == 404
    assert admin.get("/api/folders?owner=2").json() == []
    mine = {f["type"]: f for f in member.get("/api/folders").json()}
    assert mine["other"]["private"] and mine["other"]["count"] == 2
    member.put("/api/folders/other", json={"private": False})
    assert total(admin, "owner=2") == 2


def test_a_private_folder_only_covers_its_owner(admin, member):
    member.put("/api/folders/other", json={"private": True})
    upload(admin)
    read()
    assert total(member, "owner=1") == 1


def test_others_see_nothing_until_it_has_been_filed(admin, member):
    """Before sorting, DOCO can't know whether it belongs in a private folder."""
    doc = upload(member)
    assert admin.get(f"/api/documents/{doc['id']}").status_code == 404
    assert total(member) == 1


def test_the_bin_is_only_the_owners(admin, member):
    doc = upload(member)
    read()
    member.delete(f"/api/documents/{doc['id']}")
    assert admin.get(f"/api/documents/{doc['id']}").status_code == 404
    assert total(admin, "trash=true&owner=2") == 0


def test_people_lists_what_each_person_shows(admin, member):
    upload(member, b"open")
    upload(member, b"closed", "closed.txt", private="true")
    read()
    assert {p["name"]: p["count"] for p in admin.get("/api/people").json()} == {"Sam": 0, "Riya": 1}
    assert {p["name"]: p["count"] for p in member.get("/api/people").json()} == {"Sam": 0, "Riya": 2}


def test_home_is_about_your_own_papers(admin, member):
    upload(member)
    read()
    assert admin.get("/api/overview").json()["total"] == 0


def test_an_older_database_is_upgraded(client):
    db.execute("ALTER TABLE documents DROP COLUMN private")
    db.execute("ALTER TABLE documents ADD COLUMN shared INTEGER NOT NULL DEFAULT 0")
    db.init()
    columns = {r["name"] for r in db.query("PRAGMA table_info(documents)")}
    assert "private" in columns and "shared" not in columns


def test_members_cannot_manage_family(member):
    res = member.post("/api/family", json={"name": "Z", "username": "zz", "password": "12345678"})
    assert res.status_code == 403


def test_same_file_is_not_stored_twice(admin):
    first = upload(admin)
    second = upload(admin)
    assert second == {"id": first["id"], "duplicate": True}


def test_search_and_trash(admin):
    doc = upload(admin, b"x", "passport renewal.txt")
    assert admin.get("/api/documents?q=passp").json()["total"] == 1
    admin.delete(f"/api/documents/{doc['id']}")
    assert admin.get("/api/documents?q=passp").json()["total"] == 0
    assert admin.get("/api/documents?trash=true").json()["total"] == 1


def test_odd_search_input_is_harmless(admin):
    assert admin.get('/api/documents?q="(*').json()["total"] == 0


def test_refuses_programs(admin):
    res = admin.post("/api/documents", files={"files": ("x.exe", b"MZ\x00\x00", "application/pdf")})
    assert res.status_code == 415


def test_other_sites_cannot_post(admin):
    res = admin.post("/api/logout", headers={"origin": "https://evil.example"})
    assert res.status_code == 403


def test_repeated_bad_passwords_are_slowed(admin):
    codes = [admin.post("/api/login", json={"username": "sam", "password": "no"}).status_code for _ in range(9)]
    assert codes[-1] == 429
