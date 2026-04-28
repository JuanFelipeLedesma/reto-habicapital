"""End-to-end test of the value-add feature: group + smart settlement."""


def _make_group_of(app_client, names: list[str]):
    user_ids = []
    account_ids = []
    import uuid

    for name in names:
        suffix = uuid.uuid4().hex[:8]
        u = app_client.post(
            "/users", json={"name": name, "email": f"{name.lower()}.{suffix}@example.com"}
        ).json()
        a = app_client.post("/accounts", json={"user_id": u["id"]}).json()
        user_ids.append(u["id"])
        account_ids.append(a["id"])

    g = app_client.post(
        "/groups",
        json={"name": "Apartamento", "created_by": user_ids[0]},
    ).json()
    for uid in user_ids[1:]:
        r = app_client.post(f"/groups/{g['id']}/members", json={"user_id": uid})
        assert r.status_code == 201, r.text
    return g["id"], user_ids, account_ids


def test_dinner_party_settlement_plan_and_execution(app_client):
    gid, [a, b, c, d], [aa, ab, ac, ad] = _make_group_of(app_client, ["Ana", "Beto", "Cami", "Dani"])

    for acc in (aa, ab, ac, ad):
        r = app_client.post(f"/accounts/{acc}/topup", json={"amount": 200_000})
        assert r.status_code == 201

    r = app_client.post(
        f"/groups/{gid}/expenses",
        json={
            "paid_by": a,
            "amount": 120_000,
            "description": "Cena cumpleaños",
            "split_strategy": "EQUAL",
            "participants": [a, b, c, d],
        },
    )
    assert r.status_code == 201, r.text

    plan = app_client.get(f"/groups/{gid}/settlement-plan").json()
    assert len(plan["transfers"]) == 3
    assert plan["total_to_settle"] == 90_000
    assert plan["naive_transfer_count"] == 3

    r = app_client.post(f"/groups/{gid}/settle")
    assert r.status_code == 200, r.text
    txs = r.json()
    assert len(txs) == 3
    assert all(tx["kind"] == "GROUP_SETTLEMENT" for tx in txs)

    bal_a = app_client.get(f"/accounts/{aa}/balance").json()["balance"]
    bal_b = app_client.get(f"/accounts/{ab}/balance").json()["balance"]
    assert bal_a == 200_000 + 90_000
    assert bal_b == 200_000 - 30_000


def test_roommates_smart_plan_saves_transfers(app_client):
    gid, [a, b, c, d], [aa, ab, ac, ad] = _make_group_of(
        app_client, ["Roomie1", "Roomie2", "Roomie3", "Roomie4"]
    )
    for acc in (aa, ab, ac, ad):
        app_client.post(f"/accounts/{acc}/topup", json={"amount": 5_000_000})

    payments = [
        (a, 1_500_000, "Arriendo"),
        (b, 800_000, "Servicios"),
        (c, 200_000, "Mercado"),
    ]
    for payer, amt, desc in payments:
        r = app_client.post(
            f"/groups/{gid}/expenses",
            json={
                "paid_by": payer,
                "amount": amt,
                "description": desc,
                "split_strategy": "EQUAL",
                "participants": [a, b, c, d],
            },
        )
        assert r.status_code == 201

    plan = app_client.get(f"/groups/{gid}/settlement-plan").json()
    assert plan["naive_transfer_count"] == 9
    assert len(plan["transfers"]) <= 3

    r = app_client.post(f"/groups/{gid}/settle")
    assert r.status_code == 200

    bals = {
        a: app_client.get(f"/accounts/{aa}/balance").json()["balance"],
        b: app_client.get(f"/accounts/{ab}/balance").json()["balance"],
        c: app_client.get(f"/accounts/{ac}/balance").json()["balance"],
        d: app_client.get(f"/accounts/{ad}/balance").json()["balance"],
    }
    expected = {
        a: 5_000_000 + (1_500_000 - 625_000),
        b: 5_000_000 + (800_000 - 625_000),
        c: 5_000_000 + (200_000 - 625_000),
        d: 5_000_000 + (0 - 625_000),
    }
    assert bals == expected


def test_settlement_aborts_if_someone_lacks_funds(app_client):
    gid, [a, b], [aa, ab] = _make_group_of(app_client, ["Ali", "Bea"])
    app_client.post(f"/accounts/{aa}/topup", json={"amount": 100_000})

    r = app_client.post(
        f"/groups/{gid}/expenses",
        json={
            "paid_by": a,
            "amount": 100_000,
            "description": "Cena",
            "split_strategy": "EQUAL",
            "participants": [a, b],
        },
    )
    assert r.status_code == 201

    plan = app_client.get(f"/groups/{gid}/settlement-plan").json()
    assert len(plan["transfers"]) == 1
    assert plan["transfers"][0]["amount"] == 50_000

    r = app_client.post(f"/groups/{gid}/settle")
    assert r.status_code == 422

    bal_a = app_client.get(f"/accounts/{aa}/balance").json()["balance"]
    bal_b = app_client.get(f"/accounts/{ab}/balance").json()["balance"]
    assert bal_a == 100_000
    assert bal_b == 0
