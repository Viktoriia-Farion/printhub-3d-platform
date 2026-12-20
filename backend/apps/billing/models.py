from django.conf import settings
from django.db import models

from apps.orders.models import Order


class LedgerEntry(models.Model):
    """Проводка подвійного запису. Записи лише додаються (append-only)."""
    order = models.ForeignKey(Order, on_delete=models.PROTECT, related_name="ledger")
    debit = models.CharField(max_length=64)
    credit = models.CharField(max_length=64)
    amount = models.DecimalField(max_digits=12, decimal_places=2)
    memo = models.CharField(max_length=128, blank=True)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        constraints = [models.CheckConstraint(check=models.Q(amount__gt=0), name="amount_positive")]


class Payment(models.Model):
    class Status(models.TextChoices):
        PENDING = "pending", "Очікує"
        SUCCESS = "success", "Успішно"
        FAILED = "failed", "Помилка"
        REFUNDED = "refunded", "Повернено"

    order = models.ForeignKey(Order, on_delete=models.PROTECT, related_name="payments")
    provider = models.CharField(max_length=16, default="liqpay")
    external_id = models.CharField(max_length=64, unique=True)
    amount = models.DecimalField(max_digits=12, decimal_places=2)
    status = models.CharField(max_length=16, choices=Status.choices, default=Status.PENDING)
    raw = models.JSONField(default=dict)
    created_at = models.DateTimeField(auto_now_add=True)


class Payout(models.Model):
    maker = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.PROTECT, related_name="payouts")
    order = models.ForeignKey(Order, on_delete=models.PROTECT)
    amount = models.DecimalField(max_digits=12, decimal_places=2)
    release_at = models.DateTimeField()
    paid_at = models.DateTimeField(null=True, blank=True)


class Invoice(models.Model):
    order = models.OneToOneField(Order, on_delete=models.PROTECT, related_name="invoice")
    number = models.CharField(max_length=32, unique=True)
    pdf = models.FileField(upload_to="invoices/", blank=True)
    issued_at = models.DateTimeField(auto_now_add=True)
