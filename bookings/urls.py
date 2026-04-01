from django.urls import path
from . import views 
from django.contrib.auth import views as auth_views 

urlpatterns = [
    path('', views.home, name='home'),
    path('register/', views.register_view, name='register'),
    path('verify-otp/', views.verify_otp, name='verify_otp'),
    path('login/', views.login_view, name='login'),
    path(
    "password-reset/",
    auth_views.PasswordResetView.as_view(
        template_name="bookings/password_reset.html",
        email_template_name="emails/password_reset_email.html",
        subject_template_name="emails/password_reset_subject.txt",),
        name="password_reset",
    ),
    path('password-reset/done/', auth_views.PasswordResetDoneView.as_view(template_name='bookings/password_reset_done.html'),name='password_reset_done'),
    path('reset/<uidb64>/<token>/', auth_views.PasswordResetConfirmView.as_view(template_name='bookings/password_reset_confirm.html'),name='password_reset_confirm'),
    path('reset/done/', auth_views.PasswordResetCompleteView.as_view(template_name='bookings/password_reset_complete.html'),name='password_reset_complete'),
    path('redirect/', views.redirect_dashboard, name='redirect_dashboard'),
    path('logout/', views.user_logout, name='user_logout'),
    path('dashboard/', views.dashboard, name='dashboard'), 
    path("tables/", views.tables_list, name="tables"),
    path("tables/<int:pk>/", views.table_detail, name="table_detail"),
    path('api/cities/', views.get_cities, name='get_cities'),
    path('book/', views.book_table, name='book_table'), 
    path('payment/', views.payment_page, name='payment_page'),
    path('payment-success/', views.payment_success, name='payment_success'), 
    path("book/<int:pk>/", views.book_table_specific, name="book_table_specific"),
    path('booking/<int:pk>/', views.booking_detail, name='booking_detail'),
    path("quick-search/", views.quick_search_tables, name="quick_search"),
    path('booking/<int:pk>/cancel/', views.cancel_booking, name='cancel_booking'),
    path('booking/<int:booking_pk>/review/', views.add_review, name='add_review'),
    path('profile/', views.profile, name='profile'),
    path('menu/', views.menu_view, name='menu'),
    path('about/', views.about_view, name='about'),
    path('contact/', views.contact_view, name='contact'),
    path("restaurant/dashboard/", views.restaurant_dashboard, name="restaurant_dashboard"),
    path("restaurants/", views.restaurants, name="restaurants"),
    path("restaurants/", views.restaurant_list, name="restaurant_list"),
    path("admin/stats-api/", views.admin_stats, name="admin_stats"),
    path("restaurant/<int:restaurant_id>/", views.restaurant_detail, name="restaurant_detail"),
    path(
    "restaurant/<int:restaurant_id>/table/<int:table_id>/book/",
    views.book_table,
    name="restaurant_table_book"
),
]


