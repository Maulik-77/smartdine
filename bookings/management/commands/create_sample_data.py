from django.core.management.base import BaseCommand
from django.contrib.auth.models import User
from datetime import date, time, timedelta
from bookings.models import Table, Restaurant, UserProfile, Booking, Review


class Command(BaseCommand):
    help = "Populate the database with sample restaurant data"

    def handle(self, *args, **kwargs):

        self.stdout.write("\n🍽️  Creating sample data...\n")

        # ── Create Admin / Owner ─────────────────────────────────

        admin, created = User.objects.get_or_create(
            username="admin",
            defaults={
                "email": "admin@restaurant.com",
                "first_name": "Admin",
                "last_name": "User",
                "is_staff": True,
                "is_superuser": True,
            },
        )

        if created:
            admin.set_password("admin123")
            admin.save()
            self.stdout.write("  ✓ Admin created")

        UserProfile.objects.get_or_create(user=admin)

        # ── Create Restaurant ────────────────────────────────────

        restaurant, created = Restaurant.objects.get_or_create(
            name="Smartdine Restaurant Booking",
            defaults={
                "owner": admin,
                "address": "123 Fine Dining Street",
                "city": "Gourmet City",
                "phone": "+1 555 123456",
                "opening_time": time(10, 0),
                "closing_time": time(23, 0),
            },
        )

        self.stdout.write(f"  ✓ Restaurant: {restaurant.name}")

        # ── Tables ───────────────────────────────────────────────

        tables_data = [
            dict(table_number="T01", capacity=2, table_type="indoor", price_per_hour=15),
            dict(table_number="T02", capacity=4, table_type="indoor", price_per_hour=20),
            dict(table_number="T03", capacity=6, table_type="outdoor", price_per_hour=25),
            dict(table_number="T04", capacity=8, table_type="private", price_per_hour=60),
            dict(table_number="T05", capacity=4, table_type="rooftop", price_per_hour=35),
        ]

        created_tables = {}

        for td in tables_data:
            table, created = Table.objects.get_or_create(
                table_number=td["table_number"],
                defaults={
                    **td,
                    "restaurant": restaurant,
                },
            )

            created_tables[table.table_number] = table

            self.stdout.write(f"  {'✓' if created else '·'} Table {table.table_number}")

        # ── Users ────────────────────────────────────────────────

        users = {}

        sample_users = [
            dict(username="john_doe", email="john@test.com", pw="test1234", fn="John", ln="Doe"),
            dict(username="jane_smith", email="jane@test.com", pw="test1234", fn="Jane", ln="Smith"),
        ]

        for u in sample_users:

            user, created = User.objects.get_or_create(
                username=u["username"],
                defaults={
                    "email": u["email"],
                    "first_name": u["fn"],
                    "last_name": u["ln"],
                },
            )

            if created:
                user.set_password(u["pw"])
                user.save()
                self.stdout.write(f"  ✓ User {user.username}")

            UserProfile.objects.get_or_create(user=user)

            users[u["username"]] = user

        # ── Bookings ─────────────────────────────────────────────

        if Booking.objects.count() == 0:

            today = date.today()

            bookings_data = [
                dict(
                    user=users["john_doe"],
                    table=created_tables["T02"],
                    restaurant=restaurant,
                    date=today + timedelta(days=3),
                    time_slot_start=time(19, 0),
                    time_slot_end=time(21, 0),
                    number_of_guests=3,
                    occasion="birthday",
                    status="confirmed",
                ),
                dict(
                    user=users["jane_smith"],
                    table=created_tables["T05"],
                    restaurant=restaurant,
                    date=today + timedelta(days=7),
                    time_slot_start=time(20, 0),
                    time_slot_end=time(22, 0),
                    number_of_guests=2,
                    occasion="anniversary",
                    status="pending",
                ),
            ]

            for bd in bookings_data:
                booking = Booking(**bd)
                booking.save()
                self.stdout.write(f"  ✓ Booking {booking.booking_reference}")

        # ── Reviews ──────────────────────────────────────────────

        for booking in Booking.objects.filter(status="completed"):

            if not Review.objects.filter(booking=booking).exists():

                Review.objects.create(
                    user=booking.user,
                    booking=booking,
                    rating=5,
                    comment="Amazing dining experience!",
                    is_approved=True,
                )

        self.stdout.write(self.style.SUCCESS("\n✅ Sample data created!\n"))