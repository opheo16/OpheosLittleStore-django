from django.shortcuts import render
from store.models import Product


def home(request):
    products = Product.objects.all().filter(is_available=True)

    context = {
        'products': products,
    }
    return render(request, 'home.html', context)


def csrf_failure(request, reason=''):
    return render(
        request,
        '403_csrf.html',
        {'reason': reason},
        status=403,
    )
