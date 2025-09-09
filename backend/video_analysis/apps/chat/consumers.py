import json
import logging
from channels.generic.websocket import AsyncWebsocketConsumer
from channels.db import database_sync_to_async
from django.core.cache import cache
from .services import ChatService
from .models import ChatSession
from apps.videos.models import Video

logger = logging.getLogger('video_analysis')

class ChatConsumer(AsyncWebsocketConsumer):
    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self.video_id = None
        self.session_id = None
        self.chat_service = ChatService()
    
    async def connect(self):
        """Handle WebSocket connection"""
        self.video_id = self.scope['url_route']['kwargs']['video_id']
        
        # Validate video exists and is ready for chat
        try:
            video = await database_sync_to_async(Video.objects.get)(id=self.video_id)
            if not video.chat_ready:
                await self.close(code=4000)  # Video not ready
                return
        except Video.DoesNotExist:
            await self.close(code=4004)  # Video not found
            return
        
        # Create or get chat session
        self.session_id = await self.get_or_create_session()
        
        # Join video chat group
        self.group_name = f'chat_{self.video_id}'
        await self.channel_layer.group_add(self.group_name, self.channel_name)
        
        await self.accept()
        
        # Send welcome message
        await self.send(text_data=json.dumps({
            'type': 'connection',
            'message': 'Connected to video chat',
            'video_id': self.video_id,
            'session_id': self.session_id
        }))
        
        logger.info(f"WebSocket connected for video {self.video_id}")
    
    async def disconnect(self, close_code):
        """Handle WebSocket disconnection"""
        if hasattr(self, 'group_name'):
            await self.channel_layer.group_discard(self.group_name, self.channel_name)
        
        logger.info(f"WebSocket disconnected for video {self.video_id} with code {close_code}")
    
    async def receive(self, text_data):
        """Handle incoming messages from WebSocket"""
        try:
            data = json.loads(text_data)
            message_type = data.get('type', 'message')
            
            if message_type == 'message':
                await self.handle_chat_message(data)
            elif message_type == 'ping':
                await self.send(text_data=json.dumps({'type': 'pong'}))
            else:
                await self.send(text_data=json.dumps({
                    'type': 'error',
                    'message': f'Unknown message type: {message_type}'
                }))
                
        except json.JSONDecodeError:
            await self.send(text_data=json.dumps({
                'type': 'error',
                'message': 'Invalid JSON format'
            }))
        except Exception as e:
            logger.error(f"WebSocket receive error: {e}")
            await self.send(text_data=json.dumps({
                'type': 'error',
                'message': 'Internal error processing message'
            }))
    
    async def handle_chat_message(self, data):
        """Handle chat message and generate AI response"""
        message = data.get('message', '').strip()
        if not message:
            await self.send(text_data=json.dumps({
                'type': 'error',
                'message': 'Empty message not allowed'
            }))
            return
        
        # Rate limiting check
        rate_limit_key = f"chat_rate_limit:{self.video_id}:{self.channel_name}"
        if cache.get(rate_limit_key, 0) >= 10:  # 10 messages per minute
            await self.send(text_data=json.dumps({
                'type': 'error',
                'message': 'Rate limit exceeded. Please wait before sending another message.'
            }))
            return
        
        # Increment rate limit counter
        current_count = cache.get(rate_limit_key, 0)
        cache.set(rate_limit_key, current_count + 1, timeout=60)
        
        # Save user message
        user_message_id = await database_sync_to_async(self.chat_service.save_chat_message)(
            self.session_id, 'user', message
        )
        
        # Send user message confirmation
        await self.send(text_data=json.dumps({
            'type': 'user_message',
            'message_id': user_message_id,
            'message': message,
            'timestamp': self.get_current_timestamp()
        }))
        
        # Send typing indicator
        await self.send(text_data=json.dumps({
            'type': 'typing',
            'typing': True
        }))
        
        try:
            # Process query and get response
            response_data = await database_sync_to_async(self.chat_service.process_query)(
                self.video_id, message
            )
            
            # Handle errors
            if 'error' in response_data:
                await self.send(text_data=json.dumps({
                    'type': 'error',
                    'message': response_data['error']
                }))
                return
            
            # For temporal queries with quick response, send immediately
            if response_data.get('response_type') == 'quick_temporal':
                await self.send_complete_response(response_data, message)
                
                # Also stream a detailed explanation
                await self.stream_ai_explanation(message, response_data)
            else:
                # Stream the full response
                await self.stream_response(response_data, message)
                
        except Exception as e:
            logger.error(f"Chat processing error: {e}")
            await self.send(text_data=json.dumps({
                'type': 'error',
                'message': 'Failed to process your question. Please try again.'
            }))
        finally:
            # Stop typing indicator
            await self.send(text_data=json.dumps({
                'type': 'typing',
                'typing': False
            }))
    
    async def send_complete_response(self, response_data, user_message):
        """Send complete response immediately"""
        # Save assistant response
        assistant_message_id = await database_sync_to_async(self.chat_service.save_chat_message)(
            self.session_id, 
            'assistant', 
            response_data['answer'],
            metadata={
                'timestamps': response_data.get('timestamps', []),
                'confidence': response_data.get('confidence', 0.5),
                'sources': response_data.get('sources', []),
                'query_type': response_data.get('query_type', 'general')
            },
            response_time_ms=response_data.get('latency_ms'),
            confidence_score=response_data.get('confidence')
        )
        
        # Send complete response
        await self.send(text_data=json.dumps({
            'type': 'assistant_message',
            'message_id': assistant_message_id,
            'message': response_data['answer'],
            'timestamps': response_data.get('timestamps', []),
            'confidence': response_data.get('confidence', 0.5),
            'sources': response_data.get('sources', []),
            'query_type': response_data.get('query_type', 'general'),
            'response_time_ms': response_data.get('latency_ms'),
            'timestamp': self.get_current_timestamp(),
            'complete': True
        }))
    
    async def stream_response(self, response_data, user_message):
        """Stream response tokens progressively"""
        answer = response_data['answer']
        
        # Start streaming response
        assistant_message_id = await database_sync_to_async(self.chat_service.save_chat_message)(
            self.session_id, 
            'assistant', 
            answer,
            metadata={
                'timestamps': response_data.get('timestamps', []),
                'confidence': response_data.get('confidence', 0.5),
                'sources': response_data.get('sources', []),
                'query_type': response_data.get('query_type', 'general')
            },
            response_time_ms=response_data.get('latency_ms'),
            confidence_score=response_data.get('confidence')
        )
        
        # Send response start
        await self.send(text_data=json.dumps({
            'type': 'assistant_message_start',
            'message_id': assistant_message_id,
            'query_type': response_data.get('query_type', 'general'),
            'timestamp': self.get_current_timestamp()
        }))
        
        # Stream tokens (simulate streaming by splitting into chunks)
        import asyncio
        words = answer.split()
        current_text = ""
        
        for i, word in enumerate(words):
            current_text += word + " "
            
            await self.send(text_data=json.dumps({
                'type': 'assistant_message_chunk',
                'message_id': assistant_message_id,
                'chunk': word + " ",
                'current_text': current_text.strip(),
                'progress': (i + 1) / len(words)
            }))
            
            # Small delay to simulate streaming
            await asyncio.sleep(0.1)
        
        # Send completion with metadata
        await self.send(text_data=json.dumps({
            'type': 'assistant_message_complete',
            'message_id': assistant_message_id,
            'complete_message': answer,
            'timestamps': response_data.get('timestamps', []),
            'confidence': response_data.get('confidence', 0.5),
            'sources': response_data.get('sources', []),
            'response_time_ms': response_data.get('latency_ms'),
            'timestamp': self.get_current_timestamp()
        }))
    
    async def stream_ai_explanation(self, user_message, quick_response):
        """Stream additional AI explanation for temporal queries"""
        try:
            # Generate a longer explanation
            explanation_prompt = f"Provide a brief explanation about why these timestamps are relevant to the question: '{user_message}'"
            
            await self.send(text_data=json.dumps({
                'type': 'assistant_message_start',
                'message_id': 'explanation',
                'query_type': 'explanation',
                'timestamp': self.get_current_timestamp()
            }))
            
            # Simulate streaming explanation
            import asyncio
            explanation = "These timestamps contain the most relevant content based on the video's transcript and visual analysis."
            
            words = explanation.split()
            current_text = ""
            
            for i, word in enumerate(words):
                current_text += word + " "
                
                await self.send(text_data=json.dumps({
                    'type': 'assistant_message_chunk',
                    'message_id': 'explanation',
                    'chunk': word + " ",
                    'current_text': current_text.strip(),
                    'progress': (i + 1) / len(words)
                }))
                
                await asyncio.sleep(0.1)
            
            await self.send(text_data=json.dumps({
                'type': 'assistant_message_complete',
                'message_id': 'explanation',
                'complete_message': explanation,
                'timestamp': self.get_current_timestamp()
            }))
            
        except Exception as e:
            logger.error(f"AI explanation streaming failed: {e}")
    
    @database_sync_to_async
    def get_or_create_session(self):
        """Get or create chat session for this video"""
        try:
            video = Video.objects.get(id=self.video_id)
            session, created = ChatSession.objects.get_or_create(
                video=video,
                defaults={'video': video}
            )
            return str(session.id)
        except Exception as e:
            logger.error(f"Session creation failed: {e}")
            return None
    
    def get_current_timestamp(self):
        """Get current timestamp in ISO format"""
        from django.utils import timezone
        return timezone.now().isoformat()