from celery import shared_task, group, chain
from django.utils import timezone
from django.conf import settings
from django.core.cache import cache
from .services.s3_service import S3Service
from .services.optimized_video_processor import OptimizedVideoProcessor
from .services.ai_analysis_service import AIAnalysisService
import tempfile
import os
import json
import logging
from typing import Dict, Any

logger = logging.getLogger('video_analysis')

@shared_task(bind=True, max_retries=3)
def process_video_optimized(self, video_id: str, s3_key: str) -> Dict[str, Any]:
    """
    Optimized video processing pipeline:
    1. Download video from S3
    2. Extract metadata and validate
    3. Extract audio and transcribe with Whisper
    4. Extract snapshots (1 per second)
    5. Store results in Redis for AI analysis
    """
    start_time = timezone.now()
    processor = OptimizedVideoProcessor()
    s3_service = S3Service()
    
    try:
        # Update status in Redis
        cache.set(f"video_status:{video_id}", json.dumps({
            'status': 'processing',
            'stage': 'download',
            'started_at': start_time.isoformat()
        }), 3600)
        
        processor.update_progress(video_id, "download", 10, "Downloading video from S3...")
        
        # Create temporary files
        with tempfile.NamedTemporaryFile(suffix='.mp4', delete=False) as temp_video_file:
            temp_video_path = temp_video_file.name
        
        with tempfile.NamedTemporaryFile(suffix='.mp3', delete=False) as temp_audio_file:
            temp_audio_path = temp_audio_file.name
        
        with tempfile.TemporaryDirectory() as temp_snapshots_dir:
            try:
                # Download video from S3
                s3_service.download_file(s3_key, temp_video_path)
                processor.update_progress(video_id, "download", 100, "Video downloaded successfully")
                
                # Phase 1: Validate and extract metadata
                metadata = processor.validate_and_extract_metadata(temp_video_path, video_id)
                
                # Phase 2: Parallel processing - Audio extraction and snapshot extraction
                processor.update_progress(video_id, "processing", 10, "Starting parallel processing...")
                
                # Extract audio for transcription
                processor.extract_audio_for_transcription(temp_video_path, temp_audio_path, video_id)
                
                # Transcribe with OpenAI Whisper
                transcript_data = processor.transcribe_with_whisper(temp_audio_path, video_id)
                
                # Extract snapshots (1 per second)
                snapshots = processor.extract_snapshots_every_second(
                    temp_video_path, temp_snapshots_dir, video_id, metadata['duration']
                )
                
                # Upload snapshots to S3
                processor.update_progress(video_id, "upload", 10, "Uploading snapshots to S3...")
                uploaded_snapshots = []
                
                for i, snapshot in enumerate(snapshots):
                    s3_snapshot_key = f"snapshots/{video_id}/{snapshot['filename']}"
                    s3_service.upload_file(snapshot['local_path'], s3_snapshot_key, 'image/jpeg')
                    
                    snapshot['s3_key'] = s3_snapshot_key
                    uploaded_snapshots.append(snapshot)
                    
                    # Update progress
                    progress = int((i + 1) / len(snapshots) * 80) + 10
                    processor.update_progress(video_id, "upload", progress, f"Uploaded {i+1}/{len(snapshots)} snapshots")
                
                # Generate and upload thumbnail
                thumbnail_path = os.path.join(temp_snapshots_dir, "thumbnail.jpg")
                processor.generate_thumbnail(temp_video_path, thumbnail_path, 1.0)
                
                thumbnail_s3_key = f"thumbnails/{video_id}.jpg"
                s3_service.upload_file(thumbnail_path, thumbnail_s3_key, 'image/jpeg')
                processor.update_progress(video_id, "upload", 100, "All files uploaded to S3")
                
                # Store processing data in Redis for AI analysis
                processor.store_processing_data_in_redis(video_id, transcript_data, uploaded_snapshots, metadata)
                
                # Update status - ready for AI analysis
                cache.set(f"video_status:{video_id}", json.dumps({
                    'status': 'ready_for_analysis',
                    'stage': 'completed_processing',
                    'metadata': metadata,
                    'transcript_length': len(transcript_data['text']),
                    'snapshots_count': len(uploaded_snapshots),
                    'processed_at': timezone.now().isoformat()
                }), 3600)
                
                completed_at = timezone.now()
                processing_time = (completed_at - start_time).total_seconds()
                
                logger.info(f"Video processing completed for {video_id} in {processing_time:.1f}s")
                
                # Trigger AI analysis
                analyze_video_with_ai.delay(video_id)
                
                return {
                    'video_id': video_id,
                    'status': 'processing_completed',
                    'processing_time_seconds': processing_time,
                    'transcript_length': len(transcript_data['text']),
                    'snapshots_count': len(uploaded_snapshots),
                    'metadata': metadata
                }
                
            finally:
                # Cleanup temporary files
                try:
                    os.unlink(temp_video_path)
                    os.unlink(temp_audio_path)
                except:
                    pass
        
    except Exception as e:
        # Update error status
        cache.set(f"video_status:{video_id}", json.dumps({
            'status': 'failed',
            'stage': 'processing',
            'error': str(e),
            'failed_at': timezone.now().isoformat()
        }), 3600)
        
        processor.update_progress(video_id, "error", 0, f"Processing failed: {str(e)}")
        logger.error(f"Video processing failed for {video_id}: {e}")
        raise self.retry(exc=e, countdown=60)

@shared_task(bind=True, max_retries=2)
def analyze_video_with_ai(self, video_id: str) -> Dict[str, Any]:
    """
    AI analysis phase using Anthropic Claude:
    1. Get processing data from Redis
    2. Send transcript + snapshots to Claude
    3. Store comprehensive analysis in Redis
    4. Notify user that video is ready
    """
    start_time = timezone.now()
    ai_service = AIAnalysisService()
    
    try:
        # Update status
        cache.set(f"video_status:{video_id}", json.dumps({
            'status': 'analyzing',
            'stage': 'ai_analysis',
            'started_at': start_time.isoformat()
        }), 3600)
        
        # Perform comprehensive AI analysis
        analysis_results = ai_service.analyze_video_comprehensive(video_id)
        
        # Update final status - ready for questions
        cache.set(f"video_status:{video_id}", json.dumps({
            'status': 'ready',
            'stage': 'completed',
            'analyzed_at': timezone.now().isoformat(),
            'analysis_summary': analysis_results.get('summary', '')[:200],
            'key_moments_count': len(analysis_results.get('key_moments', [])),
            'main_topics': analysis_results.get('main_topics', [])
        }), 3600)
        
        completed_at = timezone.now()
        analysis_time = (completed_at - start_time).total_seconds()
        
        logger.info(f"AI analysis completed for {video_id} in {analysis_time:.1f}s")
        
        return {
            'video_id': video_id,
            'status': 'analysis_completed',
            'analysis_time_seconds': analysis_time,
            'key_moments_count': len(analysis_results.get('key_moments', [])),
            'main_topics': analysis_results.get('main_topics', [])
        }
        
    except Exception as e:
        # Update error status
        cache.set(f"video_status:{video_id}", json.dumps({
            'status': 'analysis_failed',
            'stage': 'ai_analysis',
            'error': str(e),
            'failed_at': timezone.now().isoformat()
        }), 3600)
        
        ai_service.update_progress(video_id, "error", 0, f"AI analysis failed: {str(e)}")
        logger.error(f"AI analysis failed for {video_id}: {e}")
        raise self.retry(exc=e, countdown=120)

@shared_task
def start_optimized_video_pipeline(video_id: str, s3_key: str):
    """Start the optimized video processing and analysis pipeline"""
    logger.info(f"Starting optimized pipeline for video {video_id}")
    
    # Sequential pipeline: Processing → AI Analysis
    pipeline = chain(
        process_video_optimized.s(video_id, s3_key),
        # AI analysis is triggered from within process_video_optimized
    )
    
    result = pipeline.apply_async()
    return result.id

@shared_task
def cleanup_expired_videos():
    """Cleanup task to remove expired video data from Redis"""
    try:
        # This would run daily to clean up any expired data
        # Redis TTL handles most cleanup automatically
        logger.info("Cleanup task completed")
        return {"status": "completed"}
    except Exception as e:
        logger.error(f"Cleanup task failed: {e}")
        raise

@shared_task 
def get_video_progress(video_id: str) -> Dict[str, Any]:
    """Get current processing progress for a video"""
    try:
        # Get progress from Redis
        progress_data = cache.get(f"progress:{video_id}")
        if progress_data:
            return json.loads(progress_data)
        
        # Get status from Redis
        status_data = cache.get(f"video_status:{video_id}")
        if status_data:
            return json.loads(status_data)
        
        return {"status": "not_found", "message": "Video not found"}
        
    except Exception as e:
        logger.error(f"Failed to get progress for video {video_id}: {e}")
        return {"status": "error", "message": str(e)}