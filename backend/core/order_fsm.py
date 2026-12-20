"""Скінченний автомат життєвого циклу замовлення."""
from __future__ import annotations

from enum import Enum


class S(str, Enum):
    DRAFT = "draft"              # чернетка, моделі завантажуються
    QUOTED = "quoted"            # розраховано вартість
    PAID = "paid"                # оплачено, кошти в escrow
    QUEUED = "queued"            # розміщено в пакеті нестингу, призначено принтер
    PRINTING = "printing"
    QC = "quality_check"         # контроль якості виробником
    SHIPPED = "shipped"
    COMPLETED = "completed"      # отримання підтверджено, виплати проведено
    CANCELLED = "cancelled"
    REFUNDED = "refunded"
    DISPUTE = "dispute"


TRANSITIONS = {
    S.DRAFT: {S.QUOTED, S.CANCELLED},
    S.QUOTED: {S.PAID, S.DRAFT, S.CANCELLED},
    S.PAID: {S.QUEUED, S.REFUNDED},
    S.QUEUED: {S.PRINTING, S.REFUNDED, S.PAID},       # PAID - повторний нестинг
    S.PRINTING: {S.QC, S.QUEUED},                     # QUEUED - брак, передрук
    S.QC: {S.SHIPPED, S.QUEUED},
    S.SHIPPED: {S.COMPLETED, S.DISPUTE},
    S.DISPUTE: {S.COMPLETED, S.REFUNDED, S.QUEUED},
    S.COMPLETED: set(),
    S.CANCELLED: set(),
    S.REFUNDED: set(),
}


class TransitionError(RuntimeError):
    pass


class OrderFSM:
    def __init__(self, state: S = S.DRAFT):
        self.state = state
        self.history = [state]

    def can(self, target: S) -> bool:
        return target in TRANSITIONS[self.state]

    def go(self, target: S):
        if not self.can(target):
            raise TransitionError(f"Перехід {self.state.value} -> {target.value} заборонено")
        self.state = target
        self.history.append(target)
        return self
