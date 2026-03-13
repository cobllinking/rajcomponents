from django import forms
from .models import Product, ProductRate

class ProductForm(forms.ModelForm):
    class Meta:
        model = Product
        fields = ['name']
        widgets = {
            'name': forms.TextInput(attrs={
                'id': 'product-name',
                'class': 'form-control',
                'placeholder': 'Enter product name'
            })
        }

    def clean_name(self):
        name = self.cleaned_data.get("name")

        # Case-insensitive check
        if Product.objects.filter(name__iexact=name).exists():
            raise forms.ValidationError("⚠ Product already exists!")

        return name

class ProductForm(forms.ModelForm):
    class Meta:
        model = Product
        fields = ["name"]

class ProductRateForm(forms.ModelForm):
    class Meta:
        model = ProductRate
        fields = ["price", "quantity"]   
