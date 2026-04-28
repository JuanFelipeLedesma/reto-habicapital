def test_create_user_and_account(app_client, make_user):
    user = make_user("Andrea")
    r = app_client.post("/accounts", json={"user_id": user["id"], "alias": "Mi cuenta"})
    assert r.status_code == 201, r.text
    data = r.json()
    assert data["user_id"] == user["id"]
    assert data["balance"] == 0
    assert data["alias"] == "Mi cuenta"


def test_topup_increases_balance(app_client, make_user, make_account):
    u = make_user("Beto")
    a = make_account(u["id"])

    r = app_client.post(
        f"/accounts/{a['id']}/topup",
        json={"amount": 50_000, "description": "carga inicial"},
    )
    assert r.status_code == 201, r.text

    balance = app_client.get(f"/accounts/{a['id']}/balance").json()
    assert balance["balance"] == 50_000
    assert balance["currency"] == "COP"


def test_transfer_atomic(app_client, make_user, make_account):
    u1 = make_user("Carla")
    u2 = make_user("Diego")
    a1 = make_account(u1["id"])
    a2 = make_account(u2["id"])

    app_client.post(f"/accounts/{a1['id']}/topup", json={"amount": 10_000})

    r = app_client.post(
        "/transfers",
        json={
            "source_account_id": a1["id"],
            "dest_account_id": a2["id"],
            "amount": 4_000,
            "description": "Cena viernes",
        },
    )
    assert r.status_code == 201, r.text

    b1 = app_client.get(f"/accounts/{a1['id']}/balance").json()
    b2 = app_client.get(f"/accounts/{a2['id']}/balance").json()
    assert b1["balance"] == 6_000
    assert b2["balance"] == 4_000


def test_transfer_rejects_insufficient_funds(app_client, make_user, make_account):
    u1 = make_user("Eva")
    u2 = make_user("Felipe")
    a1 = make_account(u1["id"])
    a2 = make_account(u2["id"])

    r = app_client.post(
        "/transfers",
        json={
            "source_account_id": a1["id"],
            "dest_account_id": a2["id"],
            "amount": 100,
        },
    )
    assert r.status_code == 422

    b1 = app_client.get(f"/accounts/{a1['id']}/balance").json()
    b2 = app_client.get(f"/accounts/{a2['id']}/balance").json()
    assert b1["balance"] == 0
    assert b2["balance"] == 0


def test_transfer_rejects_same_account(app_client, make_user, make_account):
    u1 = make_user("Gina")
    a1 = make_account(u1["id"])
    app_client.post(f"/accounts/{a1['id']}/topup", json={"amount": 5_000})

    r = app_client.post(
        "/transfers",
        json={
            "source_account_id": a1["id"],
            "dest_account_id": a1["id"],
            "amount": 100,
        },
    )
    assert r.status_code == 400


def test_transfer_rejects_non_positive_amount(app_client, make_user, make_account):
    u1 = make_user("Hugo")
    u2 = make_user("Ines")
    a1 = make_account(u1["id"])
    a2 = make_account(u2["id"])

    r = app_client.post(
        "/transfers",
        json={"source_account_id": a1["id"], "dest_account_id": a2["id"], "amount": 0},
    )
    assert r.status_code == 422

    r = app_client.post(
        "/transfers",
        json={"source_account_id": a1["id"], "dest_account_id": a2["id"], "amount": -10},
    )
    assert r.status_code == 422


def test_history_lists_both_directions(app_client, make_user, make_account):
    u1 = make_user("Juan")
    u2 = make_user("Karla")
    a1 = make_account(u1["id"])
    a2 = make_account(u2["id"])
    app_client.post(f"/accounts/{a1['id']}/topup", json={"amount": 10_000})
    app_client.post(
        "/transfers",
        json={"source_account_id": a1["id"], "dest_account_id": a2["id"], "amount": 3_000},
    )
    app_client.post(
        "/transfers",
        json={"source_account_id": a2["id"], "dest_account_id": a1["id"], "amount": 1_000},
    )

    h1 = app_client.get(f"/accounts/{a1['id']}/transactions").json()
    assert len(h1) == 3
    kinds = sorted([tx["kind"] for tx in h1])
    assert kinds == ["TOPUP", "TRANSFER", "TRANSFER"]

    h2 = app_client.get(f"/accounts/{a2['id']}/transactions").json()
    assert len(h2) == 2
