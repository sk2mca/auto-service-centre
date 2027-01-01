from django.core.exceptions import ValidationError
from django.db import models
from apps.inventory.models import Material, POSITIVE

def money(**kw):
    return models.DecimalField(max_digits=12, decimal_places=2, default=0, validators=POSITIVE, **kw)

class Customer(models.Model):
    name = models.CharField(max_length=150)
    mobile = models.CharField(max_length=15, blank=True, db_index=True)
    address = models.TextField(blank=True)
    state_code = models.CharField(max_length=2)
    gstin = models.CharField(max_length=15, blank=True)

    def __str__(self):
        return f"{self.name} ({self.mobile})"

class Vehicle(models.Model):
    customer = models.ForeignKey(Customer, on_delete=models.PROTECT)
    registration = models.CharField(max_length=15, unique=True)
    make_model = models.CharField(max_length=100, blank=True)
    description = models.TextField(blank=True)

    def save(self, *args, **kwargs):
        self.registration = "".join(self.registration.split()).upper()
        super().save(*args, **kwargs)

    def clean(self):
        self.registration = "".join(self.registration.split()).upper()

    def __str__(self):
        return self.registration

class InvoiceSequence(models.Model):
    financial_year = models.CharField(max_length=7, unique=True)
    last_number = models.PositiveIntegerField(default=0)

class Invoice(models.Model):
    number = models.CharField(max_length=30, unique=True, null=True, editable=False)
    customer = models.ForeignKey(Customer, on_delete=models.PROTECT)
    vehicle = models.ForeignKey(Vehicle, on_delete=models.PROTECT)
    place_of_supply = models.CharField("Place of supply (state code)", max_length=2)
    discount = money()
    date = models.DateField(null=True, editable=False)
    customer_snapshot = models.JSONField(default=dict, editable=False)
    taxable = money(editable=False)
    cgst = money(editable=False)
    sgst = money(editable=False)
    igst = money(editable=False)
    total = money(editable=False)

    def clean(self):
        if self.vehicle_id and self.customer_id and self.vehicle.customer_id != self.customer_id:
            raise ValidationError("Vehicle does not belong to this customer.")

    def __str__(self):
        return self.number or f"Draft {self.pk}"

class InvoiceItem(models.Model):
    invoice = models.ForeignKey(Invoice, on_delete=models.CASCADE, related_name="items")
    material = models.ForeignKey(Material, on_delete=models.PROTECT, null=True, blank=True,
        help_text="Leave empty for service or custom lines")
    description = models.CharField(max_length=200, blank=True)
    hsn_sac = models.CharField(max_length=8, blank=True)
    quantity = models.DecimalField(max_digits=10, decimal_places=3, validators=POSITIVE)
    price = money()
    gst_rate = models.DecimalField(max_digits=5, decimal_places=2, default=18, validators=POSITIVE)
    discount = money()
    taxable = money(editable=False)
    gst = money(editable=False)
