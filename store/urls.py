from django.urls import path
from django.contrib.auth import views as auth_views
from . import views

urlpatterns = [

    path("", views.public_products, name="public_products"),
    path("login/", auth_views.LoginView.as_view(template_name="store/login.html"), name="login"),
    path("dashboard/", views.dashboard, name="dashboard"),
    path("logout/",auth_views.LogoutView.as_view(next_page="/"),name="logout"),

    path("products/add/", views.add_product, name="add_product"),
    path("products/delete/<int:product_id>/", views.delete_product, name="delete_product"),
    path("products/", views.view_products, name="view_products"),
    path("products/<int:product_id>/add-rate/", views.add_product_rate, name="add_product_rate"),
    path("rate/edit/<int:rate_id>/", views.edit_product_rate, name="edit_product_rate"),
    path("rate/delete/<int:rate_id>/", views.delete_product_rate, name="delete_product_rate"),

    path("products/autocomplete/", views.product_autocomplete, name="product_autocomplete"),
    path("products/search/", views.product_search_ajax, name="product_search_ajax"),
    path("products/<int:product_id>/rates/", views.product_rates_api),
    path("products/<int:product_id>/rates/", views.get_product_rates, name="get_product_rates"),
    path("bill/product-search/", views.bill_product_search, name="bill_product_search"),

    path("bill/create/", views.create_bill, name="create_bill"),
    path("bill/<int:bill_id>/", views.bill_detail, name="bill_detail"),
    path("bill/edit/<int:pk>/", views.edit_bill, name="edit_bill"),
    path("bill/delete/<int:bill_id>/", views.delete_bill, name="delete_bill"),
    path("bills/", views.bill_list, name="bill_list"),
    path('bill/pdf/<int:bill_id>/', views.invoice_pdf, name='invoice_pdf'),


]
