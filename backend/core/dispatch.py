"""Розподіл пакетів друку (платформ після нестингу) між принтерами мережі.

Задача - варіант планування на неідентичних паралельних машинах з
обмеженнями сумісності (R | M_j | C_max). Використано жадібну евристику
LPT/EFT: пакети впорядковуються за спаданням тривалості (термінові -
першими), кожен призначається на сумісний принтер з найменшим значенням
цільової функції

    F = C_finish + lambda * cost,

де C_finish - момент завершення пакета на принтері з урахуванням черги,
cost - вартість машинного часу. Для порівняння реалізовано round-robin.
"""
from __future__ import annotations

from dataclasses import dataclass, field


@dataclass
class Printer:
    id: str
    technology: str
    materials: frozenset
    W: float
    D: float
    H: float
    speed: float = 1.0          # відносна продуктивність (1.0 - еталон)
    hourly_rate: float = 30.0
    backlog_h: float = 0.0      # вже наявна черга, год
    online: bool = True
    queue: list = field(default_factory=list)


@dataclass(frozen=True)
class Batch:
    id: str
    technology: str
    material: str
    W: float
    D: float
    H: float
    hours: float          # тривалість на еталонному принтері
    priority: int = 0


def compatible(p: Printer, b: Batch) -> bool:
    return (p.online and p.technology == b.technology and b.material in p.materials
            and b.W <= p.W + 1e-9 and b.D <= p.D + 1e-9 and b.H <= p.H + 1e-9)


def dispatch_eft(printers, batches, lam: float = 0.02):
    """Повертає (assignments, unassigned). assignments: {batch_id: (printer_id, start, end)}"""
    load = {p.id: p.backlog_h for p in printers}
    res, unassigned = {}, []
    for b in sorted(batches, key=lambda b: (-b.priority, -b.hours)):
        best = None
        for p in printers:
            if not compatible(p, b):
                continue
            dur = b.hours / p.speed
            finish = load[p.id] + dur
            score = finish + lam * dur * p.hourly_rate
            if best is None or score < best[0]:
                best = (score, p, load[p.id], finish)
        if best is None:
            unassigned.append(b)
            continue
        _, p, start, finish = best
        load[p.id] = finish
        res[b.id] = (p.id, start, finish)
    return res, unassigned


def dispatch_round_robin(printers, batches):
    load = {p.id: p.backlog_h for p in printers}
    res, unassigned, i = {}, [], 0
    for b in batches:
        comp = [p for p in printers if compatible(p, b)]
        if not comp:
            unassigned.append(b)
            continue
        p = comp[i % len(comp)]
        i += 1
        start = load[p.id]
        load[p.id] = start + b.hours / p.speed
        res[b.id] = (p.id, start, load[p.id])
    return res, unassigned


def metrics(printers, assignments):
    rate = {p.id: p.hourly_rate for p in printers}
    ends = [e for (_, _, e) in assignments.values()]
    cost = sum((e - s) * rate[pid] for (pid, s, e) in assignments.values())
    return {
        "makespan_h": max(ends) if ends else 0.0,
        "mean_completion_h": sum(ends) / len(ends) if ends else 0.0,
        "machine_cost": cost,
    }
