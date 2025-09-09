import subprocess
import json
import tempfile
import os
import cv2
from PIL import Image
import numpy as np
from scenedetect import VideoManager, SceneManager
from scenedetect.detectors import ContentDetector
from scenedetect.stats_manager import StatsManager
from django.conf import settings
import logging

logger = logging.getLogger('video_analysis')

class VideoProcessor:
    def __init__(self):
        self.max_duration = settings.MAX_VIDEO_DURATION
        self.target_keyframes = settings.TARGET_KEYFRAMES
        
    def validate_video_metadata(self, file_path: str) -> dict:
        """Phase 1: Validate video using ffprobe - must complete in <2s"""
        try:
            cmd = [
                'ffprobe', '-v', 'quiet', '-print_format', 'json',
                '-show_format', '-show_streams', file_path
            ]
            
            result = subprocess.run(
                cmd, capture_output=True, text=True, timeout=2
            )
            
            if result.returncode != 0:
                raise ValueError(f"ffprobe failed: {result.stderr}")
            
            data = json.loads(result.stdout)
            
            # Find video stream
            video_stream = None
            for stream in data['streams']:
                if stream['codec_type'] == 'video':
                    video_stream = stream
                    break
            
            if not video_stream:
                raise ValueError("No video stream found")
            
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
            }
            
            logger.info(f"Video metadata extracted: {metadata}")
            return metadata
            
        except subprocess.TimeoutExpired:
            raise ValueError("Video validation timeout - file may be corrupted")
        except Exception as e:
            logger.error(f"Video validation failed: {e}")
            raise
    
    def generate_thumbnail(self, file_path: str, output_path: str, timestamp: float = None) -> str:
        """Generate thumbnail at specified timestamp (default: middle of video)"""
        try:
            # If no timestamp specified, use middle of video
            if timestamp is None:
                metadata = self.validate_video_metadata(file_path)
                timestamp = metadata['duration'] / 2
            
            cmd = [
                'ffmpeg', '-i', file_path, '-ss', str(timestamp),
                '-vframes', '1', '-q:v', '2', '-y', output_path
            ]
            
            result = subprocess.run(cmd, capture_output=True, timeout=5)
            
            if result.returncode != 0:
                raise ValueError(f"Thumbnail generation failed: {result.stderr}")
            
            logger.info(f"Thumbnail generated at {output_path}")
            return output_path
            
        except Exception as e:
            logger.error(f"Thumbnail generation failed: {e}")
            raise
    
    def detect_scenes(self, file_path: str) -> list:
        """Detect scene changes using PySceneDetect"""
        try:
            stats_manager = StatsManager()
            scene_manager = SceneManager(stats_manager)
            scene_manager.add_detector(ContentDetector(threshold=30.0))
            
            video_manager = VideoManager([file_path])
            video_manager.set_duration()
            
            # Detect scenes
            scene_manager.detect_scenes(video_manager)
            scenes = scene_manager.get_scene_list()
            
            scene_list = []
            for i, scene in enumerate(scenes):
                scene_data = {
                    'scene_number': i + 1,
                    'start_time': scene[0].get_seconds(),
                    'end_time': scene[1].get_seconds(),
                    'confidence': 1.0  # SceneDetect doesn't provide confidence
                }
                scene_list.append(scene_data)
            
            logger.info(f"Detected {len(scene_list)} scenes")
            return scene_list
            
        except Exception as e:
            logger.error(f"Scene detection failed: {e}")
            raise
    
    def extract_keyframes(self, file_path: str, scenes: list, output_dir: str) -> list:
        """Extract keyframes from scenes - more for dynamic scenes"""
        try:
            cap = cv2.VideoCapture(file_path)
            fps = cap.get(cv2.CAP_PROP_FPS)
            total_frames = int(cap.get(cv2.CAP_PROP_FRAME_COUNT))
            
            keyframes = []
            
            for scene in scenes:
                scene_duration = scene['end_time'] - scene['start_time']
                
                # Calculate keyframes for this scene
                # More keyframes for longer/dynamic scenes
                if scene_duration < 5:
                    frames_per_scene = 1
                elif scene_duration < 15:
                    frames_per_scene = 2
                else:
                    frames_per_scene = 3
                
                # Extract keyframes evenly distributed in scene
                for i in range(frames_per_scene):
                    timestamp = scene['start_time'] + (scene_duration * (i + 1) / (frames_per_scene + 1))
                    frame_number = int(timestamp * fps)
                    
                    if frame_number >= total_frames:
                        continue
                    
                    # Seek to frame
                    cap.set(cv2.CAP_PROP_POS_FRAMES, frame_number)
                    ret, frame = cap.read()
                    
                    if ret:
                        # Save keyframe
                        filename = f"keyframe_{frame_number}_{timestamp:.2f}.jpg"
                        output_path = os.path.join(output_dir, filename)
                        cv2.imwrite(output_path, frame)
                        
                        keyframe_data = {
                            'frame_number': frame_number,
                            'timestamp': timestamp,
                            'scene_number': scene['scene_number'],
                            'local_path': output_path,
                            'filename': filename
                        }
                        keyframes.append(keyframe_data)
            
            cap.release()
            
            # If we have too many keyframes, select the most representative ones
            if len(keyframes) > self.target_keyframes:
                # Simple selection: evenly distributed
                step = len(keyframes) // self.target_keyframes
                keyframes = keyframes[::step][:self.target_keyframes]
            
            logger.info(f"Extracted {len(keyframes)} keyframes")
            return keyframes
            
        except Exception as e:
            logger.error(f"Keyframe extraction failed: {e}")
            raise
    
    def extract_audio(self, file_path: str, output_path: str):
        """Extract audio for transcription"""
        try:
            cmd = [
                'ffmpeg', '-i', file_path, '-vn', '-acodec', 'libmp3lame',
                '-ab', '128k', '-ar', '16000', '-y', output_path
            ]
            
            result = subprocess.run(cmd, capture_output=True, timeout=30)
            
            if result.returncode != 0:
                raise ValueError(f"Audio extraction failed: {result.stderr}")
            
            logger.info(f"Audio extracted to {output_path}")
            return output_path
            
        except Exception as e:
            logger.error(f"Audio extraction failed: {e}")
            raise