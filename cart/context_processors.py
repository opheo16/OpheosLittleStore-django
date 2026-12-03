from .models import Cart, CartItem


def counter(request):
    cart_count = 0
    if 'admin' in request.path:
        return {}

    session_key = request.session.session_key
    if session_key:
        try:
            cart = Cart.objects.get(cart_id=session_key)
            cart_items = CartItem.objects.filter(cart=cart, is_active=True, quantity__gt=0)
            for cart_item in cart_items:
                cart_count += cart_item.quantity
        except Cart.DoesNotExist:
            cart_count = 0

    return {'cart_count': cart_count}
