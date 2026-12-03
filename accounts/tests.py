import re

from django.core import mail
from django.test import Client, TestCase
from django.urls import reverse

from category.models import Category
from store.models import Product
from .forms import RegistrationForm
from .models import Account


class AccountsFlowTests(TestCase):
    def setUp(self):
        self.password = 'OpheosStore2026!'
        self.register_data = {
            'first_name': 'Priyanshi',
            'last_name': 'Sharma',
            'phone_number': '9876543210',
            'email': 'priyanshi@example.com',
            'password': self.password,
            'confirm_password': self.password,
        }

    def test_registration_form_styling_and_password_mismatch(self):
        form = RegistrationForm()
        for field in form.fields.values():
            self.assertEqual(field.widget.attrs.get('class'), 'form-control')

        bad_data = {**self.register_data, 'confirm_password': 'DifferentPassword123!'}
        invalid_form = RegistrationForm(data=bad_data)
        self.assertFalse(invalid_form.is_valid())
        self.assertIn('confirm_password', invalid_form.errors)

    def test_register_creates_inactive_user_and_sends_activation_email(self):
        response = self.client.post(reverse('register'), data=self.register_data, follow=True)
        self.assertEqual(response.status_code, 200)

        user = Account.objects.get(email='priyanshi@example.com')
        self.assertFalse(user.is_active)
        self.assertEqual(user.phone_number, '9876543210')

        self.assertEqual(len(mail.outbox), 1)
        email_body = mail.outbox[0].body
        match = re.search(r'/accounts/activate/[^"\s<]+/[^"\s<]+/', email_body)
        self.assertIsNotNone(match)

        # Unactivated user cannot log in
        login_attempt = self.client.post(
            reverse('login'),
            {'email': 'priyanshi@example.com', 'password': self.password},
            follow=True,
        )
        self.assertFalse(login_attempt.wsgi_request.user.is_authenticated)
        self.assertContains(login_attempt, 'not activated yet')

        # Invalid token fails cleanly
        bad_activate = self.client.get(
            reverse('activate', args=['invalid', 'token']),
            follow=True,
        )
        self.assertContains(bad_activate, 'Invalid or expired activation link.')

        # Valid activation link activates account
        activate_response = self.client.get(match.group(0), follow=True)
        user.refresh_from_db()
        self.assertTrue(user.is_active)
        self.assertContains(activate_response, 'Congratulations! Your account is activated.')

    def test_duplicate_username_prefix_handled_cleanly(self):
        Account.objects.create_user(
            first_name='Existing',
            last_name='User',
            username='priyanshi',
            email='priyanshi@other.com',
            password=self.password,
        )
        self.client.post(reverse('register'), data=self.register_data)
        new_user = Account.objects.get(email='priyanshi@example.com')
        self.assertEqual(new_user.username, 'priyanshi1')

    def test_login_preserves_guest_cart_dashboard_and_logout(self):
        user = Account.objects.create_user(
            first_name='Priyanshi',
            last_name='Sharma',
            username='priyanshi',
            email='priyanshi@example.com',
            password=self.password,
        )
        user.phone_number = '9876543210'
        user.is_active = True
        user.save()

        # Dashboard requires authentication
        anon_dash = self.client.get(reverse('dashboard'))
        self.assertRedirects(anon_dash, f"{reverse('login')}?next={reverse('dashboard')}")

        # Add item as guest before logging in
        category = Category.objects.create(category_name='Flowers', slug='flowers')
        product = Product.objects.create(
            product_name='Crochet Daisy',
            slug='crochet-daisy',
            description='Cute daisy',
            price=200,
            images='photos/products/daisy.jpg',
            stock=5,
            is_available=True,
            category=category,
        )
        self.client.post(reverse('add_cart', args=[product.id]), {'quantity': 2})

        # Login -> dashboard + preserves guest cart count
        login_res = self.client.post(
            reverse('login'),
            {'email': 'priyanshi@example.com', 'password': self.password},
            follow=True,
        )
        self.assertTrue(login_res.wsgi_request.user.is_authenticated)
        self.assertEqual(login_res.request['PATH_INFO'], reverse('dashboard'))
        self.assertEqual(login_res.context['cart_count'], 2)
        self.assertContains(login_res, 'Hello, Priyanshi Sharma')

        # Logout
        logout_res = self.client.get(reverse('logout'), follow=True)
        self.assertFalse(logout_res.wsgi_request.user.is_authenticated)
        self.assertContains(logout_res, 'You have been signed out.')

    def test_forgot_password_validation_and_reset_flow(self):
        user = Account.objects.create_user(
            first_name='Priyanshi',
            last_name='Sharma',
            username='priyanshi',
            email='priyanshi@example.com',
            password=self.password,
        )
        user.phone_number = '9876543210'
        user.is_active = True
        user.save()

        # Direct access to reset_password without token validation is blocked
        direct_reset = self.client.get(reverse('reset_password'), follow=True)
        self.assertEqual(direct_reset.request['PATH_INFO'], reverse('forgot_password'))

        # Unknown email shows error
        unknown_res = self.client.post(
            reverse('forgot_password'),
            {'email': 'nobody@example.com'},
            follow=True,
        )
        self.assertContains(unknown_res, 'No account found with that email address.')

        # Known email sends reset link
        forgot_res = self.client.post(
            reverse('forgot_password'),
            {'email': 'priyanshi@example.com'},
            follow=True,
        )
        self.assertEqual(forgot_res.request['PATH_INFO'], reverse('login'))
        self.assertEqual(len(mail.outbox), 1)
        match = re.search(
            r'/accounts/resetpassword_validate/[^"\s<]+/[^"\s<]+/',
            mail.outbox[0].body,
        )
        self.assertIsNotNone(match)

        # Invalid token fails
        bad_token_res = self.client.get(
            reverse('resetpassword_validate', args=['invalid', 'token']),
            follow=True,
        )
        self.assertContains(bad_token_res, 'invalid or has expired')

        # Valid token opens reset_password
        validate_res = self.client.get(match.group(0), follow=True)
        self.assertEqual(validate_res.request['PATH_INFO'], reverse('reset_password'))

        # Mismatched reset passwords rejected
        mismatch_res = self.client.post(
            reverse('reset_password'),
            {'password': 'NewOpheosPass2026!', 'confirm_password': 'WrongConfirm123!'},
        )
        self.assertEqual(mismatch_res.status_code, 200)
        self.assertContains(mismatch_res, 'Passwords do not match.')

        # Valid reset updates password and clears session uid
        new_password = 'NewOpheosPass2026!'
        reset_res = self.client.post(
            reverse('reset_password'),
            {'password': new_password, 'confirm_password': new_password},
            follow=True,
        )
        self.assertEqual(reset_res.request['PATH_INFO'], reverse('login'))
        self.assertContains(reset_res, 'Password reset successful!')
        self.assertNotIn('uid', self.client.session)

        # User can log in with the new password
        relogin = self.client.post(
            reverse('login'),
            {'email': 'priyanshi@example.com', 'password': new_password},
            follow=True,
        )
        self.assertTrue(relogin.wsgi_request.user.is_authenticated)

    def test_login_csrf_enforcement_and_never_cache_headers(self):
        user = Account.objects.create_user(
            first_name='Priyanshi',
            last_name='Sharma',
            username='priyanshi',
            email='priyanshi@example.com',
            password=self.password,
        )
        user.phone_number = '9876543210'
        user.is_active = True
        user.save()

        csrf_client = Client(enforce_csrf_checks=True)
        get_res = csrf_client.get(reverse('login'))
        self.assertEqual(get_res.status_code, 200)
        self.assertIn('no-store', get_res.headers.get('Cache-Control', ''))
        self.assertNotContains(get_res, 'max-age=604800')

        csrf_token = get_res.cookies['csrftoken'].value
        post_res = csrf_client.post(
            reverse('login'),
            {
                'csrfmiddlewaretoken': csrf_token,
                'email': 'priyanshi@example.com',
                'password': self.password,
            },
            follow=True,
        )
        self.assertEqual(post_res.status_code, 200)
        self.assertTrue(post_res.wsgi_request.user.is_authenticated)
        self.assertEqual(post_res.request['PATH_INFO'], reverse('dashboard'))

        # Submitting with a stale CSRF token returns friendly 403 retry page
        bad_post = csrf_client.post(
            reverse('login'),
            {
                'csrfmiddlewaretoken': 'stale_or_invalid_token',
                'email': 'priyanshi@example.com',
                'password': self.password,
            },
        )
        self.assertEqual(bad_post.status_code, 403)
        self.assertContains(bad_post, 'Session Expired', status_code=403)
