from __future__ import annotations

import threading

from fastapi.testclient import TestClient

from app.main import app
from tests.helpers import auth, create_family


def test_concurrent_single_use_invite_yields_one_membership(client, make_user):
    owner = make_user("Owner")
    a = make_user("A")
    b = make_user("B")
    fid = create_family(client, owner)

    code = client.post(
        f"/families/{fid}/invites", json={"role": "ADULT"}, headers=auth(owner)
    ).json()["code"]

    results: dict[str, int] = {}
    barrier = threading.Barrier(2)

    def accept(name: str, user: dict) -> None:
        local_client = TestClient(app)
        barrier.wait()
        resp = local_client.post(
            f"/family-invites/{code}/accept", headers=auth(user)
        )
        results[name] = resp.status_code

    t1 = threading.Thread(target=accept, args=("a", a))
    t2 = threading.Thread(target=accept, args=("b", b))
    t1.start()
    t2.start()
    t1.join()
    t2.join()

    statuses = sorted(results.values())
    # Ровно один успех, второй отклонён.
    assert statuses.count(200) == 1, results
    assert any(s in (400, 409) for s in statuses), results

    # В семье ровно 2 активных члена: owner + один принявший.
    members = client.get(f"/families/{fid}/members", headers=auth(owner)).json()
    assert len(members) == 2, members
