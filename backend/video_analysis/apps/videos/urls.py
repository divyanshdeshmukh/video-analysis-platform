from django.urls import path
from . import views

urlpatterns = [
    # Video upload and management
    path('video/upload/', views.upload_video, name='upload_video'),
    path('video/confirm/', views.confirm_upload, name='confirm_upload'),
    
    # Video information endpoints
    path('video/<uuid:video_id>/', views.video_detail, name='video_detail'),
    path('video/<uuid:video_id>/status/', views.video_status, name='video_status'),
    path('video/<uuid:video_id>/context/', views.video_context, name='video_context'),
    path('video/<uuid:video_id>/moments/', views.video_moments, name='video_moments'),
    
    # Video management
    path('video/<uuid:video_id>/delete/', views.delete_video, name='delete_video'),
]