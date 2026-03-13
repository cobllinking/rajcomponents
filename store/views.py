import os
import uuid
import json
from decimal import Decimal

from django.conf import settings
from django.contrib import messages
from django.contrib.auth import logout
from django.contrib.auth.decorators import login_required, user_passes_test
from django.db import transaction
from django.db.models import Q, Sum, Min
from django.db.models.functions import TruncDate, Lower
from django.http import JsonResponse, HttpResponse
from django.shortcuts import render, redirect, get_object_or_404
from django.template.loader import get_template
from django.urls import reverse
from .forms import ProductForm, ProductRateForm
from .models import (Bill,BillItem,Product,ProductRate,CompanySettings,)

# ======================================================
# PUBLIC VIEWS
# ======================================================
def public_products(request):
    products = (
        Product.objects
        .prefetch_related("rates")
        .order_by("name")   # 🔠 A to Z
    )
    return render(request, "store/public_products.html", {
        "products": products
    })

# ======================================================
# AUTH
# ======================================================
def admin_only(user):
    return user.is_superuser

def logout_view(request):
    logout(request)
    return redirect("/login/")

# ======================================================
# DASHBOARD
# ======================================================
@login_required
@user_passes_test(admin_only)
def dashboard(request):

    products = Product.objects.prefetch_related("rates")

    total_products = products.count()
    total_bills = Bill.objects.count()
    total_sales = Bill.objects.aggregate(
        Sum("total_amount")
    )["total_amount__sum"] or 0

    # ✅ Use property directly (NO SETTER)
    low_stock = [
        p for p in products
        if p.total_quantity < 5
    ]

    # Sales chart data
    sales_data = (
        Bill.objects
        .annotate(day=TruncDate("created_at"))
        .values("day")
        .annotate(total=Sum("total_amount"))
        .order_by("day")
    )

    labels = [str(i["day"]) for i in sales_data]
    values = [float(i["total"]) for i in sales_data]

    return render(request, "store/dashboard.html", {
        "total_products": total_products,
        "total_bills": total_bills,
        "total_sales": total_sales,
        "low_stock": low_stock,
        "labels": labels,
        "values": values,
    })

# ======================================================
# PRODUCTS
# ======================================================
@login_required
@user_passes_test(admin_only)
def add_product(request):
    form = ProductForm(request.POST or None)

    if form.is_valid():
        form.save()
        return redirect("view_products")

    return render(request, "store/add_product.html", {"form": form})

# Delete Product
@login_required
@user_passes_test(admin_only)
def delete_product(request, product_id):
    product = get_object_or_404(Product, id=product_id)
    product.delete()
    messages.success(request, "🗑️ Product deleted successfully!")
    return redirect("view_products")

# View Products with search
@login_required
@user_passes_test(admin_only)
def view_products(request):
    query = request.GET.get("q", "").strip()

    products = Product.objects.prefetch_related("rates").order_by(Lower("name"))

    if query:
        products = products.filter(
            Q(name__icontains=query)
        ).order_by(Lower("name"))

    context = {
        "products": products,
        "query": query,
    }

    return render(request, "store/view_products.html", context)

# AJAX search for products (returns JSON)
@login_required
@user_passes_test(admin_only)
def product_search_ajax(request):
    query = request.GET.get("q", "")

    products = Product.objects.filter(name__icontains=query).prefetch_related("rates")

    data = []

    for product in products:
        total_qty = sum(rate.quantity for rate in product.rates.all())

        rates_data = []
        for rate in product.rates.all():
            if rate.quantity > 0:
                rates_data.append({
                    "rate": float(rate.rate),
                    "price": float(rate.price),
                    "quantity": rate.quantity,
                    "edit_url": reverse("edit_product_rate", args=[rate.id]),
                    "delete_url": reverse("delete_product_rate", args=[rate.id]),
                })

        data.append({
            "id": product.id,
            "name": product.name,
            "total_quantity": total_qty,
            "add_rate_url": reverse("add_product_rate", args=[product.id]),
            "rates": rates_data
        })

    return JsonResponse(data, safe=False)

# ======================================================
# PRODUCT RATES
# ======================================================
@login_required
@user_passes_test(admin_only)
def add_product_rate(request, product_id):
    product = get_object_or_404(Product, id=product_id)

    if request.method == "POST":
        rate = request.POST.get("rate")
        price = request.POST.get("price")
        quantity = request.POST.get("quantity")

        if not rate or not price or not quantity:
            return render(request, "store/add_rate.html", {
                "product": product,
                "error": "All fields are required"
            })

        # ✅ Just create rate
        ProductRate.objects.create(
            product=product,
            rate=rate,
            price=price,
            quantity=quantity
        )

        return redirect("view_products")

    return render(request, "store/add_rate.html", {"product": product})

# Edit Product Rate
@login_required
@user_passes_test(admin_only)
def edit_product_rate(request, rate_id):
    rate = get_object_or_404(ProductRate, id=rate_id)

    if request.method == "POST":
        rate.rate = request.POST.get("rate")
        rate.price = request.POST.get("price")
        rate.quantity = int(request.POST.get("quantity"))
        rate.save()

        return redirect("view_products")

    return render(request, "store/edit_rate.html", {
        "rate": rate,
        "product": rate.product
    })

# Delete Product Rate
@login_required
@user_passes_test(admin_only)
def delete_product_rate(request, rate_id):
    rate = get_object_or_404(ProductRate, id=rate_id)

    if request.method == "POST":
        rate.delete()
        return redirect("view_products")

    return render(request, "store/delete_rate.html", {
        "rate": rate,
        "product": rate.product
    })


# ======================================================
# PRODUCT RATES API (for AJAX)
# ======================================================
def product_rates_api(request, product_id):
    product = Product.objects.get(id=product_id)
    rates = product.rates.filter(quantity__gt=0)

    data = [
        {
            "price": float(rate.price),
            "quantity": rate.quantity
        }
        for rate in rates
    ]

    return JsonResponse(data, safe=False)

# ======================================================
# BILL CREATE (AJAX SYSTEM)
# ======================================================
@login_required
@transaction.atomic
def create_bill(request):

    products = Product.objects.prefetch_related("rates")

    if request.method == "POST":

        customer_name = request.POST.get("customer_name", "").strip()
        mobile = request.POST.get("mobile", "").strip()
        items_json = request.POST.get("items")

        if not customer_name:
            messages.error(request, "Customer name is required")
            return redirect("create_bill")

        if not items_json:
            messages.error(request, "Add at least one product")
            return redirect("create_bill")

        items = json.loads(items_json)

        bill = Bill.objects.create(
            customer_name=customer_name,
            mobile=mobile,
            total_amount=0
        )

        grand_total = Decimal("0.00")

        for item in items:

            product = get_object_or_404(Product, id=item["product_id"])
            rate = get_object_or_404(
                ProductRate,
                product=product,
                price=Decimal(str(item["price"]))
            )

            qty = int(item["quantity"])

            if rate.quantity < qty:
                messages.error(
                    request,
                    f"Insufficient stock for {product.name}"
                )
                transaction.set_rollback(True)
                return redirect("create_bill")

            item_total = rate.price * qty
            BillItem.objects.create(
                bill=bill,
                product=product,
                rate=rate,
                quantity=qty,
                price=rate.price   # or price from form
            )



            rate.quantity -= qty
            rate.save()

            grand_total += item_total

        bill.total_amount = grand_total
        bill.save()

        messages.success(request, "Bill created successfully")
        return redirect("bill_detail", bill.id)

    return render(request, "store/create_bill.html", {
        "products": products
    })


# ======================================================
# ADD ITEM TO BILL (AJAX)
# ======================================================

CGST_RATE = Decimal("0.09")
SGST_RATE = Decimal("0.09")

@login_required
def add_to_bill(request):
    bill_id = request.session.get("bill_id")
    if not bill_id:
        return JsonResponse({"success": False, "error": "Bill not found"})

    bill = get_object_or_404(Bill, id=bill_id)

    rate = get_object_or_404(ProductRate, id=request.POST.get("rate_id"))
    qty = int(request.POST.get("quantity", 0))

    if qty <= 0:
        return JsonResponse({"success": False, "error": "Invalid quantity"})

    if rate.quantity <= 0:
        return JsonResponse({
            "success": False,
            "error": "Stock not available for this rate"
        })

    item_total = rate.price * qty

    # ✅ Create item
    item = BillItem.objects.create(
        bill=bill,
        product=rate.product,   # ✅ PASS PRODUCT OBJECT
        price=rate.price,
        quantity=qty,
        total_price=item_total
    )

    rate.quantity -= qty
    rate.save()

    # ✅ Update bill totals
    bill.subtotal += item_total
    bill.cgst = bill.subtotal * CGST_RATE
    bill.sgst = bill.subtotal * SGST_RATE
    bill.total_amount = bill.subtotal + bill.cgst + bill.sgst
    bill.save()

    return JsonResponse({
        "success": True,

        # ✅ totals
        "subtotal": float(bill.subtotal),
        "cgst": float(bill.cgst),
        "sgst": float(bill.sgst),
        "total": float(bill.total_amount),

        # ✅ item
        "item": {
            "id": item.id,
            "product": item.product.name,
            "price": float(item.price),
            "quantity": item.quantity,
            "total": float(item.total_price),  # 🔥 IMPORTANT
        }
    })

# ======================================================
# REMOVE BILL ITEM (AJAX)
# ======================================================
@login_required
def remove_bill_item(request, item_id):
    if request.method != "POST":
        return JsonResponse({"success": False}, status=400)

    item = get_object_or_404(BillItem, id=item_id)
    bill = item.bill

    bill.total_amount -= item.total_price
    bill.save()
    item.delete()

    return JsonResponse({
        "success": True,
        "total": float(bill.total_amount)
    })

# ======================================================
# Edit Bill (Complex Logic)
# ======================================================
@login_required
@transaction.atomic
def edit_bill(request, pk):

    bill = get_object_or_404(Bill, pk=pk)
    products = Product.objects.prefetch_related("rates")
    old_items = bill.items.all()   # related_name="items" in BillItem

    if request.method == "POST":

        customer_name = request.POST.get("customer_name", "").strip()
        mobile = request.POST.get("mobile", "").strip()
        items_json = request.POST.get("items")

        if not customer_name:
            messages.error(request, "Customer name is required")
            return redirect("edit_bill", pk=bill.pk)

        if not items_json:
            messages.error(request, "Add at least one product")
            return redirect("edit_bill", pk=bill.pk)

        items = json.loads(items_json)

        # 🔁 STEP 1: RESTORE OLD STOCK
        for old in old_items:
            old.rate.quantity += old.quantity
            old.rate.save()

        # 🔥 STEP 2: DELETE OLD ITEMS
        old_items.delete()

        grand_total = Decimal("0.00")

        # 🔥 STEP 3: SAVE NEW ITEMS
        for item in items:

            product = get_object_or_404(Product, id=item["product_id"])
            rate = get_object_or_404(
                ProductRate,
                product=product,
                price=Decimal(str(item["price"]))
            )

            qty = int(item["quantity"])

            if rate.quantity < qty:
                messages.error(
                    request,
                    f"Insufficient stock for {product.name}"
                )
                transaction.set_rollback(True)
                return redirect("edit_bill", pk=bill.pk)

            item_total = rate.price * qty

            BillItem.objects.create(
                bill=bill,
                product=product,
                rate=rate,
                quantity=qty,
                price=rate.price
            )

            # 🔻 Deduct stock again
            rate.quantity -= qty
            rate.save()

            grand_total += item_total

        # 🔥 STEP 4: UPDATE BILL
        bill.customer_name = customer_name
        bill.mobile = mobile
        bill.total_amount = grand_total
        bill.save()

        messages.success(request, "Bill updated successfully")
        return redirect("bill_detail", bill.pk)

    return render(request, "store/create_bill.html", {
        "bill": bill,
        "products": products
    })


# Update Bill Item Quantity (AJAX)
@login_required
def update_bill_item(request, item_id):
    if request.method != "POST":
        return JsonResponse({"success": False}, status=400)

    item = get_object_or_404(BillItem, id=item_id)
    bill = item.bill

    try:
        new_qty = int(request.POST.get("quantity"))
    except (TypeError, ValueError):
        return JsonResponse({"success": False, "error": "Invalid quantity"})

    if new_qty < 1:
        return JsonResponse({"success": False, "error": "Quantity must be >= 1"})

    bill.total_amount -= item.total_price

    item.quantity = new_qty
    item.total_price = item.price * new_qty
    item.save()

    bill.total_amount += item.total_price
    bill.save()

    return JsonResponse({
        "success": True,
        "item_total": float(item.total_price),
        "bill_total": float(bill.total_amount)
    })

# ======================================================
# Delete Bill
# ======================================================
@login_required
@transaction.atomic
def delete_bill(request, bill_id):
    """
    Delete bill safely and restore stock
    """

    bill = get_object_or_404(Bill, id=bill_id)

    if request.method == "POST":

        for item in bill.items.select_related("rate"):
            rate = item.rate
            rate.quantity += item.quantity
            rate.save()

        bill.delete()

        messages.success(request, "Bill deleted successfully")
        return redirect("bill_list")

    return render(request, "store/delete_bill.html", {
        "bill": bill,
        "items": bill.items.select_related("product")
    })

# ======================================================
# Bill List with Search
# ======================================================
@login_required
@user_passes_test(admin_only)
def bill_list(request):
    query = request.GET.get("q", "")

    bills = Bill.objects.all().order_by("-created_at")

    if query:
        bills = bills.filter(customer_name__icontains=query)

    total_sales = bills.aggregate(Sum("total_amount"))["total_amount__sum"] or 0

    return render(request, "store/bill_list.html", {
        "bills": bills,
        "total_sales": total_sales,
        "query": query
    })

# ======================================================
# Search Product Rates API (AJAX)
# ======================================================
def get_product_rates(request, product_id):
    rates = ProductRate.objects.filter(
        product_id=product_id,
        quantity__gt=0
    ).order_by("-created_at")

    data = []
    for rate in rates:
        data.append({
            "id": rate.id,
            "selling_price": rate.selling_price,
            "quantity": rate.quantity,
        })

    return JsonResponse(data, safe=False)

# Product Rates API (for Bill Creation)
def product_rates(request, product_id):
    rates = ProductRate.objects.filter(product_id=product_id)
    return JsonResponse([
        {
            "id": r.id,
            "price": float(r.price),
            "quantity": r.quantity
        }
        for r in rates
], safe=False)

# Bill Product Search (AJAX)
@login_required
def bill_product_search(request):
    term = request.GET.get("term", "")
    products = Product.objects.filter(name__icontains=term)[:10]
    return JsonResponse(
        [{"id": p.id, "name": p.name} for p in products],
        safe=False
    )

# ======================================================
# Product Search for Public View (AJAX)
# ======================================================
def product_search(request):
    q = request.GET.get("q", "").strip()

    products = Product.objects.prefetch_related("rates").order_by(Lower("name"))

    if q:
        products = products.filter(name__icontains=q)

    data = []

    for product in products:
        rates = []

        for rate in product.rates.all():
            if rate.quantity > 0:
                rates.append({
                    "rate": rate.rate,
                    "price": rate.price,
                    "quantity": rate.quantity,
                    "edit_url": reverse("edit_product_rate", args=[rate.id]),
                    "delete_url": reverse("delete_product_rate", args=[rate.id]),
                })

        data.append({
            "id": product.id,
            "name": product.name,
            "total_quantity": product.total_quantity,
            "add_rate_url": reverse("add_product_rate", args=[product.id]),
            "rates": rates,
        })

    return JsonResponse(data, safe=False)

# ======================================================

# ➕ Add Product
@login_required
@user_passes_test(admin_only)
def add_product(request):
    form = ProductForm(request.POST or None)

    if request.method == "POST":
        if form.is_valid():
            form.save()
            messages.success(request, "✅ Product added successfully!")
            return redirect("view_products")

    return render(request, "store/add_product.html", {"form": form})


# 🔍 Autocomplete (FIXED)
def product_autocomplete(request):
    term = request.GET.get("term", "").strip()

    products = Product.objects.filter(name__icontains=term)[:10]

    data = [
        {"id": p.id, "name": p.name}
        for p in products
    ]
    return JsonResponse(data, safe=False)
# Bill Product Search (AJAX)
@login_required
def bill_product_rates(request, product_id):
    rates = ProductRate.objects.filter(product_id=product_id)
    return JsonResponse([
        {
            "id": r.id,
            "rate": float(r.rate),
            "price": float(r.price),
        } for r in rates
    ], safe=False)


# ✅ Add total_quantity property to Product model (NO DB FIELD)
@property
def total_quantity(self):
    return sum(r.quantity for r in self.rates.all())



@login_required
def bill_detail(request, bill_id):

    bill = get_object_or_404(Bill, id=bill_id)

    # 🔥 ALWAYS LOAD FRESH ITEMS FROM DATABASE
    items = BillItem.objects.filter(bill=bill).select_related("product", "rate")

    subtotal = sum(i.total for i in items)
    cgst = subtotal * Decimal("0.09")
    sgst = subtotal * Decimal("0.09")
    grand_total = subtotal + cgst + sgst

    return render(request, "store/bill_detail.html", {
        "bill": bill,
        "items": items,
        "subtotal": subtotal,
        "cgst": cgst,
        "sgst": sgst,
        "grand_total": grand_total,
    })


import os
from decimal import Decimal
from django.conf import settings
from django.http import HttpResponse
from django.shortcuts import get_object_or_404
from django.template.loader import get_template
from xhtml2pdf import pisa

from .models import Bill, BillItem


def link_callback(uri, rel):
    if uri.startswith(settings.STATIC_URL):
        return os.path.join(settings.STATIC_ROOT, uri.replace(settings.STATIC_URL, ""))
    if uri.startswith(settings.MEDIA_URL):
        return os.path.join(settings.MEDIA_ROOT, uri.replace(settings.MEDIA_URL, ""))
    return uri


def invoice_pdf(request, bill_id):
    bill = get_object_or_404(Bill, id=bill_id)
    items = BillItem.objects.filter(bill=bill)

    subtotal = sum((item.total for item in items), Decimal("0.00"))
    cgst = subtotal * Decimal("0.09")
    sgst = subtotal * Decimal("0.09")
    grand_total = subtotal + cgst + sgst

    company = getattr(bill, "company", None)

    template = get_template("store/invoice.html")
    html = template.render({
        "bill": bill,
        "items": items,
        "subtotal": subtotal,
        "cgst": cgst,
        "sgst": sgst,
        "grand_total": grand_total,
        "company": company,
    })

    response = HttpResponse(content_type="application/pdf")
    response["Content-Disposition"] = (
        f'attachment; filename="Invoice_{bill.invoice_no}.pdf"'
    )

    pisa.CreatePDF(
        html,
        dest=response,
        link_callback=link_callback   # ✅ VERY IMPORTANT
    )

    return response

