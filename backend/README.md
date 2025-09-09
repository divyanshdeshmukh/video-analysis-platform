# Video Analysis Chat Backend

A complete Django backend MVP for natural-language Q&A over short videos using AI services.

## Features

### Core Functionality
- **3-Phase Video Processing Pipeline** with hard timing goals:
  - Phase 1 (<2s): Video validation, metadata extraction, thumbnail generation
  - Phase 2 (<10s): Audio transcription, scene detection, keyframe extraction, embedding creation
  - Phase 3 (<60s): Keyframe captioning, OCR processing, scene summaries, unified indexing
- **Real-time Chat** via WebSocket with streaming responses
- **Smart Query Classification** (temporal, visual, general)
- **Vector Search** using PostgreSQL + pgvector for semantic similarity
- **S3 Presigned Uploads** with MIME type validation and duration limits

### AI Integration
- **OpenAI Whisper** for audio transcription with word-level timestamps
- **OpenAI Embeddings** for semantic search (text-embedding-3-small)
- **Anthropic Claude** (Haiku/Sonnet) for chat responses and image captioning
- **Optional PaddleOCR** for text extraction from keyframes

### Technical Stack
- **Django 4.2** + **Django REST Framework** for API endpoints
- **Django Channels** for WebSocket support
- **Celery** + **Redis** for background processing
- **PostgreSQL** with **pgvector** extension for vector storage
- **AWS S3** for video and image storage
- **FFmpeg/FFprobe** for video processing
- **PySceneDetect** + **OpenCV** for scene detection

## Quick Start

### Prerequisites
- Python 3.11+
- PostgreSQL 14+ with pgvector extension
- Redis 6+
- FFmpeg
- AWS S3 bucket
- OpenAI API key
- Anthropic API key

### Installation

1. **Clone and setup environment:**
```bash
cd backend
python -m venv venv
source venv/bin/activate  # On Windows: venv\\Scripts\\activate
pip install -r requirements.txt
```

2. **Configure environment variables:**
```bash
cp .env.example .env
# Edit .env with your actual API keys and database credentials
```

3. **Setup database:**
```bash
# Create PostgreSQL database
createdb video_analysis

# Install pgvector extension
psql video_analysis -c "CREATE EXTENSION vector;"

# Run migrations
cd video_analysis
python manage.py makemigrations
python manage.py migrate
```

4. **Create superuser:**
```bash
python manage.py createsuperuser
```

5. **Run health checks:**
```bash
python manage.py health_check --detailed
```

6. **Start services:**
```bash
# Terminal 1: Django server
python manage.py runserver 0.0.0.0:8000

# Terminal 2: Celery worker
celery -A video_analysis worker -l info

# Terminal 3: Celery beat (for periodic tasks)
celery -A video_analysis beat -l info

# Terminal 4: Redis (if not running as service)
redis-server
```

## API Endpoints

### Video Management

#### Upload Video
```bash
POST /api/video/upload/
{
    "filename": "example.mp4",
    "content_type": "video/mp4", 
    "file_size": 1048576
}
```
**Response:**
```json
{
    "video_id": "uuid",
    "presigned_url": "https://s3...",
    "expires_in": 3600
}
```

#### Confirm Upload
```bash
POST /api/video/confirm/
{
    "video_id": "uuid",
    "filename": "example.mp4",
    "content_type": "video/mp4",
    "file_size": 1048576
}
```

#### Check Processing Status
```bash
GET /api/video/{id}/status/
```
**Response:**
```json
{
    "id": "uuid",
    "phase": "phase2",
    "processing_progress": {
        "phase1": 100,
        "phase2": 60,
        "phase3": 0,
        "overall": 53
    },
    "estimated_completion": 30,
    "features_ready": {
        "upload": true,
        "basic_info": true,
        "transcript": false,
        "chat": false
    }
}
```

#### Get Video Context
```bash
GET /api/video/{id}/context/
```
**Response:** Full video metadata, transcript chunks, scenes, keyframes

#### Get Video Moments
```bash
GET /api/video/{id}/moments/
```
**Response:** Salient timestamps with labels for timeline visualization

### Chat Interface

#### REST Chat (HTTP)
```bash
POST /api/chat/
{
    "video_id": "uuid",
    "message": "When does the speaker mention AI?"
}
```
**Response:**
```json
{
    "answer": "The speaker mentions AI at several points...",
    "timestamps": [
        {"start": 45.2, "end": 52.8, "reason": "Direct mention of artificial intelligence"}
    ],
    "confidence": 0.89,
    "sources": ["transcript", "visual"],
    "query_type": "temporal"
}
```

#### WebSocket Chat (Real-time)
```javascript
// Connect to WebSocket
const ws = new WebSocket('ws://localhost:8000/ws/chat/{video_id}/');

// Send message
ws.send(JSON.stringify({
    type: 'message',
    message: 'What do you see in this video?'
}));

// Receive streaming response
ws.onmessage = (event) => {
    const data = JSON.parse(event.data);
    if (data.type === 'assistant_message_chunk') {
        // Stream tokens as they arrive
        console.log(data.chunk);
    }
};
```

## Configuration

### Required Environment Variables
```bash
# Django
DJANGO_SECRET_KEY=your-secret-key
DEBUG=False
ALLOWED_HOSTS=yourdomain.com

# Database
DB_NAME=video_analysis
DB_USER=postgres
DB_PASSWORD=your-db-password
DB_HOST=localhost
DB_PORT=5432

# Redis
REDIS_URL=redis://localhost:6379/0

# AWS S3
AWS_ACCESS_KEY_ID=your-key
AWS_SECRET_ACCESS_KEY=your-secret
AWS_S3_REGION_NAME=us-east-1
AWS_STORAGE_BUCKET_NAME=your-bucket

# AI APIs
ANTHROPIC_API_KEY=your-anthropic-key
OPENAI_API_KEY=your-openai-key
EMBEDDING_MODEL=text-embedding-3-small

# Optional
USE_OCR=false
```

### Video Processing Limits
- **Max Duration:** 180 seconds (3 minutes)
- **Max File Size:** 500MB
- **Allowed Formats:** MP4, WebM, OGG, MOV
- **Target Keyframes:** 20-30 per video

## Testing

### Manual API Testing

1. **Upload a video:**
```bash
# Get presigned URL
curl -X POST http://localhost:8000/api/video/upload/ \\
  -H "Content-Type: application/json" \\
  -d '{"filename": "test.mp4", "content_type": "video/mp4", "file_size": 1000000}'

# Upload file to S3 using presigned URL
curl -X PUT "{presigned_url}" \\
  -H "Content-Type: video/mp4" \\
  --data-binary @test.mp4

# Confirm upload
curl -X POST http://localhost:8000/api/video/confirm/ \\
  -H "Content-Type: application/json" \\
  -d '{"video_id": "{uuid}", "filename": "test.mp4", "content_type": "video/mp4", "file_size": 1000000}'
```

2. **Check processing status:**
```bash
curl http://localhost:8000/api/video/{uuid}/status/
```

3. **Chat with video:**
```bash
curl -X POST http://localhost:8000/api/chat/ \\
  -H "Content-Type: application/json" \\
  -d '{"video_id": "{uuid}", "message": "What happens in this video?"}'
```

### Health Check
```bash
python manage.py health_check --detailed
```

Expected output:
```
✅ Database: Connected
✅ Redis: Connected (v7.0.0)
✅ S3: Connected  
✅ OpenAI: Connected
✅ Anthropic: Connected
✅ FFmpeg: Available

All services are healthy! 🎉
```

## Architecture

### Processing Pipeline
```
Upload → Phase 1 (Validation) → Phase 2 (Transcription/Scenes) → Phase 3 (AI Analysis) → Chat Ready
  <2s           <10s                    <60s background                 Ready
```

### Query Flow
```
User Query → Query Classification → Vector Search → Context Assembly → AI Response → Stream to Client
```

### Caching Strategy
- **Query Results:** 10 minutes (Redis)
- **Video Context:** 10 minutes  
- **Video Moments:** 30 minutes
- **Rate Limiting:** Per IP/user

## Monitoring & Logs

### Structured Logging
All processing phases log:
- `video_id`, `phase`, `latency_ms`
- `tokens_in`, `tokens_out`, `provider`
- Error details and retry attempts

### Database Metrics
- Processing logs per video/phase
- Token usage tracking
- Query response times
- Error rates by phase

### Health Monitoring
```bash
# Check all services
python manage.py health_check

# Monitor Celery tasks
celery -A video_analysis inspect active

# Check Redis stats
redis-cli info stats
```

## Production Deployment

### Docker Deployment
```dockerfile
# Dockerfile included for containerized deployment
FROM python:3.11-slim
# ... (full Dockerfile in repository)
```

### Required Infrastructure
- **Database:** PostgreSQL 14+ with pgvector
- **Cache:** Redis 6+ 
- **Storage:** AWS S3 bucket
- **Compute:** 2+ CPU cores, 4GB+ RAM per worker
- **FFmpeg:** Installed system-wide

### Security Checklist
- [ ] API keys in environment variables (not code)
- [ ] CORS configured for frontend domain
- [ ] Rate limiting enabled
- [ ] Input validation and sanitization
- [ ] S3 bucket policies configured
- [ ] Database connection encryption
- [ ] HTTPS in production

## Troubleshooting

### Common Issues

**"pgvector extension not found"**
```bash
# Install pgvector extension
sudo apt-get install postgresql-14-pgvector
psql video_analysis -c "CREATE EXTENSION vector;"
```

**"FFmpeg not found"**
```bash
# Ubuntu/Debian
sudo apt-get install ffmpeg

# macOS
brew install ffmpeg

# Windows
# Download from https://ffmpeg.org/download.html
```

**"Celery tasks not processing"**
```bash
# Check Redis connection
redis-cli ping

# Restart Celery worker
celery -A video_analysis worker --purge -l info
```

**"S3 permission denied"**
- Check AWS credentials
- Verify bucket policy allows PutObject/GetObject
- Confirm region matches configuration

## API Rate Limits
- **Upload:** 10/hour per user
- **Chat:** 60/minute per user  
- **Status checks:** 1000/hour per user
- **WebSocket:** 10 messages/minute per connection

## License
MIT License - see LICENSE file for details