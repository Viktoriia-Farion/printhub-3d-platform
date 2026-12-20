import uuid

from django.conf import settings
from django.db import models

from apps.catalog.models import Material
from apps.printers.models import Printer
from core.order_fsm import S, TRANSITIONS, TransitionError


class Order(models.Model):
    Status = models.TextChoices("Status", [(s.name, s.value) for s in S])

    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    client = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.PROTECT, related_name="orders")
    status = models.CharField(max_length=20, default=S.DRAFT.value)
    urgent = models.BooleanField(default=False)
    delivery_address = models.CharField(max_length=255, blank=True)
    total = models.DecimalField(max_digits=10, decimal_places=2, default=0)
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ["-created_at"]

    def transition(self, target: S, actor=None, note=""):
        current = S(self.status)
        if target not in TRANSITIONS[current]:
            raise TransitionError(f"{current.value} -> {target.value}")
        self.status = target.value
        self.save(update_fields=["status", "updated_at"])
        OrderEvent.objects.create(order=self, status=target.value, actor=actor, note=note)


class OrderItem(models.Model):
    order = models.ForeignKey(Order, on_delete=models.CASCADE, related_name="items")
    model_file = models.FileField(upload_to="models/%Y/%m/")
    file_name = models.CharField(max_length=255)
    material = models.ForeignKey(Material, on_delete=models.PROTECT)
    color = models.CharField(max_length=32, blank=True)
    layer_height = models.FloatField(default=0.2)
    infill = models.FloatField(default=0.2)
    quantity = models.PositiveIntegerField(default=1)
    # метрики сітки (заповнюються після аналізу STL)
    volume_mm3 = models.FloatField(null=True)
    area_mm2 = models.FloatField(null=True)
    size_x = models.FloatField(null=True)
    size_y = models.FloatField(null=True)
    size_z = models.FloatField(null=True)
    watertight = models.BooleanField(default=True)
    quote = models.JSONField(default=dict, blank=True)
    price = models.DecimalField(max_digits=10, decimal_places=2, default=0)

    def compat_key(self):
        return (self.material.technology, self.material.code, self.color, round(self.layer_height, 2))


class OrderEvent(models.Model):
    order = models.ForeignKey(Order, on_delete=models.CASCADE, related_name="events")
    status = models.CharField(max_length=20)
    actor = models.ForeignKey(settings.AUTH_USER_MODEL, null=True, on_delete=models.SET_NULL)
    note = models.CharField(max_length=255, blank=True)
    created_at = models.DateTimeField(auto_now_add=True)


class Batch(models.Model):
    """Пакет друку - одна платформа після нестингу."""

    class Status(models.TextChoices):
        PLANNED = "planned", "Заплановано"
        PRINTING = "printing", "Друкується"
        DONE = "done", "Надруковано"
        FAILED = "failed", "Брак"

    printer = models.ForeignKey(Printer, on_delete=models.PROTECT, related_name="batches")
    material = models.ForeignKey(Material, on_delete=models.PROTECT)
    layout = models.JSONField(default=dict)          # координати деталей на платформі
    utilization = models.FloatField(default=0)
    est_hours = models.FloatField(default=0)
    planned_start = models.DateTimeField(null=True)
    planned_end = models.DateTimeField(null=True)
    status = models.CharField(max_length=16, choices=Status.choices, default=Status.PLANNED)
    gcode = models.FileField(upload_to="gcode/", blank=True)


class BatchItem(models.Model):
    batch = models.ForeignKey(Batch, on_delete=models.CASCADE, related_name="items")
    order_item = models.ForeignKey(OrderItem, on_delete=models.CASCADE, related_name="batch_items")
    copy_index = models.PositiveIntegerField(default=0)
    x = models.FloatField()
    y = models.FloatField()
    rotated = models.BooleanField(default=False)
    setup_share = models.FloatField(default=0)
