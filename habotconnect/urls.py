"""HabotConnect Root URL Configuration."""

from django.contrib import admin
from django.urls import path, include

urlpatterns = [
    path('admin/', admin.site.urls),
    path('api/v1/', include('api.urls')),
    path('api/', include('api.urls')),  # Alias to support both /api/v1/ and /api/ paths as per spec
]
