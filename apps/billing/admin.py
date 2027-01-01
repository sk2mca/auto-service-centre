from django.contrib import admin, messages
from django.core.exceptions import ValidationError
from .models import Customer, Vehicle, Invoice, InvoiceItem
from .services import issue_invoice

@admin.register(Customer)
class CustomerAdmin(admin.ModelAdmin):
    list_display = ("name", "mobile", "state_code")
    search_fields = ("name", "mobile")

@admin.register(Vehicle)
class VehicleAdmin(admin.ModelAdmin):
    list_display = ("registration", "make_model", "customer")
    search_fields = ("registration", "customer__name")
    autocomplete_fields = ("customer",)

class Locked:
    def has_change_permission(self, request, obj=None):
        return not (obj and obj.number)

    def has_delete_permission(self, request, obj=None):
        return not (obj and obj.number)

class ItemInline(Locked, admin.TabularInline):
    model = InvoiceItem
    extra = 1
    autocomplete_fields = ("material",)
    readonly_fields = ("taxable", "gst")

    def has_add_permission(self, request, obj=None):
        return not (obj and obj.number)

@admin.register(Invoice)
class InvoiceAdmin(Locked, admin.ModelAdmin):
    inlines = [ItemInline]
    list_display = ("__str__", "date", "customer", "vehicle", "total")
    search_fields = ("number", "customer__name", "customer__mobile", "vehicle__registration")
    autocomplete_fields = ("customer", "vehicle")
    readonly_fields = ("number", "date", "taxable", "cgst", "sgst", "igst", "total")
    actions = ["issue"]

    def get_actions(self, request):
        actions = super().get_actions(request)
        actions.pop("delete_selected", None)
        return actions

    @admin.action(description="Issue selected invoices")
    def issue(self, request, queryset):
        for inv in queryset:
            try:
                self.message_user(request, f"Issued {issue_invoice(inv.pk).number}")
            except ValidationError as e:
                self.message_user(request, f"{inv}: {e.messages[0]}", messages.ERROR)
