"""Synthetic source system: CRM customers, billing invoices and payments for one week.

All names and values are generated. Nothing here comes from a real company.
"""
from __future__ import annotations

import random
from datetime import datetime, timedelta

from . import db
from .config import BUSINESS_DATES

SEGMENTS = [("RES", "Residential"), ("SMB", "Small Business"), ("SMB-PLUS", "Small Business Plus"), ("ENT", "Enterprise")]
SEGMENT_WEIGHTS = [0.70, 0.17, 0.09, 0.04]
REGIONS = ["E", "W", "N", "S"]
METHODS = ["CARD", "ACH", "CASH", "WALL"]
FIRST = ["Avery", "Jordan", "Riley", "Morgan", "Casey", "Quinn", "Parker", "Rowan", "Sage", "Reese", "Emerson", "Hayden",
         "Drew", "Logan", "Skyler", "Blake"]
LAST = ["Lane", "Brooks", "Reed", "Hayes", "Price", "Ellis", "Foster", "Grant", "Hughes", "Marsh", "Shaw", "Wells",
        "Cole", "Dunn", "Fox", "Kerr"]


def build(seed: int = 7, customers: int = 2400, invoices_per_day: int = 420) -> dict[str, int]:
    rnd = random.Random(seed)
    con = db.source(create=True)
    con.executemany("INSERT INTO ref_segment VALUES (?, ?)", SEGMENTS)

    cust = []
    for cid in range(1, customers + 1):
        f, l = rnd.choice(FIRST), rnd.choice(LAST)
        email = None if rnd.random() < 0.02 else (f"  {f}.{l}{cid}@Example.com " if rnd.random() < 0.3 else f"{f.lower()}.{l.lower()}{cid}@example.com")
        status = "TEST" if cid % 240 == 0 else ("CLOSED" if rnd.random() < 0.08 else "ACTIVE")
        created = datetime(2020, 1, 1) + timedelta(days=rnd.randint(0, 2100), seconds=rnd.randint(0, 86399))
        cust.append((cid, f, l, email, rnd.choices([s for s, _ in SEGMENTS], SEGMENT_WEIGHTS)[0], rnd.choice(REGIONS),
                     status, created.isoformat(sep=" ")))
    con.executemany("INSERT INTO crm_customer VALUES (?,?,?,?,?,?,?,?)", cust)
    active = [c for c in cust if c[6] != "CLOSED"]

    inv, pay, iid, pid = [], [], 100000, 500000
    for bd in BUSINESS_DATES:
        day = datetime.fromisoformat(bd)
        for _ in range(invoices_per_day + rnd.randint(-25, 25)):
            iid += 1
            c = rnd.choice(active)
            gross = rnd.choice([4500, 6500, 8000, 9900, 12000, 15500, 21000]) * (3 if c[4] == "ENT" else 1)
            gross += rnd.randint(0, 99)
            disc = rnd.choice([0, 0, 0, 500, 1000, 1500]) if gross > 6000 else 0
            tax = round((gross - disc) * 0.07)
            status = "TEST" if c[6] == "TEST" else ("VOID" if rnd.random() < 0.02 else "ISSUED")
            created = day + timedelta(seconds=rnd.randint(0, 86399))
            inv.append((iid, c[0], bd, bd, created.isoformat(sep=" "), "USD", c[5], gross, disc, tax, status))
            if status == "ISSUED" and rnd.random() < 0.72:
                pid += 1
                paid = created + timedelta(seconds=rnd.randint(60, 3000))
                pbd = min(paid.date().isoformat(), BUSINESS_DATES[-1])
                amt = gross - disc + tax if rnd.random() < 0.9 else (gross - disc + tax) // 2
                pay.append((pid, iid, c[0], paid.isoformat(sep=" "), pbd, amt, rnd.choice(METHODS)))
    con.executemany("INSERT INTO billing_invoice VALUES (?,?,?,?,?,?,?,?,?,?,?)", inv)
    con.executemany("INSERT INTO billing_payment VALUES (?,?,?,?,?,?,?)", pay)
    con.commit()
    return {"crm_customer": len(cust), "billing_invoice": len(inv), "billing_payment": len(pay)}
