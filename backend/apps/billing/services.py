"""Фінансові операції: оплата (LiqPay), escrow, виплати, повернення."""
from __future__ import annotations

import base64
import hashlib
import json
from datetime import timedelta
from decimal import Decimal

from django.conf import settings
from django.db import transaction
from django.db.models import Sum
from django.utils import timezone

from apps.orders.models import Order
from core.order_fsm import S

from .models import LedgerEntry, Payment, Payout


def liqpay_signature(data_b64: str) -> str:
    raw = (settings.LIQPAY_PRIVATE_KEY + data_b64 + settings.LIQPAY_PRIVATE_KEY).encode()
    return base64.b64encode(hashlib.sha1(raw).digest()).decode()


def checkout_payload(order: Order) -> dict:
    params = {
        "public_key": settings.LIQPAY_PUBLIC_KEY, "version": "3", "action": "pay",
        "amount": str(order.total), "currency": "UAH",
        "description": f"Замовлення 3D-друку {order.id}", "order_id": str(order.id),
        "server_url": "/api/payments/liqpay/callback/",
    }
    data = base64.b64encode(json.dumps(params).encode()).decode()
    return {"data": data, "signature": liqpay_signature(data)}


def post(order, debit, credit, amount, memo):
    LedgerEntry.objects.create(order=order, debit=debit, credit=credit, amount=amount, memo=memo)


def escrow_balance(order: Order) -> Decimal:
    d = order.ledger.filter(debit="escrow").aggregate(s=Sum("amount"))["s"] or Decimal(0)
    c = order.ledger.filter(credit="escrow").aggregate(s=Sum("amount"))["s"] or Decimal(0)
    return d - c


@transaction.atomic
def handle_liqpay_callback(data_b64: str, signature: str) -> Payment:
    if liqpay_signature(data_b64) != signature:
        raise PermissionError("Невірний підпис LiqPay")
    payload = json.loads(base64.b64decode(data_b64))
    order = Order.objects.select_for_update().get(pk=payload["order_id"])
    payment, created = Payment.objects.get_or_create(
        external_id=str(payload["payment_id"]),
        defaults={"order": order, "amount": Decimal(str(payload["amount"])), "raw": payload})
    if not created:            # ідемпотентність: повторний callback ігнорується
        return payment
    if payload.get("status") in ("success", "sandbox") and Decimal(str(payload["amount"])) == order.total:
        fee = (order.total * Decimal(str(settings.PRINTHUB_TARIFF["payment_fee"]))).quantize(Decimal("0.01"))
        post(order, "escrow", f"client:{order.client_id}", order.total - fee, "оплата (escrow)")
        post(order, "gateway", f"client:{order.client_id}", fee, "комісія шлюзу")
        payment.status = Payment.Status.SUCCESS
        order.transition(S.PAID, note=f"LiqPay {payment.external_id}")
    else:
        payment.status = Payment.Status.FAILED
    payment.save()
    return payment


@transaction.atomic
def complete_order(order: Order):
    """Підтвердження отримання: нарахування виплат виробникам пропорційно їх частці."""
    held = escrow_balance(order)
    shares = {}
    for it in order.items.prefetch_related("batch_items__batch__printer"):
        maker_price = Decimal(it.quote["maker_price"])
        for bi in it.batch_items.all():
            maker = bi.batch.printer.owner_id
            shares[maker] = shares.get(maker, Decimal(0)) + maker_price / it.quantity
    paid = Decimal(0)
    release = timezone.now() + timedelta(days=settings.PAYOUT_HOLD_DAYS)
    for maker, amount in shares.items():
        amount = amount.quantize(Decimal("0.01"))
        post(order, f"maker:{maker}", "escrow", amount, "виплата виробнику")
        Payout.objects.create(maker_id=maker, order=order, amount=amount, release_at=release)
        paid += amount
    if held - paid > 0:
        post(order, "platform", "escrow", held - paid, "комісія платформи")
    order.transition(S.COMPLETED)


@transaction.atomic
def refund_order(order: Order, reason=""):
    held = escrow_balance(order)
    if held > 0:
        post(order, f"client:{order.client_id}", "escrow", held, f"повернення: {reason}")
    order.transition(S.REFUNDED, note=reason)
