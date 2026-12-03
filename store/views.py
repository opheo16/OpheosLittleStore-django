from django.core.paginator import Paginator
from django.db.models import Q
from django.shortcuts import get_object_or_404, render

from cart.models import CartItem
from category.models import Category
from .models import Product


PRODUCTS_PER_PAGE = 6


def store(request, category_slug=None):
    if category_slug is not None:
        categories = get_object_or_404(Category, slug=category_slug)
        products = Product.objects.filter(category=categories, is_available=True).order_by('id')
    else:
        products = Product.objects.filter(is_available=True).order_by('id')

    product_count = products.count()
    paginator = Paginator(products, PRODUCTS_PER_PAGE)
    page = request.GET.get('page')
    paged_products = paginator.get_page(page)

    context = {
        'products': paged_products,
        'product_count': product_count,
    }
    return render(request, 'store/store.html', context)


def product_detail(request, category_slug, product_slug):
    single_product = get_object_or_404(
        Product,
        category__slug=category_slug,
        slug=product_slug,
        is_available=True,
    )

    colors = single_product.variation_set.colors()
    in_cart = False
    cart_quantity = 0
    cart_colors = []
    session_key = request.session.session_key
    if session_key:
        cart_items = (
            CartItem.objects.filter(
                cart__cart_id=session_key,
                product=single_product,
                is_active=True,
            )
            .prefetch_related('variations')
        )
        if cart_items.exists():
            in_cart = True
            for item in cart_items:
                cart_quantity += item.quantity
                item_colors = [v.variation_value for v in item.variations.all()]
                if item_colors:
                    cart_colors.append(f"{', '.join(item_colors)} ({item.quantity})")

    remaining_stock = max(0, single_product.stock - cart_quantity)

    context = {
        'single_product': single_product,
        'colors': colors,
        'in_cart': in_cart,
        'cart_quantity': cart_quantity,
        'cart_colors': cart_colors,
        'remaining_stock': remaining_stock,
    }

    return render(request, 'store/product_detail.html', context)


def search(request):
    keyword = request.GET.get('keyword', '').strip()
    if keyword:
        products = (
            Product.objects.filter(is_available=True)
            .filter(
                Q(product_name__icontains=keyword)
                | Q(description__icontains=keyword)
                | Q(category__category_name__icontains=keyword)
                | Q(variation__variation_value__icontains=keyword, variation__is_active=True)
            )
            .distinct()
            .order_by('-created_date')
        )
    else:
        products = Product.objects.filter(is_available=True).order_by('-created_date')

    product_count = products.count()
    paginator = Paginator(products, PRODUCTS_PER_PAGE)
    page = request.GET.get('page')
    paged_products = paginator.get_page(page)

    context = {
        'products': paged_products,
        'product_count': product_count,
        'keyword': keyword,
    }
    return render(request, 'store/store.html', context)
