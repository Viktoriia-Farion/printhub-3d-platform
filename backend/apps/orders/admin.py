from django.contrib import admin

from .models import Batch, BatchItem, Order, OrderEvent, OrderItem


class OrderItemInline(admin.TabularInline):
    model = OrderItem
    extra = 0


class OrderEventInline(admin.TabularInline):
    model = OrderEvent
    extra = 0
    readonly_fields = ("status", "actor", "note", "created_at")


@admin.register(Order)
class OrderAdmin(admin.ModelAdmin):
    list_display = ("id", "client", "status", "total", "urgent", "created_at")
    list_filter = ("status", "urgent")
    inlines = [OrderItemInline, OrderEventInline]


class BatchItemInline(admin.TabularInline):
    model = BatchItem
    extra = 0


@admin.register(Batch)
class BatchAdmin(admin.ModelAdmin):
    list_display = ("id", "printer", "material", "utilization", "est_hours", "planned_start", "status")
    list_filter = ("status",)
    inlines = [BatchItemInline]
