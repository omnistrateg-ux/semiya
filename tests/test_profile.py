from __future__ import annotations

from tests.helpers import auth, create_family, invite_and_accept

# Минимальный валидный 1x1 PNG.
_PNG = bytes.fromhex(
    "89504e470d0a1a0a0000000d49484452000000010000000108060000001f15c4"
    "890000000d49444154789c6360000002000100ffff03000006000557bfabd400"
    "00000049454e44ae426082"
)


def test_update_display_name(client, make_user):
    user = make_user("Старое Имя")
    r = client.patch(
        "/auth/me", json={"display_name": "Новое Имя"}, headers=auth(user)
    )
    assert r.status_code == 200
    assert r.json()["display_name"] == "Новое Имя"
    # И в /auth/me тоже.
    assert client.get("/auth/me", headers=auth(user)).json()["display_name"] == "Новое Имя"


def test_update_display_name_empty_rejected(client, make_user):
    user = make_user("Имя")
    r = client.patch(
        "/auth/me", json={"display_name": "   "}, headers=auth(user)
    )
    assert r.status_code in (400, 422)


def test_upload_avatar_sets_url(client, make_user):
    user = make_user("С Фото")
    r = client.post(
        "/auth/me/avatar",
        files={"file": ("avatar.png", _PNG, "image/png")},
        headers=auth(user),
    )
    assert r.status_code == 200, r.text
    url = r.json()["avatar_url"]
    assert url and url.startswith("/media/avatars/")

    # Файл реально отдаётся.
    got = client.get(url)
    assert got.status_code == 200
    assert got.content == _PNG


def test_avatar_rejects_non_image(client, make_user):
    user = make_user("Без Фото")
    r = client.post(
        "/auth/me/avatar",
        files={"file": ("note.txt", b"hello", "text/plain")},
        headers=auth(user),
    )
    assert r.status_code == 400


def test_avatar_appears_in_member_list(client, make_user):
    owner = make_user("Owner")
    member = make_user("Фотограф")
    fid = create_family(client, owner)
    invite_and_accept(client, owner, fid, member, "ADULT")

    client.post(
        "/auth/me/avatar",
        files={"file": ("a.png", _PNG, "image/png")},
        headers=auth(member),
    )
    members = client.get(f"/families/{fid}/members", headers=auth(owner)).json()
    photo = next(m for m in members if m["user_id"] == member["id"])
    assert photo["avatar_url"] and photo["avatar_url"].startswith("/media/avatars/")


def test_profile_requires_auth(client):
    assert client.patch("/auth/me", json={"display_name": "X"}).status_code == 401
    assert client.post("/auth/me/avatar", files={"file": ("a.png", _PNG, "image/png")}).status_code == 401
