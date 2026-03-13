from django.contrib.auth.models import User
from django.conf import settings
from django.db import models
from decimal import Decimal
import uuid

class Product(models.Model):
    name = models.CharField(max_length=200, unique=True)
    @property
    def total_quantity(self):
        return sum(rate.quantity for rate in self.rates.all())

    def __str__(self):
        return self.name

class ProductRate(models.Model):
    product = models.ForeignKey(
        Product,
        on_delete=models.CASCADE,
        related_name="rates"
    )

    rate = models.DecimalField(max_digits=10, decimal_places=2)   # Buying Price
    price = models.DecimalField(max_digits=10, decimal_places=2)  # Selling Price
    quantity = models.IntegerField()

    created_at = models.DateTimeField(auto_now_add=True)

    def __str__(self):
        return f"{self.product.name} - {self.price}"

class Bill(models.Model):
    customer_name = models.CharField(max_length=200)
    mobile = models.CharField(max_length=15)

    total_amount = models.DecimalField(
        max_digits=12,
        decimal_places=2,
        default=0
    )

    invoice_no = models.CharField(
        max_length=20,
        unique=True,
        null=True,
        blank=True
    )

    created_at = models.DateTimeField(auto_now_add=True)

    def save(self, *args, **kwargs):

        if not self.invoice_no:
            last_bill = Bill.objects.exclude(
                invoice_no__isnull=True
            ).order_by("-id").first()

            if last_bill and last_bill.invoice_no:
                last_number = int(last_bill.invoice_no.split("-")[1])
                new_number = last_number + 1
            else:
                new_number = 1

            self.invoice_no = f"BILL-{new_number:04d}"

        super().save(*args, **kwargs)

    def update_total(self):
        total = sum(item.total for item in self.items.all())
        self.total_amount = total
        self.save(update_fields=["total_amount"])

    def __str__(self):
        return self.invoice_no

class BillItem(models.Model):
    bill = models.ForeignKey(
        Bill,
        on_delete=models.CASCADE,
        related_name="items"
    )

    product = models.ForeignKey(Product, on_delete=models.CASCADE)
    rate = models.ForeignKey(ProductRate, on_delete=models.CASCADE)

    quantity = models.PositiveIntegerField()
    price = models.DecimalField(max_digits=10, decimal_places=2)

    @property
    def total(self):
        return self.quantity * self.price

class CompanySettings(models.Model):
    company_name = models.CharField(max_length=200)
    gst_number = models.CharField(max_length=50)
    phone = models.CharField(max_length=20)
    address = models.TextField()

    logo = models.ImageField(upload_to="company_logo/", null=True, blank=True)
    digital_signature = models.ImageField(upload_to="signatures/", null=True, blank=True)

    def __str__(self):
        return self.company_name
