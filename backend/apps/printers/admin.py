from django.contrib import admin

from .models import Printer


@admin.register(Printer)
class PrinterAdmin(admin.ModelAdmin):
    list_display = ("name", "owner", "technology", "build_x", "build_y", "build_z", "hourly_rate", "status")
    list_filter = ("technology", "status")
    filter_horizontal = ("loaded_materials",)
