from django.conf import settings
from django.db import models

from apps.catalog.models import Material, Technology


class Printer(models.Model):
    class Status(models.TextChoices):
        ONLINE = "online", "Доступний"
        BUSY = "busy", "Друкує"
        MAINTENANCE = "maintenance", "Обслуговування"
        OFFLINE = "offline", "Недоступний"

    owner = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.CASCADE, related_name="printers")
    name = models.CharField(max_length=64)
    model = models.CharField(max_length=64)
    technology = models.CharField(max_length=8, choices=Technology.choices)
    build_x = models.FloatField()
    build_y = models.FloatField()
    build_z = models.FloatField()
    flow_mm3_s = models.FloatField(help_text="Ефективна об'ємна продуктивність")
    speed_factor = models.FloatField(default=1.0)
    hourly_rate = models.DecimalField(max_digits=7, decimal_places=2)
    setup_minutes = models.PositiveIntegerField(default=10)
    failure_rate = models.FloatField(default=0.04)
    loaded_materials = models.ManyToManyField(Material, blank=True)
    status = models.CharField(max_length=16, choices=Status.choices, default=Status.ONLINE)
    last_heartbeat = models.DateTimeField(null=True, blank=True)

    class Meta:
        indexes = [models.Index(fields=["technology", "status"])]

    def __str__(self):
        return f"{self.name} [{self.owner}]"

    def to_profile(self):
        from core.billing import PrinterProfile
        return PrinterProfile(self.model, self.technology, self.build_x, self.build_y, self.build_z,
                              self.flow_mm3_s, float(self.hourly_rate), self.setup_minutes, self.failure_rate)

    def to_dispatch(self, backlog_h=0.0):
        from core.dispatch import Printer as P
        return P(str(self.pk), self.technology, frozenset(m.code for m in self.loaded_materials.all()),
                 self.build_x, self.build_y, self.build_z, self.speed_factor, float(self.hourly_rate),
                 backlog_h, self.status in (self.Status.ONLINE, self.Status.BUSY))
