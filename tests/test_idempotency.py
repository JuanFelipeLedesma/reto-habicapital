def test_topup_idempotency_same_payload_returns_cached(app_client, make_user, make_account):
    u = make_user("Lucia")
    a = make_account(u["id"])

    headers = {"Idempotency-Key": "topup-001"}
    r1 = app_client.post(
        f"/accounts/{a['id']}/topup", json={"amount": 1_000}, headers=headers
    )
    assert r1.status_code == 201
    r2 = app_client.post(
        f"/accounts/{a['id']}/topup", json={"amount": 1_000}, headers=headers
    )
    assert r2.status_code == 201
    assert r1.json()["id"] == r2.json()["id"]

    balance = app_client.get(f"/accounts/{a['id']}/balance").json()
    assert balance["balance"] == 1_000


def test_topup_idempotency_different_payload_conflicts(app_client, make_user, make_account):
    u = make_user("Mario")
    a = make_account(u["id"])

    headers = {"Idempotency-Key": "topup-002"}
    r1 = app_client.post(
        f"/accounts/{a['id']}/topup", json={"amount": 1_000}, headers=headers
    )
    assert r1.status_code == 201
    r2 = app_client.post(
        f"/accounts/{a['id']}/topup", json={"amount": 2_000}, headers=headers
    )
    assert r2.status_code == 409


def test_transfer_idempotency(app_client, make_user, make_account):
    u1 = make_user("Nora")
    u2 = make_user("Oscar")
    a1 = make_account(u1["id"])
    a2 = make_account(u2["id"])
    app_client.post(f"/accounts/{a1['id']}/topup", json={"amount": 10_000})

    payload = {
        "source_account_id": a1["id"],
        "dest_account_id": a2["id"],
        "amount": 3_000,
    }
    headers = {"Idempotency-Key": "tx-001"}

    r1 = app_client.post("/transfers", json=payload, headers=headers)
    assert r1.status_code == 201
    r2 = app_client.post("/transfers", json=payload, headers=headers)
    assert r2.status_code == 201
    assert r1.json()["id"] == r2.json()["id"]

    b1 = app_client.get(f"/accounts/{a1['id']}/balance").json()
    b2 = app_client.get(f"/accounts/{a2['id']}/balance").json()
    assert b1["balance"] == 7_000
    assert b2["balance"] == 3_000
