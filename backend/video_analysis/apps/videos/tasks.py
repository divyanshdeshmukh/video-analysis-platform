from celery import shared_task, chain
from django.utils import timezone
from django.conf import settings
from .models import Video, Scene, Keyframe, TranscriptSpan, TranscriptWord, ProcessingLog
from .services.s3_service import S3Service
from .services.video_processing import VideoProcessor
from .services.ai_service import AIService
import tempfile
import os
import logging
import time
from typing import Dict, Any
import json

logger = logging.getLogger('video_analysis')

@shared_task(bind=True, max_retries=3)
def process_video_phase1(self, video_id: str) -> Dict[str, Any]:
    """
    Phase 1: <2s - Validate MIME/codec, reject >180s, create Video row, 
    extract metadata, generate thumbnail
    """
    start_time = timezone.now()
    video = Video.objects.get(id=video_id)
    
    try:
        # Create processing log
        log = ProcessingLog.objects.create(
            video=video,
            phase='phase1',
            started_at=start_time
        )
        
        # Update video phase
        video.phase = 'phase1'
        video.phase1_progress = 10
        video.save()
        
        s3_service = S3Service()
        video_processor = VideoProcessor()
        
        # Download video file temporarily
        with tempfile.NamedTemporaryFile(suffix='.mp4', delete=False) as temp_file:
            temp_path = temp_file.name
            
        try:
            s3_service.download_file(video.s3_key, temp_path)
            video.phase1_progress = 30
            video.save()
            
            # Validate video metadata (must be <2s)
            metadata = video_processor.validate_video_metadata(temp_path)
            video.phase1_progress = 60
            video.save()
            
            # Update video with metadata
            video.duration = metadata['duration']
            video.width = metadata['width']
            video.height = metadata['height']
            video.fps = metadata['fps']
            video.codec = metadata['codec']
            video.phase1_progress = 80
            video.save()
            
            # Generate thumbnail
            with tempfile.NamedTemporaryFile(suffix='.jpg', delete=False) as thumb_file:
                thumb_path = thumb_file.name
                
            video_processor.generate_thumbnail(temp_path, thumb_path)
            
            # Upload thumbnail to S3
            thumb_s3_key = f"thumbnails/{video_id}.jpg"
            s3_service.upload_file(thumb_path, thumb_s3_key, 'image/jpeg')
            
            # Clean up
            os.unlink(thumb_path)
            
            video.phase1_progress = 100
            video.phase = 'phase2'
            video.save()
            
        finally:
            os.unlink(temp_path)
        
        # Complete log
        completed_at = timezone.now()
        latency_ms = int((completed_at - start_time).total_seconds() * 1000)
        
        log.completed_at = completed_at
        log.latency_ms = latency_ms
        log.success = True
        log.save()
        
        logger.info(f"Phase 1 completed for video {video_id} in {latency_ms}ms")
        
        return {
            'video_id': video_id,
            'phase': 'phase1',
            'success': True,
            'latency_ms': latency_ms
        }
        
    except Exception as e:
        # Log error
        video.phase = 'failed'
        video.error_phase = 'phase1'
        video.error_message = str(e)
        video.save()
        
        log.error_message = str(e)
        log.success = False
        log.completed_at = timezone.now()
        log.save()
        
        logger.error(f"Phase 1 failed for video {video_id}: {e}")
        raise self.retry(exc=e, countdown=60)

@shared_task(bind=True, max_retries=3)
def process_video_phase2(self, video_id: str) -> Dict[str, Any]:
    """
    Phase 2: <10s - Transcribe audio, detect scenes, extract keyframes,
    chunk transcript, embed spans, enable chat
    """
    start_time = timezone.now()
    video = Video.objects.get(id=video_id)
    
    try:
        # Create processing log
        log = ProcessingLog.objects.create(
            video=video,
            phase='phase2',
            started_at=start_time
        )
        
        video.phase = 'phase2'
        video.phase2_progress = 5
        video.save()
        
        s3_service = S3Service()
        video_processor = VideoProcessor()
        ai_service = AIService()
        
        # Download video file
        with tempfile.NamedTemporaryFile(suffix='.mp4', delete=False) as temp_file:
            temp_path = temp_file.name
            
        with tempfile.NamedTemporaryFile(suffix='.mp3', delete=False) as audio_file:
            audio_path = audio_file.name
            
        try:
            s3_service.download_file(video.s3_key, temp_path)
            video.phase2_progress = 10
            video.save()
            
            # Extract audio for transcription
            video_processor.extract_audio(temp_path, audio_path)
            video.phase2_progress = 20
            video.save()
            
            # Transcribe audio with timestamps
            transcription_result = ai_service.transcribe_audio(audio_path)
            transcript_data = transcription_result['transcript']
            
            video.phase2_progress = 40
            video.save()
            
            # Detect scenes
            scenes_data = video_processor.detect_scenes(temp_path)
            video.phase2_progress = 55
            video.save()
            
            # Create scene objects
            scenes = []
            for scene_data in scenes_data:
                scene = Scene.objects.create(
                    video=video,
                    scene_number=scene_data['scene_number'],
                    start_time=scene_data['start_time'],
                    end_time=scene_data['end_time'],
                    confidence=scene_data['confidence']
                )
                scenes.append(scene)
            
            video.has_scenes = True
            video.phase2_progress = 65
            video.save()
            
            # Extract keyframes
            with tempfile.TemporaryDirectory() as keyframes_dir:
                keyframes_data = video_processor.extract_keyframes(
                    temp_path, scenes_data, keyframes_dir
                )
                
                # Upload keyframes and create objects
                keyframes = []
                for kf_data in keyframes_data:
                    # Upload keyframe to S3
                    s3_key = f"keyframes/{video_id}/{kf_data['filename']}"
                    s3_service.upload_file(kf_data['local_path'], s3_key, 'image/jpeg')
                    
                    # Find corresponding scene
                    scene = next((s for s in scenes if s.scene_number == kf_data['scene_number']), None)
                    
                    keyframe = Keyframe.objects.create(
                        video=video,
                        scene=scene,
                        frame_number=kf_data['frame_number'],
                        timestamp=kf_data['timestamp'],
                        s3_key=s3_key
                    )
                    keyframes.append(keyframe)
            
            video.has_keyframes = True
            video.phase2_progress = 75
            video.save()
            
            # Chunk transcript into 5-15s spans
            transcript_spans = self._chunk_transcript(transcript_data, video)
            video.phase2_progress = 85
            video.save()
            
            # Create embeddings for transcript spans
            span_texts = [span.text for span in transcript_spans]
            embeddings = ai_service.create_embeddings_batch(span_texts)
            
            for span, embedding in zip(transcript_spans, embeddings):
                span.embedding = embedding
                span.save()
            
            video.has_transcript = True
            video.chat_ready = True
            video.phase2_progress = 100
            video.phase = 'phase3'
            video.save()
            
        finally:
            os.unlink(temp_path)
            os.unlink(audio_path)
        
        # Complete log
        completed_at = timezone.now()
        latency_ms = int((completed_at - start_time).total_seconds() * 1000)
        
        log.completed_at = completed_at
        log.latency_ms = latency_ms
        log.success = True
        log.tokens_in = transcription_result.get('tokens_in', 0)
        log.tokens_out = transcription_result.get('tokens_out', 0)
        log.provider = 'openai'
        log.save()
        
        logger.info(f"Phase 2 completed for video {video_id} in {latency_ms}ms")
        
        return {
            'video_id': video_id,
            'phase': 'phase2',
            'success': True,
            'latency_ms': latency_ms
        }
        
    except Exception as e:
        video.phase = 'failed'
        video.error_phase = 'phase2'
        video.error_message = str(e)
        video.save()
        
        log.error_message = str(e)
        log.success = False
        log.completed_at = timezone.now()
        log.save()
        
        logger.error(f"Phase 2 failed for video {video_id}: {e}")
        raise self.retry(exc=e, countdown=60)

@shared_task(bind=True, max_retries=3)
def process_video_phase3(self, video_id: str) -> Dict[str, Any]:
    """
    Phase 3: <60s - Caption keyframes, run OCR, embed captions/OCR,
    produce scene summaries, build unified index
    """
    start_time = timezone.now()
    video = Video.objects.get(id=video_id)
    
    try:
        # Create processing log
        log = ProcessingLog.objects.create(
            video=video,
            phase='phase3',
            started_at=start_time
        )
        
        video.phase = 'phase3'
        video.phase3_progress = 5
        video.save()
        
        s3_service = S3Service()
        ai_service = AIService()
        
        # Caption keyframes with Claude
        keyframes = video.keyframes.all()
        total_keyframes = len(keyframes)
        
        caption_results = []
        for i, keyframe in enumerate(keyframes):
            with tempfile.NamedTemporaryFile(suffix='.jpg', delete=False) as temp_file:
                temp_path = temp_file.name
                
            try:
                # Download keyframe
                s3_service.download_file(keyframe.s3_key, temp_path)
                
                # Generate caption
                caption_result = ai_service.caption_image(temp_path, video.filename)
                keyframe.caption = caption_result['caption']
                
                # Create embedding for caption
                caption_embedding = ai_service.create_embedding(keyframe.caption)
                keyframe.caption_embedding = caption_embedding
                keyframe.save()
                
                caption_results.append(caption_result)
                
                # Optional OCR
                if settings.USE_OCR:
                    try:
                        ocr_result = self._extract_ocr(temp_path)
                        if ocr_result['text']:
                            keyframe.ocr_text = ocr_result['text']
                            keyframe.ocr_confidence = ocr_result['confidence']
                            
                            # Create OCR embedding
                            ocr_embedding = ai_service.create_embedding(ocr_result['text'])
                            keyframe.ocr_embedding = ocr_embedding
                            keyframe.save()
                    except Exception as ocr_e:
                        logger.warning(f"OCR failed for keyframe {keyframe.id}: {ocr_e}")
                
                # Update progress
                progress = 10 + int((i + 1) / total_keyframes * 60)  # 10-70%
                video.phase3_progress = progress
                video.save()
                
            finally:
                os.unlink(temp_path)
        
        video.has_captions = True
        if settings.USE_OCR:
            video.has_ocr = True
        video.phase3_progress = 75
        video.save()
        
        # Generate scene summaries
        scenes = video.scenes.all()
        for scene in scenes:
            # Get transcript text for this scene
            scene_spans = video.transcript_spans.filter(
                start_time__gte=scene.start_time,
                end_time__lte=scene.end_time
            )
            scene_text = ' '.join([span.text for span in scene_spans])
            
            # Get keyframes context for this scene
            scene_keyframes = scene.keyframes.filter(caption__isnull=False)
            keyframes_context = ' '.join([kf.caption for kf in scene_keyframes])
            
            if scene_text:
                summary_result = ai_service.generate_scene_summary(scene_text, keyframes_context)
                scene.summary = summary_result['summary']
                
                # Create embedding for summary
                summary_embedding = ai_service.create_embedding(scene.summary)
                scene.summary_embedding = summary_embedding
                scene.save()
        
        video.phase3_progress = 95
        video.save()
        
        # Mark as completed
        video.phase = 'completed'
        video.phase3_progress = 100
        video.save()
        
        # Complete log
        completed_at = timezone.now()
        latency_ms = int((completed_at - start_time).total_seconds() * 1000)
        
        # Sum up all tokens from caption results
        total_tokens_in = sum([r.get('tokens_in', 0) for r in caption_results])
        total_tokens_out = sum([r.get('tokens_out', 0) for r in caption_results])
        
        log.completed_at = completed_at
        log.latency_ms = latency_ms
        log.success = True
        log.tokens_in = total_tokens_in
        log.tokens_out = total_tokens_out
        log.provider = 'anthropic'
        log.save()
        
        logger.info(f"Phase 3 completed for video {video_id} in {latency_ms}ms")
        
        return {
            'video_id': video_id,
            'phase': 'phase3',
            'success': True,
            'latency_ms': latency_ms
        }
        
    except Exception as e:
        video.phase = 'failed'
        video.error_phase = 'phase3'
        video.error_message = str(e)
        video.save()
        
        log.error_message = str(e)
        log.success = False
        log.completed_at = timezone.now()
        log.save()
        
        logger.error(f"Phase 3 failed for video {video_id}: {e}")
        raise self.retry(exc=e, countdown=60)

@shared_task
def start_video_processing_chain(video_id: str):
    """Start the 3-phase processing chain"""
    logger.info(f"Starting processing chain for video {video_id}")
    
    # Create and execute the chain
    processing_chain = chain(
        process_video_phase1.s(video_id),
        process_video_phase2.s(video_id),
        process_video_phase3.s(video_id)
    )
    
    result = processing_chain.apply_async()
    return result.id

def _chunk_transcript(transcript_data: Dict[str, Any], video: Video) -> list:
    """Chunk transcript into 5-15 second spans with embeddings"""
    words = transcript_data.get('words', [])
    segments = transcript_data.get('segments', [])
    
    if not words and not segments:
        # Fallback: create single span
        span = TranscriptSpan.objects.create(
            video=video,
            span_number=1,
            start_time=0,
            end_time=video.duration or 0,
            text=transcript_data.get('text', ''),
            confidence=1.0
        )
        return [span]
    
    spans = []
    current_span_text = []
    current_start_time = 0
    span_number = 1
    
    # Use segments if available, otherwise use words
    items = segments if segments else words
    
    for i, item in enumerate(items):
        item_start = item.get('start', 0)
        item_end = item.get('end', 0)
        item_text = item.get('text', item.get('word', ''))
        
        if not current_span_text:
            current_start_time = item_start
        
        current_span_text.append(item_text)
        
        # Check if we should end this span (5-15 seconds)
        duration = item_end - current_start_time
        is_last_item = i == len(items) - 1
        
        if duration >= 5 and (duration >= 15 or is_last_item or 
                              (i + 1 < len(items) and items[i + 1].get('start', 0) - item_end > 1)):
            
            # Create span
            span = TranscriptSpan.objects.create(
                video=video,
                span_number=span_number,
                start_time=current_start_time,
                end_time=item_end,
                text=' '.join(current_span_text).strip(),
                confidence=item.get('confidence', 1.0)
            )
            spans.append(span)
            
            # Reset for next span
            current_span_text = []
            span_number += 1
    
    logger.info(f"Created {len(spans)} transcript spans for video {video.id}")
    return spans

def _extract_ocr(image_path: str) -> Dict[str, Any]:
    """Extract text from image using PaddleOCR"""
    try:
        from paddleocr import PaddleOCR
        
        ocr = PaddleOCR(use_angle_cls=True, lang='en', show_log=False)
        result = ocr.ocr(image_path, cls=True)
        
        extracted_texts = []
        confidences = []
        
        if result and result[0]:
            for line in result[0]:
                if line[1][0]:  # Text exists
                    extracted_texts.append(line[1][0])
                    confidences.append(line[1][1])
        
        combined_text = ' '.join(extracted_texts)
        avg_confidence = sum(confidences) / len(confidences) if confidences else 0
        
        return {
            'text': combined_text,
            'confidence': avg_confidence
        }
        
    except ImportError:
        logger.warning("PaddleOCR not installed, skipping OCR")
        return {'text': '', 'confidence': 0}
    except Exception as e:
        logger.error(f"OCR extraction failed: {e}")
        return {'text': '', 'confidence': 0}