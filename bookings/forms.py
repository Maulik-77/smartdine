from django import forms
from django.contrib.auth.forms import UserCreationForm, AuthenticationForm
from django.contrib.auth.models import User
from datetime import date
from .models import Booking, UserProfile, Review, Table


class RegisterForm(UserCreationForm):
    first_name = forms.CharField(
        max_length=50, required=True,
        widget=forms.TextInput(attrs={'class': 'form-control', 'placeholder': 'First Name'})
    )
    last_name = forms.CharField(
        max_length=50, required=True,
        widget=forms.TextInput(attrs={'class': 'form-control', 'placeholder': 'Last Name'})
    )
    email = forms.EmailField(
        required=True,
        widget=forms.EmailInput(attrs={'class': 'form-control', 'placeholder': 'Email Address'})
    )
    phone = forms.CharField(
        max_length=20, required=False,
        widget=forms.TextInput(attrs={'class': 'form-control', 'placeholder': 'Phone Number (optional)'})
    )
    newsletter = forms.BooleanField(
        required=False,
        widget=forms.CheckboxInput(attrs={'class': 'form-check-input'})
    )

    class Meta:
        model = User
        fields = ['first_name', 'last_name', 'username', 'email', 'password1', 'password2']
        widgets = {
            'username': forms.TextInput(attrs={'class': 'form-control', 'placeholder': 'Username'}),
        }

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self.fields['password1'].widget = forms.PasswordInput(
            attrs={'class': 'form-control', 'placeholder': 'Password'})
        self.fields['password2'].widget = forms.PasswordInput(
            attrs={'class': 'form-control', 'placeholder': 'Confirm Password'})
        # Remove help texts that clutter UI
        for fname in ['username', 'password1', 'password2']:
            self.fields[fname].help_text = None

    def clean_email(self):
        email = self.cleaned_data.get('email')
        if User.objects.filter(email=email).exists():
            raise forms.ValidationError("An account with this email already exists.")
        return email

    def save(self, commit=True):
        user = super().save(commit=False)
        user.email = self.cleaned_data['email']
        user.first_name = self.cleaned_data['first_name']
        user.last_name = self.cleaned_data['last_name']
        if commit:
            user.save()
            UserProfile.objects.get_or_create(
                user=user,
                defaults={
                    'phone': self.cleaned_data.get('phone', ''),
                    'newsletter': self.cleaned_data.get('newsletter', False),
                }
            )
        return user


class LoginForm(AuthenticationForm):
    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self.fields['username'].widget = forms.TextInput(
            attrs={'class': 'form-control', 'placeholder': 'Username', 'autofocus': True})
        self.fields['password'].widget = forms.PasswordInput(
            attrs={'class': 'form-control', 'placeholder': 'Password'})
        self.fields['username'].help_text = None
        self.fields['password'].help_text = None


class BookingForm(forms.ModelForm):
    date = forms.DateField(
        widget=forms.DateInput(attrs={
            'class': 'form-control',
            'type': 'date',
            'min': date.today().isoformat()
        })
    )
    time_slot_start = forms.TimeField(
        label='Start Time',
        widget=forms.TimeInput(attrs={'class': 'form-control', 'type': 'time'})
    )
    time_slot_end = forms.TimeField(
        label='End Time',
        widget=forms.TimeInput(attrs={'class': 'form-control', 'type': 'time'})
    )
    number_of_guests = forms.IntegerField(
        min_value=1, max_value=20,
        widget=forms.NumberInput(attrs={'class': 'form-control', 'placeholder': 'Number of Guests', 'min': 1, 'max': 20})
    )

    class Meta:
        model = Booking
        fields = ['table', 'date', 'time_slot_start', 'time_slot_end',
                  'number_of_guests', 'occasion', 'special_requests']
        widgets = {
            'table': forms.Select(attrs={'class': 'form-control'}),
            'occasion': forms.Select(attrs={'class': 'form-control'}),
            'special_requests': forms.Textarea(attrs={
                'class': 'form-control', 'rows': 3,
                'placeholder': 'Dietary requirements, allergies, seating preferences...'
            }),
        }

    def __init__(self, *args, **kwargs):
        self.table_instance = kwargs.pop('table_instance', None)
        super().__init__(*args, **kwargs)
        self.fields['table'].queryset = Table.objects.filter(is_available=True)
        self.fields['table'].empty_label = '-- Select a Table --'
        if self.table_instance:
            self.fields['table'].initial = self.table_instance
            self.fields['table'].widget.attrs['readonly'] = True

    def clean(self):
        cleaned_data = super().clean()
        booking_date = cleaned_data.get('date')
        start = cleaned_data.get('time_slot_start')
        end = cleaned_data.get('time_slot_end')
        table = cleaned_data.get('table')
        guests = cleaned_data.get('number_of_guests')

        errors = []

        if booking_date and booking_date < date.today():
            errors.append("Booking date cannot be in the past.")

        if start and end:
            if start >= end:
                errors.append("End time must be after start time.")
            else:
                from datetime import datetime
                diff = (datetime.combine(date.today(), end) - datetime.combine(date.today(), start)).total_seconds()
                hours = diff / 3600
                if hours < 1:
                    errors.append("Minimum booking duration is 1 hour.")
                if hours > 6:
                    errors.append("Maximum booking duration is 6 hours.")

        if table and guests and guests > table.capacity:
            errors.append(
                f"Table {table.table_number} has a capacity of {table.capacity} guests. "
                f"You requested {guests}."
            )

        if table and booking_date and start and end and not errors:
            exclude_id = self.instance.pk if self.instance and self.instance.pk else None
            if not table.is_available_for_slot(booking_date, start, end, exclude_booking_id=exclude_id):
                errors.append(
                    f"Table {table.table_number} is already booked for that time slot. "
                    "Please choose a different time or table."
                )

        if errors:
            raise forms.ValidationError(errors)

        return cleaned_data


class UserProfileForm(forms.ModelForm):
    first_name = forms.CharField(
        max_length=50, required=False,
        widget=forms.TextInput(attrs={'class': 'form-control'})
    )
    last_name = forms.CharField(
        max_length=50, required=False,
        widget=forms.TextInput(attrs={'class': 'form-control'})
    )
    email = forms.EmailField(
        required=False,
        widget=forms.EmailInput(attrs={'class': 'form-control'})
    )

    class Meta:
        model = UserProfile
        fields = ['phone', 'address', 'date_of_birth', 'avatar', 'newsletter']
        widgets = {
            'phone': forms.TextInput(attrs={'class': 'form-control', 'placeholder': '+1 (555) 000-0000'}),
            'address': forms.Textarea(attrs={'class': 'form-control', 'rows': 2}),
            'date_of_birth': forms.DateInput(attrs={'class': 'form-control', 'type': 'date'}),
            'avatar': forms.FileInput(attrs={'class': 'form-control'}),
            'newsletter': forms.CheckboxInput(attrs={'class': 'form-check-input'}),
        }


class ReviewForm(forms.ModelForm):
    class Meta:
        model = Review
        fields = ['rating', 'comment']
        widgets = {
            'rating': forms.Select(attrs={'class': 'form-control'}),
            'comment': forms.Textarea(attrs={
                'class': 'form-control', 'rows': 4,
                'placeholder': 'Tell us about your dining experience...'
            }),
        }
