from django.contrib import admin

from .models import Invoice, LedgerEntry, Payment, Payout


@admin.register(LedgerEntry)
class LedgerEntryAdmin(admin.ModelAdmin):
    list_display = ("created_at", "order", "debit", "credit", "amount", "memo")
    search_fields = ("debit", "credit", "memo")


admin.site.register(Payment)
admin.site.register(Payout)
admin.site.register(Invoice)
