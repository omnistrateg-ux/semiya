from __future__ import annotations

import os
from urllib.parse import parse_qs, urlparse

import pytest

from app.core.config import get_settings
from app.core.database import SessionLocal
from app.models.user import User
from tests.helpers import auth, create_family, invite_and_accept


def _promote(user_id: int) -> None:
    """Прямое повышение пользователя до суперадмина (через БД)."""
    db = SessionLocal()
    try:
        user = db.get(User, user_id)
        user.is_superadmin = True
        db.commit()
    finally:
        db.close()


@pytest.fixture()
def superadmin(make_user):
    user = make_user("Босс")
    _promote(user["id"])
    return user


# --------------------------------------------------------------- доступ ----
def test_console_hidden_from_regular_users(client, make_user):
    user = make_user()
    # Не-суперадмин получает 404 (существование консоли не раскрывается).
    assert client.get("/admin/stats", headers=auth(user)).status_code == 404
    assert client.get("/admin/users", headers=auth(user)).status_code == 404
    assert client.delete("/admin/users/1", headers=auth(user)).status_code == 404
    # Без токена — 401.
    assert client.get("/admin/stats").status_code == 401


def test_bootstrap_from_env(client):
    email = f"boss_env_{os.getpid()}@example.com"
    os.environ["FAMILY_CELL_SUPERADMIN_EMAILS"] = f" {email} , other@x.com "
    get_settings.cache_clear()
    try:
        r = client.post(
            "/auth/register",
            json={"email": email, "password": "password123", "display_name": "Env"},
        )
        assert r.status_code == 201, r.text
        # До входа флага ещё нет.
        login = client.post(
            "/auth/login", json={"email": email, "password": "password123"}
        )
        token = login.json()["access_token"]
        me = client.get("/auth/me", headers={"Authorization": f"Bearer {token}"})
        assert me.json()["is_superadmin"] is True
        assert (
            client.get(
                "/admin/stats", headers={"Authorization": f"Bearer {token}"}
            ).status_code
            == 200
        )
    finally:
        os.environ.pop("FAMILY_CELL_SUPERADMIN_EMAILS", None)
        get_settings.cache_clear()


# --------------------------------------------------------------- stats ----
def test_stats_reflect_new_data(client, superadmin, make_user):
    before = client.get("/admin/stats", headers=auth(superadmin)).json()
    owner = make_user("Хозяин")
    create_family(client, owner, "Статсемья")
    after = client.get("/admin/stats", headers=auth(superadmin)).json()

    assert after["users_total"] >= before["users_total"] + 1
    assert after["families_total"] == before["families_total"] + 1
    assert after["members_active"] >= before["members_active"] + 1
    # Флаги конфигурации присутствуют.
    assert {"push_enabled", "smtp_configured"} <= set(after)


# --------------------------------------------------------------- users ----
def test_list_and_search_users(client, superadmin, make_user):
    user = make_user("Поисковый Иван")
    found = client.get(
        f"/admin/users?q={user['email']}", headers=auth(superadmin)
    ).json()
    assert found["total"] >= 1
    assert any(u["email"] == user["email"] for u in found["items"])
    assert all("families_count" in u for u in found["items"])


def test_user_detail_lists_memberships(client, superadmin, make_user):
    owner = make_user("Глава")
    child = make_user("Дитя")
    fid = create_family(client, owner, "Детальная")
    invite_and_accept(client, owner, fid, child, "CHILD")

    detail = client.get(
        f"/admin/users/{child['id']}", headers=auth(superadmin)
    ).json()
    assert detail["families_count"] == 1
    assert detail["memberships"][0]["family_id"] == fid
    assert detail["memberships"][0]["role"] == "CHILD"


def test_block_and_unblock(client, superadmin, make_user):
    victim = make_user("Жертва")
    # Блокировка: действующий токен немедленно отклоняется.
    assert (
        client.post(
            f"/admin/users/{victim['id']}/block", headers=auth(superadmin)
        ).status_code
        == 200
    )
    assert client.get("/auth/me", headers=auth(victim)).status_code == 401
    relogin = client.post(
        "/auth/login", json={"email": victim["email"], "password": "password123"}
    )
    assert relogin.status_code == 401

    # Разблокировка возвращает доступ.
    client.post(f"/admin/users/{victim['id']}/unblock", headers=auth(superadmin))
    ok = client.post(
        "/auth/login", json={"email": victim["email"], "password": "password123"}
    )
    assert ok.status_code == 200


def test_cannot_block_self_or_superadmin(client, superadmin, make_user):
    assert (
        client.post(
            f"/admin/users/{superadmin['id']}/block", headers=auth(superadmin)
        ).status_code
        == 400
    )
    other_admin = make_user("Админ2")
    _promote(other_admin["id"])
    assert (
        client.post(
            f"/admin/users/{other_admin['id']}/block", headers=auth(superadmin)
        ).status_code
        == 400
    )


def test_admin_password_reset_link_works(client, superadmin, make_user):
    user = make_user("Забывчивый")
    r = client.post(
        f"/admin/users/{user['id']}/reset-password", headers=auth(superadmin)
    )
    assert r.status_code == 200
    reset_url = r.json()["reset_url"]
    token = parse_qs(urlparse(reset_url).query)["reset"][0]

    done = client.post(
        "/auth/reset-password", json={"token": token, "new_password": "newpass789"}
    )
    assert done.status_code == 204
    # Новый пароль работает, старый — нет.
    assert (
        client.post(
            "/auth/login", json={"email": user["email"], "password": "newpass789"}
        ).status_code
        == 200
    )
    assert (
        client.post(
            "/auth/login", json={"email": user["email"], "password": "password123"}
        ).status_code
        == 401
    )


def test_delete_user(client, superadmin, make_user):
    owner = make_user("Владелец")
    child = make_user("Удаляемый")
    fid = create_family(client, owner, "Удаление")
    invite_and_accept(client, owner, fid, child, "CHILD")

    # Удаление обычного участника.
    assert (
        client.delete(
            f"/admin/users/{child['id']}", headers=auth(superadmin)
        ).status_code
        == 204
    )
    # Пользователя больше нет.
    assert (
        client.get(
            f"/admin/users/{child['id']}", headers=auth(superadmin)
        ).status_code
        == 404
    )
    assert (
        client.post(
            "/auth/login", json={"email": child["email"], "password": "password123"}
        ).status_code
        == 401
    )
    # Список участников семьи больше его не содержит.
    members = client.get(f"/families/{fid}/members", headers=auth(owner)).json()
    assert all(m["user_id"] != child["id"] for m in members)


def test_cannot_delete_self_or_sole_owner(client, superadmin, make_user):
    assert (
        client.delete(
            f"/admin/users/{superadmin['id']}", headers=auth(superadmin)
        ).status_code
        == 400
    )
    owner = make_user("ЕдинственныйВладелец")
    create_family(client, owner, "СольныйОвнер")
    r = client.delete(f"/admin/users/{owner['id']}", headers=auth(superadmin))
    assert r.status_code == 400
    assert "OWNER" in r.json()["detail"]


# --------------------------------------------------------------- families ----
def test_list_family_detail_and_delete(client, superadmin, make_user):
    owner = make_user("ГлаваСемьи")
    member = make_user("Взрослый")
    fid = create_family(client, owner, "Удаляемая семья")
    invite_and_accept(client, owner, fid, member, "ADULT")
    client.post(
        f"/families/{fid}/messages", json={"body": "привет"}, headers=auth(owner)
    )

    listing = client.get(
        "/admin/families?q=Удаляемая", headers=auth(superadmin)
    ).json()
    row = next(f for f in listing["items"] if f["id"] == fid)
    assert row["members_count"] == 2
    assert row["messages_count"] >= 1
    assert "ГлаваСемьи" in row["owners"]

    detail = client.get(f"/admin/families/{fid}", headers=auth(superadmin)).json()
    assert {m["user_id"] for m in detail["members"]} == {owner["id"], member["id"]}

    # Удаление семьи вычищает связанные данные.
    assert (
        client.delete(
            f"/admin/families/{fid}", headers=auth(superadmin)
        ).status_code
        == 204
    )
    assert (
        client.get(
            f"/admin/families/{fid}", headers=auth(superadmin)
        ).status_code
        == 404
    )
    # Бывший владелец больше не видит семью.
    assert client.get(f"/families/{fid}", headers=auth(owner)).status_code == 404


# --------------------------------------------------------------- audit ----
def test_global_audit_and_filter(client, superadmin, make_user):
    owner = make_user("Аудитор")
    create_family(client, owner, "Аудит-семья")

    feed = client.get("/admin/audit?limit=100", headers=auth(superadmin)).json()
    assert feed["total"] >= 1

    filtered = client.get(
        "/admin/audit?action=family.create&limit=100", headers=auth(superadmin)
    ).json()
    assert filtered["total"] >= 1
    assert all(item["action"] == "family.create" for item in filtered["items"])
