from rest_framework import serializers
from .models import Video, Scene, Keyframe, TranscriptSpan, TranscriptWord, ProcessingLog

class VideoSerializer(serializers.ModelSerializer):
    class Meta:
        model = Video
        fields = [
            'id', 'filename', 'content_type', 'duration', 'width', 'height',
            'phase', 'phase1_progress', 'phase2_progress', 'phase3_progress',
            'has_transcript', 'has_scenes', 'has_keyframes', 'has_captions',
            'has_ocr', 'chat_ready', 'created_at', 'updated_at'
        ]
        read_only_fields = ['id', 'created_at', 'updated_at']

class SceneSerializer(serializers.ModelSerializer):
    class Meta:
        model = Scene
        fields = ['scene_number', 'start_time', 'end_time', 'confidence', 'summary']

class KeyframeSerializer(serializers.ModelSerializer):
    image_url = serializers.SerializerMethodField()
    
    class Meta:
        model = Keyframe
        fields = ['frame_number', 'timestamp', 'caption', 'ocr_text', 'image_url']
    
    def get_image_url(self, obj):
        from .services.s3_service import S3Service
        s3_service = S3Service()
        return s3_service.get_object_url(obj.s3_key)

class TranscriptSpanSerializer(serializers.ModelSerializer):
    class Meta:
        model = TranscriptSpan
        fields = ['span_number', 'start_time', 'end_time', 'text', 'confidence']

class VideoStatusSerializer(serializers.ModelSerializer):
    processing_progress = serializers.SerializerMethodField()
    estimated_completion = serializers.SerializerMethodField()
    features_ready = serializers.SerializerMethodField()
    
    class Meta:
        model = Video
        fields = [
            'id', 'phase', 'processing_progress', 'estimated_completion',
            'features_ready', 'error_message', 'error_phase'
        ]
    
    def get_processing_progress(self, obj):
        return {
            'phase1': obj.phase1_progress,
            'phase2': obj.phase2_progress,
            'phase3': obj.phase3_progress,
            'overall': (obj.phase1_progress + obj.phase2_progress + obj.phase3_progress) // 3
        }
    
    def get_estimated_completion(self, obj):
        if obj.phase == 'completed':
            return 0
        elif obj.phase == 'failed':
            return None
        elif obj.phase == 'phase1':
            return 70 - obj.phase1_progress  # Rough seconds estimate
        elif obj.phase == 'phase2':
            return 60 - obj.phase2_progress
        elif obj.phase == 'phase3':
            return 60 - obj.phase3_progress
        return None
    
    def get_features_ready(self, obj):
        return {
            'upload': True,
            'basic_info': obj.phase1_progress >= 100,
            'transcript': obj.has_transcript,
            'scenes': obj.has_scenes,
            'keyframes': obj.has_keyframes,
            'chat': obj.chat_ready,
            'captions': obj.has_captions,
            'ocr': obj.has_ocr
        }

class VideoContextSerializer(serializers.ModelSerializer):
    scenes = SceneSerializer(many=True, read_only=True)
    keyframes = KeyframeSerializer(many=True, read_only=True)
    transcript_spans = TranscriptSpanSerializer(many=True, read_only=True)
    thumbnail_url = serializers.SerializerMethodField()
    
    class Meta:
        model = Video
        fields = [
            'id', 'filename', 'duration', 'width', 'height', 'created_at',
            'thumbnail_url', 'scenes', 'keyframes', 'transcript_spans'
        ]
    
    def get_thumbnail_url(self, obj):
        from .services.s3_service import S3Service
        s3_service = S3Service()
        thumb_s3_key = f"thumbnails/{obj.id}.jpg"
        return s3_service.get_object_url(thumb_s3_key)

class VideoMomentsSerializer(serializers.ModelSerializer):
    moments = serializers.SerializerMethodField()
    
    class Meta:
        model = Video
        fields = ['id', 'filename', 'duration', 'moments']
    
    def get_moments(self, obj):
        moments = []
        
        # Add scene boundaries as moments
        for scene in obj.scenes.all()[:10]:  # Limit to 10 scenes
            moments.append({
                'timestamp': scene.start_time,
                'type': 'scene_start',
                'label': f"Scene {scene.scene_number}",
                'description': scene.summary[:100] if scene.summary else None
            })
        
        # Add key transcript moments (high confidence, longer spans)
        key_spans = obj.transcript_spans.filter(
            confidence__gte=0.8,
            end_time__gt=5  # Longer than 5 seconds
        ).order_by('-confidence')[:5]
        
        for span in key_spans:
            moments.append({
                'timestamp': span.start_time,
                'type': 'transcript_highlight',
                'label': span.text[:50] + '...' if len(span.text) > 50 else span.text,
                'description': span.text
            })
        
        # Add keyframe moments with captions
        key_keyframes = obj.keyframes.filter(caption__isnull=False)[:5]
        for keyframe in key_keyframes:
            moments.append({
                'timestamp': keyframe.timestamp,
                'type': 'visual_highlight',
                'label': keyframe.caption[:50] + '...' if len(keyframe.caption) > 50 else keyframe.caption,
                'description': keyframe.caption,
                'image_url': KeyframeSerializer().get_image_url(keyframe)
            })
        
        # Sort by timestamp
        return sorted(moments, key=lambda x: x['timestamp'])

class UploadResponseSerializer(serializers.Serializer):
    video_id = serializers.UUIDField()
    presigned_url = serializers.URLField()
    expires_in = serializers.IntegerField()

class ConfirmUploadSerializer(serializers.Serializer):
    video_id = serializers.UUIDField()
    filename = serializers.CharField(max_length=255)
    content_type = serializers.CharField(max_length=100)
    file_size = serializers.IntegerField(min_value=1)