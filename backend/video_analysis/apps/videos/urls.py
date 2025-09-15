from django.urls import path
from . import views
from . import progress_views

urlpatterns = [
    # Video upload endpoints
    path('video/upload/', views.upload_video, name='upload_video'),
    path('video/confirm/', views.confirm_upload, name='confirm_upload'),
    
    # Progress and analysis endpoints
    path('video/<uuid:video_id>/progress/', progress_views.get_video_progress, name='video_progress'),
    path('video/<uuid:video_id>/ask/', progress_views.ask_question, name='ask_question'),
    path('video/<uuid:video_id>/summary/', progress_views.get_video_summary, name='video_summary'),
]
