from django import forms
from django.contrib.auth.password_validation import validate_password

from .models import Account


def _style_fields(form, placeholders):
    """Apply consistent Bootstrap styling and placeholders to form widgets."""
    for field_name, field in form.fields.items():
        field.widget.attrs['class'] = 'form-control'
        if field_name in placeholders:
            field.widget.attrs['placeholder'] = placeholders[field_name]


class RegistrationForm(forms.ModelForm):
    password = forms.CharField(
        widget=forms.PasswordInput(attrs={'placeholder': 'Create Password'}),
    )
    confirm_password = forms.CharField(
        widget=forms.PasswordInput(attrs={'placeholder': 'Confirm Password'}),
    )

    class Meta:
        model = Account
        fields = ['first_name', 'last_name', 'phone_number', 'email', 'password']

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        _style_fields(
            self,
            {
                'first_name': 'Enter First Name',
                'last_name': 'Enter Last Name',
                'phone_number': 'Enter Phone Number',
                'email': 'Enter Email Address',
                'password': 'Create Password',
                'confirm_password': 'Confirm Password',
            },
        )

    def clean_email(self):
        email = self.cleaned_data.get('email', '').strip().lower()
        if Account.objects.filter(email__iexact=email).exists():
            raise forms.ValidationError('An account with this email already exists.')
        return email

    def clean_phone_number(self):
        phone_number = self.cleaned_data.get('phone_number', '').strip()
        if Account.objects.filter(phone_number=phone_number).exists():
            raise forms.ValidationError('An account with this phone number already exists.')
        return phone_number

    def clean(self):
        cleaned_data = super().clean()
        password = cleaned_data.get('password')
        confirm_password = cleaned_data.get('confirm_password')

        if password and confirm_password and password != confirm_password:
            self.add_error('confirm_password', 'Passwords do not match.')
        elif password:
            validate_password(password)

        return cleaned_data


class ResetPasswordForm(forms.Form):
    password = forms.CharField(
        widget=forms.PasswordInput(),
        label='New Password',
    )
    confirm_password = forms.CharField(
        widget=forms.PasswordInput(),
        label='Confirm New Password',
    )

    def __init__(self, *args, user=None, **kwargs):
        self.user = user
        super().__init__(*args, **kwargs)
        _style_fields(
            self,
            {
                'password': 'Create New Password',
                'confirm_password': 'Confirm New Password',
            },
        )

    def clean(self):
        cleaned_data = super().clean()
        password = cleaned_data.get('password')
        confirm_password = cleaned_data.get('confirm_password')

        if password and confirm_password and password != confirm_password:
            self.add_error('confirm_password', 'Passwords do not match.')
        elif password:
            validate_password(password, user=self.user)

        return cleaned_data
