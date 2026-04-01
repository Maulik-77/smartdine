from decimal import Decimal
import email
import os
import time
import random
from urllib import request
import razorpay
from django.contrib.auth import login, logout, authenticate
from django.shortcuts import render, redirect, get_object_or_404
from django.contrib.auth.decorators import login_required
from django.contrib.admin.views.decorators import staff_member_required
from django.contrib import messages
from django.http import JsonResponse
from django.db.models import Avg, Count
from django.contrib.auth.models import User as AuthUser 
from datetime import datetime, timedelta, date 
from .models import Table, Booking, UserProfile, Restaurant, Review, TableImage
from .forms import RegisterForm, LoginForm, BookingForm, UserProfileForm, ReviewForm  
from django.core.mail import EmailMultiAlternatives
from django.conf import settings
from django.template.loader import render_to_string  
from .forms import BookingForm 
from django.views.decorators.http import require_POST     
from django.contrib.auth.models import Permission
from django.contrib.contenttypes.models import ContentType 
from django.contrib.auth.decorators import permission_required 
from django.db.models import Prefetch  
from django.core.mail import send_mail  

 
# ── Helpers ─────────────────────────────────────────────────────────────────

def _get_or_create_profile(user):
    profile, _ = UserProfile.objects.get_or_create(user=user)
    return profile

# ── Public pages ─────────────────────────────────────────────────────────────
 
   
def home(request):

    restaurants = Restaurant.objects.all()[:6]
    reviews = Review.objects.filter(is_approved=True).select_related('user')[:6]

    stats = Review.objects.filter(is_approved=True).aggregate(
        avg=Avg('rating'),
        total=Count('id')
    )

    total_bookings = Booking.objects.filter(status='completed').count()

    # ✅ FETCH DISTINCT CITIES (FOR DROPDOWN)
    cities = Restaurant.objects.values_list('city', flat=True).distinct()

    # GET parameters
    booking_date_str = request.GET.get("date")
    booking_time_str = request.GET.get("time")
    guests = request.GET.get("guests")
    table_type = request.GET.get("type")
    city = request.GET.get("city")

    search_active = False

    # Default tables
    tables = Table.objects.filter(is_available=True).select_related('restaurant')[:6]

    # 🔥 SEARCH LOGIC
    if booking_date_str or guests or table_type or city:

        search_active = True

        tables = Table.objects.filter(is_available=True).select_related('restaurant')

        # ✅ Guests filter
        if guests and guests.isdigit():
            tables = tables.filter(capacity__gte=int(guests))

        # ✅ Table type filter
        if table_type:
            tables = tables.filter(table_type=table_type)

        # ✅ City filter (exact match better for dropdown)
        if city:
            tables = tables.filter(restaurant__city__iexact=city)

        # ✅ Availability filter
        if booking_date_str:
            try:
                booking_date = datetime.strptime(booking_date_str, "%Y-%m-%d").date()
            except ValueError:
                booking_date = None

            if booking_date:

                if booking_time_str:
                    try:
                        start_time = datetime.strptime(booking_time_str, "%H:%M").time()
                    except ValueError:
                        start_time = datetime.strptime("19:00", "%H:%M").time()
                else:
                    start_time = datetime.strptime("19:00", "%H:%M").time()

                start_dt = datetime.combine(datetime.today(), start_time)
                end_dt = start_dt + timedelta(hours=2)
                end_time = end_dt.time()

                filtered_tables = []

                for table in tables:
                    if table.is_available_for_slot(booking_date, start_time, end_time):
                        filtered_tables.append(table)

                tables = filtered_tables

    return render(request, 'bookings/home.html', {
        'timestamp': int(time.time()),
        'restaurants': restaurants,
        'tables': tables,
        'reviews': reviews,
        'avg_rating': stats['avg'],
        'review_count': stats['total'],
        'total_bookings': total_bookings,
        'search_active': search_active,

        # ✅ Selected values
        'selected_date': booking_date_str,
        'selected_time': booking_time_str,
        'selected_guests': guests,
        'selected_type': table_type,
        'selected_city': city,

        # ✅ Cities for dropdown
        'cities': cities,
    })



def home_tables_list(request):
    tables = Table.objects.all()

    context = {
        'tables': tables
    }

    return render(request, 'bookings/tables_list.html', context)


def tables_list(request):
    tables = Table.objects.filter(is_available=True)

    selected_capacity = request.GET.get("capacity")
    selected_city = request.GET.get("city")

    # ✅ GET DISTINCT CITIES (MISSING PART)
    cities = Restaurant.objects.exclude(city__isnull=True)\
        .exclude(city__exact="")\
        .values_list('city', flat=True)\
        .distinct()

    # ✅ REMOVE TYPE FILTER (as per your requirement)
    # selected_type = request.GET.get("type")  ❌ REMOVE

    # Capacity filter
    if selected_capacity and selected_capacity.isdigit():
        tables = tables.filter(capacity__gte=int(selected_capacity))

    # ✅ CITY FILTER (use iexact for dropdown)
    if selected_city:
        tables = tables.filter(restaurant__city__iexact=selected_city)

    context = {
        "tables": tables,

        # ❌ remove this
        # "table_types": Table._meta.get_field("table_type").choices,

        "selected_capacity": selected_capacity,
        "selected_city": selected_city,

        # ✅ IMPORTANT (THIS WAS MISSING)
        "cities": cities,
    }

    return render(request, "bookings/tables_list.html", context)



def table_detail(request, pk):
    table = get_object_or_404(Table, pk=pk)
    booked_slots = list(
        Booking.objects.filter(
            table=table,
            date__gte=date.today(),
            status__in=['pending', 'confirmed']
        ).values('date', 'time_slot_start', 'time_slot_end')
    )
    return render(request, 'bookings/table_detail.html', {
        'table': table,
        'booked_slots': booked_slots,
    })

@login_required
def book_table_specific(request, pk):

    table = get_object_or_404(Table, pk=pk)

    restaurants = Restaurant.objects.all()
    tables = Table.objects.all()
 

    if request.method == "POST":
    
        form = BookingForm(request.POST)
    
        if form.is_valid():
        
            table_id = request.POST.get("table")
            table = Table.objects.get(id=table_id)
    
            start_time = form.cleaned_data.get("time_slot_start")
            end_time = form.cleaned_data.get("time_slot_end")
    
            start_dt = datetime.combine(datetime.today(), start_time)
            end_dt = datetime.combine(datetime.today(), end_time)
    
            duration = (end_dt - start_dt).total_seconds() / 3600
    
            if duration <= 0:
                duration = 1
    
            duration = Decimal(str(duration)).quantize(Decimal("0.1"))
            price_per_hour = table.price_per_hour or Decimal("100")
    
            total_price = (price_per_hour * duration).quantize(Decimal("0.01"))
            amount = int(total_price * 100)
    
            # 🔥 IMPORTANT: detect AJAX properly
            if request.headers.get('X-Requested-With') == 'XMLHttpRequest':
                return JsonResponse({
                    "amount": amount,
                    "key": settings.RAZORPAY_KEY_ID
                })
    
            # ✅ After payment success (normal submit)
            booking = form.save(commit=False)
            booking.user = request.user
            booking.table = table
            booking.restaurant = table.restaurant
            booking.save()
    
            return redirect("dashboard")

    else:

        selected_date = request.GET.get("date")
        selected_time = request.GET.get("time")
        selected_guests = request.GET.get("guests")

        initial_data = {
            "table": table,
            "selected_table": table.id
        }

        if selected_date:
            initial_data["date"] = selected_date

        if selected_time:
            initial_data["time_slot_start"] = selected_time

        if selected_guests:
            initial_data["number_of_guests"] = selected_guests

        form = BookingForm(initial=initial_data)

    return render(request, "bookings/book_table.html", {
        "form": form,
        "restaurants": restaurants,
        "tables": tables,
        "table": table,
        "selected_table": table.id,
        "selected_restaurant": table.restaurant.id,
        
    })

def menu_view(request):
    return render(request, 'bookings/menu.html')


def contact_view(request):
    restaurant = Restaurant.get_info()
    if request.method == 'POST':
        name    = request.POST.get('name', '').strip()
        email   = request.POST.get('email', '').strip()
        message_text = request.POST.get('message', '').strip()
        if name and email and message_text:
            messages.success(
                request,
                f'Thank you, {name}! We will get back to you within 24 hours.'
            )
            return redirect('contact')
        else:
            messages.error(request, 'Please fill in all required fields.')
    return render(request, 'bookings/contact.html', {'restaurant': restaurant})


# ── Auth ─────────────────────────────────────────────────────────────────────

def register_view(request):
    if request.user.is_authenticated:
        return redirect('dashboard')

    if request.method == 'POST':
        form = RegisterForm(request.POST)

        if form.is_valid():
            # Generate OTP
            otp = str(random.randint(100000, 999999))

            # Store data in session
            request.session['register_data'] = form.cleaned_data
            request.session['otp'] = otp

            email = form.cleaned_data.get('email')

            # Send Email
            subject = "SmartDine OTP Verification"
            message = f"""
Hello,

Your OTP for SmartDine registration is:

{otp}

This OTP is valid for 5 minutes.
"""

            email_obj = EmailMultiAlternatives(
                subject,
                message,
                settings.DEFAULT_FROM_EMAIL,
                [email]
            )
            email_obj.send()

            messages.success(request, "OTP sent to your email 📧")
            print("OTP:", otp)
            return redirect('verify_otp')

    else:
        form = RegisterForm()

    return render(request, 'bookings/register.html', {'form': form})

def verify_otp(request):

    if request.method == "POST":
        entered_otp = request.POST.get("otp")
        session_otp = request.session.get("otp")

        if entered_otp == session_otp:

            data = request.session.get("register_data")

            if not data:
                messages.error(request, "Session expired. Try again.")
                return redirect('register')

            # Create user
            user = AuthUser.objects.create_user(
                username=data['username'],
                email=data['email'],
                password=data['password1'],
                first_name=data['first_name'],
                last_name=data['last_name']
            )

            # Auto login
            login(request, user)

            # Clear session
            request.session.pop('otp', None)
            request.session.pop('register_data', None)

            messages.success(request, "Account created successfully 🎉")
            return redirect('dashboard')

        else:
            messages.error(request, "Invalid OTP ❌")

    return render(request, "bookings/verify_otp.html")


def login_view(request):

    if request.user.is_authenticated:
        return redirect('redirect_dashboard')

    if request.method == 'POST':
        form = LoginForm(request, data=request.POST)

        if form.is_valid():
            user = form.get_user()

            login(request, user)

            # ⭐ ROLE BASED MESSAGE
            if user.is_superuser:
                messages.success(request, f'Welcome Admin {user.first_name or user.username} 👑')

            elif Restaurant.objects.filter(owner=user).exists():
                messages.success(request, f'Welcome Restaurant Partner {user.first_name or user.username} 🍽️')

            else:
                messages.success(request, f'Welcome back {user.first_name or user.username}!')

            next_url = request.GET.get('next')

            if next_url and next_url.startswith('/'):
                return redirect(next_url)

            return redirect('redirect_dashboard')

        else:
            messages.error(request, "Invalid username or password.")

    else:
        form = LoginForm()

    return render(request, 'bookings/login.html', {'form': form})

def redirect_dashboard(request):

    user = request.user

    if user.is_superuser:
        return redirect("/admin/")
        
    if Restaurant.objects.filter(owner=user).exists():
        return redirect("/admin/")
        

    # Normal Customer
    return redirect("dashboard")

def get_queryset(self, request):
    qs = super().get_queryset(request)

    if request.user.is_superuser:
        return qs

    return qs.filter(owner=request.user)

def user_logout(request):
    name = request.user.first_name or request.user.username
    logout(request)
    messages.info(request, f'Goodbye, You have been logged out.')
    return redirect('/')   # redirect to home page


def admin_logout(request):
    name = request.user.first_name or request.user.username
    logout(request)
    messages.info(request, f'Goodbye {name}!')
    return redirect('/')
 


@login_required
def dashboard(request):
    today = date.today()
    upcoming = Booking.objects.filter(
        user=request.user,
        date__gte=today,
        status__in=['pending', 'confirmed']
    ).select_related('table').order_by('date', 'time_slot_start')

    past = Booking.objects.filter(
        user=request.user
    ).exclude(
        date__gte=today,
        status__in=['pending', 'confirmed']
    ).select_related('table').order_by('-date')[:10]

    return render(request, 'bookings/dashboard.html', {
        'upcoming_bookings': upcoming,
        'past_bookings': past,
        'total_bookings': Booking.objects.filter(user=request.user).count(),
        'confirmed_count': Booking.objects.filter(user=request.user, status='confirmed').count(),
        'completed_count': Booking.objects.filter(user=request.user, status='completed').count(),
        'today': today,
    })


# ── Booking ──────────────────────────────────────────────────────────────────
 


def send_booking_email(request, booking):
    context = {
        "name": request.user.get_full_name() or request.user.username,
        "restaurant": booking.restaurant.name,
        "table": booking.table.table_number,
        "date": booking.date,
        "time": booking.time_slot_start,
        "guests": booking.number_of_guests,
        "booking_id": booking.id,
    }

    subject = "Your SmartDine Reservation Confirmation"

    html_content = render_to_string(
        "emails/booking_confirmation.html",  # ✅ your template path
        context
    )

    email = EmailMultiAlternatives(
        subject,
        "",  # plain text fallback (optional)
        settings.DEFAULT_FROM_EMAIL,
        [request.user.email]
    )

    email.attach_alternative(html_content, "text/html") 

    pdf_path = os.path.join(settings.BASE_DIR, "static/pdfs/SmartDine.pdf")

    if os.path.exists(pdf_path):
        email.attach_file(pdf_path)
        
    email.send()

@login_required
def book_table(request):
    restaurants = Restaurant.objects.all()
    tables = Table.objects.filter(is_available=True)

    if request.method == "POST":
        form = BookingForm(request.POST)

        if form.is_valid():
            table_id = request.POST.get("table")
            payment_method = request.POST.get("payment_method")
            razorpay_payment_id = request.POST.get("razorpay_payment_id")  # ✅ IMPORTANT

            table = Table.objects.get(id=table_id)

            start_time = form.cleaned_data.get("time_slot_start")
            end_time = form.cleaned_data.get("time_slot_end")

            start_dt = datetime.combine(datetime.today(), start_time)
            end_dt = datetime.combine(datetime.today(), end_time)

            duration = (end_dt - start_dt).total_seconds() / 3600

            if duration <= 0:
                duration = 1

            duration = Decimal(str(duration)).quantize(Decimal("0.1"))
            price_per_hour = table.price_per_hour or Decimal("100")
            total_price = (price_per_hour * duration).quantize(Decimal("0.01"))

            amount = int(total_price * 100)

            # ✅ STEP 1: AJAX call → only send Razorpay data
            if payment_method == "online" and request.headers.get('x-requested-with') == 'XMLHttpRequest':
                return JsonResponse({
                    "amount": amount,
                    "key": settings.RAZORPAY_KEY_ID
                })

            # ✅ STEP 2: Save booking after payment / direct booking
            booking = form.save(commit=False)
            booking.user = request.user
            booking.table = table
            booking.restaurant = table.restaurant
            booking.payment_method = payment_method
            booking.total_amount = total_price  # ✅ ensure saved

            # ✅ CORRECT PAYMENT LOGIC
            if payment_method == "online":
                if razorpay_payment_id:
                    booking.payment_status = "paid"
                    booking.razorpay_payment_id = razorpay_payment_id
                else:
                    booking.payment_status = "pending"  # user didn’t complete payment
            else:
                booking.payment_status = "pending"

            booking.save()
            send_booking_email(request, booking)
            print("EMAIL TRIGGERED")
            return redirect("dashboard")

    else:
        form = BookingForm()

    return render(request, "bookings/book_table.html", {
        "form": form,
        "restaurants": restaurants,
        "tables": tables,
        "razorpay_key": settings.RAZORPAY_KEY_ID,
    })

@login_required
def booking_detail(request, pk):
    booking = get_object_or_404(Booking, pk=pk, user=request.user)
    review = Review.objects.filter(booking=booking).first()
    return render(request, 'bookings/booking_detail.html', {
        'booking': booking,
        'review': review,
        'today': date.today(),
        "hide_breadcrumbs": True,
    })
 
@login_required
def payment_page(request):

    total_price = request.session.get("total_price")
    table_id = request.session.get("table_id")

    if not total_price:
        return redirect("home")

    table = Table.objects.get(id=table_id)

    return render(request, "bookings/payment_confirm.html", {
        "total_price": total_price,
        "table": table,
        "razorpay_key": settings.RAZORPAY_KEY_ID,
    })
    
@login_required
def payment_success(request):

    data = request.session.get('booking_data')

    if not data:
        return redirect('home')

    form = BookingForm(data)

    if form.is_valid():

        booking = form.save(commit=False)
        booking.user = request.user

        table = Table.objects.get(id=data.get("table"))
        booking.table = table
        booking.restaurant = table.restaurant

        booking.save()

        # ✅ EMAIL (your original logic unchanged)
        context = {
            "name": request.user.get_full_name() or request.user.username,
            "restaurant": booking.restaurant.name,
            "table": booking.table.table_number,
            "date": booking.date,
            "time": booking.time_slot_start,
            "guests": booking.number_of_guests,
            "booking_id": booking.id,
        }

        subject = "Your SmartDine Reservation Confirmation"

        text_content = f"""
Hello {context['name']}

Your reservation is confirmed.

Restaurant: {context['restaurant']}
Table: {context['table']}
Date: {context['date']}
Time: {context['time']}
Guests: {context['guests']}

Booking ID: {context['booking_id']}
"""

        html_content = render_to_string("emails/booking_confirmation.html", context)

        email = EmailMultiAlternatives(
            subject,
            text_content,
            settings.DEFAULT_FROM_EMAIL,
            [request.user.email],
        )

        email.attach_alternative(html_content, "text/html")

        pdf_path = os.path.join(settings.BASE_DIR, "static/pdfs/SmartDine.pdf")

        if os.path.exists(pdf_path):
            email.attach_file(pdf_path)

        email.send(fail_silently=False)

    # ✅ Clear session
    request.session.pop('booking_data', None)
    request.session.pop('razorpay_order_id', None)

    messages.success(request, "Payment successful & booking confirmed 🎉")

    return redirect("dashboard")
 

def get_cities(request):
    cities = Restaurant.objects.values_list('city', flat=True).distinct()
    return JsonResponse(list(cities), safe=False)


def quick_search_tables(request):

    tables = Table.objects.filter(is_available=True)

    booking_date = request.GET.get("date")
    booking_time = request.GET.get("time")
    guests = request.GET.get("guests")
    table_type = request.GET.get("type")
    city = request.GET.get("city")  # ✅ NEW

    # City filter
    if city:
        tables = tables.filter(restaurant__city__icontains=city)

    if booking_date:

        if booking_time:
            start_time = datetime.strptime(booking_time, "%H:%M").time()
        else:
            start_time = datetime.strptime("19:00", "%H:%M").time()

        start_dt = datetime.combine(datetime.today(), start_time)
        end_dt = start_dt + timedelta(hours=2)
        end_time = end_dt.time()

        if guests and guests.isdigit():
            tables = tables.filter(capacity__gte=int(guests))

        if table_type:
            tables = tables.filter(table_type=table_type)

        available_tables = []

        for table in tables:
            if table.is_available_for_slot(booking_date, start_time, end_time):
                available_tables.append(table)

        tables = available_tables

    return render(request, "bookings/quick_search_results.html", {
        "tables": tables,
        "selected_date": booking_date,
        "selected_time": booking_time,
        "selected_guests": guests,
        "selected_type": table_type,
        "selected_city": city,
    })



@login_required
def cancel_booking(request, pk):
    booking = get_object_or_404(Booking, pk=pk, user=request.user)

    if request.method == 'POST':
 
        if booking.status in ['pending', 'confirmed']:
            booking.status = 'cancelled'
            booking.save()

            messages.success(
                request,
                f'Booking {booking.booking_reference} cancelled.'
            )
        else:
            messages.error(
                request,
                f'Booking cannot be cancelled (status: {booking.get_status_display()}).'
            )

        return redirect('dashboard')

    return render(request, 'bookings/cancel_confirm.html', {'booking': booking})


# ── Profile ──────────────────────────────────────────────────────────────────

@login_required
def profile(request):
    user = request.user
    user_profile = _get_or_create_profile(user)
    if request.method == 'POST':
        form = UserProfileForm(request.POST, request.FILES, instance=user_profile)
        if form.is_valid():
            fn = form.cleaned_data.get('first_name', '').strip()
            ln = form.cleaned_data.get('last_name', '').strip()
            em = form.cleaned_data.get('email', '').strip()
            if fn:
                user.first_name = fn
            if ln:
                user.last_name = ln
            if em and em != user.email:
                if AuthUser.objects.exclude(pk=user.pk).filter(email=em).exists():
                    messages.error(request, 'That email is already used by another account.')
                    return render(request, 'bookings/profile.html',
                                  {'form': form, 'user_profile': user_profile})
                user.email = em
            user.save()
            form.save()
            messages.success(request, 'Profile updated successfully!')
            return redirect('profile')
    else:
        form = UserProfileForm(instance=user_profile, initial={
            'first_name': user.first_name,
            'last_name':  user.last_name,
            'email':      user.email,
        })
    return render(request, 'bookings/profile.html', {
        'form': form,
        'user_profile': user_profile,
    })


# ── Reviews ──────────────────────────────────────────────────────────────────

@login_required
def add_review(request, booking_pk):
    booking = get_object_or_404(Booking, pk=booking_pk, user=request.user)
    if booking.status != 'completed':
        messages.error(request, 'You can only review completed bookings.')
        return redirect('booking_detail', pk=booking_pk)
    if Review.objects.filter(booking=booking).exists():
        messages.warning(request, 'You have already reviewed this booking.')
        return redirect('booking_detail', pk=booking_pk)
    if request.method == 'POST':
        form = ReviewForm(request.POST)
        if form.is_valid():
            review = form.save(commit=False)
            review.user    = request.user
            review.booking = booking
            review.save()
            messages.success(request, 'Thank you for your review!')
            return redirect('booking_detail', pk=booking_pk)
    else:
        form = ReviewForm()
    return render(request, 'bookings/add_review.html', {
        'form': form,
        'booking': booking,
    })


# ── Admin Stats API ──────────────────────────────────────────────────────────

def admin_stats(request):

    data = {
        "pending": Booking.objects.filter(status="pending").count(),
        "confirmed_today": Booking.objects.filter(
            status="confirmed",
            date=date.today()
        ).count(),
        "active_tables": Table.objects.filter(is_available=True).count(),
        "users": AuthUser.objects.count(),
        "pending_reviews": Review.objects.filter(is_approved=False).count()
    }

    return JsonResponse(data)

@login_required
def restaurant_dashboard(request):

    restaurant = Restaurant.objects.filter(owner=request.user).first()

    if not restaurant:
        messages.error(request, "You don't own any restaurant yet.")
        return redirect("restaurants")

    tables = restaurant.tables.all()
    bookings = restaurant.bookings.all()

    return render(request, "bookings/restaurant_dashboard.html", {
        "restaurant": restaurant,
        "tables": tables,
        "bookings": bookings
    })


def restaurants(request):
    restaurants = Restaurant.objects.all()
    return render(request, "bookings/restaurants.html", {"restaurants": restaurants})

def restaurant_list(request):
    restaurants = Restaurant.objects.all()
    return render(request, "restaurants/list.html", {
        "restaurants": restaurants
    })

def restaurant_detail(request, restaurant_id):

    restaurant = Restaurant.objects.get(id=restaurant_id)
    tables = restaurant.tables.filter(is_available=True)

    return render(request ,"bookings/restaurant_detail.html",{
        "restaurant": restaurant,
        "tables": tables,
        "hide_breadcrumbs": True
    })

def assign_restaurant_permissions(user):
    from bookings.models import Booking

    content_type = ContentType.objects.get_for_model(Booking)

    permissions = Permission.objects.filter(
        content_type=content_type,
        codename__in=[
            "view_booking",
            "add_booking",
            "change_booking",
            "delete_booking"
        ]
    )

    user.user_permissions.add(*permissions)


def create_restaurant(request):

    if request.method == "POST":
        name = request.POST.get("name")

        restaurant = Restaurant.objects.create(
            name=name,
            owner=request.user
        )

        # assign permissions automatically
        assign_restaurant_permissions(request.user)

        messages.success(request, "Restaurant created successfully 🍽️")

        return redirect("restaurant_dashboard")
    
    
    
def about_view(request):
    return render(request, "bookings/about_us.html")

def contact_view(request):
    return render(request, "bookings/contact_us.html")