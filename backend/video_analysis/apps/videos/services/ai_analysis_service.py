import json
import gzip
import base64
from typing import Dict, List, Any
from django.conf import settings
from django.core.cache import cache
import anthropic
import logging
from datetime import datetime
import os

logger = logging.getLogger('video_analysis')

class AIAnalysisService:
    def __init__(self):
        self.anthropic_client = anthropic.Anthropic(api_key=settings.ANTHROPIC_API_KEY)
        self.max_images = 50  # Limit images per analysis to avoid token limits
        
    def update_progress(self, video_id: str, stage: str, progress: int, message: str = ""):
        """Update analysis progress in Redis"""
        progress_data = {
            'video_id': video_id,
            'stage': stage,
            'progress': progress,
            'message': message,
            'timestamp': datetime.utcnow().isoformat()
        }
        cache.set(f"progress:{video_id}", json.dumps(progress_data), 3600)
        logger.info(f"Video {video_id} - {stage}: {progress}% - {message}")
    
    def analyze_video_comprehensive(self, video_id: str) -> Dict[str, Any]:
        """Comprehensive video analysis using Anthropic Claude with transcript and snapshots"""
        try:
            self.update_progress(video_id, "ai_analysis", 10, "Starting AI analysis...")
            
            # Get processing data from Redis
            processing_data = self._get_processing_data(video_id)
            if not processing_data:
                raise ValueError("Processing data not found in Redis")
            
            transcript_data = processing_data['transcript']
            snapshots = processing_data['snapshots']
            metadata = processing_data['metadata']
            
            self.update_progress(video_id, "ai_analysis", 20, "Preparing data for AI analysis...")
            
            # Prepare transcript text with timestamps
            transcript_with_timestamps = self._format_transcript_with_timestamps(transcript_data)
            
            # Select representative snapshots (avoid token limit)
            selected_snapshots = self._select_representative_snapshots(snapshots, self.max_images)
            
            self.update_progress(video_id, "ai_analysis", 40, f"Analyzing {len(selected_snapshots)} snapshots with transcript...")
            
            # Prepare Claude message with images
            message_content = [
                {
                    "type": "text",
                    "text": f"""Please analyze this video comprehensively. I will provide you with:
1. Complete transcript with precise timestamps
2. Screenshots taken every second of the video

Video Metadata:
- Duration: {metadata['duration']:.1f} seconds
- Resolution: {metadata['width']}x{metadata['height']}
- Format: {metadata['format']}

TRANSCRIPT WITH TIMESTAMPS:
{transcript_with_timestamps}

Please provide a comprehensive analysis in the following JSON format:
{{
    "summary": "Brief overview of the entire video content",
    "key_moments": [
        {{
            "timestamp": 15.5,
            "title": "Brief title",
            "description": "What happens at this moment",
            "importance": "why this moment is significant"
        }}
    ],
    "main_topics": ["topic1", "topic2", "topic3"],
    "objects_detected": ["object1", "object2"],
    "people_and_actions": ["person doing action"],
    "scene_types": ["indoor", "outdoor", "kitchen", etc.],
    "mood_and_tone": "description of overall mood",
    "technical_quality": "video quality assessment",
    "content_type": "tutorial/entertainment/educational/etc",
    "visual_highlights": [
        {{
            "timestamp": 30.0,
            "description": "Notable visual element"
        }}
    ],
    "audio_highlights": [
        {{
            "timestamp": 45.0,
            "description": "Important audio moment",
            "quote": "exact quote if relevant"
        }}
    ],
    "detailed_breakdown": {{
        "beginning": "what happens in first third",
        "middle": "what happens in middle third", 
        "end": "what happens in final third"
    }},
    "questions_and_answers": [
        {{
            "question": "What is this video about?",
            "answer": "Detailed answer based on analysis"
        }},
        {{
            "question": "What are the main steps or points?",
            "answer": "Step by step breakdown"
        }}
    ]
}}

Make sure to reference specific timestamps throughout your analysis."""
                }
            ]
            
            # Add snapshots as images
            for i, snapshot in enumerate(selected_snapshots):
                image_data = self._load_image_as_base64(snapshot['local_path'])
                if image_data:
                    message_content.append({
                        "type": "image",
                        "source": {
                            "type": "base64",
                            "media_type": "image/jpeg",
                            "data": image_data
                        }
                    })
                    
                    # Update progress
                    progress = 40 + int((i + 1) / len(selected_snapshots) * 30)
                    self.update_progress(video_id, "ai_analysis", progress, f"Processing snapshot {i+1}/{len(selected_snapshots)}")
            
            self.update_progress(video_id, "ai_analysis", 75, "Sending to Claude for analysis...")
            
            # Send to Claude
            response = self.anthropic_client.messages.create(
                model="claude-3-haiku-20240307",
                max_tokens=4096,
                messages=[{
                    "role": "user",
                    "content": message_content
                }]
            )
            
            self.update_progress(video_id, "ai_analysis", 90, "Processing Claude response...")
            
            # Parse Claude's response
            analysis_text = response.content[0].text
            
            try:
                # Try to parse as JSON
                analysis_data = json.loads(analysis_text)
            except json.JSONDecodeError:
                # If not valid JSON, create structured response
                analysis_data = {
                    "summary": analysis_text[:500] + "..." if len(analysis_text) > 500 else analysis_text,
                    "raw_analysis": analysis_text,
                    "key_moments": [],
                    "main_topics": ["general"],
                    "content_type": "unknown"
                }
            
            # Add metadata
            analysis_data.update({
                "video_id": video_id,
                "analyzed_at": datetime.utcnow().isoformat(),
                "analysis_version": "1.0",
                "snapshots_analyzed": len(selected_snapshots),
                "transcript_length": len(transcript_data['text']),
                "duration": metadata['duration']
            })
            
            self.update_progress(video_id, "ai_analysis", 95, "Storing analysis results...")
            
            # Store in Redis with 6-month TTL
            self._store_analysis_results(video_id, analysis_data)
            
            self.update_progress(video_id, "ai_analysis", 100, "Analysis complete! Ready for questions.")
            
            logger.info(f"AI analysis completed for video {video_id}")
            return analysis_data
            
        except Exception as e:
            self.update_progress(video_id, "ai_analysis", 0, f"Analysis failed: {str(e)}")
            logger.error(f"AI analysis failed for video {video_id}: {e}")
            raise
    
    def answer_question(self, video_id: str, question: str) -> Dict[str, Any]:
        """Answer user question using stored analysis"""
        try:
            # Get analysis from Redis
            analysis_data = self._get_analysis_results(video_id)
            if not analysis_data:
                return {"error": "Video analysis not found. Please wait for processing to complete."}
            
            # Prepare context for Claude
            context = f"""Video Analysis Context:
Summary: {analysis_data.get('summary', '')}
Duration: {analysis_data.get('duration', 0)} seconds
Main Topics: {', '.join(analysis_data.get('main_topics', []))}
Content Type: {analysis_data.get('content_type', 'unknown')}

Key Moments:
{self._format_key_moments(analysis_data.get('key_moments', []))}

Detailed Analysis:
{json.dumps(analysis_data, indent=2)}"""
            
            # Send question with context to Claude
            response = self.anthropic_client.messages.create(
                model="claude-3-haiku-20240307",  # Faster model for Q&A
                max_tokens=1024,
                messages=[{
                    "role": "user",
                    "content": f"""Based on this video analysis, please answer the user's question concisely and accurately.
                    
{context}

User Question: {question}

Please provide a direct, helpful answer referencing specific timestamps when relevant. If the question asks about timing (like "when does X happen"), always include the timestamp in your response."""
                }]
            )
            
            answer = response.content[0].text
            
            # Find timestamps mentioned in the analysis for this question
            relevant_timestamps = self._extract_relevant_timestamps(question, analysis_data)
            
            return {
                "answer": answer,
                "timestamps": relevant_timestamps,
                "confidence": 0.9,
                "source": "ai_analysis"
            }
            
        except Exception as e:
            logger.error(f"Question answering failed: {e}")
            return {"error": f"Failed to answer question: {str(e)}"}
    
    def _get_processing_data(self, video_id: str) -> Dict[str, Any]:
        """Get processing data from Redis"""
        try:
            compressed_data = cache.get(f"processing_data:{video_id}")
            if not compressed_data:
                return None
            
            # Decompress and parse
            json_data = gzip.decompress(compressed_data).decode('utf-8')
            return json.loads(json_data)
            
        except Exception as e:
            logger.error(f"Failed to get processing data: {e}")
            return None
    
    def _store_analysis_results(self, video_id: str, analysis_data: Dict[str, Any]):
        """Store analysis results in Redis with compression"""
        try:
            # Compress data
            compressed_data = gzip.compress(json.dumps(analysis_data).encode('utf-8'))
            
            # Store with 6-month TTL (15552000 seconds)
            cache.set(f"analysis:{video_id}", compressed_data, 15552000)
            
        except Exception as e:
            logger.error(f"Failed to store analysis results: {e}")
            raise
    
    def _get_analysis_results(self, video_id: str) -> Dict[str, Any]:
        """Get analysis results from Redis"""
        try:
            compressed_data = cache.get(f"analysis:{video_id}")
            if not compressed_data:
                return None
            
            json_data = gzip.decompress(compressed_data).decode('utf-8')
            return json.loads(json_data)
            
        except Exception as e:
            logger.error(f"Failed to get analysis results: {e}")
            return None
    
    def _format_transcript_with_timestamps(self, transcript_data: Dict[str, Any]) -> str:
        """Format transcript with timestamps for Claude"""
        if 'segments' in transcript_data and transcript_data['segments']:
            formatted_text = ""
            for segment in transcript_data['segments']:
                start_time = segment.get('start', 0)
                text = segment.get('text', '').strip()
                formatted_text += f"[{start_time:.1f}s] {text}\n"
            return formatted_text
        else:
            return transcript_data.get('text', '')
    
    def _select_representative_snapshots(self, snapshots: List[Dict[str, Any]], max_count: int) -> List[Dict[str, Any]]:
        """Select representative snapshots to avoid token limits"""
        if len(snapshots) <= max_count:
            return snapshots
        
        # Select evenly distributed snapshots
        step = len(snapshots) // max_count
        selected = []
        for i in range(0, len(snapshots), step):
            if len(selected) < max_count:
                selected.append(snapshots[i])
        
        return selected
    
    def _load_image_as_base64(self, image_path: str) -> str:
        """Load image and convert to base64"""
        try:
            if os.path.exists(image_path):
                with open(image_path, 'rb') as image_file:
                    return base64.b64encode(image_file.read()).decode('utf-8')
            return None
        except Exception as e:
            logger.error(f"Failed to load image {image_path}: {e}")
            return None
    
    def _format_key_moments(self, key_moments: List[Dict[str, Any]]) -> str:
        """Format key moments for context"""
        formatted = ""
        for moment in key_moments:
            timestamp = moment.get('timestamp', 0)
            title = moment.get('title', 'Moment')
            description = moment.get('description', '')
            formatted += f"[{timestamp}s] {title}: {description}\n"
        return formatted
    
    def _extract_relevant_timestamps(self, question: str, analysis_data: Dict[str, Any]) -> List[Dict[str, Any]]:
        """Extract timestamps relevant to the question"""
        timestamps = []
        
        # Check key moments
        for moment in analysis_data.get('key_moments', []):
            if any(word.lower() in moment.get('description', '').lower() 
                   for word in question.split() if len(word) > 3):
                timestamps.append({
                    'timestamp': moment.get('timestamp', 0),
                    'title': moment.get('title', ''),
                    'description': moment.get('description', '')
                })
        
        # Check visual highlights
        for highlight in analysis_data.get('visual_highlights', []):
            if any(word.lower() in highlight.get('description', '').lower() 
                   for word in question.split() if len(word) > 3):
                timestamps.append({
                    'timestamp': highlight.get('timestamp', 0),
                    'title': 'Visual Highlight',
                    'description': highlight.get('description', '')
                })
        
        return timestamps[:5]  # Limit to 5 most relevant