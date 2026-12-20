from django.db import models


class Technology(models.TextChoices):
    FDM = "FDM", "FDM (екструзія пластику)"
    SLA = "SLA", "SLA/MSLA (фотополімер)"


class Material(models.Model):
    code = models.CharField(max_length=32, unique=True)
    name = models.CharField(max_length=64)
    technology = models.CharField(max_length=8, choices=Technology.choices)
    density_g_cm3 = models.FloatField()
    price_per_kg = models.DecimalField(max_digits=8, decimal_places=2)
    waste_factor = models.FloatField(default=0.05)
    colors = models.JSONField(default=list, blank=True)
    is_active = models.BooleanField(default=True)

    def __str__(self):
        return f"{self.name} ({self.technology})"

    def to_core(self):
        from core.billing import Material as M
        return M(self.code, self.technology, self.density_g_cm3, float(self.price_per_kg), self.waste_factor)
