from django.db import models
from apps.videos.models import Video
import uuid

class ChatSession(models.Model):
    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    video = models.ForeignKey(Video, on_delete=models.CASCADE, related_name='chat_sessions')
    created_at = models.DateTimeField(auto_now_add=True)
    last_activity = models.DateTimeField(auto_now=True)
    
    class Meta:
        db_table = 'chat_sessions'
        indexes = [
            models.Index(fields=['video', 'created_at']),
        ]

class ChatMessage(models.Model):
    TYPE_CHOICES = [
        ('user', 'User'),
        ('assistant', 'Assistant'),
    ]
    
    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    session = models.ForeignKey(ChatSession, on_delete=models.CASCADE, related_name='messages')
    type = models.CharField(max_length=20, choices=TYPE_CHOICES)
    content = models.TextField()
    
    # Response metadata
    response_time_ms = models.IntegerField(null=True, blank=True)
    tokens_used = models.IntegerField(null=True, blank=True)
    confidence_score = models.FloatField(null=True, blank=True)
    
    # JSON field for structured response data
    metadata = models.JSONField(null=True, blank=True)  # timestamps, sources, etc.
    
    created_at = models.DateTimeField(auto_now_add=True)
    
    class Meta:
        db_table = 'chat_messages'
        indexes = [
            models.Index(fields=['session', 'created_at']),
            models.Index(fields=['type', 'created_at']),
        ]