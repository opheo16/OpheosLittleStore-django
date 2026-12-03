from django.test import TestCase
from django.urls import reverse

from category.models import Category
from .models import Product, Variation


class StoreAndSearchTests(TestCase):
    def setUp(self):
        self.flowers = Category.objects.create(
            category_name='Crochet Flowers',
            slug='crochet-flowers',
        )
        self.accessories = Category.objects.create(
            category_name='Accessories',
            slug='accessories',
        )
        self.tulip = Product.objects.create(
            product_name='Crochet Tulip',
            slug='crochet-tulip',
            description='Soft pastel handmade flower',
            price=250,
            images='photos/products/tulip.jpg',
            stock=5,
            is_available=True,
            category=self.flowers,
        )
        Variation.objects.create(
            product=self.tulip,
            variation_category='color',
            variation_value='Peach',
            is_active=True,
        )
        self.bow = Product.objects.create(
            product_name='Ribbon Hair Clip',
            slug='ribbon-hair-clip',
            description='Cute daily accessory',
            price=180,
            images='photos/products/clip.jpg',
            stock=4,
            is_available=True,
            category=self.accessories,
        )
        self.hidden = Product.objects.create(
            product_name='Hidden Tulip',
            slug='hidden-tulip',
            description='Unavailable item',
            price=200,
            images='photos/products/hidden.jpg',
            stock=2,
            is_available=False,
            category=self.flowers,
        )

    def test_home_and_store_have_view_detail_links_and_cart_link(self):
        for url in [reverse('home'), reverse('store')]:
            response = self.client.get(url)
            self.assertEqual(response.status_code, 200)
            self.assertContains(response, self.tulip.get_url())
            self.assertContains(response, reverse('cart'))
            self.assertContains(response, reverse('search'))

    def test_store_pagination_works(self):
        for idx in range(7):
            Product.objects.create(
                product_name=f'Extra Crochet Item {idx}',
                slug=f'extra-crochet-item-{idx}',
                description='Handmade item',
                price=100 + idx,
                images='photos/products/extra.jpg',
                stock=3,
                is_available=True,
                category=self.accessories,
            )

        page1 = self.client.get(reverse('store'))
        self.assertEqual(page1.status_code, 200)
        self.assertEqual(page1.context['product_count'], 9)
        self.assertEqual(len(page1.context['products']), 6)
        self.assertTrue(page1.context['products'].has_next())
        self.assertContains(page1, '?page=2')

        page2 = self.client.get(reverse('store'), {'page': 2})
        self.assertEqual(page2.status_code, 200)
        self.assertEqual(len(page2.context['products']), 3)
        self.assertTrue(page2.context['products'].has_previous())

        # Out-of-range page handled cleanly by Paginator.get_page
        page_oob = self.client.get(reverse('store'), {'page': 999})
        self.assertEqual(page_oob.status_code, 200)
        self.assertEqual(len(page_oob.context['products']), 3)

    def test_search_by_name_description_category_and_color(self):
        res_name = self.client.get(reverse('search'), {'keyword': 'Tulip'})
        self.assertEqual(res_name.status_code, 200)
        self.assertEqual(res_name.context['product_count'], 1)
        self.assertContains(res_name, 'Crochet Tulip')
        self.assertNotContains(res_name, 'Hidden Tulip')

        res_desc = self.client.get(reverse('search'), {'keyword': 'pastel'})
        self.assertEqual(res_desc.context['product_count'], 1)
        self.assertContains(res_desc, 'Crochet Tulip')

        res_cat = self.client.get(reverse('search'), {'keyword': 'Accessories'})
        self.assertEqual(res_cat.context['product_count'], 1)
        self.assertContains(res_cat, 'Ribbon Hair Clip')

        res_color = self.client.get(reverse('search'), {'keyword': 'Peach'})
        self.assertEqual(res_color.context['product_count'], 1)
        self.assertContains(res_color, 'Crochet Tulip')

    def test_search_empty_results_and_blank_keyword(self):
        res_none = self.client.get(reverse('search'), {'keyword': 'nonexistent'})
        self.assertEqual(res_none.status_code, 200)
        self.assertEqual(res_none.context['product_count'], 0)
        self.assertContains(res_none, 'No handmade treasures found')

        res_blank = self.client.get(reverse('search'), {'keyword': '   '})
        self.assertEqual(res_blank.status_code, 200)
        self.assertEqual(res_blank.context['product_count'], 2)
