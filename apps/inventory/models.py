from decimal import Decimal
from django.core.exceptions import ValidationError
from django.core.validators import MaxValueValidator, MinValueValidator
from django.db import models, transaction
from django.db.models.functions import Lower

POSITIVE = [MinValueValidator(Decimal("0"))]

class Material(models.Model):
    name = models.CharField(max_length=150)
    code = models.CharField(max_length=50, unique=True)
    hsn_code = models.CharField(max_length=8, blank=True)
    cost = models.DecimalField(max_digits=12, decimal_places=2, default=0, validators=POSITIVE)
    discount = models.DecimalField("Discount per unit", max_digits=12, decimal_places=2, default=0, validators=POSITIVE)
    selling_price = models.DecimalField(max_digits=12, decimal_places=2, validators=POSITIVE)
    gst_rate = models.DecimalField(max_digits=5, decimal_places=2, validators=POSITIVE + [MaxValueValidator(100)])
    stock = models.DecimalField(max_digits=12, decimal_places=3, default=0, editable=False)
    min_stock = models.DecimalField(max_digits=12, decimal_places=3, default=0, validators=POSITIVE)
    is_active = models.BooleanField(default=True)
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        constraints = [
            models.UniqueConstraint(Lower("name"), name="material_name_ci_unique", violation_error_message="A material with this name already exists."),
            models.CheckConstraint(condition=models.Q(stock__gte=0), name="material_stock_gte_0"),
            models.CheckConstraint(condition=models.Q(selling_price__gte=0), name="material_price_gte_0")]

    @property
    def half_gst(self):
        return f"{self.gst_rate / 2:.2f}"

    def __str__(self):
        return f"{self.code} - {self.name} (stock {self.stock})"

class StockTransaction(models.Model):
    TYPES = [(x, x.title()) for x in ("OPENING", "PURCHASE", "SALE", "RETURN", "ADJUSTMENT")]
    material = models.ForeignKey(Material, on_delete=models.PROTECT)
    kind = models.CharField(max_length=10, choices=TYPES)
    quantity = models.DecimalField(max_digits=12, decimal_places=3, help_text="Negative reduces stock")
    reference = models.CharField(max_length=100, blank=True)
    created_at = models.DateTimeField(auto_now_add=True)

    def clean(self):
        if self.material_id and self.quantity is not None:
            if self.material.stock + self.quantity < 0:
                raise ValidationError("Insufficient stock.")
            if self.kind in ("OPENING", "PURCHASE", "RETURN") and self.quantity <= 0:
                raise ValidationError("Quantity must be positive.")

    @transaction.atomic
    def save(self, *args, **kwargs):
        if self.pk:
            raise ValidationError("Stock ledger entries cannot be changed.")
        material = Material.objects.select_for_update().get(pk=self.material_id)
        if material.stock + self.quantity < 0:
            raise ValidationError(f"Insufficient stock for {material.name}.")
        material.stock += self.quantity
        material.save(update_fields=["stock", "updated_at"])
        super().save(*args, **kwargs)
