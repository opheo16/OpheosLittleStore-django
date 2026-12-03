from django.contrib.auth.tokens import default_token_generator
from django.contrib.sites.shortcuts import get_current_site
from django.core.mail import EmailMessage
from django.template.loader import render_to_string
from django.utils.encoding import force_bytes
from django.utils.http import urlsafe_base64_decode, urlsafe_base64_encode

from .models import Account


def generate_unique_username(email):
    """Build a unique username from the local part of an email address."""
    base = email.split('@')[0][:40] or 'user'
    candidate = base
    counter = 1
    while Account.objects.filter(username=candidate).exists():
        suffix = str(counter)
        candidate = f'{base[: 50 - len(suffix)]}{suffix}'
        counter += 1
    return candidate


def send_verification_email(request, user, mail_subject, template_name):
    """Send a tokenized verification or password-reset email to the user."""
    current_site = get_current_site(request)
    message = render_to_string(
        template_name,
        {
            'user': user,
            'domain': current_site.domain,
            'uid': urlsafe_base64_encode(force_bytes(user.pk)),
            'token': default_token_generator.make_token(user),
            'protocol': 'https' if request.is_secure() else 'http',
        },
    )
    email = EmailMessage(mail_subject, message, to=[user.email])
    email.content_subtype = 'html'
    email.send()


def decode_uid_user(uidb64):
    """Decode base64 user ID and fetch matching Account, returning (uid, user)."""
    try:
        uid = urlsafe_base64_decode(uidb64).decode()
        user = Account._default_manager.get(pk=uid)
    except (TypeError, ValueError, OverflowError, Account.DoesNotExist):
        return None, None
    return uid, user
