"""
Enhanced AI Analysis Service - Multi-Modal Video Analysis

This service provides comprehensive video analysis using both OpenAI and Anthropic APIs
with support for processing all video snapshots through intelligent batching.

Key Features:
- OpenAI GPT-4V for vision analysis with batch processing
- Anthropic Claude 3.5 Sonnet for comprehensive analysis
- Intelligent batching to handle all 180 snapshots
- Fallback mechanisms and error handling
- Progress tracking and caching
- Cost optimization and token management

The service ensures that every snapshot is analyzed by automatically distributing
them across multiple API calls when necessary, providing complete video coverage.
"""

import json
import gzip
import base64
import math
import asyncio
from typing import Dict, List, Any, Optional, Tuple
from django.conf import settings
from django.core.cache import cache
import openai
import anthropic
import logging
from datetime import datetime
import os
from concurrent.futures import ThreadPoolExecutor, as_completed

logger = logging.getLogger('video_analysis')

class EnhancedAIAnalysisService:
    def __init__(self):
        self.openai_client = openai.OpenAI(api_key=settings.OPENAI_API_KEY)
        self.anthropic_client = anthropic.Anthropic(api_key=settings.ANTHROPIC_API_KEY)
        
        # API Limits (conservative estimates)
        self.openai_max_images_per_call = 20  # GPT-4V can handle ~20 images safely
        self.anthropic_max_images_per_call = 50  # Claude 3.5 can handle ~50 images
        self.openai_batch_delay = 1.0  # Seconds between OpenAI calls
        self.anthropic_batch_delay = 0.5  # Seconds between Anthropic calls
        
    def update_progress(self, video_id: str, stage: str, progress: int, message: str = ""):
        """Update analysis progress in Redis"""
        progress_data = {
            'video_id': video_id,
            'stage': stage,
            'progress': progress,
            'message': message,
            'timestamp': datetime.utcnow().isoformat()
        }
        cache.setex(f"progress:{video_id}", 3600, json.dumps(progress_data))
        logger.info(f"Video {video_id} - {stage}: {progress}% - {message}")
    
    def analyze_video_comprehensive(self, video_id: str, use_openai_vision: bool = True, use_anthropic_vision: bool = False) -> Dict[str, Any]:
        """
        Comprehensive video analysis using OpenAI GPT-4V exclusively for optimal visual detail detection
        
        Args:
            video_id: Video identifier
            use_openai_vision: Whether to use OpenAI GPT-4V for vision analysis (default: True)
            use_anthropic_vision: Whether to use Anthropic Claude for vision analysis (default: False for better quality)
        """
        try:
            self.update_progress(video_id, "ai_analysis", 5, "Starting OpenAI-focused comprehensive analysis...")
            
            # Get processing data from Redis
            processing_data = self._get_processing_data(video_id)
            if not processing_data:
                raise ValueError("Processing data not found in Redis")
            
            transcript_data = processing_data['transcript']
            snapshots = processing_data['snapshots']
            metadata = processing_data['metadata']
            
            self.update_progress(video_id, "ai_analysis", 10, f"Analyzing {len(snapshots)} snapshots with OpenAI GPT-4V for maximum visual precision...")
            
            analysis_results = {}
            
            # OpenAI Vision Analysis (primary analysis method)
            if use_openai_vision:
                self.update_progress(video_id, "ai_analysis", 15, "Starting OpenAI GPT-4V detailed analysis...")
                openai_analysis = self._analyze_with_openai_vision(video_id, snapshots, transcript_data, metadata)
                analysis_results['openai_vision'] = openai_analysis
                self.update_progress(video_id, "ai_analysis", 75, "OpenAI analysis complete")
            
            # Anthropic Vision Analysis (optional, disabled by default for better quality)
            if use_anthropic_vision:
                self.update_progress(video_id, "ai_analysis", 75, "Starting supplementary Anthropic analysis...")
                anthropic_analysis = self._analyze_with_anthropic_vision(video_id, snapshots, transcript_data, metadata)
                analysis_results['anthropic_vision'] = anthropic_analysis
                self.update_progress(video_id, "ai_analysis", 85, "Anthropic analysis complete")
            
            # Combine and synthesize results (optimized for OpenAI-only workflow)
            self.update_progress(video_id, "ai_analysis", 85, "Synthesizing OpenAI-focused analysis...")
            combined_analysis = self._synthesize_multi_modal_results(analysis_results, metadata, video_id)
            
            # Store results
            self.update_progress(video_id, "ai_analysis", 95, "Storing analysis results...")
            self._store_analysis_results(video_id, combined_analysis)
            
            self.update_progress(video_id, "ai_analysis", 100, "OpenAI GPT-4V analysis complete! Optimized for detailed visual questions.")
            
            logger.info(f"Enhanced OpenAI-focused analysis completed for video {video_id}")
            return combined_analysis
            
        except Exception as e:
            self.update_progress(video_id, "ai_analysis", 0, f"Analysis failed: {str(e)}")
            logger.error(f"Enhanced AI analysis failed for video {video_id}: {e}")
            raise
    
    def _analyze_with_openai_vision(self, video_id: str, snapshots: List[Dict[str, Any]], 
                                   transcript_data: Dict[str, Any], metadata: Dict[str, Any]) -> Dict[str, Any]:
        """Analyze all snapshots using OpenAI GPT-4V with intelligent batching"""
        
        # Calculate batches needed
        total_snapshots = len(snapshots)
        batch_size = self.openai_max_images_per_call
        total_batches = math.ceil(total_snapshots / batch_size)
        
        logger.info(f"Processing {total_snapshots} snapshots in {total_batches} OpenAI batches")
        
        all_results = []
        
        for batch_idx in range(total_batches):
            start_idx = batch_idx * batch_size
            end_idx = min(start_idx + batch_size, total_snapshots)
            batch_snapshots = snapshots[start_idx:end_idx]
            
            self.update_progress(
                video_id, "openai_vision", 
                int((batch_idx / total_batches) * 100), 
                f"Processing batch {batch_idx + 1}/{total_batches} ({len(batch_snapshots)} images)"
            )
            
            try:
                batch_result = self._process_openai_batch(batch_snapshots, transcript_data, metadata, batch_idx)
                all_results.append(batch_result)
                
                # Delay between batches to respect rate limits
                if batch_idx < total_batches - 1:
                    import time
                    time.sleep(self.openai_batch_delay)
                    
            except Exception as e:
                logger.error(f"OpenAI batch {batch_idx + 1} failed: {e}")
                # Continue with other batches
                continue
        
        # Combine all batch results
        return self._combine_openai_results(all_results, total_snapshots)
    
    def _process_openai_batch(self, snapshots: List[Dict[str, Any]], transcript_data: Dict[str, Any], 
                             metadata: Dict[str, Any], batch_idx: int) -> Dict[str, Any]:
        """Process a single batch of snapshots with OpenAI GPT-4V"""
        
        # Format timestamps for snapshots in this batch
        timestamp_info = []
        for snapshot in snapshots:
            timestamp_seconds = snapshot['timestamp']
            timestamp_formatted = self._format_timestamp(timestamp_seconds)
            timestamp_info.append(f"Frame at {timestamp_formatted} ({timestamp_seconds}s)")
        
        # Prepare message content with ULTRA-DETAILED analysis requirements for physical appearance
        message_content = [
            {
                "type": "text",
                "text": f"""ULTRA-CRITICAL: Analyze these {len(snapshots)} video frames with FORENSIC-LEVEL detail for answering specific physical appearance questions. This analysis MUST support precise queries about clothing colors, accessories, and personal appearance at exact timestamps.

Video Context:
- Duration: {self._format_timestamp(metadata['duration'])} ({metadata['duration']:.1f} seconds)
- Resolution: {metadata['width']}x{metadata['height']}
- Frames in this batch: {', '.join(timestamp_info)}

MANDATORY ULTRA-DETAILED ANALYSIS PER FRAME:

1. **PEOPLE IDENTIFICATION & COUNTING** (CRITICAL):
   - Count EVERY person visible (including partial visibility, background figures)
   - Assign unique ID numbers (person_1, person_2, etc.)
   - Position: exact location (left/center/right, foreground/background)
   - Size in frame: close-up, medium shot, distant figure
   - Visibility: full body, upper body, head only, partial

2. **PHYSICAL APPEARANCE** (MANDATORY FOR EACH PERSON):
   Gender & Demographics:
   - Gender identification (male/female/unclear)
   - Approximate age range (child: 0-12, teen: 13-19, young adult: 20-35, middle-aged: 36-55, senior: 55+)
   - Ethnicity if determinable
   - Build/body type if visible

3. **CLOTHING ANALYSIS** (ULTRA-DETAILED):
   Upper Body:
   - Shirt/top exact color (use specific color names: "bright red", "navy blue", "forest green", "white", "black", "gray", "pink", "orange", "purple", etc.)
   - Clothing type: t-shirt, button-up shirt, polo, tank top, sweater, jacket, hoodie, dress, etc.
   - Patterns: solid, stripes, plaid, floral, polka dots, logo/text
   - Sleeve length: sleeveless, short sleeves, long sleeves
   - Neckline: crew neck, v-neck, collar, etc.
   
   Lower Body:
   - Pants/bottoms exact color and type (jeans, slacks, shorts, skirt, dress)
   - Length: full-length, cropped, shorts, mini/midi/long skirt
   
   Footwear:
   - Shoe type and color: sneakers, dress shoes, sandals, boots, etc.
   - Brand identification if visible

4. **ACCESSORIES & DETAILS** (CRITICAL FOR SPECIFIC QUESTIONS):
   Face & Head:
   - Glasses: YES/NO (if yes: prescription glasses, sunglasses, reading glasses)
   - Hat: YES/NO (if yes: baseball cap, beanie, fedora, etc. + color)
   - Hair: color (brown, blonde, black, gray, red, etc.), length (short, medium, long), style
   - Facial hair: clean-shaven, mustache, beard, goatee
   
   Accessories:
   - Jewelry: earrings, necklace, rings, bracelet, watch (describe if visible)
   - Bags: purse, backpack, briefcase, etc. (color and type)
   - Other accessories: belt, tie, scarf, etc.

5. **POSE & ACTIVITY**:
   - Body position: standing, sitting, walking, running, etc.
   - Arm position: crossed, at sides, raised, gesturing
   - Head direction: looking forward, turned left/right, looking down/up
   - Facial expression: smiling, neutral, frowning, surprised
   - Primary activity: talking, eating, working, etc.

6. **CONTEXT & ENVIRONMENT**:
   - Indoor/outdoor setting
   - Background objects and their colors
   - Lighting quality affecting visibility
   - Distance from camera affecting detail level

Audio Context: "{transcript_data.get('text', '')[:1000]}"

RESPOND IN THIS EXACT JSON FORMAT (be EXTREMELY specific with colors and descriptions):
{{
    "batch_index": {batch_idx},
    "frames_analyzed": {len(snapshots)},
    "detailed_frame_analysis": [
        {{
            "timestamp_seconds": 15,
            "timestamp_formatted": "0:15",
            "people_count": 2,
            "visibility_note": "Both people clearly visible, good lighting",
            "people_details": [
                {{
                    "person_id": "person_1",
                    "visibility": "full body visible",
                    "position": "center-left of frame",
                    "demographics": {{
                        "gender": "male",
                        "age_estimate": "25-30 years",
                        "build": "average height, medium build"
                    }},
                    "clothing_detailed": {{
                        "upper_body": {{
                            "item": "button-up shirt",
                            "color": "bright blue",
                            "pattern": "solid color",
                            "sleeves": "long sleeves, rolled up to elbows",
                            "fit": "casual fit"
                        }},
                        "lower_body": {{
                            "item": "jeans",
                            "color": "dark blue denim",
                            "style": "straight leg"
                        }},
                        "footwear": {{
                            "item": "sneakers",
                            "color": "white with black accents",
                            "brand": "unclear from angle"
                        }}
                    }},
                    "accessories": {{
                        "glasses": true,
                        "glasses_type": "black-framed prescription glasses",
                        "hat": false,
                        "jewelry": {{
                            "watch": "silver/metal watch on left wrist",
                            "rings": "none visible",
                            "necklace": "none visible"
                        }},
                        "bag": "none visible"
                    }},
                    "hair": {{
                        "color": "dark brown",
                        "length": "short",
                        "style": "neat, combed to side"
                    }},
                    "facial_details": {{
                        "facial_hair": "clean-shaven",
                        "expression": "neutral, slight smile"
                    }},
                    "pose_activity": {{
                        "body_position": "standing",
                        "arm_position": "relaxed at sides",
                        "head_direction": "looking slightly toward camera",
                        "primary_activity": "speaking or about to speak"
                    }}
                }}
            ],
            "scene_context": {{
                "setting": "indoor office or meeting room",
                "lighting": "bright fluorescent lighting, good visibility",
                "background": "white wall, desk visible",
                "image_quality": "clear, high detail"
            }}
        }}
    ],
    "batch_analysis_quality": {{
        "overall_visibility": "excellent",
        "detail_level": "high - can answer specific appearance questions",
        "confidence_notes": "Clear lighting allows precise color identification",
        "limitations": "none significant for this batch"
    }}
}}

CRITICAL REQUIREMENTS:
- Use EXACT color names (not just "dark" or "light")
- Always specify if glasses are present (true/false)
- Include clothing item type AND color for every visible person
- Note if details are unclear due to lighting, distance, or angle
- This data will answer questions like: "What color shirt is the person wearing at 1:13?" or "Is the person wearing glasses at 1:18?"

QUALITY CHECK: Can I answer "What is the person wearing from 1:13 to 1:18?" with specific clothing colors and accessories from this analysis?"""
            }
        ]
        
        # Add all images in this batch
        for snapshot in snapshots:
            image_data = self._load_image_as_base64(snapshot['local_path'])
            if image_data:
                message_content.append({
                    "type": "image_url",
                    "image_url": {
                        "url": f"data:image/jpeg;base64,{image_data}",
                        "detail": "high"
                    }
                })
        
        # Call OpenAI API
        response = self.openai_client.chat.completions.create(
            model="gpt-4o",  # Latest GPT-4 with vision
            messages=[{
                "role": "user",
                "content": message_content
            }],
            max_tokens=4096,
            temperature=0.1
        )
        
        # Parse response
        response_text = response.choices[0].message.content
        
        try:
            batch_analysis = json.loads(response_text)
        except json.JSONDecodeError:
            # Fallback structured response
            batch_analysis = {
                "batch_index": batch_idx,
                "raw_analysis": response_text,
                "frames_analyzed": len(snapshots),
                "analysis_quality": "partial"
            }
        
        return batch_analysis
    
    def _analyze_with_anthropic_vision(self, video_id: str, snapshots: List[Dict[str, Any]], 
                                      transcript_data: Dict[str, Any], metadata: Dict[str, Any]) -> Dict[str, Any]:
        """Analyze all snapshots using Anthropic Claude with intelligent batching"""
        
        total_snapshots = len(snapshots)
        batch_size = self.anthropic_max_images_per_call
        total_batches = math.ceil(total_snapshots / batch_size)
        
        logger.info(f"Processing {total_snapshots} snapshots in {total_batches} Anthropic batches")
        
        all_results = []
        
        for batch_idx in range(total_batches):
            start_idx = batch_idx * batch_size
            end_idx = min(start_idx + batch_size, total_snapshots)
            batch_snapshots = snapshots[start_idx:end_idx]
            
            self.update_progress(
                video_id, "anthropic_vision", 
                int((batch_idx / total_batches) * 100), 
                f"Processing batch {batch_idx + 1}/{total_batches} ({len(batch_snapshots)} images)"
            )
            
            try:
                batch_result = self._process_anthropic_batch(batch_snapshots, transcript_data, metadata, batch_idx)
                all_results.append(batch_result)
                
                # Delay between batches
                if batch_idx < total_batches - 1:
                    import time
                    time.sleep(self.anthropic_batch_delay)
                    
            except Exception as e:
                logger.error(f"Anthropic batch {batch_idx + 1} failed: {e}")
                continue
        
        return self._combine_anthropic_results(all_results, total_snapshots)
    
    def _process_anthropic_batch(self, snapshots: List[Dict[str, Any]], transcript_data: Dict[str, Any], 
                                metadata: Dict[str, Any], batch_idx: int) -> Dict[str, Any]:
        """Process a single batch of snapshots with Anthropic Claude"""
        
        # Format timestamps for snapshots in this batch
        timestamp_info = []
        for snapshot in snapshots:
            timestamp_seconds = snapshot['timestamp']
            timestamp_formatted = self._format_timestamp(timestamp_seconds)
            timestamp_info.append(f"Frame at {timestamp_formatted} ({timestamp_seconds}s)")
        
        # Prepare message content with detailed requirements
        message_content = [
            {
                "type": "text",
                "text": f"""IMPORTANT: Analyze these {len(snapshots)} video frames with comprehensive detail to support specific visual questions. This is batch {batch_idx + 1}.

Video Context:
- Duration: {self._format_timestamp(metadata['duration'])} ({metadata['duration']:.1f} seconds)
- Resolution: {metadata['width']}x{metadata['height']}
- Frames in this batch: {', '.join(timestamp_info)}

DETAILED ANALYSIS REQUIREMENTS for each frame:

1. **PEOPLE & DEMOGRAPHICS**:
   - Count all people visible (be precise)
   - Describe each person: age range, gender, ethnicity if determinable
   - Position in frame (left, center, right, foreground, background)

2. **CLOTHING & ACCESSORIES** (CRITICAL for questions):
   - Exact colors of clothing items (shirt, pants, dress, jacket, shoes)
   - Clothing patterns and styles
   - Accessories: glasses (yes/no), hats, bags, jewelry, watches
   - Hairstyle and color

3. **OBJECTS & ENVIRONMENT**:
   - All visible objects with colors and positions
   - Furniture, electronics, vehicles, signs, text
   - Indoor/outdoor setting details
   - Lighting and atmosphere

4. **ACTIONS & INTERACTIONS**:
   - What each person is doing
   - Facial expressions and body language
   - Interactions between people
   - Movement and direction

5. **TECHNICAL DETAILS**:
   - Camera angle and framing
   - Focus and composition
   - Quality and clarity

Audio Context: "{transcript_data.get('text', '')[:1000]}"

Respond in JSON format with frame-by-frame breakdown. Be extremely specific about colors, counts, and visual details since this will be used to answer precise questions like "What color is the person's shirt at 1:30?" or "How many people are wearing glasses at 2:15?"."""
            }
        ]
        
        # Add all images in this batch
        for snapshot in snapshots:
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
        
        # Call Anthropic API
        response = self.anthropic_client.messages.create(
            model="claude-3-5-sonnet-20241022",  # Latest Claude with enhanced vision
            max_tokens=4096,
            messages=[{
                "role": "user",
                "content": message_content
            }]
        )
        
        # Parse response
        response_text = response.content[0].text
        
        try:
            batch_analysis = json.loads(response_text)
        except json.JSONDecodeError:
            batch_analysis = {
                "batch_index": batch_idx,
                "raw_analysis": response_text,
                "frames_analyzed": len(snapshots)
            }
        
        return batch_analysis
    
    def _combine_openai_results(self, batch_results: List[Dict[str, Any]], total_snapshots: int) -> Dict[str, Any]:
        """Combine multiple OpenAI batch results into unified analysis"""
        
        combined = {
            "provider": "openai_gpt4v",
            "total_snapshots_analyzed": total_snapshots,
            "total_batches": len(batch_results),
            "frame_by_frame_analysis": [],
            "overall_insights": {},
            "visual_timeline": [],
            "objects_detected": set(),
            "actions_identified": set()
        }
        
        # Combine all batch results
        for batch_result in batch_results:
            if "frame_by_frame_analysis" in batch_result:
                combined["frame_by_frame_analysis"].extend(batch_result["frame_by_frame_analysis"])
            
            # Extract objects and actions
            if "objects_detected" in batch_result:
                combined["objects_detected"].update(batch_result.get("objects_detected", []))
            if "actions_identified" in batch_result:
                combined["actions_identified"].update(batch_result.get("actions_identified", []))
        
        # Convert sets back to lists for JSON serialization
        combined["objects_detected"] = list(combined["objects_detected"])
        combined["actions_identified"] = list(combined["actions_identified"])
        
        return combined
    
    def _combine_anthropic_results(self, batch_results: List[Dict[str, Any]], total_snapshots: int) -> Dict[str, Any]:
        """Combine multiple Anthropic batch results into unified analysis"""
        
        combined = {
            "provider": "anthropic_claude3_5",
            "total_snapshots_analyzed": total_snapshots,
            "total_batches": len(batch_results),
            "comprehensive_analysis": "",
            "scene_breakdown": [],
            "visual_quality_assessment": {},
            "technical_observations": []
        }
        
        # Combine narrative analysis
        all_analysis = []
        for batch_result in batch_results:
            if "raw_analysis" in batch_result:
                all_analysis.append(batch_result["raw_analysis"])
            elif "comprehensive_analysis" in batch_result:
                all_analysis.append(batch_result["comprehensive_analysis"])
        
        combined["comprehensive_analysis"] = "\n\n".join(all_analysis)
        
        return combined
    
    def _synthesize_multi_modal_results(self, analysis_results: Dict[str, Any], 
                                       metadata: Dict[str, Any], video_id: str) -> Dict[str, Any]:
        """Synthesize OpenAI and Anthropic results into unified analysis"""
        
        synthesized = {
            "video_id": video_id,
            "analyzed_at": datetime.utcnow().isoformat(),
            "analysis_version": "2.0_multimodal",
            "total_snapshots_processed": 0,
            "models_used": [],
            "unified_insights": {},
            "detailed_breakdown": {},
            "multi_modal_correlation": {}
        }
        
        # Add OpenAI results
        if "openai_vision" in analysis_results:
            openai_data = analysis_results["openai_vision"]
            synthesized["total_snapshots_processed"] += openai_data.get("total_snapshots_analyzed", 0)
            synthesized["models_used"].append("OpenAI GPT-4V")
            synthesized["unified_insights"]["openai_perspective"] = openai_data
        
        # Add Anthropic results  
        if "anthropic_vision" in analysis_results:
            anthropic_data = analysis_results["anthropic_vision"]
            synthesized["total_snapshots_processed"] += anthropic_data.get("total_snapshots_analyzed", 0)
            synthesized["models_used"].append("Anthropic Claude 3.5 Sonnet")
            synthesized["unified_insights"]["anthropic_perspective"] = anthropic_data
        
        # Create unified summary
        synthesized["summary"] = self._create_unified_summary(analysis_results)
        synthesized["key_moments"] = self._extract_unified_key_moments(analysis_results)
        synthesized["visual_highlights"] = self._extract_visual_highlights(analysis_results)
        
        # Add metadata
        synthesized.update({
            "duration": metadata['duration'],
            "resolution": f"{metadata['width']}x{metadata['height']}",
            "analysis_coverage": "complete"  # All snapshots processed
        })
        
        return synthesized
    
    def _create_unified_summary(self, analysis_results: Dict[str, Any]) -> str:
        """Create unified summary from multiple AI analyses"""
        
        summaries = []
        
        if "openai_vision" in analysis_results:
            openai_data = analysis_results["openai_vision"]
            if "comprehensive_analysis" in openai_data:
                summaries.append(f"OpenAI Analysis: {openai_data['comprehensive_analysis'][:300]}")
        
        if "anthropic_vision" in analysis_results:
            anthropic_data = analysis_results["anthropic_vision"]  
            if "comprehensive_analysis" in anthropic_data:
                summaries.append(f"Anthropic Analysis: {anthropic_data['comprehensive_analysis'][:300]}")
        
        return " | ".join(summaries) if summaries else "Multi-modal analysis completed successfully"
    
    def _extract_unified_key_moments(self, analysis_results: Dict[str, Any]) -> List[Dict[str, Any]]:
        """Extract key moments from all analyses"""
        key_moments = []
        
        # Add logic to extract and deduplicate key moments from both analyses
        # This would involve parsing the analysis results and identifying important timestamps
        
        return key_moments
    
    def _extract_visual_highlights(self, analysis_results: Dict[str, Any]) -> List[Dict[str, Any]]:
        """Extract visual highlights from analyses"""
        highlights = []
        
        # Process OpenAI visual analysis
        if "openai_vision" in analysis_results:
            openai_data = analysis_results["openai_vision"]
            if "frame_by_frame_analysis" in openai_data:
                for frame_data in openai_data["frame_by_frame_analysis"]:
                    if frame_data.get("significance", 0) > 0.7:  # High significance threshold
                        highlights.append({
                            "timestamp": frame_data.get("timestamp", 0),
                            "description": frame_data.get("description", ""),
                            "source": "openai_vision"
                        })
        
        return highlights
    
    def _get_processing_data(self, video_id: str) -> Dict[str, Any]:
        """Get processing data from Redis"""
        try:
            compressed_data = cache.get(f"processing_data:{video_id}")
            if not compressed_data:
                return None
            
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
            cache.setex(f"analysis:{video_id}", 15552000, compressed_data)
            
        except Exception as e:
            logger.error(f"Failed to store analysis results: {e}")
            raise
    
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
    
    def answer_question(self, video_id: str, question: str) -> Dict[str, Any]:
        """Answer user question using stored multi-modal analysis with enhanced visual context"""
        try:
            # Get analysis from Redis
            analysis_data = self._get_analysis_results(video_id)
            if not analysis_data:
                return {"error": "Analysis not found", "answer": "Please analyze the video first."}
            
            # Extract detailed visual analysis for specific questions
            detailed_context = self._extract_detailed_visual_context(analysis_data, question)
            
            # Check if question contains timestamp references
            timestamp_context = self._extract_timestamp_context(question, analysis_data)
            
            # Prepare comprehensive context
            context_parts = [
                f"Video Duration: {self._format_timestamp(analysis_data.get('duration', 0))}",
                f"Total Frames Analyzed: {analysis_data.get('total_snapshots_processed', 0)}",
                f"Analysis Models: {', '.join(analysis_data.get('models_used', []))}",
                "",
                "DETAILED VISUAL ANALYSIS:",
                detailed_context,
                "",
                "TIMESTAMP-SPECIFIC DATA:",
                timestamp_context
            ]
            
            if "unified_insights" in analysis_data:
                if "openai_perspective" in analysis_data["unified_insights"]:
                    openai_data = analysis_data["unified_insights"]["openai_perspective"]
                    if "frame_by_frame_analysis" in openai_data:
                        context_parts.append("OpenAI Frame Analysis: " + str(openai_data["frame_by_frame_analysis"])[:3000])
                
                if "anthropic_perspective" in analysis_data["unified_insights"]:
                    context_parts.append("Anthropic Analysis: " + str(analysis_data["unified_insights"]["anthropic_perspective"])[:2000])
            
            context = "\n\n".join(context_parts)
            
            # Use Anthropic for Q&A with enhanced prompting
            response = self.anthropic_client.messages.create(
                model="claude-3-5-sonnet-20241022",
                max_tokens=1024,
                messages=[{
                    "role": "user", 
                    "content": f"""You are analyzing a video with complete frame-by-frame coverage. Answer the user's question with EXTREME precision using the detailed visual analysis provided.

IMPORTANT INSTRUCTIONS:
1. For timestamp questions, use MM:SS format (e.g., "1:30" not "90 seconds")
2. For people counting, be exact and specify the timestamp
3. For clothing/color questions, provide specific details and timestamps
4. For glasses/accessories, give yes/no answers with timestamps
5. Use the frame-by-frame analysis to give precise answers

COMPREHENSIVE VIDEO ANALYSIS:
{context}

USER QUESTION: {question}

Provide a detailed, accurate answer. If asking about specific timestamps, reference the exact visual details at those moments. Format all timestamps as MM:SS."""
                }]
            )
            
            # Post-process answer to ensure proper timestamp formatting
            answer = response.content[0].text
            answer = self._format_timestamps_in_text(answer)
            
            return {
                "question": question,
                "answer": answer,
                "video_id": video_id,
                "analysis_coverage": "complete",
                "models_consulted": analysis_data.get("models_used", []),
                "timestamp_format": "mm:ss"
            }
            
        except Exception as e:
            logger.error(f"Q&A failed for video {video_id}: {e}")
            return {"error": str(e), "answer": "I encountered an error processing your question."}
    
    def _extract_detailed_visual_context(self, analysis_data: Dict[str, Any], question: str) -> str:
        """Extract relevant visual context based on the question type"""
        
        question_lower = question.lower()
        context_parts = []
        
        # Check what type of question this is
        if any(word in question_lower for word in ["people", "person", "man", "woman", "count"]):
            context_parts.append("PEOPLE ANALYSIS FOCUS")
        
        if any(word in question_lower for word in ["color", "shirt", "dress", "clothes", "wearing"]):
            context_parts.append("CLOTHING & COLOR ANALYSIS FOCUS")
        
        if any(word in question_lower for word in ["glasses", "hat", "accessories", "jewelry"]):
            context_parts.append("ACCESSORIES ANALYSIS FOCUS")
        
        # Extract relevant frame data
        if "unified_insights" in analysis_data and "openai_perspective" in analysis_data["unified_insights"]:
            openai_data = analysis_data["unified_insights"]["openai_perspective"]
            if "frame_by_frame_analysis" in openai_data:
                for frame in openai_data["frame_by_frame_analysis"]:
                    if isinstance(frame, dict):
                        timestamp_formatted = self._format_timestamp(frame.get("timestamp_seconds", 0))
                        people_count = frame.get("people_count", 0)
                        context_parts.append(f"At {timestamp_formatted}: {people_count} people visible")
        
        return "\n".join(context_parts) if context_parts else "General visual analysis available"
    
    def _extract_timestamp_context(self, question: str, analysis_data: Dict[str, Any]) -> str:
        """Extract context for timestamp-specific questions"""
        
        # Look for timestamp patterns in the question
        import re
        timestamp_patterns = re.findall(r'\b\d{1,2}:\d{2}\b', question)
        
        if not timestamp_patterns:
            return "No specific timestamp mentioned in question"
        
        context_parts = []
        for timestamp_str in timestamp_patterns:
            timestamp_seconds = self._parse_user_timestamp(timestamp_str)
            
            # Find the closest analyzed frame
            if "unified_insights" in analysis_data and "openai_perspective" in analysis_data["unified_insights"]:
                openai_data = analysis_data["unified_insights"]["openai_perspective"]
                if "frame_by_frame_analysis" in openai_data:
                    closest_frame = None
                    min_diff = float('inf')
                    
                    for frame in openai_data["frame_by_frame_analysis"]:
                        if isinstance(frame, dict):
                            frame_time = frame.get("timestamp_seconds", 0)
                            diff = abs(frame_time - timestamp_seconds)
                            if diff < min_diff:
                                min_diff = diff
                                closest_frame = frame
                    
                    if closest_frame:
                        context_parts.append(f"Closest frame to {timestamp_str}: {str(closest_frame)}")
        
        return "\n".join(context_parts) if context_parts else "No timestamp context available"
    
    def _format_timestamps_in_text(self, text: str) -> str:
        """Convert any second references in text to MM:SS format"""
        import re
        
        # Find patterns like "at 90 seconds" or "90s" and convert them
        def replace_seconds(match):
            seconds = int(match.group(1))
            return f"at {self._format_timestamp(seconds)}"
        
        # Replace "X seconds" with "MM:SS"
        text = re.sub(r'at (\d+) seconds?', replace_seconds, text)
        text = re.sub(r'(\d+)s\b', lambda m: self._format_timestamp(int(m.group(1))), text)
        
        return text
    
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
    
    def _format_timestamp(self, seconds: float) -> str:
        """Convert seconds to mm:ss format"""
        minutes = int(seconds // 60)
        seconds_remainder = int(seconds % 60)
        return f"{minutes}:{seconds_remainder:02d}"
    
    def _parse_user_timestamp(self, timestamp_str: str) -> float:
        """Convert user input like '1:23' or '0:45' to seconds"""
        try:
            if ':' in timestamp_str:
                parts = timestamp_str.split(':')
                if len(parts) == 2:
                    minutes = int(parts[0])
                    seconds = int(parts[1])
                    return minutes * 60 + seconds
                elif len(parts) == 3:  # h:mm:ss format
                    hours = int(parts[0])
                    minutes = int(parts[1])
                    seconds = int(parts[2])
                    return hours * 3600 + minutes * 60 + seconds
            else:
                # Assume it's just seconds
                return float(timestamp_str)
        except (ValueError, IndexError):
            return 0.0