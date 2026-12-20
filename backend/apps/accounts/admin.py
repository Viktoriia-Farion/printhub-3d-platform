from django.contrib import admin
from django.contrib.auth.admin import UserAdmin

from .models import User


@admin.register(User)
class PrintHubUserAdmin(UserAdmin):
    fieldsets = UserAdmin.fieldsets + (("PrintHub", {"fields": ("role", "phone", "city", "iban", "rating")}),)
    add_fieldsets = UserAdmin.add_fieldsets + (("PrintHub", {"fields": ("role",)}),)
    list_display = ("username", "email", "role", "is_staff")
    list_filter = ("role", "is_staff")
