from decimal import Decimal as D
from django.core.exceptions import ValidationError
from django.db import IntegrityError
from django.test import TestCase, override_settings
from apps.inventory.models import Material, StockTransaction
from .models import Customer, Vehicle, Invoice
from .services import issue_invoice

@override_settings(BUSINESS_STATE_CODE="33")
class BillingTests(TestCase):
    def setUp(self):
        self.m = Material.objects.create(name="Oil", code="O1", selling_price=D("100.05"), gst_rate=18)
        StockTransaction.objects.create(material=self.m, kind="OPENING", quantity=5)
        self.c = Customer.objects.create(name="A", mobile="9", state_code="33")
        self.v = Vehicle.objects.create(customer=self.c, registration="tn 01 a 1", make_model="X")

    def draft(self, qty, state="33"):
        inv = Invoice.objects.create(customer=self.c, vehicle=self.v, place_of_supply=state, discount=10)
        inv.items.create(material=self.m, quantity=qty, price=1)
        inv.items.create(description="Labour", quantity=1, price=500)
        return inv

    def test_intra_state_and_repeat_submit(self):
        inv = issue_invoice(self.draft(2).pk)
        issue_invoice(inv.pk)
        self.m.refresh_from_db()
        self.assertEqual(self.m.stock, 3)
        self.assertEqual(inv.taxable, D("690.10"))
        self.assertEqual(inv.total, inv.taxable + inv.cgst + inv.sgst)
        self.assertTrue(inv.number.endswith("-0001"))

    def test_inter_state(self):
        inv = issue_invoice(self.draft(1, "29").pk)
        self.assertEqual((inv.cgst, inv.sgst), (0, 0))
        self.assertGreater(inv.igst, 0)

    def test_insufficient_stock_rolls_back(self):
        inv = self.draft(9)
        with self.assertRaises(ValidationError):
            issue_invoice(inv.pk)
        inv.refresh_from_db()
        self.m.refresh_from_db()
        self.assertIsNone(inv.number)
        self.assertEqual(self.m.stock, 5)

    def test_duplicate_name(self):
        with self.assertRaises(IntegrityError):
            Material.objects.create(name="OIL", code="O2", selling_price=1, gst_rate=0)

    def test_preview_issue_and_pdf(self):
        from django.contrib.auth.models import User
        self.client.force_login(User.objects.create_user("u"))
        data = {"token": "t", "vehicle": self.v.pk, "place": "33", "discount": "0", "material": str(self.m.pk),
                "description": "", "hsn": "", "quantity": "1", "price": "1", "gst": "0", "item_discount": "0"}
        self.assertContains(self.client.post("/bill/new/", {**data, "preview": 1}), "DRAFT")
        self.assertFalse(Invoice.objects.exists())
        self.client.post("/bill/new/", data)
        self.client.post("/bill/new/", data)
        inv = Invoice.objects.get()
        for url in ("/", f"/bill/{inv.pk}/"):
            self.assertContains(self.client.get(url), inv.number)
        self.assertEqual(self.client.get(f"/bill/{inv.pk}/pdf/").content[:4], b"%PDF")

    def test_stock_and_customer_pages(self):
        from django.contrib.auth.models import User
        self.client.force_login(User.objects.create_user("s"))
        data = {"code": "F1", "name": "Filter", "cost": "50", "selling_price": "80", "gst_rate": "18", "discount": "2", "min_stock": "1", "add_quantity": "4"}
        self.assertEqual(self.client.post("/stock/", data).status_code, 302)
        self.assertEqual(Material.objects.get(code="F1").stock, 4)
        self.assertContains(self.client.post("/stock/", {**data, "code": "F2", "name": "FILTER"}), "already exists")
        self.client.post("/customers/", {"name": "Ravi", "vehicle_no": "tn 30 b 2", "description": "Brake noise"})
        self.assertContains(self.client.get("/customers/"), "TN30B2")
        self.assertContains(self.client.get("/bill/new/"), 'id="find"')

    def test_invoice_frame_is_escaped(self):
        from django.contrib.auth.models import User
        self.client.force_login(User.objects.create_user("f"))
        inv = issue_invoice(self.draft(1).pk)
        self.assertContains(self.client.get(f"/bill/{inv.pk}/"), 'srcdoc="&lt;!doctype html&gt;')

    def test_stock_edit_delete_and_users(self):
        from django.contrib.auth.models import User
        self.client.force_login(User.objects.create_user("plain"))
        self.assertEqual(self.client.get("/users/").status_code, 403)
        data = {"code": "O1", "name": "Oil", "cost": "1", "selling_price": "100", "gst_rate": "18", "discount": "0", "min_stock": "0"}
        self.client.post(f"/stock/?edit={self.m.pk}", {**data, "add_quantity": "8", "seen": "5"})
        self.m.refresh_from_db()
        self.assertEqual(self.m.stock, 8)
        issue_invoice(self.draft(1).pk)
        self.client.post("/stock/", {"delete": self.m.pk})
        self.assertTrue(Material.objects.filter(pk=self.m.pk).exists())
        spare = Material.objects.create(name="Spare", code="S", selling_price=1, gst_rate=0)
        self.client.post("/stock/", {"delete": spare.pk})
        self.assertFalse(Material.objects.filter(pk=spare.pk).exists())
        self.client.force_login(User.objects.create_superuser("boss", "", "longpassword1"))
        self.client.post("/users/", {"username": "staff1", "password": "longpassword2", "is_active": "on"})
        self.assertTrue(User.objects.get(username="staff1").check_password("longpassword2"))
        self.assertContains(self.client.get(f"/customers/?edit={self.v.pk}"), self.v.registration)

    def test_whole_quantity_and_words(self):
        from .views import rupees
        with self.assertRaises(ValidationError):
            issue_invoice(self.draft(D("1.008")).pk)
        self.assertEqual(rupees(D("123456.50")), "Rupees One Lakh Twenty Three Thousand Four Hundred Fifty Six and Fifty Paise Only")
