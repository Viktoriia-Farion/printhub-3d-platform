"""Сервісний шар замовлень: аналіз моделей, котирування, нестинг, планування."""
from __future__ import annotations

from collections import defaultdict
from datetime import timedelta
from decimal import Decimal

from django.conf import settings
from django.db import transaction
from django.utils import timezone

from apps.printers.models import Printer
from core import billing, dispatch, nesting, stl
from core.order_fsm import S

from .models import Batch, BatchItem, Order, OrderItem


def tariff() -> billing.Tariff:
    return billing.Tariff(**settings.PRINTHUB_TARIFF)


def reference_profile(technology: str) -> billing.PrinterProfile:
    """Еталонний профіль для попереднього розрахунку (медіана мережі)."""
    qs = Printer.objects.filter(technology=technology).exclude(status=Printer.Status.OFFLINE)
    printers = sorted(qs, key=lambda p: float(p.hourly_rate))
    if not printers:
        raise ValueError(f"У мережі немає принтерів технології {technology}")
    return printers[len(printers) // 2].to_profile()


def analyze_item(item: OrderItem) -> None:
    item.model_file.seek(0)
    m = stl.analyze(item.model_file.read())
    item.volume_mm3, item.area_mm2 = m.volume_mm3, m.area_mm2
    item.size_x, item.size_y, item.size_z = m.size_mm
    item.watertight = m.is_watertight_hint
    item.save()


def quote_item(item: OrderItem, setup_share: float = 1.0) -> billing.Quote:
    s = billing.PrintSettings(layer_height=item.layer_height, infill=item.infill, quantity=item.quantity)
    q = billing.quote(item.volume_mm3, item.area_mm2, item.size_z, item.material.to_core(),
                      reference_profile(item.material.technology), s, tariff(), setup_share)
    item.quote = {k: str(v) for k, v in q.__dict__.items() if k != "breakdown"} | q.breakdown
    item.price = q.client_price
    item.save(update_fields=["quote", "price"])
    return q


@transaction.atomic
def quote_order(order: Order) -> Decimal:
    total = Decimal("0")
    for item in order.items.select_related("material"):
        if item.volume_mm3 is None:
            analyze_item(item)
        total += quote_item(item).client_price
    order.total = total
    order.save(update_fields=["total"])
    if order.status == S.DRAFT.value:
        order.transition(S.QUOTED)
    return total


def _backlog_hours(printer: Printer) -> float:
    now = timezone.now()
    last = printer.batches.filter(status__in=["planned", "printing"]).order_by("-planned_end").first()
    if not last or not last.planned_end:
        return 0.0
    return max(0.0, (last.planned_end - now).total_seconds() / 3600)


@transaction.atomic
def run_nesting_cycle() -> list[Batch]:
    """Групує оплачені позиції, виконує нестинг та призначає пакети принтерам."""
    cfg = settings.PRINTHUB_NESTING
    items = (OrderItem.objects.select_related("order", "material")
             .filter(order__status=S.PAID.value).select_for_update(of=("self",)))
    parts_by_key = defaultdict(list)
    item_map = {}
    for it in items:
        item_map[it.pk] = it
        for c in range(it.quantity):
            parts_by_key[it.compat_key()].append(nesting.Part(
                f"{it.pk}:{c}", str(it.order_id), it.size_x, it.size_y, it.size_z,
                it.compat_key(), int(it.order.urgent)))
    printers = list(Printer.objects.prefetch_related("loaded_materials")
                    .exclude(status__in=[Printer.Status.OFFLINE, Printer.Status.MAINTENANCE]))
    created = []
    for key, parts in parts_by_key.items():
        tech, material_code = key[0], key[1]
        cands = [p for p in printers if p.technology == tech
                 and material_code in {m.code for m in p.loaded_materials.all()}]
        if not cands:
            continue
        # платформа - найменша серед сумісних принтерів (гарантує фізичну сумісність пакета)
        W = min(p.build_x for p in cands)
        D = min(p.build_y for p in cands)
        H = min(p.build_z for p in cands)
        plates, _rejected = nesting.nest_maxrects(parts, W, D, H, cfg["gap_mm"], cfg["allow_rotate"], cfg["margin_mm"])
        dp = [p.to_dispatch(_backlog_hours(p)) for p in cands]
        ref = reference_profile(tech)
        batches_core, plate_by_id = [], {}
        for i, pl in enumerate(plates):
            hours = sum(_part_hours(item_map[int(pp.part.id.split(":")[0])], ref) for pp in pl.placements)
            hours += ref.setup_minutes / 60
            bid = f"{key}-{i}"
            batches_core.append(dispatch.Batch(bid, tech, material_code, W, D, pl.max_height, hours,
                                               max(pp.part.priority for pp in pl.placements)))
            plate_by_id[bid] = pl
        assignment, _ = dispatch.dispatch_eft(dp, batches_core)
        now = timezone.now()
        for b in batches_core:
            if b.id not in assignment:
                continue
            pid, start, end = assignment[b.id]
            pl = plate_by_id[b.id]
            shares = billing.allocate_setup([pp.w * pp.d for pp in pl.placements])
            batch = Batch.objects.create(
                printer_id=int(pid), material=item_map[int(pl.placements[0].part.id.split(":")[0])].material,
                layout={"W": pl.W, "D": pl.D, "items": [
                    {"id": pp.part.id, "x": pp.x, "y": pp.y, "w": pp.w, "d": pp.d, "rot": pp.rotated}
                    for pp in pl.placements]},
                utilization=pl.utilization, est_hours=b.hours,
                planned_start=now + timedelta(hours=start), planned_end=now + timedelta(hours=end))
            for pp, sh in zip(pl.placements, shares):
                item_id, copy_idx = map(int, pp.part.id.split(":"))
                BatchItem.objects.create(batch=batch, order_item_id=item_id, copy_index=copy_idx,
                                         x=pp.x, y=pp.y, rotated=pp.rotated, setup_share=sh)
            created.append(batch)
    # замовлення, всі позиції яких розміщено, переходять у чергу
    for order in Order.objects.filter(status=S.PAID.value):
        if all(it.batch_items.count() == it.quantity for it in order.items.all()):
            order.transition(S.QUEUED, note="Розміщено в пакетах друку")
    return created


def _part_hours(item: OrderItem, ref: billing.PrinterProfile) -> float:
    s = billing.PrintSettings(layer_height=item.layer_height, infill=item.infill)
    v = billing.effective_volume_mm3(item.volume_mm3, item.area_mm2, s)
    return billing.print_time_h(v, item.size_z, ref, s)
