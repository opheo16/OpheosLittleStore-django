from django.contrib import messages
from django.core.exceptions import ObjectDoesNotExist
from django.shortcuts import get_object_or_404, redirect, render
from django.utils.http import url_has_allowed_host_and_scheme

from store.models import Product, Variation
from .models import Cart, CartItem


def _cart_id(request):
    cart = request.session.session_key
    if not cart:
        request.session.create()
        cart = request.session.session_key
    return cart


def _get_redirect_target(request, fallback):
    next_url = request.POST.get('next') or request.GET.get('next') or request.META.get('HTTP_REFERER')
    if next_url and url_has_allowed_host_and_scheme(
        next_url,
        allowed_hosts={request.get_host()},
        require_https=request.is_secure(),
    ):
        return next_url
    return fallback


def add_cart(request, product_id, cart_item_id=None):
    product = get_object_or_404(Product, id=product_id)
    redirect_target = _get_redirect_target(request, product.get_url())

    if not product.is_available or product.stock <= 0:
        messages.warning(request, f'"{product.product_name}" is currently out of stock.')
        return redirect(redirect_target)

    try:
        quantity = int(request.POST.get('quantity', 1))
    except (TypeError, ValueError):
        quantity = 1
    quantity = max(1, quantity)

    cart, _ = Cart.objects.get_or_create(cart_id=_cart_id(request))
    existing_items = CartItem.objects.filter(
        product=product,
        cart=cart,
        is_active=True,
    ).prefetch_related('variations')
    total_in_cart = sum(item.quantity for item in existing_items)
    available_to_add = max(0, product.stock - total_in_cart)

    # Incrementing a specific CartItem row (e.g. '+' button on the cart page)
    if cart_item_id is not None:
        cart_item = get_object_or_404(CartItem, id=cart_item_id, product=product, cart=cart)
        if available_to_add <= 0:
            messages.info(
                request,
                f'Maximum available stock for "{product.product_name}" is already in your cart.',
            )
        else:
            cart_item.quantity += min(quantity, available_to_add)
            cart_item.is_active = True
            cart_item.save()
        return redirect(redirect_target)

    # Resolving colour variation (only colour variation is supported)
    product_variations = []
    color_value = (request.POST.get('color') or request.GET.get('color') or '').strip()
    available_colors = product.variation_set.colors()

    if available_colors.exists():
        if not color_value:
            messages.warning(request, 'Please select a colour before adding to cart.')
            return redirect(redirect_target)
        variation = available_colors.filter(variation_value__iexact=color_value).first()
        if not variation:
            messages.warning(request, 'Selected colour is not available for this product.')
            return redirect(redirect_target)
        product_variations.append(variation)

    if available_to_add <= 0:
        messages.info(
            request,
            f'Maximum available stock for "{product.product_name}" is already in your cart.',
        )
        return redirect(redirect_target)

    added_qty = min(quantity, available_to_add)
    target_variation_ids = sorted(v.id for v in product_variations)

    # Group identical product + colour variation; add different colours as separate items
    matching_item = None
    for item in existing_items:
        item_variation_ids = sorted(v.id for v in item.variations.all())
        if item_variation_ids == target_variation_ids:
            matching_item = item
            break

    if matching_item is not None:
        matching_item.quantity += added_qty
        matching_item.is_active = True
        matching_item.save()
    else:
        new_item = CartItem.objects.create(
            product=product,
            quantity=added_qty,
            cart=cart,
        )
        if product_variations:
            new_item.variations.add(*product_variations)

    variation_label = f' ({product_variations[0].variation_value})' if product_variations else ''
    messages.success(
        request,
        f'Added {added_qty} × "{product.product_name}"{variation_label} to your cart.',
    )
    return redirect(redirect_target)


def remove_cart(request, product_id, cart_item_id=None):
    cart = get_object_or_404(Cart, cart_id=_cart_id(request))
    product = get_object_or_404(Product, id=product_id)
    if cart_item_id is not None:
        cart_item = get_object_or_404(CartItem, id=cart_item_id, product=product, cart=cart)
    else:
        cart_item = CartItem.objects.filter(product=product, cart=cart, is_active=True).first()
        if cart_item is None:
            return redirect('cart')

    if cart_item.quantity > 1:
        cart_item.quantity -= 1
        cart_item.save()
    else:
        cart_item.delete()
    return redirect('cart')


def remove_cart_item(request, product_id, cart_item_id=None):
    cart = get_object_or_404(Cart, cart_id=_cart_id(request))
    product = get_object_or_404(Product, id=product_id)
    if cart_item_id is not None:
        CartItem.objects.filter(id=cart_item_id, product=product, cart=cart).delete()
    else:
        CartItem.objects.filter(product=product, cart=cart).delete()
    return redirect('cart')


def cart(request, total=0, quantity=0, cart_items=None):
    try:
        cart = Cart.objects.get(cart_id=_cart_id(request))
        cart_items = (
            CartItem.objects.filter(cart=cart, is_active=True, quantity__gt=0)
            .select_related('product')
            .prefetch_related('variations')
            .order_by('id')
        )
        for cart_item in cart_items:
            total += cart_item.product.price * cart_item.quantity
            quantity += cart_item.quantity
    except ObjectDoesNotExist:
        cart_items = []

    context = {
        'total': total,
        'quantity': quantity,
        'cart_items': cart_items,
    }
    return render(request, 'store/cart.html', context)
