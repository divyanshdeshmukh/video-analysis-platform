import subprocess
import json
import tempfile
import os
import cv2
import gzip
from PIL import Image
import numpy as np
from django.conf import settings
from django.core.cache import cache
import logging
import openai
from typing import List, Dict, Any
from datetime import datetime, timedelta

logger = logging.getLogger('video_analysis')

class OptimizedVideoProcessor:
    def __init__(self):
        self.max_duration = 180  # 3 minutes
        self.snapshot_interval = 1  # 1 snapshot per second
        
    def update_progress(self, video_id: str, stage: str, progress: int, message: str = ""):
        """Update processing progress in Redis for real-time updates"""
        progress_data = {
            'video_id': video_id,
            'stage': stage,
            'progress': progress,
            'message': message,
            'timestamp': datetime.utcnow().isoformat()
        }
        
        # Store with 1-hour expiry (enough for processing)
        cache.set(f"progress:{video_id}", json.dumps(progress_data), 3600)
        logger.info(f"Video {video_id} - {stage}: {progress}% - {message}")
    
    def validate_and_extract_metadata(self, file_path: str, video_id: str) -> Dict[str, Any]:
        """Phase 1: Quick validation and metadata extraction"""
        self.update_progress(video_id, "validation", 10, "Validating video file...")
        
        try:
            cmd = [
                'ffprobe', '-v', 'quiet', '-print_format', 'json',
                '-show_format', '-show_streams', file_path
            ]
            
            result = subprocess.run(cmd, capture_output=True, text=True, timeout=5)
            
            if result.returncode != 0:
                raise ValueError(f"Invalid video file: {result.stderr}")
            
            data = json.loads(result.stdout)
            
            # Find video stream
            video_stream = None
            for stream in data['streams']:
                if stream['codec_type'] == 'video':
                    video_stream = stream
                    break
            
            if not video_stream:
                raise ValueError("No video stream found in file")
            
            # Extract metadata
            format_info = data['format']
            duration = float(format_info.get('duration', 0))
            
            if duration > self.max_duration:
                raise ValueError(f"Video duration {duration}s exceeds maximum {self.max_duration}s")
            
            metadata = {
                'duration': duration,
                'width': int(video_stream.get('width', 0)),
                'height': int(video_stream.get('height', 0)),
                'codec': video_stream.get('codec_name'),
                'fps': eval(video_stream.get('r_frame_rate', '0/1')),
                'file_size': int(format_info.get('size', 0)),
                'format': format_info.get('format_name'),
                'total_snapshots': min(int(duration), 180)  # Max 180 snapshots
            }
            
            self.update_progress(video_id, "validation", 100, f"Video validated - {duration:.1f}s duration")
            logger.info(f"Video {video_id} metadata: {metadata}")
            return metadata
            
        except Exception as e:
            self.update_progress(video_id, "validation", 0, f"Validation failed: {str(e)}")
            logger.error(f"Video validation failed: {e}")
            raise
    
    def extract_audio_for_transcription(self, file_path: str, output_path: str, video_id: str):
        """Extract high-quality audio for OpenAI Whisper"""
        self.update_progress(video_id, "audio_extraction", 10, "Extracting audio for transcription...")
        
        try:
            # Use optimal settings for Whisper
            cmd = [
                'ffmpeg', '-i', file_path, 
                '-vn',  # No video
                '-acodec', 'libmp3lame',  # MP3 codec
                '-ar', '16000',  # 16kHz sample rate (Whisper optimal)
                '-ac', '1',  # Mono channel
                '-ab', '64k',  # 64kbps bitrate
                '-y', output_path
            ]
            
            result = subprocess.run(cmd, capture_output=True, timeout=30)
            
            if result.returncode != 0:
                raise ValueError(f"Audio extraction failed: {result.stderr}")
            
            self.update_progress(video_id, "audio_extraction", 100, "Audio extracted successfully")
            logger.info(f"Audio extracted to {output_path} for video {video_id}")
            return output_path
            
        except Exception as e:
            self.update_progress(video_id, "audio_extraction", 0, f"Audio extraction failed: {str(e)}")
            logger.error(f"Audio extraction failed: {e}")
            raise
    
    def transcribe_with_whisper(self, audio_path: str, video_id: str) -> Dict[str, Any]:
        """Generate transcript with timestamps using OpenAI Whisper"""
        self.update_progress(video_id, "transcription", 10, "Starting transcription with OpenAI Whisper...")
        
        try:
            client = openai.OpenAI(api_key=settings.OPENAI_API_KEY)
            
            with open(audio_path, "rb") as audio_file:
                self.update_progress(video_id, "transcription", 30, "Processing audio with Whisper...")
                
                transcript = client.audio.transcriptions.create(
                    model="whisper-1",
                    file=audio_file,
                    response_format="verbose_json",  # Includes word-level timestamps
                    timestamp_granularities=["word", "segment"]
                )
            
            # Process the transcript data
            transcript_data = {
                'text': transcript.text,
                'language': transcript.language,
                'duration': transcript.duration if hasattr(transcript, 'duration') else 0,
                'words': [],
                'segments': []
            }
            
            # Add word-level timestamps if available
            if hasattr(transcript, 'words') and transcript.words:
                transcript_data['words'] = [
                    {
                        'word': word.word,
                        'start': word.start,
                        'end': word.end
                    }
                    for word in transcript.words
                ]
            
            # Add segment-level timestamps if available
            if hasattr(transcript, 'segments') and transcript.segments:
                transcript_data['segments'] = [
                    {
                        'text': segment.text,
                        'start': segment.start,
                        'end': segment.end,
                        'id': segment.id if hasattr(segment, 'id') else i
                    }
                    for i, segment in enumerate(transcript.segments)
                ]
            
            self.update_progress(video_id, "transcription", 100, f"Transcription complete - {len(transcript_data['text'])} characters")
            logger.info(f"Transcription completed for video {video_id}: {len(transcript_data['text'])} characters")
            return transcript_data
            
        except Exception as e:
            self.update_progress(video_id, "transcription", 0, f"Transcription failed: {str(e)}")
            logger.error(f"Whisper transcription failed: {e}")
            raise
    
    def extract_snapshots_every_second(self, file_path: str, output_dir: str, video_id: str, duration: float) -> List[Dict[str, Any]]:
        """Extract one snapshot per second for comprehensive analysis"""
        self.update_progress(video_id, "snapshots", 10, "Starting snapshot extraction...")
        
        try:
            os.makedirs(output_dir, exist_ok=True)
            
            total_snapshots = min(int(duration), 180)  # Max 180 snapshots (3 minutes)
            snapshots = []
            
            cap = cv2.VideoCapture(file_path)
            fps = cap.get(cv2.CAP_PROP_FPS)
            
            for second in range(total_snapshots):
                # Calculate frame number for this second
                frame_number = int(second * fps)
                
                # Seek to the frame
                cap.set(cv2.CAP_PROP_POS_FRAMES, frame_number)
                ret, frame = cap.read()
                
                if ret:
                    # Save snapshot
                    filename = f"snapshot_{second:03d}_{second}s.jpg"
                    output_path = os.path.join(output_dir, filename)
                    
                    # Resize to reasonable dimensions to save space and processing time
                    height, width = frame.shape[:2]
                    max_dimension = 1024
                    if max(height, width) > max_dimension:
                        scale = max_dimension / max(height, width)
                        new_width = int(width * scale)
                        new_height = int(height * scale)
                        frame = cv2.resize(frame, (new_width, new_height))
                    
                    cv2.imwrite(output_path, frame, [cv2.IMWRITE_JPEG_QUALITY, 85])
                    
                    snapshot_data = {
                        'timestamp': second,
                        'filename': filename,
                        'local_path': output_path,
                        'frame_number': frame_number
                    }
                    snapshots.append(snapshot_data)
                    
                    # Update progress
                    progress = int((second + 1) / total_snapshots * 90) + 10
                    self.update_progress(video_id, "snapshots", progress, f"Extracted {second + 1}/{total_snapshots} snapshots")
                else:
                    logger.warning(f"Could not extract frame at {second}s for video {video_id}")
            
            cap.release()
            
            self.update_progress(video_id, "snapshots", 100, f"Extracted {len(snapshots)} snapshots")
            logger.info(f"Extracted {len(snapshots)} snapshots for video {video_id}")
            return snapshots
            
        except Exception as e:
            self.update_progress(video_id, "snapshots", 0, f"Snapshot extraction failed: {str(e)}")
            logger.error(f"Snapshot extraction failed: {e}")
            raise
    
    def generate_thumbnail(self, file_path: str, output_path: str, timestamp: float = None) -> str:
        """Generate thumbnail at specified timestamp"""
        try:
            if timestamp is None:
                # Use first frame as thumbnail
                timestamp = 1.0
            
            cmd = [
                'ffmpeg', '-i', file_path, '-ss', str(timestamp),
                '-vframes', '1', '-q:v', '2', '-y', output_path
            ]
            
            result = subprocess.run(cmd, capture_output=True, timeout=10)
            
            if result.returncode != 0:
                raise ValueError(f"Thumbnail generation failed: {result.stderr}")
            
            logger.info(f"Thumbnail generated at {output_path}")
            return output_path
            
        except Exception as e:
            logger.error(f"Thumbnail generation failed: {e}")
            raise
    
    def store_processing_data_in_redis(self, video_id: str, transcript_data: Dict[str, Any], 
                                     snapshots: List[Dict[str, Any]], metadata: Dict[str, Any]):
        """Store processing results in Redis for AI analysis"""
        try:
            processing_data = {
                'video_id': video_id,
                'metadata': metadata,
                'transcript': transcript_data,
                'snapshots': snapshots,
                'processed_at': datetime.utcnow().isoformat(),
                'status': 'ready_for_analysis'
            }
            
            # Compress data to save Redis memory
            compressed_data = gzip.compress(json.dumps(processing_data).encode('utf-8'))
            
            # Store with 7-day TTL (longer than analysis TTL for debugging)
            cache.set(f"processing_data:{video_id}", compressed_data, 604800)
            
            logger.info(f"Processing data stored in Redis for video {video_id}")
            
        except Exception as e:
            logger.error(f"Failed to store processing data in Redis: {e}")
            raise