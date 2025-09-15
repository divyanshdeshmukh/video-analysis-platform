"""
Enhanced Optimized Video Processing Tasks with Multi-Modal AI Analysis

This module provides enhanced video processing tasks that support:
- Complete snapshot analysis (all 180 frames maximum)
- Multi-modal AI analysis using both OpenAI and Anthropic
- Intelligent batching to handle API rate limits
- Progress tracking and error recovery
- Cost optimization and quality assurance

Key improvements over the original:
1. All snapshots are processed (not just a subset)
2. Both OpenAI GPT-4V and Anthropic Claude 3.5 Sonnet are used
3. Intelligent batching respects API rate limits
4. Better error handling and progress tracking
5. Unified analysis combining multiple AI perspectives
"""

from celery import shared_task, chain
from django.utils import timezone
from django.conf import settings
from .models import Video, ProcessingLog
from .services.s3_service import S3Service
from .services.optimized_video_processor import OptimizedVideoProcessor
from .services.enhanced_ai_analysis_service import EnhancedAIAnalysisService
import tempfile
import os
import logging
import json
from typing import Dict, Any

logger = logging.getLogger('video_analysis')

@shared_task(bind=True, max_retries=3)
def enhanced_optimized_video_pipeline(self, video_id: str, use_openai_vision: bool = True, use_anthropic_vision: bool = False) -> Dict[str, Any]:
    """
    Enhanced optimized video processing pipeline with OpenAI-focused analysis for maximum quality
    
    This task processes video through the entire pipeline:
    1. Video validation and metadata extraction
    2. Audio transcription with OpenAI Whisper
    3. Complete snapshot extraction (every second, max 180)
    4. OpenAI GPT-4V analysis with ultra-detailed visual prompts
    5. Result synthesis and storage optimized for specific appearance questions
    
    Args:
        video_id: Video identifier
        use_openai_vision: Enable OpenAI GPT-4V analysis (default: True)
        use_anthropic_vision: Enable Anthropic Claude analysis (default: False for better quality)
    """
    start_time = timezone.now()
    video = Video.objects.get(id=video_id)
    
    try:
        # Create processing log
        log = ProcessingLog.objects.create(
            video=video,
            phase='enhanced_pipeline',
            started_at=start_time
        )
        
        video.phase = 'phase1'
        video.save()
        
        processor = OptimizedVideoProcessor()
        s3_service = S3Service()
        ai_service = EnhancedAIAnalysisService()
        
        # Step 1: Download and validate video
        with tempfile.NamedTemporaryFile(suffix='.mp4', delete=False) as temp_video_file:
            temp_video_path = temp_video_file.name
            
        with tempfile.NamedTemporaryFile(suffix='.wav', delete=False) as temp_audio_file:
            temp_audio_path = temp_audio_file.name
            
        try:
            # Download video from S3
            processor.update_progress(video_id, "download", 10, "Downloading video from S3...")
            s3_service.download_file(video.s3_key, temp_video_path)
            
            # Extract metadata and validate
            processor.update_progress(video_id, "validation", 20, "Extracting metadata...")
            metadata = processor.extract_metadata(temp_video_path)
            
            # Update video model with metadata
            video.duration = metadata['duration']
            video.width = metadata['width']
            video.height = metadata['height']
            video.fps = metadata['fps']
            video.codec = metadata['codec']
            video.phase = 'phase2'
            video.save()
            
            # Step 2: Audio transcription
            processor.update_progress(video_id, "transcription", 30, "Extracting and transcribing audio...")
            processor.extract_audio(temp_video_path, temp_audio_path)
            transcript_result = processor.transcribe_audio_optimized(temp_audio_path, video_id)
            
            # Step 3: Complete snapshot extraction (ALL frames)
            with tempfile.TemporaryDirectory() as temp_snapshots_dir:
                processor.update_progress(video_id, "snapshots", 40, "Extracting ALL video snapshots...")
                
                snapshots = processor.extract_snapshots_every_second(
                    temp_video_path, temp_snapshots_dir, video_id, metadata['duration']
                )
                
                logger.info(f"Extracted {len(snapshots)} snapshots for complete analysis")
                
                # Upload snapshots to S3
                processor.update_progress(video_id, "upload", 50, "Uploading snapshots to S3...")
                s3_snapshots = []
                
                for i, snapshot in enumerate(snapshots):
                    s3_key = f"snapshots/{video_id}/{snapshot['filename']}"
                    s3_service.upload_file(snapshot['local_path'], s3_key, 'image/jpeg')
                    
                    s3_snapshots.append({
                        'timestamp': snapshot['timestamp'],
                        'filename': snapshot['filename'],
                        'local_path': snapshot['local_path'],  # Keep local path for analysis
                        's3_key': s3_key,
                        'frame_number': snapshot['frame_number']
                    })
                    
                    # Update progress
                    progress = 50 + int((i + 1) / len(snapshots) * 15)
                    if i % 10 == 0 or i == len(snapshots) - 1:  # Update every 10th snapshot
                        processor.update_progress(video_id, "upload", progress, 
                                               f"Uploaded {i + 1}/{len(snapshots)} snapshots")
                
                # Step 4: Store processing data for AI analysis
                processor.update_progress(video_id, "preparation", 65, "Preparing data for AI analysis...")
                processing_data = {
                    'transcript': transcript_result,
                    'snapshots': s3_snapshots,  # ALL snapshots will be analyzed
                    'metadata': metadata,
                    'total_snapshots': len(s3_snapshots),
                    'complete_coverage': True  # Flag indicating all frames are available
                }
                
                processor._store_processing_data(video_id, processing_data)
                
                # Step 5: Enhanced AI Analysis with complete coverage
                processor.update_progress(video_id, "ai_analysis", 70, 
                                       f"Starting comprehensive AI analysis of {len(s3_snapshots)} snapshots...")
                
                # Run enhanced multi-modal analysis
                analysis_result = ai_service.analyze_video_comprehensive(
                    video_id=video_id,
                    use_openai_vision=use_openai_vision,
                    use_anthropic_vision=use_anthropic_vision
                )
                
                logger.info(f"Enhanced analysis completed: {len(s3_snapshots)} snapshots analyzed with {len(analysis_result.get('models_used', []))} AI models")
        
        finally:
            # Clean up temporary files
            for temp_path in [temp_video_path, temp_audio_path]:
                if os.path.exists(temp_path):
                    os.unlink(temp_path)
        
        # Step 6: Mark as completed
        video.phase = 'completed'
        video.chat_ready = True
        video.has_transcript = True
        video.save()
        
        # Complete processing log
        completed_at = timezone.now()
        latency_ms = int((completed_at - start_time).total_seconds() * 1000)
        
        log.completed_at = completed_at
        log.latency_ms = latency_ms
        log.success = True
        log.provider = 'multi_modal'  # Indicates multiple AI providers used
        log.save()
        
        processor.update_progress(video_id, "complete", 100, 
                               f"Enhanced analysis complete! {len(s3_snapshots)} snapshots analyzed by {len(analysis_result.get('models_used', []))} AI models.")
        
        logger.info(f"Enhanced optimized pipeline completed for video {video_id} in {latency_ms}ms")
        
        return {
            'video_id': video_id,
            'success': True,
            'latency_ms': latency_ms,
            'snapshots_analyzed': len(s3_snapshots),
            'ai_models_used': analysis_result.get('models_used', []),
            'complete_coverage': True,
            'analysis_version': '2.0_enhanced'
        }
        
    except Exception as e:
        video.phase = 'failed'
        video.error_phase = 'enhanced_pipeline'
        video.error_message = str(e)
        video.save()
        
        log.error_message = str(e)
        log.success = False
        log.completed_at = timezone.now()
        log.save()
        
        logger.error(f"Enhanced pipeline failed for video {video_id}: {e}")
        raise self.retry(exc=e, countdown=60)

@shared_task(bind=True, max_retries=2)
def reprocess_video_with_enhanced_analysis(self, video_id: str) -> Dict[str, Any]:
    """
    Reprocess an existing video with enhanced AI analysis
    
    This task can be used to upgrade existing videos to the new enhanced analysis
    without re-extracting snapshots or re-transcribing audio.
    """
    try:
        video = Video.objects.get(id=video_id)
        ai_service = EnhancedAIAnalysisService()
        
        logger.info(f"Starting enhanced reprocessing for video {video_id}")
        
        # Run enhanced analysis on existing data (OpenAI-focused for better quality)
        analysis_result = ai_service.analyze_video_comprehensive(
            video_id=video_id,
            use_openai_vision=True,
            use_anthropic_vision=False  # Disabled for better visual analysis quality
        )
        
        # Update video status
        video.phase = 'completed'
        video.chat_ready = True
        video.save()
        
        logger.info(f"Enhanced reprocessing completed for video {video_id}")
        
        return {
            'video_id': video_id,
            'success': True,
            'reprocessed': True,
            'ai_models_used': analysis_result.get('models_used', []),
            'analysis_version': '2.0_enhanced'
        }
        
    except Exception as e:
        logger.error(f"Enhanced reprocessing failed for video {video_id}: {e}")
        raise self.retry(exc=e, countdown=30)

# Backwards compatibility - alias to the original function name
start_optimized_video_pipeline = enhanced_optimized_video_pipeline