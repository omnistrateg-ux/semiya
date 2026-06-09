from __future__ import annotations

from tests.helpers import auth, create_family, invite_and_accept


def test_sos_with_coordinates_sets_map_url(client, make_user):
    owner = make_user("Owner")
    child = make_user("Child")
    fid = create_family(client, owner)
    invite_and_accept(client, owner, fid, child, "CHILD")

    r = client.post(
        f"/families/{fid}/safety/sos",
        json={"note": "помогите", "lat": 42.8746, "lon": 74.5698},
        headers=auth(child),
    )
    assert r.status_code == 201, r.text
    event = r.json()
    assert event["lat"] == 42.8746
    assert event["lon"] == 74.5698
    assert event["map_url"]
    assert "42.8746" in event["map_url"] and "74.5698" in event["map_url"]


def test_sos_without_coordinates_still_works(client, make_user):
    owner = make_user("Owner")
    child = make_user("Child")
    fid = create_family(client, owner)
    invite_and_accept(client, owner, fid, child, "CHILD")

    r = client.post(
        f"/families/{fid}/safety/sos", json={"note": "без гео"}, headers=auth(child)
    )
    assert r.status_code == 201, r.text
    event = r.json()
    assert event["lat"] is None
    assert event["lon"] is None
    assert event["map_url"] is None


def test_sos_location_link_in_notification(client, make_user):
    owner = make_user("Owner")
    child = make_user("Child")
    fid = create_family(client, owner)
    invite_and_accept(client, owner, fid, child, "CHILD")

    client.post(
        f"/families/{fid}/safety/sos",
        json={"lat": 42.87, "lon": 74.59},
        headers=auth(child),
    )
    # Владелец получает уведомление со ссылкой на карту.
    notifs = client.get("/notifications", headers=auth(owner)).json()["items"]
    sos = next(n for n in notifs if n["type"] == "SOS")
    assert "openstreetmap.org" in sos["body"]


def test_sos_invalid_coordinates_rejected(client, make_user):
    owner = make_user("Owner")
    child = make_user("Child")
    fid = create_family(client, owner)
    invite_and_accept(client, owner, fid, child, "CHILD")

    r = client.post(
        f"/families/{fid}/safety/sos",
        json={"lat": 200, "lon": 0},
        headers=auth(child),
    )
    assert r.status_code == 422


def test_sos_partial_coordinates_ignored(client, make_user):
    owner = make_user("Owner")
    child = make_user("Child")
    fid = create_family(client, owner)
    invite_and_accept(client, owner, fid, child, "CHILD")

    # Только широта без долготы — координаты не сохраняются.
    r = client.post(
        f"/families/{fid}/safety/sos", json={"lat": 42.87}, headers=auth(child)
    )
    assert r.status_code == 201
    event = r.json()
    assert event["lat"] is None and event["map_url"] is None
