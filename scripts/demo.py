"""Demo de la cena de cumpleaños.

Simula 4 amigos que comparten una cena. Uno paga todo. La liquidación
inteligente convierte los 3 pagos individuales en transferencias atómicas.

Uso (con el server arriba en :8000):
    python scripts/demo.py
"""
from __future__ import annotations

import sys
import uuid

import httpx


BASE = "http://localhost:8000"


def post(client: httpx.Client, path: str, **kwargs):
    r = client.post(path, **kwargs)
    if r.status_code >= 400:
        print(f"ERROR {r.status_code} en {path}: {r.text}", file=sys.stderr)
        sys.exit(1)
    return r.json()


def get(client: httpx.Client, path: str):
    r = client.get(path)
    if r.status_code >= 400:
        print(f"ERROR {r.status_code} en {path}: {r.text}", file=sys.stderr)
        sys.exit(1)
    return r.json()


def setup_users(c: httpx.Client, names: list[str], topup: int) -> tuple[list[dict], list[dict]]:
    suffix = uuid.uuid4().hex[:6]
    users, accounts = [], []
    for name in names:
        u = post(
            c,
            "/users",
            json={"name": name, "email": f"{name.lower()}.{suffix}@example.com"},
        )
        a = post(c, "/accounts", json={"user_id": u["id"]})
        post(c, f"/accounts/{a['id']}/topup", json={"amount": topup})
        users.append(u)
        accounts.append(a)
    return users, accounts


def print_plan(plan: dict, users: list[dict]) -> None:
    print(f"  total a liquidar:        {plan['total_to_settle']:>10,} COP")
    print(f"  transferencias naïves:   {plan['naive_transfer_count']}")
    print(f"  transferencias mínimas:  {len(plan['transfers'])}")
    for t in plan["transfers"]:
        from_name = next(u["name"] for u in users if u["id"] == t["from_user_id"])
        to_name = next(u["name"] for u in users if u["id"] == t["to_user_id"])
        print(f"    {from_name} -> {to_name}: {t['amount']:,} COP")


def scenario_cena(c: httpx.Client) -> None:
    print("\n" + "=" * 60)
    print(" Escenario 1 — Cena de cumpleaños (1 pagador, 3 deudores)")
    print("=" * 60)
    users, _ = setup_users(c, ["Andrés", "Beatriz", "Camila", "David"], 200_000)
    g = post(c, "/groups", json={"name": "Cumple Andrés", "created_by": users[0]["id"]})
    for u in users[1:]:
        post(c, f"/groups/{g['id']}/members", json={"user_id": u["id"]})
    post(
        c,
        f"/groups/{g['id']}/expenses",
        json={
            "paid_by": users[0]["id"],
            "amount": 120_000,
            "description": "Cena restaurant",
            "split_strategy": "EQUAL",
            "participants": [u["id"] for u in users],
        },
    )
    plan = get(c, f"/groups/{g['id']}/settlement-plan")
    print_plan(plan, users)


def scenario_roommates(c: httpx.Client) -> None:
    print("\n" + "=" * 60)
    print(" Escenario 2 — Roommates (varios gastos cruzados)")
    print("=" * 60)
    users, _ = setup_users(
        c, ["Roomie1", "Roomie2", "Roomie3", "Roomie4"], 5_000_000
    )
    g = post(c, "/groups", json={"name": "Apartamento", "created_by": users[0]["id"]})
    for u in users[1:]:
        post(c, f"/groups/{g['id']}/members", json={"user_id": u["id"]})

    expenses = [
        (users[0]["id"], 1_500_000, "Arriendo enero"),
        (users[1]["id"], 800_000, "Servicios públicos"),
        (users[2]["id"], 200_000, "Mercado y aseo"),
    ]
    for paid_by, amount, desc in expenses:
        post(
            c,
            f"/groups/{g['id']}/expenses",
            json={
                "paid_by": paid_by,
                "amount": amount,
                "description": desc,
                "split_strategy": "EQUAL",
                "participants": [u["id"] for u in users],
            },
        )

    plan = get(c, f"/groups/{g['id']}/settlement-plan")
    print_plan(plan, users)
    saved = plan["naive_transfer_count"] - len(plan["transfers"])
    print(f"\n  -> el plan inteligente ahorró {saved} transferencias bancarias")

    post(c, f"/groups/{g['id']}/settle")
    print("  [ejecución] liquidación atómica completada")


def main() -> None:
    with httpx.Client(base_url=BASE, timeout=10) as c:
        scenario_cena(c)
        scenario_roommates(c)


if __name__ == "__main__":
    main()
