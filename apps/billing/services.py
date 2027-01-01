from decimal import Decimal, ROUND_HALF_UP
from django.conf import settings
from django.core.exceptions import ValidationError
from django.db import transaction
from django.utils import timezone
from apps.inventory.models import StockTransaction
from .models import Invoice, InvoiceSequence

def r(value):
    return value.quantize(Decimal("0.01"), rounding=ROUND_HALF_UP)

def financial_year(day):
    start = day.year if day.month >= 4 else day.year - 1
    return f"{start}-{(start + 1) % 100:02d}"

@transaction.atomic
def issue_invoice(pk):
    inv = Invoice.objects.select_for_update().get(pk=pk)
    if inv.number:
        return inv  # repeat submission: nothing changes
    if not settings.BUSINESS_STATE_CODE:
        raise ValidationError("Set BUSINESS_STATE_CODE.")
    lines = list(inv.items.select_related("material").order_by("material_id", "pk"))
    if not lines:
        raise ValidationError("Add at least one item.")
    for x in lines:
        if x.material:  # database price and tax always win
            m = x.material
            x.description, x.hsn_sac, x.price, x.gst_rate = m.name, m.hsn_code, m.selling_price, m.gst_rate
            if not m.is_active:
                raise ValidationError(f"{m.name} is inactive.")
        if not x.description or x.quantity <= 0:
            raise ValidationError("Each item needs a description and a positive quantity.")
        if x.quantity % 1:
            raise ValidationError("Quantity must be a whole number.")
        x.taxable = r(x.quantity * x.price) - x.discount
        if x.taxable < 0:
            raise ValidationError("Item discount exceeds line amount.")
    base = sum(x.taxable for x in lines)
    if inv.discount > base:
        raise ValidationError("Invoice discount exceeds amount.")
    running = allocated = Decimal("0")
    inter = inv.place_of_supply != settings.BUSINESS_STATE_CODE
    inv.date = timezone.localdate()
    year = financial_year(inv.date)
    InvoiceSequence.objects.get_or_create(financial_year=year)
    seq = InvoiceSequence.objects.select_for_update().get(financial_year=year)
    seq.last_number += 1
    seq.save()
    inv.number = f"ASC-{year}-{seq.last_number:04d}"
    inv.taxable = inv.cgst = inv.sgst = inv.igst = Decimal("0")
    for x in lines:
        running += x.taxable
        share = r(inv.discount * running / base) - allocated if base else Decimal("0")
        allocated += share
        x.taxable -= share
        x.gst = r(x.taxable * x.gst_rate / 100)
        x.save()
        inv.taxable += x.taxable
        if inter:
            inv.igst += x.gst
        else:
            half = r(x.gst / 2)
            inv.cgst += half
            inv.sgst += x.gst - half
        if x.material:
            StockTransaction.objects.create(material=x.material, kind="SALE", quantity=-x.quantity, reference=inv.number)
    inv.total = inv.taxable + inv.cgst + inv.sgst + inv.igst
    c = inv.customer
    inv.customer_snapshot = {"name": c.name, "mobile": c.mobile, "address": c.address, "gstin": c.gstin, "vehicle": inv.vehicle.registration}
    inv.save()
    return inv
