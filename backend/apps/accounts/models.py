from django.contrib.auth.models import AbstractUser
from django.db import models


class User(AbstractUser):
    class Role(models.TextChoices):
        CLIENT = "client", "Замовник"
        MAKER = "maker", "Виробник (власник принтерів)"
        ADMIN = "admin", "Адміністратор"

    role = models.CharField(max_length=16, choices=Role.choices, default=Role.CLIENT)
    phone = models.CharField(max_length=20, blank=True)
    city = models.CharField(max_length=64, blank=True)
    iban = models.CharField("IBAN для виплат", max_length=34, blank=True)
    rating = models.DecimalField(max_digits=3, decimal_places=2, default=5)

    @property
    def is_maker(self):
        return self.role == self.Role.MAKER
