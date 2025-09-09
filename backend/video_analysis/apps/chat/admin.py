from django.contrib import admin
from .models import ChatSession, ChatMessage

@admin.register(ChatSession)
class ChatSessionAdmin(admin.ModelAdmin):
    list_display = ['id', 'video', 'created_at', 'last_activity']
    list_filter = ['created_at', 'last_activity']
    search_fields = ['video__filename']
    readonly_fields = ['id', 'created_at']

@admin.register(ChatMessage)
class ChatMessageAdmin(admin.ModelAdmin):
    list_display = ['id', 'session', 'type', 'content', 'created_at', 'response_time_ms']
    list_filter = ['type', 'created_at']
    search_fields = ['content', 'session__video__filename']
    readonly_fields = ['id', 'created_at']