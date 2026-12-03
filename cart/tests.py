from django.test import TestCase
from django.urls import reverse

from category.models import Category
from store.models import Product, Variation
from .models import CartItem


class CartFlowTests(TestCase):
    def setUp(self):
        self.category = Category.objects.create(
            category_name='Crochet Flowers',
            slug='crochet-flowers',
        )
        self.product = Product.objects.create(
            product_name='Crochet Tulip',
            slug='crochet-tulip',
            description='Handmade tulip',
            price=250,
            images='photos/products/tulip.jpg',
            stock=6,
            is_available=True,
            category=self.category,
        )
        self.pink = Variation.objects.create(
            product=self.product,
            variation_category='color',
            variation_value='Pink',
            is_active=True,
        )
        self.yellow = Variation.objects.create(
            product=self.product,
            variation_category='color',
            variation_value='Yellow',
            is_active=True,
        )
        self.inactive_blue = Variation.objects.create(
            product=self.product,
            variation_category='color',
            variation_value='Blue',
            is_active=False,
        )
        self.second_product = Product.objects.create(
            product_name='Crochet Keychain',
            slug='crochet-keychain',
            description='Cute keychain',
            price=150,
            images='photos/products/keychain.jpg',
            stock=3,
            is_available=True,
            category=self.category,
        )
        self.out_of_stock_product = Product.objects.create(
            product_name='Crochet Rose',
            slug='crochet-rose',
            description='Out of stock rose',
            price=300,
            images='photos/products/rose.jpg',
            stock=0,
            is_available=True,
            category=self.category,
        )

    def test_empty_cart_renders_without_checkout_summary(self):
        response = self.client.get(reverse('cart'))
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.context['total'], 0)
        self.assertEqual(response.context['cart_count'], 0)
        self.assertContains(response, 'Your cart is feeling a little empty')
        self.assertNotContains(response, 'Proceed to Checkout')

    def test_product_detail_fetches_active_colors_only(self):
        response = self.client.get(self.product.get_url())
        self.assertEqual(response.status_code, 200)
        self.assertFalse(response.context['in_cart'])
        self.assertContains(response, 'Pink')
        self.assertContains(response, 'Yellow')
        self.assertNotContains(response, 'Blue')
        self.assertNotContains(response, '```')

        oos_response = self.client.get(self.out_of_stock_product.get_url())
        self.assertEqual(oos_response.status_code, 200)
        self.assertContains(oos_response, 'Currently out of stock')

    def test_add_cart_requires_color_when_variations_exist(self):
        detail_url = self.product.get_url()
        response = self.client.post(
            reverse('add_cart', args=[self.product.id]),
            {'quantity': 1, 'next': detail_url},
        )
        self.assertRedirects(response, detail_url)
        self.assertEqual(CartItem.objects.count(), 0)

    def test_different_colors_added_individually_and_same_color_grouped(self):
        detail_url = self.product.get_url()

        # Add 2 Pink tulips -> stays on product page
        res1 = self.client.post(
            reverse('add_cart', args=[self.product.id]),
            {'quantity': 2, 'color': 'Pink', 'next': detail_url},
        )
        self.assertRedirects(res1, detail_url)

        # Add 1 Yellow tulip -> separate CartItem row
        res2 = self.client.post(
            reverse('add_cart', args=[self.product.id]),
            {'quantity': 1, 'color': 'Yellow', 'next': detail_url},
        )
        self.assertRedirects(res2, detail_url)

        # Add 1 more Pink tulip -> grouped with existing Pink CartItem (2 -> 3)
        res3 = self.client.post(
            reverse('add_cart', args=[self.product.id]),
            {'quantity': 1, 'color': 'pink', 'next': detail_url},
        )
        self.assertRedirects(res3, detail_url)

        items = CartItem.objects.filter(product=self.product).order_by('id')
        self.assertEqual(items.count(), 2)
        pink_item = items.filter(variations=self.pink).get()
        yellow_item = items.filter(variations=self.yellow).get()
        self.assertEqual(pink_item.quantity, 3)
        self.assertEqual(yellow_item.quantity, 1)

        # Product detail shows in_cart & navbar count = 4
        detail_page = self.client.get(detail_url)
        self.assertTrue(detail_page.context['in_cart'])
        self.assertEqual(detail_page.context['cart_quantity'], 4)
        self.assertEqual(detail_page.context['remaining_stock'], 2)
        self.assertEqual(detail_page.context['cart_count'], 4)
        self.assertContains(detail_page, '<span class="cart-badge">4</span>', html=True)

        # Add product without variations -> stays on that product's page
        second_url = self.second_product.get_url()
        res4 = self.client.post(
            reverse('add_cart', args=[self.second_product.id]),
            {'quantity': 2, 'next': second_url},
            follow=True,
        )
        self.assertEqual(res4.request['PATH_INFO'], second_url)
        self.assertEqual(res4.context['cart_count'], 6)

        # Manual visit to cart shows all 3 line items and total (4*250 + 2*150 = 1300)
        cart_res = self.client.get(reverse('cart'))
        self.assertEqual(cart_res.status_code, 200)
        self.assertEqual(cart_res.context['total'], 1300)
        self.assertContains(cart_res, 'Colour: Pink')
        self.assertContains(cart_res, 'Colour: Yellow')

    def test_cart_item_increment_decrement_and_remove_by_variation(self):
        self.client.post(
            reverse('add_cart', args=[self.product.id]),
            {'quantity': 2, 'color': 'Pink'},
        )
        self.client.post(
            reverse('add_cart', args=[self.product.id]),
            {'quantity': 1, 'color': 'Yellow'},
        )

        pink_item = CartItem.objects.get(product=self.product, variations=self.pink)
        yellow_item = CartItem.objects.get(product=self.product, variations=self.yellow)

        # Increment Pink specifically -> stays on cart page, leaves Yellow untouched
        inc_res = self.client.get(
            f"{reverse('add_cart_item', args=[self.product.id, pink_item.id])}?next={reverse('cart')}"
        )
        self.assertRedirects(inc_res, reverse('cart'))
        pink_item.refresh_from_db()
        yellow_item.refresh_from_db()
        self.assertEqual(pink_item.quantity, 3)
        self.assertEqual(yellow_item.quantity, 1)

        # Decrement Pink specifically (3 -> 2)
        self.client.get(reverse('remove_cart', args=[self.product.id, pink_item.id]))
        pink_item.refresh_from_db()
        self.assertEqual(pink_item.quantity, 2)

        # Remove Pink item completely -> Yellow remains
        self.client.get(reverse('remove_cart_item', args=[self.product.id, pink_item.id]))
        self.assertFalse(CartItem.objects.filter(id=pink_item.id).exists())
        self.assertTrue(CartItem.objects.filter(id=yellow_item.id).exists())

        # Decrement Yellow from 1 -> deletes item -> renders empty cart
        rem_last = self.client.get(
            reverse('remove_cart', args=[self.product.id, yellow_item.id]),
            follow=True,
        )
        self.assertFalse(CartItem.objects.filter(id=yellow_item.id).exists())
        self.assertContains(rem_last, 'Your cart is feeling a little empty')
        self.assertNotContains(rem_last, 'Proceed to Checkout')

    def test_stock_cap_across_variations(self):
        self.client.post(
            reverse('add_cart', args=[self.product.id]),
            {'quantity': 4, 'color': 'Pink'},
        )
        self.client.post(
            reverse('add_cart', args=[self.product.id]),
            {'quantity': 5, 'color': 'Yellow'},
        )
        pink_item = CartItem.objects.get(product=self.product, variations=self.pink)
        yellow_item = CartItem.objects.get(product=self.product, variations=self.yellow)
        self.assertEqual(pink_item.quantity, 4)
        self.assertEqual(yellow_item.quantity, 2)

        detail_res = self.client.get(self.product.get_url())
        self.assertContains(detail_res, 'Maximum available stock (6) is already in your cart.')

    def test_out_of_stock_product_not_added(self):
        response = self.client.post(
            reverse('add_cart', args=[self.out_of_stock_product.id]),
            {'quantity': 1},
        )
        self.assertRedirects(response, self.out_of_stock_product.get_url())
        self.assertFalse(CartItem.objects.filter(product=self.out_of_stock_product).exists())
