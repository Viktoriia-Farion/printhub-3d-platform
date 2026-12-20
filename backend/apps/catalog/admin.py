from django.contrib import admin

from .models import Material


@admin.register(Material)
class MaterialAdmin(admin.ModelAdmin):
    list_display = ("code", "name", "technology", "density_g_cm3", "price_per_kg", "is_active")
    list_filter = ("technology", "is_active")
