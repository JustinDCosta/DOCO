def upload(client, text=b"hello", name="note.txt", **data):
    res = client.post("/api/documents", files={"files": (name, text, "text/plain")}, data=data)
    assert res.status_code == 201, res.text
    return res.json()[0]


def test_setup_only_happens_once(admin):
    again = admin.post("/api/setup", json={"name": "X", "username": "xx", "password": "12345678"})
    assert again.status_code == 409


def test_signed_out_visitors_get_nothing(client):
    assert client.get("/api/documents").status_code == 401


def test_private_by_default_even_from_admin(admin, member):
    doc = upload(member)
    assert admin.get(f"/api/documents/{doc['id']}").status_code == 404
    assert admin.get(f"/api/documents/{doc['id']}/file").status_code == 404
    assert admin.get("/api/documents").json()["total"] == 0


def test_shared_documents_are_readable_not_editable(admin, member):
    doc = upload(admin, shared="true")
    assert member.get(f"/api/documents/{doc['id']}").status_code == 200
    assert member.patch(f"/api/documents/{doc['id']}", json={"title": "mine now"}).status_code == 403
    assert member.delete(f"/api/documents/{doc['id']}").status_code == 403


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
