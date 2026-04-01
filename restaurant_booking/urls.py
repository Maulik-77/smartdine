from django.contrib import admin
from django.urls import path, include
from django.conf import settings
from django.conf.urls.static import static
from bookings import views as booking_views  
from bookings.views import admin_logout

admin.site.site_header = "Smartdine"
admin.site.site_title = "Smartdine Admin"
admin.site.index_title = ""

urlpatterns = [
    # Admin stats API MUST come before admin/ to avoid namespace collision
    path('admin/stats-api/', booking_views.admin_stats, name='admin_stats_api'),
    path('admin/', admin.site.urls), 
    path('logout/', admin_logout, name='admin_logout'),
    path('', include('bookings.urls')), 
] + static(settings.MEDIA_URL, document_root=settings.MEDIA_ROOT)
