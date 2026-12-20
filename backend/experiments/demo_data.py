"""Формує демонстраційні дані для екранів інтерфейсу з реальних розрахунків ядра."""
import json, sys
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from core import billing, stl

R = json.loads((Path(__file__).parent / "results/results.json").read_text())
PLA = billing.Material("PLA", "FDM", 1.24, 800.0)
PETG = billing.Material("PETG", "FDM", 1.27, 950.0)
MK4 = billing.PrinterProfile("Prusa MK4", "FDM", 250, 210, 220, 11.0, 22.0)

def item(i, name, data, mat, s):
    m = stl.analyze(data)
    q = billing.quote(m.volume_mm3, m.area_mm2, m.size_mm[2], mat, MK4, s)
    return {"id": i, "file_name": name, "material": 1, "color": "чорний", "layer_height": s.layer_height,
            "infill": s.infill, "quantity": s.quantity, "size_x": m.size_mm[0], "size_y": m.size_mm[1],
            "size_z": m.size_mm[2], "volume_mm3": m.volume_mm3, "watertight": m.is_watertight_hint,
            "quote": {k: str(v) for k, v in q.__dict__.items() if k != "breakdown"}, "price": str(q.client_price)}, q

i1, q1 = item(1, "bracket_v3.stl", stl.box_stl(20, 30, 40), PLA, billing.PrintSettings(infill=0.2, quantity=10))
i2, q2 = item(2, "enclosure_top.stl", stl.box_stl(80, 60, 40), PETG, billing.PrintSettings(infill=0.3))
order = {"id": "7f3c2a91-5b1e-4c7a-9d2f-1a2b3c4d5e6f", "status": "quoted", "urgent": False,
         "created_at": "2026-11-12T10:15:00", "total": str(q1.client_price + q2.client_price), "items": [i1, i2]}
materials = [{"id": 1, "code": "PLA", "name": "PLA", "technology": "FDM", "price_per_kg": "800", "colors": []},
             {"id": 2, "code": "PETG", "name": "PETG", "technology": "FDM", "price_per_kg": "950", "colors": []},
             {"id": 3, "code": "RESIN_STD", "name": "Фотополімер стандартний", "technology": "SLA", "price_per_kg": "2400", "colors": []}]
statuses = ["shipped", "printing", "queued", "paid", "completed", "refunded"]
orders = []
for k, st in enumerate(statuses):
    o = json.loads(json.dumps(order)); o["id"] = f"{k+3:x}a{k}e{k}91c-0000-4000-8000-00000000000{k}"
    o["status"] = st; o["urgent"] = k == 2; o["created_at"] = f"2026-11-{17-k:02d}T09:00:00"
    o["items"] = [i1] if k % 2 else [i1, i2]; o["total"] = q1.client_price if k % 2 else order["total"]
    o["total"] = str(o["total"]); orders.append(o)
plates = R["sample_layout"]["maxrects"]
batches = []
for n, p in enumerate(plates):
    batches.append({"id": 101 + n, "printer": 1 + n % 3, "material": 1, "utilization": p["util"] / 100,
                    "est_hours": round(2.5 + len(p["items"]) * 0.45, 1),
                    "planned_start": f"2026-11-19T{8 + 3*n:02d}:00:00", "planned_end": "",
                    "status": ["printing", "planned", "planned", "planned"][n % 4],
                    "layout": {"W": p["W"], "D": p["D"], "items": [{**it, "order": it["order"]} for it in p["items"]]}})
# фінанси: симуляція журналу
led = billing.Ledger()
ent = []
qs = [(f"o{k}", billing.quote(8000 + 6000 * k, 3000 + 900 * k, 20 + 5 * k, PLA, MK4, billing.PrintSettings(quantity=1 + k % 4))) for k in range(12)]
for oid, q in qs:
    led.capture_payment(oid, "c1", q)
for oid, q in qs[:8]:
    led.settle(oid, "m1", q)
led.refund(qs[11][0], "c1")
turn = sum(q.client_price for _, q in qs)
fin = {"period": "листопад 2026", "turnover": float(turn), "escrow": float(led.balance("escrow")),
       "payouts": float(led.balance("maker:m1")), "platform": float(led.balance("platform")),
       "gateway": float(led.balance("gateway")), "refunds": float(led.balance("client:c1") + turn),
       "entries": [{"date": f"{12 + n // 3}.11.2026", "order": e.order_id, "debit": e.debit, "credit": e.credit,
                    "amount": float(e.amount), "memo": e.memo} for n, e in enumerate(led.entries[-10:])]}
assert led.total() == 0
Path("../screens/demo.json").write_text(json.dumps({"materials": materials, "order": order, "orders": orders,
    "batches": batches, "printers": {1: "Prusa MK4 #1", 2: "Bambu P1S", 3: "Prusa MK3S"}, "finance": fin}, ensure_ascii=False))
print("ok", len(batches), fin["platform"], fin["refunds"])
