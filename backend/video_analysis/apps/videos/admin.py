from django.contrib import admin
from .models import Video, Scene, Keyframe, TranscriptSpan, TranscriptWord, ProcessingLog

@admin.register(Video)
class VideoAdmin(admin.ModelAdmin):
    list_display = ['id', 'filename', 'phase', 'duration', 'chat_ready', 'created_at']
    list_filter = ['phase', 'chat_ready', 'has_transcript', 'has_scenes']
    search_fields = ['filename', 'id']
    readonly_fields = ['id', 'created_at', 'updated_at']

@admin.register(Scene)
class SceneAdmin(admin.ModelAdmin):
    list_display = ['video', 'scene_number', 'start_time', 'end_time', 'confidence']
    list_filter = ['video__phase']
    search_fields = ['video__filename']

@admin.register(Keyframe)
class KeyframeAdmin(admin.ModelAdmin):
    list_display = ['video', 'frame_number', 'timestamp', 'caption']
    list_filter = ['video__phase']
    search_fields = ['video__filename', 'caption']

@admin.register(TranscriptSpan)
class TranscriptSpanAdmin(admin.ModelAdmin):
    list_display = ['video', 'span_number', 'start_time', 'end_time', 'text']
    list_filter = ['video__phase']
    search_fields = ['video__filename', 'text']

@admin.register(ProcessingLog)
class ProcessingLogAdmin(admin.ModelAdmin):
    list_display = ['video', 'phase', 'started_at', 'completed_at', 'success', 'latency_ms']
    list_filter = ['phase', 'success', 'provider']
    search_fields = ['video__filename']