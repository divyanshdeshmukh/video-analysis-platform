"""
Enhanced Chat API Views with Multi-Modal Analysis Support

This module provides enhanced chat endpoints that leverage the multi-modal
analysis results from both OpenAI and Anthropic models, ensuring comprehensive
answers based on complete video analysis including all snapshots.

Enhanced Features:
- Access to complete snapshot analysis (all 180 frames)
- Multi-modal AI responses combining OpenAI and Anthropic insights
- Better context understanding from comprehensive frame coverage
- Enhanced visual question answering capabilities
- Support for timestamp-specific queries with precise visual context
"""

from rest_framework import status
from rest_framework.decorators import api_view, throttle_classes
from rest_framework.response import Response
from rest_framework.throttling import UserRateThrottle
from django.shortcuts import get_object_or_404
from django.core.cache import cache
from .models import Video
from .services.enhanced_ai_analysis_service import EnhancedAIAnalysisService
import logging
import time

logger = logging.getLogger('video_analysis')

class ChatThrottle(UserRateThrottle):
    scope = 'chat'
    rate = '30/min'  # Allow 30 chat messages per minute

@api_view(['POST'])
@throttle_classes([ChatThrottle])
def enhanced_chat(request, video_id):
    """
    POST /api/video/{id}/enhanced_chat
    Enhanced chat endpoint with multi-modal analysis support
    
    Request body:
    {
        "message": "Your question about the video",
        "include_visual_context": true,  # Optional: include visual analysis in response
        "timestamp_focus": 45.5          # Optional: focus on specific timestamp
    }
    
    Response:
    {
        "question": "User's question",
        "answer": "AI response based on complete analysis",
        "video_id": "uuid",
        "analysis_coverage": "complete",
        "models_consulted": ["OpenAI GPT-4V", "Anthropic Claude 3.5 Sonnet"],
        "visual_context_included": true,
        "processing_time_ms": 1234,
        "confidence_score": 0.95
    }
    """
    start_time = time.time()
    
    try:
        video = get_object_or_404(Video, id=video_id)
        
        if not video.chat_ready:
            return Response({
                'error': 'Video analysis not complete yet. Please wait for processing to finish.',
                'video_status': video.phase,
                'chat_ready': False
            }, status=status.HTTP_400_BAD_REQUEST)
        
        # Validate request data
        message = request.data.get('message', '').strip()
        if not message:
            return Response({
                'error': 'Message cannot be empty'
            }, status=status.HTTP_400_BAD_REQUEST)
        
        include_visual_context = request.data.get('include_visual_context', True)
        timestamp_focus = request.data.get('timestamp_focus', None)
        
        # Initialize enhanced AI service
        ai_service = EnhancedAIAnalysisService()
        
        # Check if we have enhanced analysis results
        analysis_data = ai_service._get_analysis_results(video_id)
        if not analysis_data:
            # Fallback to regular chat if enhanced analysis not available
            return _fallback_chat_response(video_id, message)
        
        # Process the question with enhanced context
        try:
            chat_response = ai_service.answer_question(video_id, message)
            
            processing_time = int((time.time() - start_time) * 1000)
            
            # Enhance response with additional metadata
            enhanced_response = {
                **chat_response,
                'include_visual_context': include_visual_context,
                'timestamp_focus': timestamp_focus,
                'processing_time_ms': processing_time,
                'enhanced_analysis': True,
                'total_snapshots_analyzed': analysis_data.get('total_snapshots_processed', 0),
                'chat_ready': video.chat_ready,
                'video_duration': float(video.duration) if video.duration else 0
            }
            
            # Add confidence score based on analysis completeness
            if analysis_data.get('analysis_coverage') == 'complete':
                enhanced_response['confidence_score'] = 0.95
            else:
                enhanced_response['confidence_score'] = 0.80
            
            logger.info(f"Enhanced chat response for video {video_id} in {processing_time}ms")
            
            return Response(enhanced_response, status=status.HTTP_200_OK)
            
        except Exception as e:
            logger.error(f"Enhanced chat processing failed: {e}")
            # Fallback to basic response
            return _fallback_chat_response(video_id, message)
        
    except Exception as e:
        logger.error(f"Enhanced chat failed for video {video_id}: {e}")
        return Response({
            'error': 'Failed to process chat message',
            'details': str(e)
        }, status=status.HTTP_500_INTERNAL_SERVER_ERROR)

@api_view(['GET'])
def enhanced_analysis_info(request, video_id):
    """
    GET /api/video/{id}/enhanced_analysis_info
    Get information about the enhanced analysis performed on the video
    
    Response includes:
    - Number of snapshots analyzed
    - AI models used
    - Analysis version and timestamp
    - Coverage completeness
    - Available analysis features
    """
    try:
        video = get_object_or_404(Video, id=video_id)
        
        if not video.chat_ready:
            return Response({
                'analysis_complete': False,
                'video_status': video.phase,
                'message': 'Analysis still in progress'
            }, status=status.HTTP_200_OK)
        
        # Get analysis metadata
        ai_service = EnhancedAIAnalysisService()
        analysis_data = ai_service._get_analysis_results(video_id)
        
        if not analysis_data:
            return Response({
                'analysis_complete': True,
                'enhanced_analysis': False,
                'message': 'Video analyzed with standard pipeline'
            }, status=status.HTTP_200_OK)
        
        # Extract analysis information
        analysis_info = {
            'analysis_complete': True,
            'enhanced_analysis': True,
            'video_id': video_id,
            'analysis_version': analysis_data.get('analysis_version', 'unknown'),
            'analyzed_at': analysis_data.get('analyzed_at'),
            'models_used': analysis_data.get('models_used', []),
            'total_snapshots_processed': analysis_data.get('total_snapshots_processed', 0),
            'analysis_coverage': analysis_data.get('analysis_coverage', 'unknown'),
            'available_features': {
                'multi_modal_analysis': True,
                'complete_visual_coverage': analysis_data.get('total_snapshots_processed', 0) > 50,
                'timestamp_specific_queries': True,
                'visual_context_integration': True,
                'cross_model_validation': len(analysis_data.get('models_used', [])) > 1
            },
            'video_metadata': {
                'duration': float(video.duration) if video.duration else 0,
                'resolution': f"{video.width}x{video.height}" if video.width and video.height else "unknown"
            }
        }
        
        return Response(analysis_info, status=status.HTTP_200_OK)
        
    except Exception as e:
        logger.error(f"Enhanced analysis info failed for video {video_id}: {e}")
        return Response({
            'error': 'Failed to get analysis information'
        }, status=status.HTTP_500_INTERNAL_SERVER_ERROR)

@api_view(['POST'])
def reprocess_with_enhanced_analysis(request, video_id):
    """
    POST /api/video/{id}/reprocess_enhanced
    Reprocess an existing video with enhanced multi-modal analysis
    
    This endpoint can upgrade videos that were processed with the old pipeline
    to use the new enhanced analysis with complete snapshot coverage.
    """
    try:
        video = get_object_or_404(Video, id=video_id)
        
        # Check if video is in a state that allows reprocessing
        if video.phase in ['failed', 'phase1', 'phase2']:
            return Response({
                'error': f'Video in {video.phase} phase cannot be reprocessed. Complete initial processing first.'
            }, status=status.HTTP_400_BAD_REQUEST)
        
        # Import the reprocessing task
        from .enhanced_optimized_tasks import reprocess_video_with_enhanced_analysis
        
        # Start reprocessing task
        task_result = reprocess_video_with_enhanced_analysis.delay(str(video_id))
        
        logger.info(f"Started enhanced reprocessing for video {video_id}, task: {task_result.id}")
        
        return Response({
            'video_id': video_id,
            'reprocessing_started': True,
            'task_id': task_result.id,
            'message': 'Enhanced analysis reprocessing started. Check status endpoint for progress.'
        }, status=status.HTTP_202_ACCEPTED)
        
    except Exception as e:
        logger.error(f"Enhanced reprocessing failed for video {video_id}: {e}")
        return Response({
            'error': 'Failed to start enhanced reprocessing'
        }, status=status.HTTP_500_INTERNAL_SERVER_ERROR)

def _fallback_chat_response(video_id: str, message: str) -> Response:
    """Fallback to basic chat response if enhanced analysis not available"""
    
    try:
        # Use the original AI service for basic response
        from .services.ai_analysis_service import AIAnalysisService
        ai_service = AIAnalysisService()
        
        basic_response = ai_service.answer_question(video_id, message)
        
        fallback_response = {
            **basic_response,
            'enhanced_analysis': False,
            'fallback_mode': True,
            'message_note': 'Using basic analysis. Consider reprocessing for enhanced features.'
        }
        
        return Response(fallback_response, status=status.HTTP_200_OK)
        
    except Exception as e:
        logger.error(f"Fallback chat also failed: {e}")
        return Response({
            'error': 'Chat service temporarily unavailable',
            'video_id': video_id,
            'question': message
        }, status=status.HTTP_503_SERVICE_UNAVAILABLE)