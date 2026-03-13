from django.contrib import admin
from .models import Bill, BillItem, Product, ProductRate

@admin.register(Bill)
class BillAdmin(admin.ModelAdmin):
    list_display = ("id", "customer_name", "mobile", "total_amount", "created_at")
    list_filter = ("created_at",)
    search_fields = ("customer_name", "mobile")

@admin.register(Product)
class ProductAdmin(admin.ModelAdmin):
    list_display = ("name",)
    search_fields = ("name",)

@admin.register(ProductRate)
class ProductRateAdmin(admin.ModelAdmin):
    list_display = ("product", "price", "quantity", "created_at")

@admin.register(BillItem)
class BillItemAdmin(admin.ModelAdmin):
    list_display = ("bill", "product", "quantity", "price", "total")
