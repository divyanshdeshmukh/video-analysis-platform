from django.contrib import admin
from django.urls import path, include
from apps.videos.views import health_check

urlpatterns = [
    path('admin/', admin.site.urls),
    path('api/', include('apps.videos.urls')),
    path('healthz/', health_check, name='health_check'),
]
