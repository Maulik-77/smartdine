from django.db import models
from django.contrib.auth.models import User
from datetime import time
import random
import string
 

class Restaurant(models.Model):
    owner = models.ForeignKey(User, on_delete=models.CASCADE, related_name="owned_restaurants")

    name = models.CharField(max_length=200)
    address = models.TextField()
    city = models.CharField(max_length=100)
    phone = models.CharField(max_length=20)

    opening_time = models.TimeField(default=time(10, 0))
    closing_time = models.TimeField(default=time(22, 0))

    logo = models.ImageField(upload_to='restaurants/', blank=True, null=True)
    cover_image = models.ImageField(upload_to='restaurants/', blank=True, null=True)

    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["name"]

    def __str__(self):
        return self.name

class Table(models.Model):

    restaurant = models.ForeignKey(
    Restaurant,
    on_delete=models.CASCADE,
    related_name="tables"
    )

    TABLE_TYPE_CHOICES = [
        ('indoor',  'Indoor'),
        ('outdoor', 'Outdoor'),
        ('private', 'Private Room'),
        ('bar',     'Bar Seating'),
        ('rooftop', 'Rooftop'),
    ]


    table_number   = models.CharField(max_length=10, unique=True)
    capacity       = models.PositiveIntegerField()
    table_type     = models.CharField(max_length=20, choices=TABLE_TYPE_CHOICES, default='indoor')
    description    = models.TextField(blank=True)
    is_available   = models.BooleanField(default=True)
    image          = models.ImageField(upload_to='tables/', blank=True, null=True)
    price_per_hour = models.DecimalField(max_digits=8, decimal_places=2, default=0.00)

    class Meta:
        ordering = ['table_number']

    def __str__(self): 
        return f"{self.restaurant.name} - Table {self.table_number}"

    def is_available_for_slot(self, booking_date, start, end, exclude_booking_id=None):
        """Return True if no confirmed/pending bookings overlap this time window."""
        qs = self.bookings.filter(
            date=booking_date,
            status__in=['pending', 'confirmed'],
        ).exclude(
            time_slot_end__lte=start
        ).exclude(
            time_slot_start__gte=end
        )
        if exclude_booking_id:
            qs = qs.exclude(id=exclude_booking_id)
        return not qs.exists()

class TableImage(models.Model):

    table = models.ForeignKey(
        Table,
        on_delete=models.CASCADE,
        related_name="gallery"
    )

    image = models.ImageField(upload_to="table_gallery/")

    uploaded_at = models.DateTimeField(auto_now_add=True)

    def __str__(self):
        return f"{self.table} Image"



class Booking(models.Model): 
    
    STATUS_CHOICES = [
        ('pending',   'Pending'),
        ('confirmed', 'Confirmed'),
        ('cancelled', 'Cancelled'),
        ('completed', 'Completed'),
    ]

    OCCASION_CHOICES = [
        ('',           '— Select Occasion (Optional) —'),
        ('birthday',   'Birthday'),
        ('anniversary','Anniversary'),
        ('business',   'Business Dinner'),
        ('date',       'Date Night'),
        ('family',     'Family Gathering'),
        ('other',      'Other'),
    ]

    # ✅ NEW
    PAYMENT_METHOD_CHOICES = [
        ('online', 'Online Payment'),
        ('restaurant', 'Pay at Restaurant'),
    ]

    PAYMENT_STATUS_CHOICES = [
        ('pending', 'Pending'),
        ('paid', 'Paid'),
        ('failed', 'Failed'),
    ]


    user = models.ForeignKey(User, on_delete=models.CASCADE, related_name='bookings')

    restaurant = models.ForeignKey(
        'Restaurant',
        on_delete=models.CASCADE,
        related_name="bookings"
    )

    table = models.ForeignKey('Table', on_delete=models.CASCADE, related_name='bookings')

    date              = models.DateField()
    time_slot_start   = models.TimeField()
    time_slot_end     = models.TimeField()
    number_of_guests  = models.PositiveIntegerField()

    occasion          = models.CharField(max_length=20, choices=OCCASION_CHOICES, blank=True, default='')
    special_requests  = models.TextField(blank=True)

    status            = models.CharField(max_length=20, choices=STATUS_CHOICES, default='pending')

    # ✅ NEW PAYMENT FIELDS
    payment_method    = models.CharField(max_length=20, choices=PAYMENT_METHOD_CHOICES, default='online')
    payment_status    = models.CharField(max_length=20, choices=PAYMENT_STATUS_CHOICES, default='pending')
    razorpay_payment_id = models.CharField(max_length=100, blank=True, null=True)

    total_amount      = models.DecimalField(max_digits=10, decimal_places=2, default=0.00)

    booking_reference = models.CharField(max_length=20, unique=True, blank=True)

    admin_notes       = models.TextField(blank=True)

    created_at        = models.DateTimeField(auto_now_add=True)
    updated_at        = models.DateTimeField(auto_now=True)


    class Meta:
        ordering = ['-created_at']


    def __str__(self):
        return (
            f"Booking #{self.booking_reference} – "
            f"{self.user.get_full_name() or self.user.username} – {self.date}"
        )


    def _generate_reference(self):
        for _ in range(20):
            ref = 'RB' + ''.join(random.choices(string.digits, k=8))
            if not Booking.objects.filter(booking_reference=ref).exists():
                return ref
        return 'RB' + ''.join(random.choices(string.digits + string.ascii_uppercase, k=10))


    def save(self, *args, **kwargs):

        # ✅ Generate booking reference
        if not self.booking_reference:
            self.booking_reference = self._generate_reference()

        # ✅ Auto assign restaurant
        if self.table and not self.restaurant:
            self.restaurant = self.table.restaurant

        # ✅ Calculate total amount
        if self.time_slot_start and self.time_slot_end and self.table_id:
            from datetime import datetime, date as _date

            base = _date.today()
            start_dt = datetime.combine(base, self.time_slot_start)
            end_dt   = datetime.combine(base, self.time_slot_end)

            hours = (end_dt - start_dt).total_seconds() / 3600

            if hours <= 0:
                hours = 1

            price = float(self.table.price_per_hour or 100)
            self.total_amount = round(price * hours, 2)

        # ✅ Payment logic (AUTO HANDLE)
        if self.payment_method == "restaurant":
            self.payment_status = "pending"
        elif self.payment_method == "online" and self.razorpay_payment_id:
            self.payment_status = "paid"

        super().save(*args, **kwargs)


    def can_cancel(self):
        from datetime import date as _date
        return self.status in ['pending', 'confirmed'] and self.date > _date.today()


    def get_duration_display(self):
        from datetime import datetime, date as _date

        start_dt = datetime.combine(_date.today(), self.time_slot_start)
        end_dt   = datetime.combine(_date.today(), self.time_slot_end)

        hours = (end_dt - start_dt).total_seconds() / 3600

        if hours == int(hours):
            return f"{int(hours)} hour{'s' if hours != 1 else ''}"

        return f"{hours:.1f} hours"
    
    
class UserProfile(models.Model):
    user          = models.OneToOneField(User, on_delete=models.CASCADE, related_name='profile')
    phone         = models.CharField(max_length=20, blank=True)
    address       = models.TextField(blank=True)
    date_of_birth = models.DateField(null=True, blank=True)
    avatar        = models.ImageField(upload_to='avatars/', blank=True, null=True)
    newsletter    = models.BooleanField(default=False)
    created_at    = models.DateTimeField(auto_now_add=True)

    def __str__(self):
        return f"{self.user.username}'s Profile"
 

class Review(models.Model):
    RATING_CHOICES = [(i, f'{i} Star{"s" if i > 1 else ""}') for i in range(1, 6)]

    user       = models.ForeignKey(User, on_delete=models.CASCADE, related_name='reviews')
    booking    = models.OneToOneField(
        Booking, on_delete=models.SET_NULL,
        related_name='review', null=True, blank=True
    )
    rating     = models.PositiveIntegerField(choices=RATING_CHOICES)
    comment    = models.TextField()
    created_at = models.DateTimeField(auto_now_add=True)
    is_approved = models.BooleanField(default=True)

    class Meta:
        ordering = ['-created_at']

    def __str__(self):
        return f"Review by {self.user.username} – {self.rating}/5"
