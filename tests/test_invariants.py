"""Conservation: every peso created by a top-up must equal the sum of balances.

After arbitrary mixes of top-ups, transfers, and rejected transfers, this must
hold. This is the single most important property of the system.
"""
import random


def total_balance(app_client, account_ids: list[int]) -> int:
    return sum(
        app_client.get(f"/accounts/{aid}/balance").json()["balance"] for aid in account_ids
    )


def test_conservation_under_random_workload(app_client, make_user, make_account):
    random.seed(1729)
    users = [make_user(f"U{i}") for i in range(6)]
    accounts = [make_account(u["id"])["id"] for u in users]

    deposited = 0
    for aid in accounts:
        amt = random.randint(1_000, 50_000)
        deposited += amt
        r = app_client.post(f"/accounts/{aid}/topup", json={"amount": amt})
        assert r.status_code == 201

    assert total_balance(app_client, accounts) == deposited

    for _ in range(200):
        src, dst = random.sample(accounts, 2)
        amount = random.randint(1, 5_000)
        app_client.post(
            "/transfers",
            json={"source_account_id": src, "dest_account_id": dst, "amount": amount},
        )

    assert total_balance(app_client, accounts) == deposited


def test_no_negative_balance_under_attack(app_client, make_user, make_account):
    u1 = make_user("Pablo")
    u2 = make_user("Quena")
    a1 = make_account(u1["id"])["id"]
    a2 = make_account(u2["id"])["id"]
    app_client.post(f"/accounts/{a1}/topup", json={"amount": 1_000})

    for _ in range(20):
        app_client.post(
            "/transfers",
            json={"source_account_id": a1, "dest_account_id": a2, "amount": 999},
        )

    b1 = app_client.get(f"/accounts/{a1}/balance").json()["balance"]
    b2 = app_client.get(f"/accounts/{a2}/balance").json()["balance"]
    assert b1 >= 0
    assert b2 >= 0
    assert b1 + b2 == 1_000
