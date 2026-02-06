from django.urls import path
from . import views

urlpatterns = [
    path('', views.dashboard, name='dashboard'),

    # Product
    path('add-product/', views.add_product, name='add_product'),
    path('products/', views.view_products, name='view_products'),
    path('edit-product/<int:pk>/', views.edit_product, name='edit_product'),

    # Billing
    path('create-bill/', views.create_bill, name='create_bill'),
    path('generate-bill/', views.generate_bill, name='generate_bill'),
    path('remove-item/<int:product_id>/', views.remove_from_bill, name='remove_item'),
    path('update-qty/<int:product_id>/', views.update_quantity, name='update_qty'),

    # Bills
    path('bill/<int:bill_no>/', views.bill_detail, name='bill_detail'),
    path('old-bills/', views.old_bills, name='old_bills'),
    path('delete-bill/<int:bill_no>/', views.delete_bill, name='delete_bill'),
    path('bill-pdf/<int:bill_no>/', views.bill_pdf, name='bill_pdf'),

    # Auth
    path('logout/', views.logout_view, name='logout'),
    path('edit-bill/<int:bill_id>/', views.edit_bill, name='edit_bill'),
    path('update-bill/<int:bill_id>/', views.update_bill, name='update_bill'),

]
