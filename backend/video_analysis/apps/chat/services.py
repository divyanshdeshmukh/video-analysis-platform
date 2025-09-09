from typing import Dict, List, Any, Tuple
from apps.videos.models import Video, TranscriptSpan, Keyframe, Scene
from apps.videos.services.ai_service import AIService
from django.db.models import Q
from django.core.cache import cache
import logging
import json
from pgvector.django import CosineDistance

logger = logging.getLogger('video_analysis')

class ChatService:
    def __init__(self):
        self.ai_service = AIService()
    
    def process_query(self, video_id: str, query: str) -> Dict[str, Any]:
        """Main entry point for processing chat queries"""
        try:
            # Get video
            video = Video.objects.get(id=video_id)
            
            if not video.chat_ready:
                return {
                    'error': 'Video not ready for chat',
                    'ready': False
                }
            
            # Check cache first
            cache_key = f"chat_query:{video_id}:{hash(query)}"
            cached_response = cache.get(cache_key)
            if cached_response:
                logger.info(f"Returning cached response for query: {query[:50]}")
                return cached_response
            
            # Classify query type
            query_type = self.ai_service.classify_query(query)
            logger.info(f"Query classified as: {query_type}")
            
            # Get relevant context based on query type
            context = self._get_relevant_context(video, query, query_type)
            
            # Generate response using AI
            response_data = self._generate_response(video, query, context, query_type)
            
            # Cache the response for 10 minutes
            cache.set(cache_key, response_data, timeout=600)
            
            return response_data
            
        except Exception as e:
            logger.error(f"Query processing failed: {e}")
            return {
                'error': 'Failed to process query',
                'details': str(e)
            }
    
    def _get_relevant_context(self, video: Video, query: str, query_type: str) -> Dict[str, Any]:
        """Retrieve relevant context based on query type and semantic similarity"""
        context = {
            'transcript_spans': [],
            'keyframe_captions': [],
            'scene_summaries': [],
            'query_type': query_type
        }
        
        try:
            # Create query embedding
            query_embedding = self.ai_service.create_embedding(query)
            
            # Get relevant transcript spans using vector similarity
            transcript_spans = TranscriptSpan.objects.filter(
                video=video
            ).annotate(
                distance=CosineDistance('embedding', query_embedding)
            ).order_by('distance')[:5]
            
            context['transcript_spans'] = [
                {
                    'span_number': span.span_number,
                    'start_time': span.start_time,
                    'end_time': span.end_time,
                    'text': span.text,
                    'confidence': span.confidence
                }
                for span in transcript_spans
            ]
            
            # For visual queries, get relevant keyframes
            if query_type == 'visual':
                keyframes = Keyframe.objects.filter(
                    video=video,
                    caption_embedding__isnull=False
                ).annotate(
                    distance=CosineDistance('caption_embedding', query_embedding)
                ).order_by('distance')[:5]
                
                context['keyframe_captions'] = [
                    {
                        'timestamp': kf.timestamp,
                        'caption': kf.caption,
                        'frame_number': kf.frame_number
                    }
                    for kf in keyframes if kf.caption
                ]
                
                # Also check OCR if available
                if video.has_ocr:
                    ocr_keyframes = Keyframe.objects.filter(
                        video=video,
                        ocr_embedding__isnull=False
                    ).annotate(
                        distance=CosineDistance('ocr_embedding', query_embedding)
                    ).order_by('distance')[:3]
                    
                    for kf in ocr_keyframes:
                        if kf.ocr_text and kf.ocr_text not in [item['caption'] for item in context['keyframe_captions']]:
                            context['keyframe_captions'].append({
                                'timestamp': kf.timestamp,
                                'caption': f"OCR: {kf.ocr_text}",
                                'frame_number': kf.frame_number
                            })
            
            # Get relevant scene summaries
            if video.has_scenes:
                scenes = Scene.objects.filter(
                    video=video,
                    summary_embedding__isnull=False
                ).annotate(
                    distance=CosineDistance('summary_embedding', query_embedding)
                ).order_by('distance')[:3]
                
                context['scene_summaries'] = [
                    {
                        'scene_number': scene.scene_number,
                        'start_time': scene.start_time,
                        'end_time': scene.end_time,
                        'summary': scene.summary
                    }
                    for scene in scenes if scene.summary
                ]
            
            logger.info(f"Retrieved context: {len(context['transcript_spans'])} transcript spans, "
                       f"{len(context['keyframe_captions'])} visual items, "
                       f"{len(context['scene_summaries'])} scene summaries")
            
        except Exception as e:
            logger.error(f"Context retrieval failed: {e}")
        
        return context
    
    def _generate_response(self, video: Video, query: str, context: Dict[str, Any], query_type: str) -> Dict[str, Any]:
        """Generate AI response using Claude"""
        try:
            video_metadata = {
                'filename': video.filename,
                'duration': video.duration,
                'has_scenes': video.has_scenes,
                'has_captions': video.has_captions,
                'has_ocr': video.has_ocr
            }
            
            # For temporal queries, provide immediate timestamp if possible
            if query_type == 'temporal':
                # Try to find direct timestamp matches first
                timestamps = self._extract_timestamps_from_context(context)
                if timestamps:
                    # Return quick response for temporal queries
                    quick_response = {
                        'answer': f"Found relevant content at these timestamps: {', '.join([f'{t:.1f}s' for t in timestamps[:3]])}",
                        'timestamps': [
                            {
                                'start': t,
                                'end': t + 5,  # Assume 5-second relevance window
                                'reason': 'Direct content match'
                            }
                            for t in timestamps[:3]
                        ],
                        'confidence': 0.9,
                        'sources': ['transcript'],
                        'query_type': query_type,
                        'response_type': 'quick_temporal'
                    }
                    return quick_response
            
            # Generate full AI response
            ai_response = self.ai_service.generate_chat_response(query, context, video_metadata)
            
            # Parse AI response (should be JSON)
            try:
                parsed_response = json.loads(ai_response['response'])
                
                # Validate response structure
                if not isinstance(parsed_response, dict):
                    raise ValueError("Response not a dictionary")
                
                response_data = {
                    'answer': parsed_response.get('answer', 'I could not process your question properly.'),
                    'timestamps': parsed_response.get('timestamps', []),
                    'confidence': parsed_response.get('confidence', 0.5),
                    'sources': parsed_response.get('sources', ['general']),
                    'query_type': query_type,
                    'response_type': 'full_ai',
                    'latency_ms': ai_response['latency_ms'],
                    'tokens_in': ai_response['tokens_in'],
                    'tokens_out': ai_response['tokens_out']
                }
                
            except (json.JSONDecodeError, ValueError) as e:
                logger.warning(f"Failed to parse AI response as JSON: {e}")
                # Fallback to raw response
                response_data = {
                    'answer': ai_response['response'],
                    'timestamps': [],
                    'confidence': 0.5,
                    'sources': ['general'],
                    'query_type': query_type,
                    'response_type': 'raw_text',
                    'latency_ms': ai_response['latency_ms'],
                    'tokens_in': ai_response['tokens_in'],
                    'tokens_out': ai_response['tokens_out']
                }
            
            return response_data
            
        except Exception as e:
            logger.error(f"Response generation failed: {e}")
            return {
                'error': 'Failed to generate response',
                'details': str(e)
            }
    
    def _extract_timestamps_from_context(self, context: Dict[str, Any]) -> List[float]:
        """Extract timestamps from context for quick temporal responses"""
        timestamps = []
        
        # Get timestamps from transcript spans
        for span in context.get('transcript_spans', [])[:3]:
            timestamps.append(span['start_time'])
        
        # Get timestamps from keyframes
        for kf in context.get('keyframe_captions', [])[:3]:
            timestamps.append(kf['timestamp'])
        
        # Get timestamps from scenes
        for scene in context.get('scene_summaries', [])[:3]:
            timestamps.append(scene['start_time'])
        
        # Remove duplicates and sort
        timestamps = sorted(list(set(timestamps)))
        
        return timestamps
    
    def get_chat_history(self, session_id: str) -> List[Dict[str, Any]]:
        """Get chat history for a session"""
        try:
            from .models import ChatMessage, ChatSession
            
            session = ChatSession.objects.get(id=session_id)
            messages = session.messages.order_by('created_at')
            
            history = []
            for message in messages:
                history.append({
                    'id': str(message.id),
                    'type': message.type,
                    'content': message.content,
                    'created_at': message.created_at.isoformat(),
                    'metadata': message.metadata,
                    'response_time_ms': message.response_time_ms,
                    'confidence_score': message.confidence_score
                })
            
            return history
            
        except Exception as e:
            logger.error(f"Chat history retrieval failed: {e}")
            return []
    
    def save_chat_message(self, session_id: str, message_type: str, content: str, 
                         metadata: Dict[str, Any] = None, response_time_ms: int = None,
                         confidence_score: float = None) -> str:
        """Save a chat message to the database"""
        try:
            from .models import ChatMessage, ChatSession
            
            session = ChatSession.objects.get(id=session_id)
            
            message = ChatMessage.objects.create(
                session=session,
                type=message_type,
                content=content,
                metadata=metadata,
                response_time_ms=response_time_ms,
                confidence_score=confidence_score
            )
            
            return str(message.id)
            
        except Exception as e:
            logger.error(f"Message save failed: {e}")
            return None