import math
import random
from decimal import Decimal

import pytest

from core import billing, dispatch, nesting, stl
from core.order_fsm import S, OrderFSM, TransitionError

PLA = billing.Material("PLA", "FDM", 1.24, 800.0)
RESIN = billing.Material("RESIN_STD", "SLA", 1.10, 2400.0, 0.10)
MK3 = billing.PrinterProfile("Prusa MK3S", "FDM", 250, 210, 210, 8.0, 18.0)
SL1 = billing.PrinterProfile("Prusa SL1S", "SLA", 127, 80, 150, 20.0, 35.0)


# ------------------------------------------------------------------ STL
@pytest.mark.parametrize("binary", [True, False])
def test_box_volume_area(binary):
    m = stl.analyze(stl.box_stl(20, 30, 40, binary=binary))
    assert m.triangles == 12
    assert m.volume_mm3 == pytest.approx(24000, rel=1e-6)
    assert m.area_mm2 == pytest.approx(2 * (600 + 800 + 1200), rel=1e-6)
    assert m.size_mm == pytest.approx((20, 30, 40))
    assert m.is_watertight_hint


def test_cylinder_volume_close_to_analytic():
    m = stl.analyze(stl.cylinder_stl(10, 50, segments=256))
    assert m.volume_mm3 == pytest.approx(math.pi * 100 * 50, rel=1e-3)


def test_open_mesh_detected():
    data = stl.box_stl(10, 10, 10)
    # видаляємо один трикутник - сітка стає незамкненою
    n = 11
    broken = data[:80] + n.to_bytes(4, "little") + data[84:84 + 50 * n]
    assert not stl.analyze(broken).is_watertight_hint


def test_corrupted_file():
    with pytest.raises(stl.STLError):
        stl.analyze(b"garbage")


# -------------------------------------------------------------- білінг
def test_quote_components_and_rounding():
    s = billing.PrintSettings(infill=0.2, quantity=1)
    q = billing.quote(24000, 5200, 40, PLA, MK3, s)
    parts = q.material_cost + q.machine_cost + q.post_cost + q.setup_cost + q.risk_cost
    assert q.client_price > q.maker_price > parts * Decimal("0.99")
    assert q.client_price == q.client_price.quantize(Decimal("0.01"))
    assert q.maker_price + q.platform_fee == q.client_price


def test_infill_increases_price():
    p1 = billing.quote(50000, 9000, 50, PLA, MK3, billing.PrintSettings(infill=0.1)).client_price
    p2 = billing.quote(50000, 9000, 50, PLA, MK3, billing.PrintSettings(infill=0.6)).client_price
    assert p2 > p1


def test_quantity_discount_bounded():
    t = billing.Tariff()
    assert billing.quantity_discount(1, t) == 0
    assert billing.quantity_discount(10, t) == pytest.approx(0.05 * math.log(10))
    assert billing.quantity_discount(10_000, t) == t.max_discount


def test_setup_share_reduces_price():
    s = billing.PrintSettings()
    alone = billing.quote(8000, 2400, 20, PLA, MK3, s, setup_share=1.0).client_price
    nested = billing.quote(8000, 2400, 20, PLA, MK3, s, setup_share=0.2).client_price
    assert nested < alone


def test_failure_rate_risk_component():
    s = billing.PrintSettings()
    q = billing.quote(24000, 5200, 40, PLA, MK3, s)
    base = q.material_cost + q.machine_cost + q.post_cost + q.setup_cost
    assert q.risk_cost == pytest.approx(base * Decimal(MK3.failure_rate / (1 - MK3.failure_rate)), abs=Decimal("0.02"))


def test_incompatible_material():
    with pytest.raises(ValueError):
        billing.quote(1000, 600, 10, RESIN, MK3, billing.PrintSettings())


def test_min_order():
    q = billing.quote(10, 30, 2, PLA, MK3, billing.PrintSettings(post_minutes=0))
    assert q.client_price >= Decimal("50.00") - Decimal("0.01")


def test_allocate_setup_sums_to_one():
    shares = billing.allocate_setup([100, 300, 600])
    assert sum(shares) == pytest.approx(1.0)
    assert shares == pytest.approx([0.1, 0.3, 0.6])


def test_ledger_payment_settlement_balanced():
    led = billing.Ledger()
    q = billing.quote(24000, 5200, 40, PLA, MK3, billing.PrintSettings())
    led.capture_payment("o1", "c1", q)
    assert led.order_escrow("o1") > 0
    led.settle("o1", "m1", q)
    assert led.order_escrow("o1") == 0
    assert led.balance("maker:m1") == q.maker_price
    assert led.total() == 0
    assert led.balance("platform") > 0


def test_ledger_refund():
    led = billing.Ledger()
    q = billing.quote(24000, 5200, 40, PLA, MK3, billing.PrintSettings())
    led.capture_payment("o2", "c1", q)
    led.refund("o2", "c1")
    assert led.order_escrow("o2") == 0
    assert led.total() == 0


# -------------------------------------------------------------- нестинг
def _parts(n, seed=1, key=("FDM", "PLA")):
    rnd = random.Random(seed)
    return [nesting.Part(f"p{i}", f"o{i % 7}", rnd.uniform(10, 90), rnd.uniform(10, 90),
                         rnd.uniform(5, 150), key) for i in range(n)]


def test_maxrects_no_overlap_and_all_placed():
    parts = _parts(60)
    plates, rej = nesting.nest_maxrects(parts, 250, 210, 210, gap=5)
    assert not rej
    assert sum(len(p.placements) for p in plates) == 60
    for pl in plates:
        assert nesting.check_no_overlap(pl, gap=5)


def test_maxrects_not_worse_than_shelf():
    for seed in range(5):
        parts = _parts(80, seed)
        a, _ = nesting.nest_maxrects(parts, 250, 210, 210)
        b, _ = nesting.nest_shelf(parts, 250, 210, 210)
        assert len(a) <= len(b)


def test_too_high_part_rejected():
    p = nesting.Part("big", "o", 50, 50, 300)
    plates, rej = nesting.nest_maxrects([p], 250, 210, 210)
    assert rej == [p] and plates == []


def test_rotation_needed():
    p = nesting.Part("long", "o", 180, 230, 10)  # не влазить без повороту на 250x210 ... з поворотом влазить
    plates, rej = nesting.nest_maxrects([p], 250, 210, 210, gap=0, margin=0)
    assert not rej and plates[0].placements[0].rotated


def test_priority_first_plate():
    parts = _parts(50)
    urgent = nesting.Part("u", "ou", 20, 20, 20, parts[0].key, priority=1)
    plates, _ = nesting.nest_maxrects(parts + [urgent], 250, 210, 210)
    assert any(pl.part.id == "u" for pl in plates[0].placements)


# ----------------------------------------------------------- диспетчеризація
def _fleet():
    return [
        dispatch.Printer("A", "FDM", frozenset({"PLA", "PETG"}), 250, 210, 210, 1.0, 18),
        dispatch.Printer("B", "FDM", frozenset({"PLA"}), 220, 220, 250, 1.6, 25),
        dispatch.Printer("C", "FDM", frozenset({"PETG"}), 300, 300, 300, 0.8, 15),
        dispatch.Printer("D", "SLA", frozenset({"RESIN_STD"}), 127, 80, 150, 1.0, 35),
    ]


def test_dispatch_compatibility():
    b = [dispatch.Batch("b1", "SLA", "RESIN_STD", 100, 70, 50, 3.0),
         dispatch.Batch("b2", "FDM", "PETG", 280, 280, 100, 5.0)]
    res, un = dispatch.dispatch_eft(_fleet(), b)
    assert res["b1"][0] == "D" and res["b2"][0] == "C" and not un


def test_dispatch_unassignable():
    b = [dispatch.Batch("x", "FDM", "ABS", 100, 100, 100, 1.0)]
    res, un = dispatch.dispatch_eft(_fleet(), b)
    assert not res and un == b


def test_eft_better_makespan_than_round_robin():
    rnd = random.Random(7)
    batches = [dispatch.Batch(f"b{i}", "FDM", "PLA", 200, 200, 100, rnd.uniform(1, 12)) for i in range(30)]
    eft, _ = dispatch.dispatch_eft(_fleet(), batches)
    rr, _ = dispatch.dispatch_round_robin(_fleet(), batches)
    assert dispatch.metrics(_fleet(), eft)["makespan_h"] <= dispatch.metrics(_fleet(), rr)["makespan_h"]


# ------------------------------------------------------------------ FSM
def test_fsm_happy_path():
    f = OrderFSM()
    for s in (S.QUOTED, S.PAID, S.QUEUED, S.PRINTING, S.QC, S.SHIPPED, S.COMPLETED):
        f.go(s)
    assert f.state == S.COMPLETED


def test_fsm_reprint_after_failure():
    f = OrderFSM(S.PRINTING).go(S.QUEUED).go(S.PRINTING)
    assert f.history == [S.PRINTING, S.QUEUED, S.PRINTING]


def test_fsm_forbidden():
    with pytest.raises(TransitionError):
        OrderFSM().go(S.PRINTING)
