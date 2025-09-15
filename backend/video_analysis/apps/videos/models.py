"""
Django Models for Video Analysis Platform

This module defines the database schema for the video analysis system.
It uses PostgreSQL with pgvector extension for vector storage and semantic search.

Core Models:
- Video: Main video entity with metadata, processing status, and analysis flags
- Scene: Video scene segmentation with timestamps and descriptions
- Keyframe: Important video frames with captions and OCR text
- TranscriptSpan: Speech transcription segments with timing
- TranscriptWord: Individual word-level transcription data
- ProcessingLog: Audit trail for video processing operations

Database Design:
- Uses UUID primary keys for security and scalability
- Tracks processing phases with progress percentages
- Stores S3 references for video files and generated assets
- Supports vector embeddings for semantic search
- Includes comprehensive metadata for AI analysis results

The schema supports the complete video analysis workflow from upload
through processing to final AI-powered insights and search capabilities.
"""

from django.db import models
from django.contrib.postgres.fields import ArrayField
from pgvector.django import VectorField
import uuid

class Video(models.Model):
    PHASE_CHOICES = [
        ('uploaded', 'Uploaded'),
        ('phase1', 'Phase 1 - Validation'),
        ('phase2', 'Phase 2 - Processing'),
        ('phase3', 'Phase 3 - Analysis'),
        ('completed', 'Completed'),
        ('failed', 'Failed'),
    ]
    
    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    filename = models.CharField(max_length=255)
    content_type = models.CharField(max_length=100)
    file_size = models.BigIntegerField()
    s3_key = models.CharField(max_length=500)
    s3_bucket = models.CharField(max_length=255)
    
    # Phase tracking
    phase = models.CharField(max_length=20, choices=PHASE_CHOICES, default='uploaded')
    phase1_progress = models.IntegerField(default=0)
    phase2_progress = models.IntegerField(default=0)
    phase3_progress = models.IntegerField(default=0)
    
    # Video metadata
    duration = models.FloatField(null=True, blank=True)
    width = models.IntegerField(null=True, blank=True)
    height = models.IntegerField(null=True, blank=True)
    fps = models.FloatField(null=True, blank=True)
    codec = models.CharField(max_length=50, null=True, blank=True)
    
    # Processing flags
    has_transcript = models.BooleanField(default=False)
    has_scenes = models.BooleanField(default=False)
    has_keyframes = models.BooleanField(default=False)
    has_captions = models.BooleanField(default=False)
    has_ocr = models.BooleanField(default=False)
    chat_ready = models.BooleanField(default=False)
    
    # Timestamps
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)
    
    # Error tracking
    error_message = models.TextField(null=True, blank=True)
    error_phase = models.CharField(max_length=20, null=True, blank=True)
    
    class Meta:
        db_table = 'videos'
        indexes = [
            models.Index(fields=['phase']),
            models.Index(fields=['created_at']),
            models.Index(fields=['chat_ready']),
        ]

class Scene(models.Model):
    video = models.ForeignKey(Video, on_delete=models.CASCADE, related_name='scenes')
    scene_number = models.IntegerField()
    start_time = models.FloatField()  # seconds
    end_time = models.FloatField()    # seconds
    confidence = models.FloatField(default=1.0)
    
    # AI-generated summary
    summary = models.TextField(null=True, blank=True)
    summary_embedding = VectorField(dimensions=1536, null=True, blank=True)
    
    created_at = models.DateTimeField(auto_now_add=True)
    
    class Meta:
        db_table = 'scenes'
        unique_together = ['video', 'scene_number']
        indexes = [
            models.Index(fields=['video', 'start_time']),
        ]

class Keyframe(models.Model):
    video = models.ForeignKey(Video, on_delete=models.CASCADE, related_name='keyframes')
    scene = models.ForeignKey(Scene, on_delete=models.CASCADE, related_name='keyframes', null=True, blank=True)
    
    frame_number = models.IntegerField()
    timestamp = models.FloatField()  # seconds
    s3_key = models.CharField(max_length=500)  # Path to keyframe image
    
    # AI-generated caption
    caption = models.TextField(null=True, blank=True)
    caption_embedding = VectorField(dimensions=1536, null=True, blank=True)
    
    # OCR results
    ocr_text = models.TextField(null=True, blank=True)
    ocr_embedding = VectorField(dimensions=1536, null=True, blank=True)
    ocr_confidence = models.FloatField(null=True, blank=True)
    
    created_at = models.DateTimeField(auto_now_add=True)
    
    class Meta:
        db_table = 'keyframes'
        unique_together = ['video', 'frame_number']
        indexes = [
            models.Index(fields=['video', 'timestamp']),
        ]

class TranscriptSpan(models.Model):
    video = models.ForeignKey(Video, on_delete=models.CASCADE, related_name='transcript_spans')
    
    span_number = models.IntegerField()
    start_time = models.FloatField()  # seconds
    end_time = models.FloatField()    # seconds
    text = models.TextField()
    confidence = models.FloatField(default=1.0)
    
    # Embeddings for semantic search
    embedding = VectorField(dimensions=1536)
    
    created_at = models.DateTimeField(auto_now_add=True)
    
    class Meta:
        db_table = 'transcript_spans'
        unique_together = ['video', 'span_number']
        indexes = [
            models.Index(fields=['video', 'start_time']),
        ]

class TranscriptWord(models.Model):
    transcript_span = models.ForeignKey(TranscriptSpan, on_delete=models.CASCADE, related_name='words')
    
    word = models.CharField(max_length=100)
    start_time = models.FloatField()  # seconds
    end_time = models.FloatField()    # seconds
    confidence = models.FloatField(default=1.0)
    
    class Meta:
        db_table = 'transcript_words'
        indexes = [
            models.Index(fields=['transcript_span', 'start_time']),
        ]

class ProcessingLog(models.Model):
    PHASE_CHOICES = Video.PHASE_CHOICES
    
    video = models.ForeignKey(Video, on_delete=models.CASCADE, related_name='processing_logs')
    phase = models.CharField(max_length=20, choices=PHASE_CHOICES)
    
    started_at = models.DateTimeField()
    completed_at = models.DateTimeField(null=True, blank=True)
    latency_ms = models.IntegerField(null=True, blank=True)
    
    # AI service metrics
    tokens_in = models.IntegerField(null=True, blank=True)
    tokens_out = models.IntegerField(null=True, blank=True)
    provider = models.CharField(max_length=50, null=True, blank=True)  # 'openai', 'anthropic'
    
    # Error tracking
    error_message = models.TextField(null=True, blank=True)
    success = models.BooleanField(default=True)
    
    created_at = models.DateTimeField(auto_now_add=True)
    
    class Meta:
        db_table = 'processing_logs'
        indexes = [
            models.Index(fields=['video', 'phase']),
            models.Index(fields=['created_at']),
        ]