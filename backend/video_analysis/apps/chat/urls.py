from django.urls import path
from . import views

urlpatterns = [
    path('chat/', views.chat_message, name='chat_message'),
    path('chat/session/', views.create_chat_session, name='create_chat_session'),
    path('chat/<uuid:video_id>/history/', views.chat_history, name='chat_history'),
]