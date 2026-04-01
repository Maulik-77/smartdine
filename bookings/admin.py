from django.contrib import admin
from django.contrib.auth.admin import UserAdmin as BaseUserAdmin
from django.contrib.auth.models import User, Group
from django.utils.html import format_html
from django.db.models import Count
from django.urls import reverse
from django.utils.safestring import mark_safe
from django.contrib.auth.models import Permission
from django.contrib.contenttypes.models import ContentType
from .models import Table, Booking, UserProfile, Restaurant, Review, TableImage
 


# ─────────────────────────────────────────────
# USER PROFILE INLINE
# ─────────────────────────────────────────────

class UserProfileInline(admin.StackedInline):
    model = UserProfile
    can_delete = False
    verbose_name_plural = "Profile"
    fields = ("phone", "address", "date_of_birth", "avatar", "newsletter")
    extra = 0

    def has_add_permission(self, request, obj=None):
        if obj and not UserProfile.objects.filter(user=obj).exists():
            return True
        return False


# ─────────────────────────────────────────────
# CUSTOM USER ADMIN
# ─────────────────────────────────────────────

class CustomUserAdmin(BaseUserAdmin):

    inlines = (UserProfileInline,)

    list_display = [
        "username",
        "email",
        "full_name",
        "is_active",
        "is_staff",
        "date_joined",
        "booking_count_display",
    ]

    list_filter = ["is_staff", "is_active", "is_superuser", "date_joined"]

    search_fields = ["username", "email", "first_name", "last_name"]

    ordering = ["-date_joined"]

    def has_module_permission(self, request):
        return request.user.is_superuser

    def has_view_permission(self, request, obj=None):
        return request.user.is_superuser

    def full_name(self, obj):
        name = obj.get_full_name()
        return name if name else mark_safe('<span style="color:#5a5650;">—</span>')
    full_name.short_description = "Full Name"

    def booking_count_display(self, obj):

        count = obj.bookings.count()

        if count:
            url = reverse("admin:bookings_booking_changelist") + f"?user__id__exact={obj.id}"

            return format_html(
                '<a href="{}" style="color:#c9a84c;font-weight:600;">{} booking{}</a>',
                url,
                count,
                "s" if count != 1 else "",
            )

        return mark_safe('<span style="color:#5a5650;">0</span>')

    booking_count_display.short_description = "Bookings"


admin.site.unregister(User)
admin.site.register(User, CustomUserAdmin)


# ─────────────────────────────────────────────
# GROUP ADMIN (SUPERUSER ONLY)
# ─────────────────────────────────────────────

class GroupAdmin(admin.ModelAdmin):

    def has_module_permission(self, request):
        return request.user.is_superuser


admin.site.unregister(Group)
admin.site.register(Group, GroupAdmin)


# ─────────────────────────────────────────────
# RESTAURANT ADMIN
# ─────────────────────────────────────────────

@admin.register(Restaurant)
class RestaurantAdmin(admin.ModelAdmin):

    list_display = ["name", "city", "owner", "phone", "opening_time", "closing_time"]

    search_fields = ["name", "city", "owner__username"]

    ordering = ["name"]

    def get_queryset(self, request):

        qs = super().get_queryset(request)

        if request.user.is_superuser:
            return qs

        return qs.filter(owner=request.user)

    def has_change_permission(self, request, obj=None):

        if request.user.is_superuser:
            return True

        if obj and obj.owner == request.user:
            return True

        return False

    def save_model(self, request, obj, form, change):

        super().save_model(request, obj, form, change)

        if obj.owner:

            user = obj.owner

            # Make restaurant owner admin staff
            user.is_staff = True

            # Get content types
            booking_ct = ContentType.objects.get_for_model(Booking)
            table_ct = ContentType.objects.get_for_model(Table)
            review_ct = ContentType.objects.get_for_model(Review)

            # Get permissions for Booking, Table, Review
            permissions = Permission.objects.filter(
                content_type__in=[booking_ct, table_ct, review_ct]
            )

            # Assign permissions
            user.user_permissions.add(*permissions)

            user.save()

    def has_add_permission(self, request):
        return request.user.is_superuser

    def has_delete_permission(self, request, obj=None):
        return request.user.is_superuser


# ─────────────────────────────────────────────
# TABLE ADMIN
# ─────────────────────────────────────────────

class TableImageInline(admin.TabularInline):
    model = TableImage
    extra = 3

@admin.register(Table)
class TableAdmin(admin.ModelAdmin):

    inlines = [TableImageInline] 

    list_display = [
        "restaurant",
        "table_number",
        "table_type_badge",
        "capacity",
        "price_display",
        "is_available",
        "active_bookings_count",
    ]

    list_filter = ["restaurant", "table_type", "is_available"]

    def get_queryset(self, request):

        qs = super().get_queryset(request).annotate(_booking_count=Count("bookings"))

        if request.user.is_superuser:
            return qs

        return qs.filter(restaurant__owner=request.user)

    def get_fields(self, request, obj=None):

        fields = list(super().get_fields(request, obj))

        if not request.user.is_superuser and "restaurant" in fields:
            fields.remove("restaurant")

        return fields

    def save_model(self, request, obj, form, change):

        if not request.user.is_superuser:
            obj.restaurant = request.user.owned_restaurants.first()

        super().save_model(request, obj, form, change)

    def has_change_permission(self, request, obj=None):

        if request.user.is_superuser:
            return True

        if obj and obj.restaurant.owner == request.user:
            return True

        return False

    def has_delete_permission(self, request, obj=None):

        if request.user.is_superuser:
            return True

        if obj and obj.restaurant.owner == request.user:
            return True

        return False

    def table_type_badge(self, obj):

        colors = {
            "indoor": "#5b9bd5",
            "outdoor": "#4caf7d",
            "private": "#9b72cf",
            "bar": "#e09a32",
            "rooftop": "#e05e8a",
        }

        color = colors.get(obj.table_type, "#666")

        return format_html(
            '<span style="background:{};color:#fff;padding:4px 12px;border-radius:20px;font-size:11px;font-weight:600;">{}</span>',
            color,
            obj.get_table_type_display(),
        )

    table_type_badge.short_description = "Type"

    def price_display(self, obj):

        if obj.price_per_hour > 0:
            return format_html(
                '<span style="color:#c9a84c;font-weight:600;">${}/hr</span>',
                obj.price_per_hour,
            )

        return mark_safe('<span style="color:#5a5650;">Free</span>')

    price_display.short_description = "Price"

    def active_bookings_count(self, obj):

        count = obj.bookings.filter(status__in=["pending", "confirmed"]).count()

        if count == 0:
            return mark_safe('<span style="color:#5a5650;">0</span>')

        url = reverse("admin:bookings_booking_changelist") + f"?table__id__exact={obj.id}"

        return format_html(
            '<a href="{}" style="color:#e09a32;font-weight:700;">{} active</a>',
            url,
            count,
        )

    active_bookings_count.short_description = "Active Bookings"


# ─────────────────────────────────────────────
# BOOKING ADMIN
# ─────────────────────────────────────────────


@admin.register(Booking)
class BookingAdmin(admin.ModelAdmin):

    list_display = [
        "booking_reference",
        "restaurant",
        "customer_info",
        "table_info",
        "date_display",
        "time_range",
        "guest_count",
        "payment_info",     # ✅ NEW
        "status",
    ]

    list_filter = [
        "restaurant",
        "status",
        "payment_method",   # ✅ NEW
        "payment_status",   # ✅ NEW
        "date",
        "table__table_type",
    ]

    search_fields = [
        "booking_reference",
        "user__username",
        "user__email",
        "user__first_name",
        "user__last_name",
        "razorpay_payment_id",   # ✅ NEW
    ]

    date_hierarchy = "date"

    list_editable = ["status"]

    readonly_fields = [
        "booking_reference",
        "total_amount",
        "payment_method",        # ✅ optional readonly
        "payment_status",
        "razorpay_payment_id",
        "created_at",
        "updated_at",
    ]

    ordering = ["-created_at"]

    # ✅ Restrict restaurant owners
    def get_queryset(self, request):
        qs = super().get_queryset(request)

        if request.user.is_superuser:
            return qs

        return qs.filter(restaurant__owner=request.user)

    # ✅ CUSTOMER INFO
    def customer_info(self, obj):
        name = obj.user.get_full_name() or obj.user.username
        url = reverse("admin:auth_user_change", args=[obj.user.pk])

        return format_html(
            '<a href="{}" style="font-weight:600;color:#c9a84c;">{}</a><br>'
            '<small style="color:#5a5650;">{}</small>',
            url,
            name,
            obj.user.email,
        )

    customer_info.short_description = "Customer"

    # ✅ TABLE INFO
    def table_info(self, obj):
        url = reverse("admin:bookings_table_change", args=[obj.table.pk])

        return format_html(
            '<a href="{}" style="color:#c9a84c;font-weight:600;">Table #{}</a><br>'
            '<small style="color:#5a5650;">{}</small>',
            url,
            obj.table.table_number,
            obj.table.get_table_type_display(),
        )

    table_info.short_description = "Table"

    # ✅ DATE DISPLAY
    def date_display(self, obj):
        from datetime import date

        today = date.today()

        if obj.date == today:
            return mark_safe('<span style="color:#4caf7d;font-weight:700;">Today</span>')

        elif obj.date > today:
            delta = (obj.date - today).days

            return format_html(
                '<span style="color:#c9a84c;">{}</span><br>'
                '<small style="color:#5a5650;">in {} day{}</small>',
                obj.date.strftime("%b %d"),
                delta,
                "s" if delta != 1 else "",
            )

        return format_html(
            '<span style="color:#5a5650;">{}</span>',
            obj.date.strftime("%b %d, %Y")
        )

    date_display.short_description = "Date"

    # ✅ TIME RANGE
    def time_range(self, obj):
        return format_html(
            '<span style="color:#9d9680;">{} – {}</span>',
            obj.time_slot_start.strftime("%I:%M %p"),
            obj.time_slot_end.strftime("%I:%M %p"),
        )

    time_range.short_description = "Time"

    # ✅ GUEST COUNT
    def guest_count(self, obj):
        return format_html(
            '<span style="color:#9d9680;">{} Guests</span>',
            obj.number_of_guests
        )

    guest_count.short_description = "Guests"
 
    def payment_info(self, obj):
 
        if obj.payment_method == "online":
        
            # 🟢 SUCCESS
            if obj.payment_status == "paid":
                return format_html(
                    '<span style="color:#4caf7d;font-weight:600;">Paid Online</span><br>'
                    '<small style="color:#5a5650;">ID: {}</small>',
                    obj.razorpay_payment_id or "Payment ID"
                )

            # 🟡 PENDING (NOT FAILED)
            return format_html(
                '<span style="color:#f4b400;font-weight:600;">Payment Pending</span>'
            )

        # 🟡 PAY AT RESTAURANT
        return format_html(
            '<span style="color:#c9a84c;font-weight:600;">Pay at Restaurant</span>'
        )

        payment_info.short_description = "Payment"

# ─────────────────────────────────────────────
# REVIEW ADMIN
# ─────────────────────────────────────────────

@admin.register(Review)
class ReviewAdmin(admin.ModelAdmin):

    list_display = ["restaurant", "user", "rating", "created_at"]

    list_filter = ["rating", "restaurant"]

    search_fields = ["user__username", "restaurant__name"]

    ordering = ["-created_at"]

    list_display = [
        'user_link', 'star_rating', 'short_comment',
        'booking_ref', 'is_approved', 'approval_badge', 'created_at'
    ]

    list_filter = ['rating', 'is_approved', 'created_at']
    list_editable = ['is_approved']

    def user_link(self, obj):
        url = reverse('admin:auth_user_change', args=[obj.user.pk])
        name = obj.user.get_full_name() or obj.user.username
        return format_html('<a href="{}">{}</a>', url, name)

    def star_rating(self, obj):
        stars = "★" * obj.rating + "☆" * (5 - obj.rating)
        return format_html('<span style="color:#c9a84c;">{}</span>', stars)

    def short_comment(self, obj):
        text = obj.comment[:70] + "…" if len(obj.comment) > 70 else obj.comment
        return format_html('<span style="color:#9d9680;">{}</span>', text)

    def booking_ref(self, obj):
        if obj.booking:
            url = reverse('admin:bookings_booking_change', args=[obj.booking.pk])
            return format_html('<a href="{}">{}</a>', url, obj.booking.booking_reference)
        return mark_safe('<span style="color:#5a5650;">—</span>')

    def approval_badge(self, obj):
        if obj.is_approved:
            return mark_safe('<span style="color:#4caf7d;">✓ Visible</span>')
        return mark_safe('<span style="color:#e05252;">✗ Hidden</span>')