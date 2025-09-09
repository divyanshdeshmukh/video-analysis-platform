from rest_framework import status
from rest_framework.decorators import api_view, throttle_classes
from rest_framework.response import Response
from rest_framework.throttling import UserRateThrottle
from django.shortcuts import get_object_or_404
from apps.videos.models import Video
from .models import ChatSession, ChatMessage
from .services import ChatService
import logging
import time

logger = logging.getLogger('video_analysis')

class ChatThrottle(UserRateThrottle):
    scope = 'chat'

@api_view(['POST'])
@throttle_classes([ChatThrottle])
def chat_message(request):
    """
    POST /api/chat
    Process chat message and return response
    """
    try:
        video_id = request.data.get('video_id')
        message = request.data.get('message', '').strip()
        
        if not video_id or not message:
            return Response(
                {'error': 'video_id and message are required'},
                status=status.HTTP_400_BAD_REQUEST
            )
        
        # Get video
        video = get_object_or_404(Video, id=video_id)
        
        if not video.chat_ready:
            return Response(
                {'error': 'Video not ready for chat', 'video_phase': video.phase},
                status=status.HTTP_400_BAD_REQUEST
            )
        
        # Process query
        chat_service = ChatService()
        start_time = time.time()
        
        response_data = chat_service.process_query(video_id, message)
        
        if 'error' in response_data:
            return Response(response_data, status=status.HTTP_500_INTERNAL_SERVER_ERROR)
        
        # Add timing information
        response_data['processing_time_ms'] = int((time.time() - start_time) * 1000)
        
        logger.info(f"Chat response generated for video {video_id} in {response_data['processing_time_ms']}ms")
        
        return Response(response_data, status=status.HTTP_200_OK)
        
    except Exception as e:
        logger.error(f"Chat message processing failed: {e}")
        return Response(
            {'error': 'Failed to process chat message'},
            status=status.HTTP_500_INTERNAL_SERVER_ERROR
        )

@api_view(['GET'])
def chat_history(request, video_id):
    """
    GET /api/chat/{video_id}/history
    Get chat history for a video
    """
    try:
        video = get_object_or_404(Video, id=video_id)
        
        # Get most recent chat session
        try:
            session = ChatSession.objects.filter(video=video).latest('created_at')
            
            chat_service = ChatService()
            history = chat_service.get_chat_history(str(session.id))
            
            return Response({
                'session_id': str(session.id),
                'video_id': video_id,
                'messages': history
            }, status=status.HTTP_200_OK)
            
        except ChatSession.DoesNotExist:
            return Response({
                'session_id': None,
                'video_id': video_id,
                'messages': []
            }, status=status.HTTP_200_OK)
        
    except Exception as e:
        logger.error(f"Chat history retrieval failed: {e}")
        return Response(
            {'error': 'Failed to retrieve chat history'},
            status=status.HTTP_500_INTERNAL_SERVER_ERROR
        )

@api_view(['POST'])
def create_chat_session(request):
    """
    POST /api/chat/session
    Create new chat session for a video
    """
    try:
        video_id = request.data.get('video_id')
        if not video_id:
            return Response(
                {'error': 'video_id is required'},
                status=status.HTTP_400_BAD_REQUEST
            )
        
        video = get_object_or_404(Video, id=video_id)
        
        if not video.chat_ready:
            return Response(
                {'error': 'Video not ready for chat'},
                status=status.HTTP_400_BAD_REQUEST
            )
        
        # Create new session
        session = ChatSession.objects.create(video=video)
        
        return Response({
            'session_id': str(session.id),
            'video_id': video_id,
            'created_at': session.created_at.isoformat()
        }, status=status.HTTP_201_CREATED)
        
    except Exception as e:
        logger.error(f"Chat session creation failed: {e}")
        return Response(
            {'error': 'Failed to create chat session'},
            status=status.HTTP_500_INTERNAL_SERVER_ERROR
        )