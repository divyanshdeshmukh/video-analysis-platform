from django.core.management.base import BaseCommand
from django.db import connection
from django.core.cache import cache
from django.conf import settings
import redis
import boto3
from botocore.exceptions import ClientError
import openai
import anthropic

class Command(BaseCommand):
    help = 'Comprehensive health check for all services'
    
    def add_arguments(self, parser):
        parser.add_argument(
            '--detailed',
            action='store_true',
            help='Show detailed output for each check'
        )
    
    def handle(self, *args, **options):
        detailed = options['detailed']
        
        checks = [
            ('Database', self.check_database),
            ('Redis', self.check_redis),
            ('S3', self.check_s3),
            ('OpenAI', self.check_openai),
            ('Anthropic', self.check_anthropic),
            ('FFmpeg', self.check_ffmpeg),
        ]
        
        results = {}
        all_healthy = True
        
        for name, check_func in checks:
            try:
                result = check_func()
                results[name] = result
                status = '✅' if result['healthy'] else '❌'
                self.stdout.write(f"{status} {name}: {result['message']}")
                
                if detailed and 'details' in result:
                    for detail in result['details']:
                        self.stdout.write(f"   {detail}")
                
                if not result['healthy']:
                    all_healthy = False
                    
            except Exception as e:
                results[name] = {'healthy': False, 'message': f'Error: {str(e)}'}
                self.stdout.write(f"❌ {name}: Error: {str(e)}")
                all_healthy = False
        
        self.stdout.write('')
        if all_healthy:
            self.stdout.write(self.style.SUCCESS('All services are healthy! 🎉'))
        else:
            self.stdout.write(self.style.ERROR('Some services have issues! 🚨'))
        
        return results
    
    def check_database(self):
        """Check PostgreSQL database connection and pgvector extension"""
        try:
            with connection.cursor() as cursor:
                cursor.execute("SELECT 1")
                cursor.execute("SELECT version()")
                db_version = cursor.fetchone()[0]
                
                # Check pgvector extension
                cursor.execute("SELECT extname FROM pg_extension WHERE extname = 'vector'")
                has_vector = cursor.fetchone() is not None
                
            details = [f"Database version: {db_version}"]
            if has_vector:
                details.append("✅ pgvector extension is available")
            else:
                details.append("❌ pgvector extension is missing")
            
            return {
                'healthy': has_vector,
                'message': 'Connected' if has_vector else 'Missing pgvector extension',
                'details': details
            }
            
        except Exception as e:
            return {'healthy': False, 'message': f'Connection failed: {str(e)}'}
    
    def check_redis(self):
        """Check Redis connection"""
        try:
            # Test Django cache
            cache.set('health_check', 'test', 60)
            cache_result = cache.get('health_check')
            
            # Test direct Redis connection
            redis_client = redis.from_url(settings.REDIS_URL)
            redis_info = redis_client.info()
            
            return {
                'healthy': cache_result == 'test',
                'message': f"Connected (v{redis_info.get('redis_version', 'unknown')})",
                'details': [
                    f"Memory used: {redis_info.get('used_memory_human', 'unknown')}",
                    f"Connected clients: {redis_info.get('connected_clients', 'unknown')}"
                ]
            }
            
        except Exception as e:
            return {'healthy': False, 'message': f'Connection failed: {str(e)}'}
    
    def check_s3(self):
        """Check AWS S3 connection and bucket access"""
        try:
            s3_client = boto3.client(
                's3',
                aws_access_key_id=settings.AWS_ACCESS_KEY_ID,
                aws_secret_access_key=settings.AWS_SECRET_ACCESS_KEY,
                region_name=settings.AWS_S3_REGION_NAME
            )
            
            # Check if bucket exists and we have access
            s3_client.head_bucket(Bucket=settings.AWS_STORAGE_BUCKET_NAME)
            
            # Check bucket location
            location = s3_client.get_bucket_location(Bucket=settings.AWS_STORAGE_BUCKET_NAME)
            
            return {
                'healthy': True,
                'message': 'Connected',
                'details': [
                    f"Bucket: {settings.AWS_STORAGE_BUCKET_NAME}",
                    f"Region: {location.get('LocationConstraint', 'us-east-1')}"
                ]
            }
            
        except ClientError as e:
            error_code = e.response['Error']['Code']
            return {'healthy': False, 'message': f'Access failed: {error_code}'}
        except Exception as e:
            return {'healthy': False, 'message': f'Connection failed: {str(e)}'}
    
    def check_openai(self):
        """Check OpenAI API connection"""
        try:
            client = openai.OpenAI(api_key=settings.OPENAI_API_KEY)
            
            # Test with a simple completion
            response = client.embeddings.create(
                model=settings.EMBEDDING_MODEL,
                input="health check test"
            )
            
            return {
                'healthy': True,
                'message': 'Connected',
                'details': [
                    f"Model: {settings.EMBEDDING_MODEL}",
                    f"Embedding dimensions: {len(response.data[0].embedding)}"
                ]
            }
            
        except Exception as e:
            return {'healthy': False, 'message': f'API call failed: {str(e)}'}
    
    def check_anthropic(self):
        """Check Anthropic API connection"""
        try:
            client = anthropic.Anthropic(api_key=settings.ANTHROPIC_API_KEY)
            
            # Test with a simple message
            response = client.messages.create(
                model="claude-3-haiku-20240307",
                max_tokens=10,
                messages=[{"role": "user", "content": "health check"}]
            )
            
            return {
                'healthy': True,
                'message': 'Connected',
                'details': [
                    f"Model: claude-3-haiku-20240307",
                    f"Response: {response.content[0].text[:30]}..."
                ]
            }
            
        except Exception as e:
            return {'healthy': False, 'message': f'API call failed: {str(e)}'}
    
    def check_ffmpeg(self):
        """Check FFmpeg installation"""
        try:
            import subprocess
            result = subprocess.run(['ffmpeg', '-version'], capture_output=True, text=True)
            
            if result.returncode == 0:
                version_line = result.stdout.split('\n')[0]
                return {
                    'healthy': True,
                    'message': 'Available',
                    'details': [version_line]
                }
            else:
                return {'healthy': False, 'message': 'FFmpeg not working'}
                
        except FileNotFoundError:
            return {'healthy': False, 'message': 'FFmpeg not installed'}
        except Exception as e:
            return {'healthy': False, 'message': f'Check failed: {str(e)}'}