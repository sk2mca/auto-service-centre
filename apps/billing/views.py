from django.contrib import messages
from django.contrib.auth import update_session_auth_hash
from django.contrib.auth.models import User
from django.contrib.auth.password_validation import validate_password
from django.core.exceptions import PermissionDenied
from datetime import timedelta
from decimal import Decimal, InvalidOperation
from django import forms
from django.conf import settings
from django.contrib.auth.decorators import login_required
from django.core.exceptions import ValidationError
from django.db import transaction
from django.db.models import Q, Sum
from django.http import HttpResponse
from django.shortcuts import get_object_or_404, redirect, render
from django.template.loader import render_to_string
from django.utils import timezone
from apps.inventory.models import Material, StockTransaction
from .models import Customer, Vehicle, Invoice, InvoiceItem
from .services import issue_invoice

def words(n):
    ones = ("Zero One Two Three Four Five Six Seven Eight Nine Ten Eleven Twelve Thirteen Fourteen Fifteen Sixteen Seventeen Eighteen Nineteen").split()
    tens = "Twenty Thirty Forty Fifty Sixty Seventy Eighty Ninety".split()
    if n < 20:
        return ones[n]
    if n < 100:
        return tens[n // 10 - 2] + (f" {ones[n % 10]}" if n % 10 else "")
    for size, name in ((10**7, "Crore"), (10**5, "Lakh"), (1000, "Thousand"), (100, "Hundred")):
        if n >= size:
            return f"{words(n // size)} {name}" + (f" {words(n % size)}" if n % size else "")

def rupees(amount):
    whole, paise = divmod(int(amount * 100), 100)
    return f"Rupees {words(whole)}" + (f" and {words(paise)} Paise" if paise else "") + " Only"

def context(inv):
    rows = [(x, (x.quantity * x.price).quantize(Decimal("0.01"), "ROUND_HALF_UP") - x.taxable) for x in inv.items.order_by("pk")]
    for x, _ in rows:
        x.line_total = x.taxable + x.gst
    return {"words": rupees(inv.total), "inv": inv, "rows": rows, "biz": settings.BUSINESS}

@login_required
def home(request):
    q = request.GET.get("q", "").strip()
    issued = Invoice.objects.filter(number__isnull=False)
    found = issued.select_related("customer", "vehicle").order_by("-pk")
    if q:
        found = found.filter(Q(number__icontains=q) | Q(customer__name__icontains=q) | Q(customer__mobile__icontains=q) | Q(vehicle__registration__icontains=q))
    today = issued.filter(date=timezone.localdate()).aggregate(t=Sum("total"))["t"] or 0
    low = [m for m in Material.objects.filter(is_active=True).order_by("stock") if m.stock <= m.min_stock]
    days = [timezone.localdate() - timedelta(days=n) for n in range(6, -1, -1)]
    sums = dict(issued.filter(date__gte=days[0]).values_list("date").annotate(t=Sum("total")))
    peak = max(sums.values(), default=0) or 1
    week = [(d, sums.get(d, 0), int(sums.get(d, 0) * 130 / peak)) for d in days]
    return render(request, "home.html", {"invoices": found[:50], "q": q, "today": today, "count": issued.count(),
        "low": low, "week": week, "vehicles": Vehicle.objects.count()})

def number(value):
    try:
        d = Decimal(value or "0")
    except InvalidOperation:
        raise ValidationError("Enter valid numbers.")
    if not d.is_finite() or d < 0:
        raise ValidationError("Numbers cannot be negative.")
    return d

def build(post):
    vehicle = Vehicle.objects.select_related("customer").filter(pk=post.get("vehicle") or None).first()
    if not vehicle:
        raise ValidationError("Choose a vehicle.")
    inv = Invoice.objects.create(customer=vehicle.customer, vehicle=vehicle,
        place_of_supply=post.get("place", "")[:2], discount=number(post.get("discount")))
    names = ("material", "description", "hsn", "quantity", "price", "gst", "item_discount")
    for m, desc, hsn, qty, price, gst, disc in zip(*(post.getlist(n) for n in names)):
        if m or desc.strip():
            item = InvoiceItem(invoice=inv, material_id=m or None, description=desc.strip(), hsn_sac=hsn,
                quantity=number(qty), price=number(price), gst_rate=number(gst), discount=number(disc))
            item.full_clean(exclude=["taxable", "gst"])
            item.save()
    return issue_invoice(inv.pk)

@login_required
def new_bill(request):
    error, preview = "", None
    if request.method == "POST":
        token, done = request.POST.get("token"), request.session.get("done", {})
        if token in done:
            return redirect("bill", done[token])
        try:
            with transaction.atomic():
                inv = build(request.POST)
                if "preview" in request.POST:
                    inv.number = "DRAFT"
                    preview = render_to_string("invoice_doc.html", context(inv))
                    transaction.set_rollback(True)  # nothing is saved
            if not preview:
                request.session["done"] = {**done, token: inv.pk}
                return redirect("bill", inv.pk)
        except ValidationError as e:
            error = " ".join(e.messages)
    keys = ("material", "description", "hsn", "quantity", "price", "gst", "item_discount")
    lines = [dict(zip(keys, v)) for v in zip(*(request.POST.getlist(k) for k in keys))]
    return render(request, "new_bill.html", {"vehicles": Vehicle.objects.select_related("customer"),
        "materials": Material.objects.filter(is_active=True), "lines": lines, "error": error, "preview": preview,
        "open": bool(preview), "token": request.POST.get("token") or timezone.now().timestamp(), "home_state": settings.BUSINESS_STATE_CODE})

def issued(pk):
    return get_object_or_404(Invoice, pk=pk, number__isnull=False)

@login_required
def bill(request, pk):
    inv = issued(pk)
    return render(request, "bill.html", {"inv": inv, "doc": render_to_string("invoice_doc.html", context(inv))})

@login_required
def pdf(request, pk):
    from weasyprint import HTML
    inv = issued(pk)
    data = HTML(string=render_to_string("invoice_doc.html", context(inv))).write_pdf()
    return HttpResponse(data, content_type="application/pdf", headers={"Content-Disposition": f'attachment; filename="{inv.number}.pdf"'})

class MaterialForm(forms.ModelForm):
    add_quantity = forms.DecimalField(label="Add stock quantity", min_value=0, required=False, max_digits=9, decimal_places=0)

    class Meta:
        model = Material
        fields = ["code", "name", "hsn_code", "cost", "selling_price", "gst_rate", "discount", "min_stock"]
        labels = {"code": "Identification code", "selling_price": "Price (before GST)", "gst_rate": "GST % (split as CGST + SGST)"}

@login_required
def stock(request):
    if request.method == "POST" and request.POST.get("delete"):
        with transaction.atomic():
            m = get_object_or_404(Material.objects.select_for_update(), pk=request.POST["delete"])
            if InvoiceItem.objects.filter(material=m).exists():
                messages.error(request, f"{m.name} is used in a bill, so it cannot be deleted.")
            else:
                StockTransaction.objects.filter(material=m).delete()
                m.delete()
                messages.success(request, "Material deleted.")
        return redirect("stock")
    edit = request.GET.get("edit", "")
    obj = get_object_or_404(Material, pk=edit) if edit.isdigit() else None
    seen = number(request.POST.get("seen")) if request.method == "POST" else (obj.stock if obj else 0)
    form = MaterialForm(request.POST or None, instance=obj, initial={"add_quantity": int(obj.stock)} if obj else None)
    form.fields["add_quantity"].label = "Available stock" if obj else "Opening stock"
    if form.is_valid():
        try:
            with transaction.atomic():
                m = form.save(commit=False)
                if obj:
                    m.save(update_fields=[*MaterialForm.Meta.fields, "updated_at"])
                else:
                    m.save()
                qty = form.cleaned_data["add_quantity"]
                change = None if qty is None else qty - (seen if obj else 0)
                if change:
                    StockTransaction.objects.create(material=m, kind="ADJUSTMENT" if obj else "OPENING", quantity=change)
            messages.success(request, "Material saved.")
            return redirect("stock")
        except ValidationError as e:
            form.add_error(None, e)
    q = request.GET.get("q", "").strip()
    items = Material.objects.filter(Q(name__icontains=q) | Q(code__icontains=q)).order_by("name")
    return render(request, "stock.html", {"form": form, "items": items, "q": q, "editing": obj, "seen": seen,
        "open": bool(obj) or request.method == "POST"})

class CustomerForm(forms.Form):
    name = forms.CharField(max_length=150)
    vehicle_no = forms.CharField(label="Vehicle number", max_length=15)
    mobile = forms.CharField(label="Mobile (optional)", max_length=15, required=False)
    description = forms.CharField(required=False, widget=forms.Textarea(attrs={"rows": 2}))

    def __init__(self, *args, vehicle=None, **kwargs):
        super().__init__(*args, **kwargs)
        self.vehicle = vehicle

    def clean_vehicle_no(self):
        value = "".join(self.cleaned_data["vehicle_no"].split()).upper()
        if Vehicle.objects.filter(registration=value).exclude(pk=self.vehicle and self.vehicle.pk).exists():
            raise ValidationError("This vehicle number is already registered.")
        return value

@login_required
def customers(request):
    edit = request.GET.get("edit", "")
    v = get_object_or_404(Vehicle.objects.select_related("customer"), pk=edit) if edit.isdigit() else None
    initial = v and {"name": v.customer.name, "vehicle_no": v.registration, "mobile": v.customer.mobile, "description": v.description}
    form = CustomerForm(request.POST or None, vehicle=v, initial=initial)
    if form.is_valid():
        d = form.cleaned_data
        with transaction.atomic():
            if v:
                c = v.customer
                c.name, c.mobile = d["name"], d["mobile"]
                c.save()
            else:
                c = Customer.objects.filter(name__iexact=d["name"], mobile=d["mobile"]).first() if d["mobile"] else None
                c = c or Customer.objects.create(name=d["name"], mobile=d["mobile"], state_code=settings.BUSINESS_STATE_CODE)
                v = Vehicle(customer=c)
            v.registration, v.description = d["vehicle_no"], d["description"]
            v.save()
        messages.success(request, "Vehicle saved.")
        return redirect("customers")
    q = request.GET.get("q", "").strip()
    items = Vehicle.objects.select_related("customer").filter(Q(registration__icontains=q) | Q(customer__name__icontains=q)).order_by("-pk")
    return render(request, "customers.html", {"form": form, "items": items, "q": q, "editing": v if edit else None,
        "open": bool(edit) or request.method == "POST"})

class UserForm(forms.ModelForm):
    password = forms.CharField(widget=forms.PasswordInput, required=False, help_text="Leave empty to keep the current one")

    class Meta:
        model = User
        fields = ["username", "is_active", "is_superuser"]
        labels = {"is_superuser": "Super user"}

    def clean(self):
        data = super().clean()
        if not self.instance.pk and not data.get("password"):
            self.add_error("password", "Enter a password.")
        elif data.get("password"):
            try:
                validate_password(data["password"], self.instance)
            except ValidationError as e:
                self.add_error("password", e)
        return data

@login_required
def users(request):
    if not request.user.is_superuser:
        raise PermissionDenied
    edit = request.GET.get("edit", "")
    obj = get_object_or_404(User, pk=edit) if edit.isdigit() else None
    myself = obj is not None and obj.pk == request.user.pk
    form = UserForm(request.POST or None, instance=obj)
    if myself:
        form.fields["is_active"].disabled = form.fields["is_superuser"].disabled = True
    if form.is_valid():
        user = form.save(commit=False)
        user.is_staff = user.is_superuser
        if form.cleaned_data["password"]:
            user.set_password(form.cleaned_data["password"])
        user.save()
        if myself:
            update_session_auth_hash(request, user)
        messages.success(request, "User saved.")
        return redirect("users")
    return render(request, "users.html", {"form": form, "items": User.objects.order_by("username"), "editing": obj,
        "open": bool(obj) or request.method == "POST"})
