from django.contrib import auth, messages
from django.contrib.auth.decorators import login_required
from django.contrib.auth.tokens import default_token_generator
from django.shortcuts import redirect, render
from django.urls import reverse
from django.utils.http import url_has_allowed_host_and_scheme
from django.views.decorators.cache import never_cache
from django.views.decorators.csrf import csrf_protect

from cart.models import Cart
from .forms import RegistrationForm, ResetPasswordForm
from .models import Account
from .utils import decode_uid_user, generate_unique_username, send_verification_email


def _preserve_guest_cart(old_session_key, new_session_key):
    """Keep an anonymous shopper's session cart attached after auth session cycling."""
    if not old_session_key or not new_session_key or old_session_key == new_session_key:
        return
    if not Cart.objects.filter(cart_id=new_session_key).exists():
        Cart.objects.filter(cart_id=old_session_key).update(cart_id=new_session_key)


@csrf_protect
@never_cache
def register(request):
    if request.user.is_authenticated:
        return redirect('dashboard')

    if request.method == 'POST':
        form = RegistrationForm(request.POST)
        if form.is_valid():
            first_name = form.cleaned_data['first_name'].strip()
            last_name = form.cleaned_data['last_name'].strip()
            phone_number = form.cleaned_data['phone_number'].strip()
            email = form.cleaned_data['email']
            password = form.cleaned_data['password']
            username = generate_unique_username(email)

            user = Account.objects.create_user(
                first_name=first_name,
                last_name=last_name,
                username=username,
                email=email,
                password=password,
                phone_number=phone_number,
            )
            user.is_active = False
            user.save(update_fields=['is_active'])

            send_verification_email(
                request,
                user,
                mail_subject='Please activate your Opheos Little Store account',
                template_name='accounts/account_verification_email.html',
            )
            messages.success(
                request,
                f'Thank you for registering! We sent a verification link to {email}.',
            )
            return redirect(f"{reverse('login')}?command=verification&email={email}")
    else:
        form = RegistrationForm()

    return render(request, 'accounts/register.html', {'form': form})


@csrf_protect
@never_cache
def login(request):
    if request.user.is_authenticated:
        return redirect('dashboard')

    if request.method == 'POST':
        email = request.POST.get('email', '').strip().lower()
        password = request.POST.get('password', '')

        old_session_key = request.session.session_key
        user = auth.authenticate(request, email=email, password=password)

        if user is not None:
            auth.login(request, user)
            _preserve_guest_cart(old_session_key, request.session.session_key)
            messages.success(request, f'Welcome back, {user.first_name}!')

            next_url = request.POST.get('next') or request.GET.get('next')
            if next_url and url_has_allowed_host_and_scheme(
                next_url,
                allowed_hosts={request.get_host()},
                require_https=request.is_secure(),
            ):
                return redirect(next_url)
            return redirect('dashboard')

        inactive_user = Account.objects.filter(email__iexact=email, is_active=False).first()
        if inactive_user and inactive_user.check_password(password):
            messages.warning(
                request,
                'Your account is not activated yet. Please check your email for the verification link.',
            )
        else:
            messages.error(request, 'Invalid email or password.')
        return redirect('login')

    return render(request, 'accounts/login.html')


@login_required(login_url='login')
def logout(request):
    auth.logout(request)
    messages.success(request, 'You have been signed out.')
    return redirect('login')


def activate(request, uidb64, token):
    _, user = decode_uid_user(uidb64)
    if user is not None and default_token_generator.check_token(user, token):
        user.is_active = True
        user.save(update_fields=['is_active'])
        messages.success(request, 'Congratulations! Your account is activated. You can now sign in.')
        return redirect('login')

    messages.error(request, 'Invalid or expired activation link.')
    return redirect('register')


@login_required(login_url='login')
def dashboard(request):
    return render(request, 'accounts/dashboard.html')


@csrf_protect
@never_cache
def forgot_password(request):
    if request.method == 'POST':
        email = request.POST.get('email', '').strip().lower()
        user = Account.objects.filter(email__iexact=email).first()
        if user is not None:
            send_verification_email(
                request,
                user,
                mail_subject='Reset your Opheos Little Store password',
                template_name='accounts/reset_password_email.html',
            )
            messages.success(
                request,
                'Password reset instructions have been sent to your email address.',
            )
            return redirect('login')

        messages.error(request, 'No account found with that email address.')
        return redirect('forgot_password')

    return render(request, 'accounts/forgot_password.html')


def resetpassword_validate(request, uidb64, token):
    uid, user = decode_uid_user(uidb64)
    if user is not None and default_token_generator.check_token(user, token):
        request.session['uid'] = uid
        messages.info(request, 'Please choose your new password.')
        return redirect('reset_password')

    messages.error(request, 'This password reset link is invalid or has expired.')
    return redirect('login')


@csrf_protect
@never_cache
def reset_password(request):
    uid = request.session.get('uid')
    if not uid:
        messages.error(request, 'Please use the password reset link sent to your email.')
        return redirect('forgot_password')

    user = Account.objects.filter(pk=uid).first()
    if user is None:
        request.session.pop('uid', None)
        messages.error(request, 'Account not found.')
        return redirect('forgot_password')

    if request.method == 'POST':
        form = ResetPasswordForm(request.POST, user=user)
        if form.is_valid():
            user.set_password(form.cleaned_data['password'])
            user.save()
            request.session.pop('uid', None)
            messages.success(request, 'Password reset successful! You can now sign in.')
            return redirect('login')
    else:
        form = ResetPasswordForm(user=user)

    return render(request, 'accounts/reset_password.html', {'form': form})
