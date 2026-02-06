from decimal import Decimal

from django.contrib.auth import logout
from django.contrib.auth.decorators import login_required, user_passes_test
from django.db.models import Sum
from django.http import HttpResponse
from django.shortcuts import render, redirect, get_object_or_404

from reportlab.pdfgen import canvas

from .models import Product, Bill, BillItem
from .forms import ProductForm


# ==================================================
# ACCESS CONTROL
# ==================================================
def admin_only(user):
    return user.is_superuser


# ==================================================
# AUTH
# ==================================================
def logout_view(request):
    logout(request)
    return redirect('/login/')


# ==================================================
# DASHBOARD
# ==================================================
from django.db.models.functions import TruncDate

@login_required
@user_passes_test(admin_only)
def dashboard(request):
    total_products = Product.objects.count()
    total_bills = Bill.objects.count()
    total_sales = Bill.objects.aggregate(Sum('total'))['total__sum'] or 0
    low_stock = Product.objects.filter(quantity__lt=5)

    # 🔥 DAILY SALES DATA (last 7 days)
    sales_data = (
        Bill.objects
        .annotate(day=TruncDate('date'))
        .values('day')
        .annotate(total=Sum('total'))
        .order_by('day')
    )

    labels = [str(item['day']) for item in sales_data]
    values = [float(item['total']) for item in sales_data]

    context = {
        'total_products': total_products,
        'total_bills': total_bills,
        'total_sales': total_sales,
        'low_stock': low_stock,
        'labels': labels,
        'values': values,
    }
    return render(request, 'store/dashboard.html', context)


# ==================================================
# PRODUCT MANAGEMENT
# ==================================================
@login_required
@user_passes_test(admin_only)
def add_product(request):
    if request.method == 'POST':
        form = ProductForm(request.POST)
        if form.is_valid():
            name = form.cleaned_data['name']
            rate = form.cleaned_data['rate']
            price = form.cleaned_data['price']
            quantity = form.cleaned_data['quantity']

            # SMART MERGE LOGIC
            product = Product.objects.filter(name=name, rate=rate).first()
            if product:
                product.quantity += quantity
                product.price = price
                product.save()
            else:
                form.save()

            return redirect('view_products')
    else:
        form = ProductForm()

    return render(request, 'store/add_product.html', {'form': form})


@login_required
@user_passes_test(admin_only)
def view_products(request):
    query = request.GET.get('q')
    products = Product.objects.filter(name__icontains=query) if query else Product.objects.all()

    return render(request, 'store/view_products.html', {
        'products': products,
        'query': query
    })


@login_required
@user_passes_test(admin_only)
def edit_product(request, pk):
    product = get_object_or_404(Product, pk=pk)

    if request.method == 'POST':
        form = ProductForm(request.POST, instance=product)
        if form.is_valid():
            form.save()
            return redirect('view_products')
    else:
        form = ProductForm(instance=product)

    return render(request, 'store/edit_product.html', {
        'form': form,
        'product': product
    })


# ==================================================
# BILLING (SESSION CART)
# ==================================================
@login_required
@user_passes_test(admin_only)
def create_bill(request):
    cart = request.session.get('cart', {})
    products = Product.objects.all()

    if request.method == 'POST':
        product_id = request.POST.get('product')
        quantity = int(request.POST.get('quantity'))

        product = get_object_or_404(Product, id=product_id)

        if quantity > product.quantity:
            return render(request, 'store/create_bill.html', {
                'products': products,
                'cart': cart,
                'error': 'Insufficient stock'
            })

        # ADD / UPDATE CART ITEM
        if str(product_id) in cart:
            cart[str(product_id)]['quantity'] += quantity
            cart[str(product_id)]['total'] = float(
                cart[str(product_id)]['quantity'] * product.price
            )
        else:
            cart[str(product_id)] = {
                'name': product.name,
                'price': float(product.price),   # IMPORTANT
                'quantity': quantity,
                'total': float(product.price * quantity)
            }

        request.session['cart'] = cart
        request.session.modified = True
        return redirect('create_bill')

    # CALCULATE TOTALS
    subtotal = sum(item['total'] for item in cart.values())
    gst = round(subtotal * 0.18, 2)
    total = round(subtotal + gst, 2)

    return render(request, 'store/create_bill.html', {
        'products': products,
        'cart': cart,
        'subtotal': subtotal,
        'gst': gst,
        'total': total
    })


@login_required
@user_passes_test(admin_only)
def remove_from_bill(request, product_id):
    cart = request.session.get('cart', {})
    cart.pop(str(product_id), None)
    request.session['cart'] = cart
    request.session.modified = True
    return redirect('create_bill')


@login_required
@user_passes_test(admin_only)
def update_quantity(request, product_id):
    if request.method == 'POST':
        cart = request.session.get('cart', {})
        new_qty = int(request.POST.get('quantity'))

        if str(product_id) in cart:
            product = Product.objects.get(id=product_id)
            if new_qty <= product.quantity:
                cart[str(product_id)]['quantity'] = new_qty
                cart[str(product_id)]['total'] = float(product.price * new_qty)

        request.session['cart'] = cart
        request.session.modified = True

    return redirect('create_bill')


# ==================================================
# FINAL BILL GENERATION
# ==================================================
@login_required
@user_passes_test(admin_only)
def generate_bill(request):
    cart = request.session.get('cart', {})
    if not cart:
        return redirect('create_bill')

    customer_name = request.POST.get('customer_name')
    mobile_no = request.POST.get('mobile_no')

    if not customer_name or not mobile_no:
        return redirect('create_bill')

    subtotal = sum(Decimal(str(item['total'])) for item in cart.values())
    gst = subtotal * Decimal('0.18')
    total = subtotal + gst

    bill = Bill.objects.create(
        customer_name=customer_name,
        mobile_no=mobile_no,
        subtotal=subtotal,
        gst=gst,
        total=total
    )

    for pid, item in cart.items():
        product = Product.objects.get(id=pid)

        BillItem.objects.create(
            bill=bill,
            product=product,
            quantity=item['quantity'],
            price=item['price'],
            total=item['total']
        )

        product.quantity -= item['quantity']
        product.save()

    request.session['cart'] = {}
    return redirect('bill_detail', bill.id)


# ==================================================
# BILL HISTORY
# ==================================================
@login_required
@user_passes_test(admin_only)
def bill_detail(request, bill_no):
    bill = get_object_or_404(Bill, id=bill_no)
    return render(request, 'store/bill_detail.html', {'bill': bill})


@login_required
@user_passes_test(admin_only)
def old_bills(request):
    name = request.GET.get('name')
    mobile = request.GET.get('mobile')

    bills = Bill.objects.all().order_by('-date')

    if name:
        bills = bills.filter(customer_name__icontains=name)

    if mobile:
        bills = bills.filter(mobile_no__icontains=mobile)

    return render(request, 'store/old_bills.html', {
        'bills': bills,
        'name': name,
        'mobile': mobile,
    })



@login_required
@user_passes_test(admin_only)
def delete_bill(request, bill_no):
    bill = get_object_or_404(Bill, id=bill_no)

    # RESTORE STOCK
    for item in bill.items.all():
        product = item.product
        product.quantity += item.quantity
        product.save()

    bill.delete()
    return redirect('old_bills')


# ==================================================
# PDF INVOICE
# ==================================================
from reportlab.lib.pagesizes import A4
from reportlab.lib.units import mm
from reportlab.lib import colors
from reportlab.platypus import (
    SimpleDocTemplate, Paragraph, Table, TableStyle, Spacer
)
from reportlab.lib.styles import getSampleStyleSheet
from django.http import HttpResponse
from django.shortcuts import get_object_or_404

@login_required
@user_passes_test(admin_only)
def bill_pdf(request, bill_no):
    bill = get_object_or_404(Bill, id=bill_no)

    response = HttpResponse(content_type='application/pdf')
    response['Content-Disposition'] = f'attachment; filename="Invoice_{bill.id}.pdf"'

    doc = SimpleDocTemplate(
        response,
        pagesize=A4,
        rightMargin=20,
        leftMargin=20,
        topMargin=20,
        bottomMargin=20
    )

    styles = getSampleStyleSheet()
    elements = []

    # ==========================
    # HEADER
    # ==========================
    elements.append(Paragraph(
        "<b>ELECTRONIC SHOP</b><br/>"
        "Electronic Components & Accessories<br/>"
        "Raj Garande<br/>"
        "Mobile: 7666638403",
        styles['Title']
    ))

    elements.append(Spacer(1, 12))

    # ==========================
    # BILL + CUSTOMER DETAILS
    # ==========================
    details_table = Table([
        ["Invoice No:   ", str(bill.id), "Date:", bill.date.strftime("%d-%m-%Y")],
        [" Name: ", bill.customer_name, "Mobile:", bill.mobile_no],
    ], colWidths=[70, 180, 50, 120])

    details_table.setStyle(TableStyle([
        ('GRID', (0,0), (-1,-1), 0.5, colors.black),
        ('BACKGROUND', (0,0), (-1,0), colors.whitesmoke),
        ('VALIGN', (0,0), (-1,-1), 'MIDDLE'),
    ]))

    elements.append(details_table)
    elements.append(Spacer(1, 15))

    # ==========================
    # ITEMS TABLE
    # ==========================
    item_data = [
        ["Sr No", "Product", "Qty", "Price (₹)", "Total (₹)"]
    ]

    for i, item in enumerate(bill.items.all(), start=1):
        item_data.append([
            i,
            item.product.name,
            item.quantity,
            f"{item.price:.2f}",
            f"{item.total:.2f}"
        ])

    items_table = Table(item_data, colWidths=[40, 200, 50, 80, 80])

    items_table.setStyle(TableStyle([
        ('GRID', (0,0), (-1,-1), 0.5, colors.black),
        ('BACKGROUND', (0,0), (-1,0), colors.lightgrey),
        ('ALIGN', (2,1), (-1,-1), 'CENTER'),
        ('ALIGN', (3,1), (-1,-1), 'RIGHT'),
    ]))

    elements.append(items_table)
    elements.append(Spacer(1, 15))

    # ==========================
    # TOTALS SECTION
    # ==========================
    totals_table = Table([
        ["Subtotal", f"₹ {bill.subtotal:.2f}"],
        ["GST (18%)", f"₹ {bill.gst:.2f}"],
        ["Grand Total", f"₹ {bill.total:.2f}"],
    ], colWidths=[300, 150])

    totals_table.setStyle(TableStyle([
        ('GRID', (0,0), (-1,-1), 0.5, colors.black),
        ('BACKGROUND', (0,-1), (-1,-1), colors.lightgrey),
        ('ALIGN', (1,0), (-1,-1), 'RIGHT'),
        ('FONT', (0,-1), (-1,-1), 'Helvetica-Bold'),
    ]))

    elements.append(totals_table)
    elements.append(Spacer(1, 20))

    # ==========================
    # FOOTER
    # ==========================
    elements.append(Paragraph(
        "Thank you for shopping with us!<br/>"
        "<i>This is a computer-generated invoice.</i>",
        styles['Normal']
    ))

    doc.build(elements)
    return response



@login_required
@user_passes_test(admin_only)
def edit_bill(request, bill_id):
    bill = get_object_or_404(Bill, id=bill_id)

    # 🔥 MARK EDIT MODE
    request.session['edit_bill_id'] = bill.id

    # 🔥 RESTORE STOCK FIRST
    for item in bill.items.all():
        product = item.product
        product.quantity += item.quantity
        product.save()

    # 🔥 LOAD BILL ITEMS INTO SESSION CART
    cart = {}
    for item in bill.items.all():
        cart[str(item.product.id)] = {
            'name': item.product.name,
            'price': float(item.price),
            'quantity': item.quantity,
            'total': float(item.total),
        }

    request.session['cart'] = cart
    request.session.modified = True

    return redirect('create_bill')

@login_required
@user_passes_test(admin_only)
def update_bill(request, bill_id):
    bill = get_object_or_404(Bill, id=bill_id)
    cart = request.session.get('cart', {})

    if not cart:
        return redirect('create_bill')

    customer_name = request.POST.get('customer_name', '').strip()
    mobile_no = request.POST.get('mobile_no', '').strip()

    # 🔥 DELETE OLD ITEMS (stock already restored)
    bill.items.all().delete()

    subtotal = sum(Decimal(str(item['total'])) for item in cart.values())
    gst = subtotal * Decimal('0.18')
    total = subtotal + gst

    # 🔥 UPDATE SAME BILL (NO NEW BILL)
    bill.customer_name = customer_name
    bill.mobile_no = mobile_no
    bill.subtotal = subtotal
    bill.gst = gst
    bill.total = total
    bill.save()

    # 🔥 ADD UPDATED ITEMS + REDUCE STOCK
    for pid, item in cart.items():
        product = Product.objects.get(id=pid)

        BillItem.objects.create(
            bill=bill,
            product=product,
            quantity=item['quantity'],
            price=item['price'],
            total=item['total']
        )

        product.quantity -= item['quantity']
        product.save()

    # 🔥 CLEAR SESSION FLAGS
    request.session.pop('cart', None)
    request.session.pop('edit_bill_id', None)

    return redirect('bill_detail', bill.id)
