import openai
import anthropic
from django.conf import settings
import logging
import time
from typing import List, Dict, Any
import base64
from PIL import Image
import io

logger = logging.getLogger('video_analysis')

class AIService:
    def __init__(self):
        self.openai_client = openai.OpenAI(api_key=settings.OPENAI_API_KEY)
        self.anthropic_client = anthropic.Anthropic(api_key=settings.ANTHROPIC_API_KEY)
        self.embedding_model = settings.EMBEDDING_MODEL
        
    def transcribe_audio(self, audio_path: str) -> Dict[str, Any]:
        """Transcribe audio using OpenAI Whisper with word-level timestamps"""
        try:
            start_time = time.time()
            
            with open(audio_path, 'rb') as audio_file:
                response = self.openai_client.audio.transcriptions.create(
                    model="whisper-1",
                    file=audio_file,
                    response_format="verbose_json",
                    timestamp_granularities=["word", "segment"]
                )
            
            latency_ms = int((time.time() - start_time) * 1000)
            
            # Process response to extract segments and words
            transcript_data = {
                'text': response.text,
                'segments': [],
                'words': response.words if hasattr(response, 'words') else [],
                'duration': getattr(response, 'duration', 0),
                'language': getattr(response, 'language', 'en')
            }
            
            # Process segments if available
            if hasattr(response, 'segments'):
                for segment in response.segments:
                    transcript_data['segments'].append({
                        'start': segment['start'],
                        'end': segment['end'],
                        'text': segment['text'],
                        'confidence': segment.get('confidence', 1.0)
                    })
            
            logger.info(f"Transcription completed in {latency_ms}ms")
            return {
                'transcript': transcript_data,
                'latency_ms': latency_ms,
                'provider': 'openai'
            }
            
        except Exception as e:
            logger.error(f"Transcription failed: {e}")
            raise
    
    def create_embedding(self, text: str) -> List[float]:
        """Create text embedding using OpenAI"""
        try:
            start_time = time.time()
            
            response = self.openai_client.embeddings.create(
                model=self.embedding_model,
                input=text
            )
            
            latency_ms = int((time.time() - start_time) * 1000)
            embedding = response.data[0].embedding
            
            logger.info(f"Embedding created in {latency_ms}ms for text length {len(text)}")
            return embedding
            
        except Exception as e:
            logger.error(f"Embedding creation failed: {e}")
            raise
    
    def create_embeddings_batch(self, texts: List[str]) -> List[List[float]]:
        """Create multiple embeddings in batch"""
        try:
            start_time = time.time()
            
            response = self.openai_client.embeddings.create(
                model=self.embedding_model,
                input=texts
            )
            
            latency_ms = int((time.time() - start_time) * 1000)
            embeddings = [item.embedding for item in response.data]
            
            logger.info(f"Batch embedding created in {latency_ms}ms for {len(texts)} texts")
            return embeddings
            
        except Exception as e:
            logger.error(f"Batch embedding creation failed: {e}")
            raise
    
    def caption_image(self, image_path: str, context: str = None) -> Dict[str, Any]:
        """Generate image caption using Claude"""
        try:
            start_time = time.time()
            
            # Read and encode image
            with open(image_path, 'rb') as image_file:
                image_data = image_file.read()
            
            # Determine image type
            image_type = "image/jpeg"
            if image_path.lower().endswith('.png'):
                image_type = "image/png"
            elif image_path.lower().endswith('.webp'):
                image_type = "image/webp"
            
            base64_image = base64.b64encode(image_data).decode('utf-8')
            
            prompt = "Describe this video frame in detail. Focus on objects, people, actions, text visible, and the overall scene context. Be concise but comprehensive."
            
            if context:
                prompt = f"This frame is from a video about: {context}. {prompt}"
            
            message = self.anthropic_client.messages.create(
                model="claude-3-haiku-20240307",
                max_tokens=200,
                messages=[
                    {
                        "role": "user",
                        "content": [
                            {
                                "type": "image",
                                "source": {
                                    "type": "base64",
                                    "media_type": image_type,
                                    "data": base64_image
                                }
                            },
                            {
                                "type": "text",
                                "text": prompt
                            }
                        ]
                    }
                ]
            )
            
            latency_ms = int((time.time() - start_time) * 1000)
            caption = message.content[0].text
            
            logger.info(f"Image caption generated in {latency_ms}ms")
            return {
                'caption': caption,
                'latency_ms': latency_ms,
                'tokens_in': message.usage.input_tokens,
                'tokens_out': message.usage.output_tokens,
                'provider': 'anthropic'
            }
            
        except Exception as e:
            logger.error(f"Image captioning failed: {e}")
            raise
    
    def generate_scene_summary(self, transcript_text: str, keyframes_context: str = None) -> Dict[str, Any]:
        """Generate scene summary using Claude"""
        try:
            start_time = time.time()
            
            prompt = f"""Summarize this video scene based on the transcript and visual context.
            
Transcript: {transcript_text}"""
            
            if keyframes_context:
                prompt += f"\n\nVisual context from keyframes: {keyframes_context}"
            
            prompt += "\n\nProvide a concise 2-3 sentence summary focusing on key events, topics, or actions."
            
            message = self.anthropic_client.messages.create(
                model="claude-3-haiku-20240307",
                max_tokens=150,
                messages=[
                    {
                        "role": "user",
                        "content": prompt
                    }
                ]
            )
            
            latency_ms = int((time.time() - start_time) * 1000)
            summary = message.content[0].text
            
            logger.info(f"Scene summary generated in {latency_ms}ms")
            return {
                'summary': summary,
                'latency_ms': latency_ms,
                'tokens_in': message.usage.input_tokens,
                'tokens_out': message.usage.output_tokens,
                'provider': 'anthropic'
            }
            
        except Exception as e:
            logger.error(f"Scene summary generation failed: {e}")
            raise
    
    def classify_query(self, query: str) -> str:
        """Classify user query type"""
        query_lower = query.lower()
        
        # Time-based queries
        time_keywords = ['when', 'what time', 'at what point', 'timestamp', 'minute', 'second', 'start', 'end', 'beginning']
        if any(keyword in query_lower for keyword in time_keywords):
            return 'temporal'
        
        # Visual queries
        visual_keywords = ['show', 'see', 'visual', 'image', 'picture', 'look', 'appear', 'visible', 'color', 'shape']
        if any(keyword in query_lower for keyword in visual_keywords):
            return 'visual'
        
        # Default to general content query
        return 'general'
    
    def generate_chat_response(self, query: str, context: Dict[str, Any], video_metadata: Dict[str, Any]) -> Dict[str, Any]:
        """Generate chat response using Claude Sonnet"""
        try:
            start_time = time.time()
            
            # Build context prompt
            prompt = f"""You are a video analysis assistant. Answer the user's question based on the provided video content.

Video Information:
- Duration: {video_metadata.get('duration', 0):.1f} seconds
- Title: {video_metadata.get('filename', 'Unknown')}

Available Content:"""
            
            # Add transcript context
            if context.get('transcript_spans'):
                prompt += "\n\nRelevant transcript segments:"
                for i, span in enumerate(context['transcript_spans'][:3]):
                    prompt += f"\n[{span['start_time']:.1f}s-{span['end_time']:.1f}s]: {span['text']}"
            
            # Add visual context
            if context.get('keyframe_captions'):
                prompt += "\n\nRelevant visual information:"
                for i, caption in enumerate(context['keyframe_captions'][:3]):
                    prompt += f"\n[{caption['timestamp']:.1f}s]: {caption['caption']}"
            
            # Add scene context
            if context.get('scene_summaries'):
                prompt += "\n\nRelevant scene summaries:"
                for summary in context['scene_summaries'][:2]:
                    prompt += f"\n[{summary['start_time']:.1f}s-{summary['end_time']:.1f}s]: {summary['summary']}"
            
            prompt += f"\n\nUser Question: {query}"
            
            prompt += """\n\nProvide your response in the following JSON format:
{
    "answer": "Your detailed answer here",
    "timestamps": [{"start": 12.5, "end": 15.3, "reason": "Why this timestamp is relevant"}],
    "confidence": 0.85,
    "sources": ["transcript", "visual", "scene"]
}

Be specific about timestamps when answering temporal questions. Include confidence score (0-1)."""
            
            message = self.anthropic_client.messages.create(
                model="claude-3-sonnet-20240229",
                max_tokens=500,
                messages=[
                    {
                        "role": "user",
                        "content": prompt
                    }
                ]
            )
            
            latency_ms = int((time.time() - start_time) * 1000)
            response_text = message.content[0].text
            
            logger.info(f"Chat response generated in {latency_ms}ms")
            return {
                'response': response_text,
                'latency_ms': latency_ms,
                'tokens_in': message.usage.input_tokens,
                'tokens_out': message.usage.output_tokens,
                'provider': 'anthropic'
            }
            
        except Exception as e:
            logger.error(f"Chat response generation failed: {e}")
            raise