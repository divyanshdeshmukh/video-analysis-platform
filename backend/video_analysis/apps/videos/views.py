from rest_framework import status
from rest_framework.decorators import api_view, throttle_classes
from rest_framework.response import Response
from rest_framework.throttling import UserRateThrottle, AnonRateThrottle
from django.shortcuts import get_object_or_404
from django.conf import settings
from django.core.cache import cache
from .models import Video
from .serializers import (
    VideoSerializer, VideoStatusSerializer, VideoContextSerializer,
    VideoMomentsSerializer, UploadResponseSerializer, ConfirmUploadSerializer
)
from .services.s3_service import S3Service
from .tasks import start_video_processing_chain
import uuid
import logging

logger = logging.getLogger('video_analysis')

class UploadThrottle(UserRateThrottle):
    scope = 'upload'

@api_view(['POST'])
@throttle_classes([UploadThrottle])
def upload_video(request):
    """
    POST /api/video/upload
    Returns {video_id, presigned_url} with whitelisted MIME types
    """
    try:
        filename = request.data.get('filename', '')
        content_type = request.data.get('content_type', '')
        file_size = request.data.get('file_size', 0)
        
        # Validate content type
        if content_type not in settings.ALLOWED_VIDEO_TYPES:
            return Response(
                {'error': f'Content type {content_type} not allowed. Allowed types: {settings.ALLOWED_VIDEO_TYPES}'},
                status=status.HTTP_400_BAD_REQUEST
            )
        
        # Validate file size
        if file_size > settings.MAX_VIDEO_SIZE:
            return Response(
                {'error': f'File size {file_size} exceeds maximum {settings.MAX_VIDEO_SIZE} bytes'},
                status=status.HTTP_400_BAD_REQUEST
            )
        
        # Generate video ID and presigned URL
        video_id = uuid.uuid4()
        s3_service = S3Service()
        
        presigned_data = s3_service.generate_presigned_upload_url(filename, content_type)
        
        # Store temporary upload info in cache for confirmation
        cache_key = f"upload_temp:{video_id}"
        cache.set(cache_key, {
            'filename': filename,
            'content_type': content_type,
            'file_size': file_size,
            's3_key': presigned_data['s3_key'],
            's3_bucket': presigned_data['bucket']
        }, timeout=settings.AWS_S3_PRESIGNED_EXPIRY)
        
        response_data = {
            'video_id': video_id,
            'presigned_url': presigned_data['presigned_url'],
            'expires_in': settings.AWS_S3_PRESIGNED_EXPIRY
        }
        
        logger.info(f"Generated presigned URL for video {video_id}")
        return Response(response_data, status=status.HTTP_200_OK)
        
    except Exception as e:
        logger.error(f"Upload URL generation failed: {e}")
        return Response(
            {'error': 'Failed to generate upload URL'},
            status=status.HTTP_500_INTERNAL_SERVER_ERROR
        )

@api_view(['POST'])
@throttle_classes([UploadThrottle])
def confirm_upload(request):
    """
    POST /api/video/confirm
    Validates video, creates Video row, starts Phase 1→2→3 chain
    """
    try:
        serializer = ConfirmUploadSerializer(data=request.data)
        if not serializer.is_valid():
            return Response(serializer.errors, status=status.HTTP_400_BAD_REQUEST)
        
        video_id = serializer.validated_data['video_id']
        
        # Get upload info from cache
        cache_key = f"upload_temp:{video_id}"
        upload_info = cache.get(cache_key)
        
        if not upload_info:
            return Response(
                {'error': 'Upload session expired or not found'},
                status=status.HTTP_404_NOT_FOUND
            )
        
        # Create Video record
        video = Video.objects.create(
            id=video_id,
            filename=upload_info['filename'],
            content_type=upload_info['content_type'],
            file_size=upload_info['file_size'],
            s3_key=upload_info['s3_key'],
            s3_bucket=upload_info['s3_bucket'],
            phase='uploaded'
        )
        
        # Clear cache
        cache.delete(cache_key)
        
        # Start processing chain
        chain_id = start_video_processing_chain(str(video_id))
        
        logger.info(f"Started processing chain {chain_id} for video {video_id}")
        
        return Response(
            {'video_id': video_id, 'processing_started': True},
            status=status.HTTP_201_CREATED
        )
        
    except Exception as e:
        logger.error(f"Upload confirmation failed: {e}")
        return Response(
            {'error': 'Failed to confirm upload'},
            status=status.HTTP_500_INTERNAL_SERVER_ERROR
        )

@api_view(['GET'])
def video_status(request, video_id):
    """
    GET /api/video/{id}/status
    Returns phase percentages and feature readiness flags
    """
    try:
        video = get_object_or_404(Video, id=video_id)
        serializer = VideoStatusSerializer(video)
        
        return Response(serializer.data, status=status.HTTP_200_OK)
        
    except Exception as e:
        logger.error(f"Status check failed for video {video_id}: {e}")
        return Response(
            {'error': 'Failed to get video status'},
            status=status.HTTP_500_INTERNAL_SERVER_ERROR
        )

@api_view(['GET'])
def video_context(request, video_id):
    """
    GET /api/video/{id}/context
    Returns metadata + transcript chunk headers + scenes + keyframe manifest
    """
    try:
        video = get_object_or_404(Video, id=video_id)
        
        if not video.chat_ready:
            return Response(
                {'error': 'Video not ready for chat. Check status endpoint.'},
                status=status.HTTP_400_BAD_REQUEST
            )
        
        # Use caching for context data
        cache_key = f"video_context:{video_id}"
        cached_data = cache.get(cache_key)
        
        if cached_data:
            return Response(cached_data, status=status.HTTP_200_OK)
        
        serializer = VideoContextSerializer(video)
        response_data = serializer.data
        
        # Cache for 10 minutes
        cache.set(cache_key, response_data, timeout=600)
        
        return Response(response_data, status=status.HTTP_200_OK)
        
    except Exception as e:
        logger.error(f"Context retrieval failed for video {video_id}: {e}")
        return Response(
            {'error': 'Failed to get video context'},
            status=status.HTTP_500_INTERNAL_SERVER_ERROR
        )

@api_view(['GET'])
def video_moments(request, video_id):
    """
    GET /api/video/{id}/moments
    Returns salient timestamps/labels for video timeline
    """
    try:
        video = get_object_or_404(Video, id=video_id)
        
        if not video.chat_ready:
            return Response(
                {'error': 'Video not ready. Check status endpoint.'},
                status=status.HTTP_400_BAD_REQUEST
            )
        
        # Use caching
        cache_key = f"video_moments:{video_id}"
        cached_data = cache.get(cache_key)
        
        if cached_data:
            return Response(cached_data, status=status.HTTP_200_OK)
        
        serializer = VideoMomentsSerializer(video)
        response_data = serializer.data
        
        # Cache for 30 minutes
        cache.set(cache_key, response_data, timeout=1800)
        
        return Response(response_data, status=status.HTTP_200_OK)
        
    except Exception as e:
        logger.error(f"Moments retrieval failed for video {video_id}: {e}")
        return Response(
            {'error': 'Failed to get video moments'},
            status=status.HTTP_500_INTERNAL_SERVER_ERROR
        )

@api_view(['GET'])
def video_detail(request, video_id):
    """
    GET /api/video/{id}
    Returns basic video information
    """
    try:
        video = get_object_or_404(Video, id=video_id)
        serializer = VideoSerializer(video)
        
        return Response(serializer.data, status=status.HTTP_200_OK)
        
    except Exception as e:
        logger.error(f"Video detail retrieval failed for video {video_id}: {e}")
        return Response(
            {'error': 'Failed to get video details'},
            status=status.HTTP_500_INTERNAL_SERVER_ERROR
        )

@api_view(['DELETE'])
def delete_video(request, video_id):
    """
    DELETE /api/video/{id}
    Deletes video and associated S3 objects
    """
    try:
        video = get_object_or_404(Video, id=video_id)
        s3_service = S3Service()
        
        # Delete S3 objects
        try:
            s3_service.delete_object(video.s3_key)
            # Delete thumbnail
            thumb_s3_key = f"thumbnails/{video_id}.jpg"
            s3_service.delete_object(thumb_s3_key)
            
            # Delete keyframes
            for keyframe in video.keyframes.all():
                s3_service.delete_object(keyframe.s3_key)
                
        except Exception as s3_e:
            logger.warning(f"S3 cleanup failed for video {video_id}: {s3_e}")
        
        # Delete from database
        video.delete()
        
        # Clear caches
        cache.delete(f"video_context:{video_id}")
        cache.delete(f"video_moments:{video_id}")
        
        logger.info(f"Deleted video {video_id}")
        return Response(status=status.HTTP_204_NO_CONTENT)
        
    except Exception as e:
        logger.error(f"Video deletion failed for video {video_id}: {e}")
        return Response(
            {'error': 'Failed to delete video'},
            status=status.HTTP_500_INTERNAL_SERVER_ERROR
        )