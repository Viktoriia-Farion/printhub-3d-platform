"""Обчислювальні експерименти для розділу 3: нестинг, диспетчеризація, білінг."""
import json
import random
import statistics
import sys
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from core import billing, dispatch, nesting, stl  # noqa: E402

OUT = Path(__file__).parent / "results"
OUT.mkdir(exist_ok=True)
W, D, H = 250, 210, 210
res = {}


def gen_parts(n, seed):
    rnd = random.Random(seed)
    parts = []
    for i in range(n):
        kind = rnd.random()
        if kind < 0.6:      # дрібні деталі (кріплення, корпуси)
            w, d = rnd.uniform(10, 50), rnd.uniform(10, 50)
        elif kind < 0.9:    # середні
            w, d = rnd.uniform(40, 100), rnd.uniform(30, 90)
        else:               # великі
            w, d = rnd.uniform(90, 180), rnd.uniform(60, 150)
        parts.append(nesting.Part(f"p{i}", f"o{i // 3}", w, d, rnd.uniform(5, 120), ("FDM", "PLA")))
    return parts


# ---------------------------------------------------------------- 1. нестинг
rows = []
for n in (20, 50, 100, 200):
    agg = {"maxrects": [], "maxrects_norot": [], "shelf": []}
    util = {k: [] for k in agg}
    tms = {k: [] for k in agg}
    for seed in range(10):
        parts = gen_parts(n, seed)
        for name, fn in (("maxrects", lambda p: nesting.nest_maxrects(p, W, D, H)),
                         ("maxrects_norot", lambda p: nesting.nest_maxrects(p, W, D, H, allow_rotate=False)),
                         ("shelf", lambda p: nesting.nest_shelf(p, W, D, H))):
            t0 = time.perf_counter()
            plates, rej = fn(parts)
            tms[name].append((time.perf_counter() - t0) * 1000)
            assert not rej
            agg[name].append(len(plates))
            # середня заповненість без останньої (неповної) платформи
            full = plates[:-1] or plates
            util[name].append(statistics.mean(pl.utilization for pl in full))
    rows.append({
        "n": n,
        **{f"plates_{k}": round(statistics.mean(v), 1) for k, v in agg.items()},
        **{f"util_{k}": round(100 * statistics.mean(v), 1) for k, v in util.items()},
        **{f"ms_{k}": round(statistics.mean(v), 1) for k, v in tms.items()},
    })
res["nesting"] = rows

# зразок розкладки для рисунка
sample_parts = gen_parts(45, 3)
pl_mr, _ = nesting.nest_maxrects(sample_parts, W, D, H)
pl_sh, _ = nesting.nest_shelf(sample_parts, W, D, H)


def dump(plates):
    return [{"W": p.W, "D": p.D, "util": round(p.utilization * 100, 1),
             "items": [{"id": q.part.id, "order": q.part.order_id, "x": q.x, "y": q.y, "w": q.w, "d": q.d,
                        "rot": q.rotated} for q in p.placements]} for p in plates]


res["sample_layout"] = {"maxrects": dump(pl_mr), "shelf": dump(pl_sh)}

# -------------------------------------------------------- 2. диспетчеризація
fleet = [
    dispatch.Printer("P1 Prusa MK4", "FDM", frozenset({"PLA", "PETG"}), 250, 210, 220, 1.4, 22),
    dispatch.Printer("P2 Ender-3 V3", "FDM", frozenset({"PLA"}), 220, 220, 250, 1.2, 14),
    dispatch.Printer("P3 Bambu P1S", "FDM", frozenset({"PLA", "PETG", "ABS"}), 256, 256, 256, 2.2, 28),
    dispatch.Printer("P4 Prusa MK3S", "FDM", frozenset({"PLA", "PETG"}), 250, 210, 210, 1.0, 18),
    dispatch.Printer("P5 Ender-3", "FDM", frozenset({"PLA"}), 220, 220, 250, 0.8, 12),
    dispatch.Printer("P6 Voron 2.4", "FDM", frozenset({"ABS", "PETG"}), 300, 300, 300, 2.0, 30),
]
drows = []
for nb in (10, 25, 50, 100):
    acc = {"eft": [], "rr": []}
    for seed in range(20):
        rnd = random.Random(100 + seed)
        mats = ["PLA"] * 6 + ["PETG"] * 3 + ["ABS"]
        batches = [dispatch.Batch(f"b{i}", "FDM", rnd.choice(mats), 200, 200, rnd.uniform(20, 200),
                                  rnd.uniform(0.5, 14), int(rnd.random() < 0.1)) for i in range(nb)]
        for p in fleet:
            p.backlog_h = rnd.uniform(0, 4)
        e, _ = dispatch.dispatch_eft(fleet, batches)
        r, _ = dispatch.dispatch_round_robin(fleet, batches)
        acc["eft"].append(dispatch.metrics(fleet, e))
        acc["rr"].append(dispatch.metrics(fleet, r))
    row = {"batches": nb}
    for k in acc:
        for m in ("makespan_h", "mean_completion_h", "machine_cost"):
            row[f"{k}_{m}"] = round(statistics.mean(x[m] for x in acc[k]), 2)
    row["makespan_gain_pct"] = round(100 * (1 - row["eft_makespan_h"] / row["rr_makespan_h"]), 1)
    drows.append(row)
res["dispatch"] = drows

# приклад для діаграми Ганта
rnd = random.Random(42)
for p in fleet:
    p.backlog_h = 0
gb = [dispatch.Batch(f"B{i+1}", "FDM", rnd.choice(["PLA", "PLA", "PETG", "ABS"]), 200, 200, 100,
                     round(rnd.uniform(1, 9), 1)) for i in range(16)]
ge, _ = dispatch.dispatch_eft(fleet, gb)
gr, _ = dispatch.dispatch_round_robin(fleet, gb)
res["gantt"] = {"eft": ge, "rr": gr, "printers": [p.id for p in fleet],
                "materials": {b.id: b.material for b in gb}}

# ------------------------------------------------------------------- 3. білінг
PLA = billing.Material("PLA", "FDM", 1.24, 800.0)
PETG = billing.Material("PETG", "FDM", 1.27, 950.0)
RES = billing.Material("RESIN_STD", "SLA", 1.10, 2400.0, 0.10)
MK4 = billing.PrinterProfile("Prusa MK4", "FDM", 250, 210, 220, 11.0, 22.0)
SL1 = billing.PrinterProfile("Prusa SL1S", "SLA", 127, 80, 150, 25.0, 35.0, 10, 0.06)
cases = [
    ("Кріплення 20×30×40 мм, PLA, 20 %", stl.box_stl(20, 30, 40), PLA, MK4, billing.PrintSettings(infill=0.2)),
    ("Кріплення ×10 шт.", stl.box_stl(20, 30, 40), PLA, MK4, billing.PrintSettings(infill=0.2, quantity=10)),
    ("Корпус 80×60×40 мм, PETG, 30 %", stl.box_stl(80, 60, 40), PETG, MK4, billing.PrintSettings(infill=0.3)),
    ("Втулка Ø20×50 мм, PLA, 100 %", stl.cylinder_stl(10, 50), PLA, MK4, billing.PrintSettings(infill=1.0)),
    ("Мініатюра 30×30×40 мм, смола", stl.box_stl(30, 30, 40), RES, SL1, billing.PrintSettings(layer_height=0.05, infill=1.0, post_minutes=10)),
]
brows = []
for name, data, mat, pr, s in cases:
    m = stl.analyze(data)
    q = billing.quote(m.volume_mm3, m.area_mm2, m.size_mm[2], mat, pr, s)
    brows.append({"case": name, "mass_g": q.mass_g, "hours": q.print_hours,
                  "material": str(q.material_cost), "machine": str(q.machine_cost),
                  "post": str(q.post_cost), "setup": str(q.setup_cost), "risk": str(q.risk_cost),
                  "maker": str(q.maker_price), "fee": str(q.platform_fee),
                  "discount": str(q.discount), "client": str(q.client_price)})
res["billing"] = brows

# вплив нестингу на ціну: 8 замовлень по 1 деталі, окремо vs в одному пакеті
small = [stl.box_stl(20 + 3 * i, 25, 15 + 2 * i) for i in range(8)]
ms = [stl.analyze(x) for x in small]
areas = [(m.size_mm[0] + 5) * (m.size_mm[1] + 5) for m in ms]
shares = billing.allocate_setup(areas)
alone = sum(billing.quote(m.volume_mm3, m.area_mm2, m.size_mm[2], PLA, MK4, billing.PrintSettings()).client_price for m in ms)
nested = sum(billing.quote(m.volume_mm3, m.area_mm2, m.size_mm[2], PLA, MK4, billing.PrintSettings(), setup_share=sh).client_price
             for m, sh in zip(ms, shares))
res["nest_billing"] = {"alone": str(alone), "nested": str(nested),
                       "saving_pct": round(float(100 * (1 - nested / alone)), 1)}

# ------------------------------------------------------ 4. продуктивність STL
perf = []
for seg in (1000, 10000, 50000, 125000):
    data = stl.cylinder_stl(30, 80, segments=seg)
    t0 = time.perf_counter()
    m = stl.analyze(data)
    perf.append({"triangles": m.triangles, "size_mb": round(len(data) / 1e6, 2),
                 "ms": round((time.perf_counter() - t0) * 1000, 1)})
res["stl_perf"] = perf

(OUT / "results.json").write_text(json.dumps(res, ensure_ascii=False, indent=1))
print(json.dumps({k: v for k, v in res.items() if k not in ("sample_layout", "gantt")}, ensure_ascii=False, indent=1))
