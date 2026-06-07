from __future__ import annotations


def auth(user: dict) -> dict:
    return {"Authorization": f"Bearer {user['token']}"}


def create_family(client, owner, name: str = "Семья") -> int:
    r = client.post("/families", json={"name": name}, headers=auth(owner))
    assert r.status_code == 201, r.text
    return r.json()["id"]


def invite_and_accept(client, owner, fid: int, user, role: str) -> dict:
    inv = client.post(
        f"/families/{fid}/invites",
        json={"role": role},
        headers=auth(owner),
    )
    assert inv.status_code == 201, inv.text
    code = inv.json()["code"]
    acc = client.post(f"/family-invites/{code}/accept", headers=auth(user))
    assert acc.status_code == 200, acc.text
    return acc.json()
