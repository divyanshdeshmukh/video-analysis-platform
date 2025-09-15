from rest_framework import status
from rest_framework.decorators import api_view
from rest_framework.response import Response
from django.core.cache import cache
from .services.ai_analysis_service import AIAnalysisService
import json
import logging

logger = logging.getLogger('video_analysis')

@api_view(['GET'])
def get_video_progress(request, video_id):
    """
    GET /api/video/{video_id}/progress
    Returns real-time processing progress and status
    """
    try:
        # Get current progress
        progress_data = cache.get(f"progress:{video_id}")
        if progress_data:
            progress_info = json.loads(progress_data)
        else:
            progress_info = None
        
        # Get overall status
        status_data = cache.get(f"video_status:{video_id}")
        if status_data:
            status_info = json.loads(status_data)
        else:
            status_info = {"status": "not_found"}
        
        # Combine information
        response_data = {
            "video_id": video_id,
            "status": status_info.get("status", "unknown"),
            "stage": status_info.get("stage", "unknown"),
            "overall_progress": 0,
            "current_stage_progress": 0,
            "message": "",
            "is_ready": status_info.get("status") == "ready",
            "error": None
        }
        
        if progress_info:
            response_data.update({
                "current_stage_progress": progress_info.get("progress", 0),
                "message": progress_info.get("message", ""),
                "stage": progress_info.get("stage", status_info.get("stage", "unknown"))
            })
        
        # Calculate overall progress based on stage
        stage = response_data["stage"]
        stage_progress = response_data["current_stage_progress"]
        
        if stage == "validation":
            response_data["overall_progress"] = int(stage_progress * 0.05)  # 0-5%
        elif stage == "download":
            response_data["overall_progress"] = 5 + int(stage_progress * 0.05)  # 5-10%
        elif stage == "audio_extraction":
            response_data["overall_progress"] = 10 + int(stage_progress * 0.05)  # 10-15%
        elif stage == "transcription":
            response_data["overall_progress"] = 15 + int(stage_progress * 0.20)  # 15-35%
        elif stage == "snapshots":
            response_data["overall_progress"] = 35 + int(stage_progress * 0.25)  # 35-60%
        elif stage == "upload":
            response_data["overall_progress"] = 60 + int(stage_progress * 0.10)  # 60-70%
        elif stage == "ai_analysis":
            response_data["overall_progress"] = 70 + int(stage_progress * 0.30)  # 70-100%
        elif stage == "completed" or status_info.get("status") == "ready":
            response_data["overall_progress"] = 100
            response_data["is_ready"] = True
            response_data["message"] = "Video analysis complete! You can now ask questions."
        elif stage == "error" or "failed" in status_info.get("status", ""):
            response_data["error"] = status_info.get("error", "Processing failed")
            response_data["message"] = f"Error: {response_data['error']}"
        
        return Response(response_data, status=status.HTTP_200_OK)
        
    except Exception as e:
        logger.error(f"Progress check failed for video {video_id}: {e}")
        return Response(
            {"error": "Failed to get progress", "details": str(e)},
            status=status.HTTP_500_INTERNAL_SERVER_ERROR
        )

@api_view(['POST'])
def ask_question(request, video_id):
    """
    POST /api/video/{video_id}/ask
    Ask a question about the analyzed video
    """
    try:
        question = request.data.get('question', '').strip()
        if not question:
            return Response(
                {"error": "Question is required"},
                status=status.HTTP_400_BAD_REQUEST
            )
        
        # Check if video is ready
        status_data = cache.get(f"video_status:{video_id}")
        if not status_data:
            return Response(
                {"error": "Video not found"},
                status=status.HTTP_404_NOT_FOUND
            )
        
        status_info = json.loads(status_data)
        if status_info.get("status") != "ready":
            return Response(
                {
                    "error": "Video not ready for questions",
                    "current_status": status_info.get("status"),
                    "message": "Please wait for analysis to complete"
                },
                status=status.HTTP_400_BAD_REQUEST
            )
        
        # Answer question using AI service
        ai_service = AIAnalysisService()
        answer_data = ai_service.answer_question(video_id, question)
        
        if "error" in answer_data:
            return Response(answer_data, status=status.HTTP_500_INTERNAL_SERVER_ERROR)
        
        return Response({
            "question": question,
            "answer": answer_data.get("answer", ""),
            "timestamps": answer_data.get("timestamps", []),
            "confidence": answer_data.get("confidence", 0.5),
            "source": answer_data.get("source", "ai_analysis")
        }, status=status.HTTP_200_OK)
        
    except Exception as e:
        logger.error(f"Question answering failed for video {video_id}: {e}")
        return Response(
            {"error": "Failed to answer question", "details": str(e)},
            status=status.HTTP_500_INTERNAL_SERVER_ERROR
        )

@api_view(['GET'])
def get_video_summary(request, video_id):
    """
    GET /api/video/{video_id}/summary
    Get comprehensive video analysis summary
    """
    try:
        ai_service = AIAnalysisService()
        analysis_data = ai_service._get_analysis_results(video_id)
        
        if not analysis_data:
            return Response(
                {"error": "Video analysis not found"},
                status=status.HTTP_404_NOT_FOUND
            )
        
        # Return summary information
        summary_data = {
            "video_id": video_id,
            "summary": analysis_data.get("summary", ""),
            "duration": analysis_data.get("duration", 0),
            "main_topics": analysis_data.get("main_topics", []),
            "content_type": analysis_data.get("content_type", "unknown"),
            "key_moments": analysis_data.get("key_moments", [])[:10],  # Limit to 10
            "analyzed_at": analysis_data.get("analyzed_at", ""),
            "snapshots_analyzed": analysis_data.get("snapshots_analyzed", 0)
        }
        
        return Response(summary_data, status=status.HTTP_200_OK)
        
    except Exception as e:
        logger.error(f"Summary retrieval failed for video {video_id}: {e}")
        return Response(
            {"error": "Failed to get summary", "details": str(e)},
            status=status.HTTP_500_INTERNAL_SERVER_ERROR
        )

@api_view(['DELETE'])
def delete_video_analysis(request, video_id):
    """
    DELETE /api/video/{video_id}/analysis
    Delete all analysis data for a video
    """
    try:
        # Remove from Redis
        cache.delete(f"progress:{video_id}")
        cache.delete(f"video_status:{video_id}")
        cache.delete(f"analysis:{video_id}")
        cache.delete(f"processing_data:{video_id}")
        
        logger.info(f"Deleted analysis data for video {video_id}")
        return Response({"message": "Analysis data deleted"}, status=status.HTTP_204_NO_CONTENT)
        
    except Exception as e:
        logger.error(f"Failed to delete analysis data for video {video_id}: {e}")
        return Response(
            {"error": "Failed to delete analysis data"},
            status=status.HTTP_500_INTERNAL_SERVER_ERROR
        )