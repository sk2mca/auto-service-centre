from django.contrib import admin
from .models import Material, StockTransaction

@admin.register(Material)
class MaterialAdmin(admin.ModelAdmin):
    list_display = ("code", "name", "selling_price", "gst_rate", "stock", "low_stock", "is_active")
    search_fields = ("name", "code")
    readonly_fields = ("stock",)

    @admin.display(boolean=True)
    def low_stock(self, m):
        return m.stock <= m.min_stock

    def has_delete_permission(self, request, obj=None):
        return False

@admin.register(StockTransaction)
class StockAdmin(admin.ModelAdmin):
    list_display = ("created_at", "material", "kind", "quantity", "reference")
    autocomplete_fields = ("material",)

    def has_change_permission(self, request, obj=None):
        return False

    def has_delete_permission(self, request, obj=None):
        return False
