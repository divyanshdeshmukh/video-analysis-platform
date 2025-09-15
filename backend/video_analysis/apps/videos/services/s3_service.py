"""
AWS S3 Service for Video Analysis Platform

This module provides a comprehensive service for managing video file operations with AWS S3.
It handles secure video uploads, downloads, playback copies, and lifecycle management.

Key Features:
- Presigned URLs for secure direct uploads from frontend to S3
- Separate playback copies to avoid interference between video processing and streaming
- IAM role authentication for EC2 instances or explicit credentials
- Lifecycle policies for automatic cleanup of old files
- Comprehensive error handling and logging

The service supports the video analysis workflow by:
1. Generating presigned URLs for client-side uploads
2. Creating separate copies for playback vs analysis processing
3. Managing video file lifecycle and storage costs
4. Providing secure access URLs for video streaming
"""

import boto3
import uuid
from botocore.exceptions import ClientError
from django.conf import settings
import logging

logger = logging.getLogger('video_analysis')

class S3Service:
    def __init__(self):
        # Use IAM role if no explicit credentials are provided
        if settings.AWS_ACCESS_KEY_ID and settings.AWS_SECRET_ACCESS_KEY:
            self.s3_client = boto3.client(
                's3',
                aws_access_key_id=settings.AWS_ACCESS_KEY_ID,
                aws_secret_access_key=settings.AWS_SECRET_ACCESS_KEY,
                region_name=settings.AWS_S3_REGION_NAME
            )
        else:
            # Use IAM role attached to EC2 instance
            self.s3_client = boto3.client(
                's3',
                region_name=settings.AWS_S3_REGION_NAME
            )
        self.bucket_name = settings.AWS_STORAGE_BUCKET_NAME
    
    def generate_presigned_upload_url(self, filename: str, content_type: str) -> dict:
        """Generate presigned URL for video upload"""
        try:
            # Generate unique S3 key
            file_extension = filename.split('.')[-1].lower()
            s3_key = f"videos/{uuid.uuid4()}.{file_extension}"
            
            # Generate presigned URL
            presigned_url = self.s3_client.generate_presigned_url(
                'put_object',
                Params={
                    'Bucket': self.bucket_name,
                    'Key': s3_key,
                    'ContentType': content_type,
                },
                ExpiresIn=settings.AWS_S3_PRESIGNED_EXPIRY,
                HttpMethod='PUT'
            )
            
            logger.info(f"Generated presigned URL for {filename} -> {s3_key}")
            
            return {
                'presigned_url': presigned_url,
                's3_key': s3_key,
                'bucket': self.bucket_name
            }
            
        except ClientError as e:
            logger.error(f"Failed to generate presigned URL: {e}")
            raise
    
    def get_object_url(self, s3_key: str) -> str:
        """Get object URL for accessing uploaded file"""
        return f"https://{self.bucket_name}.s3.{settings.AWS_S3_REGION_NAME}.amazonaws.com/{s3_key}"
    
    def create_playback_copy(self, source_s3_key: str, video_id: str) -> str:
        """Create a separate copy of video for playback to avoid interference with processing"""
        try:
            # Generate playback S3 key
            file_extension = source_s3_key.split('.')[-1]
            playback_s3_key = f"playback/{video_id}.{file_extension}"
            
            # Copy the video to playback folder
            copy_source = {'Bucket': self.bucket_name, 'Key': source_s3_key}
            
            # Get the content type from the source object first
            try:
                head_response = self.s3_client.head_object(Bucket=self.bucket_name, Key=source_s3_key)
                content_type = head_response.get('ContentType', 'video/mp4')
            except:
                content_type = 'video/mp4'  # fallback
            
            self.s3_client.copy_object(
                CopySource=copy_source,
                Bucket=self.bucket_name,
                Key=playback_s3_key,
                MetadataDirective='COPY',
                ContentType=content_type
            )
            
            logger.info(f"Created playback copy: {source_s3_key} -> {playback_s3_key}")
            return playback_s3_key
            
        except ClientError as e:
            logger.error(f"Failed to create playback copy for {source_s3_key}: {e}")
            raise
    
    def generate_presigned_playback_url(self, s3_key: str, expires_in: int = 7200) -> str:
        """Generate presigned URL for video playback (default: 2 hours)"""
        try:
            presigned_url = self.s3_client.generate_presigned_url(
                'get_object',
                Params={
                    'Bucket': self.bucket_name,
                    'Key': s3_key,
                },
                ExpiresIn=expires_in,
                HttpMethod='GET'
            )
            
            logger.info(f"Generated playback URL for {s3_key} (expires in {expires_in}s)")
            return presigned_url
            
        except ClientError as e:
            logger.error(f"Failed to generate playback URL for {s3_key}: {e}")
            raise
    
    def download_file(self, s3_key: str, local_path: str):
        """Download file from S3 to local path"""
        try:
            self.s3_client.download_file(self.bucket_name, s3_key, local_path)
            logger.info(f"Downloaded {s3_key} to {local_path}")
        except ClientError as e:
            logger.error(f"Failed to download {s3_key}: {e}")
            raise
    
    def upload_file(self, local_path: str, s3_key: str, content_type: str = None):
        """Upload file from local path to S3"""
        try:
            extra_args = {}
            if content_type:
                extra_args['ContentType'] = content_type
            
            self.s3_client.upload_file(local_path, self.bucket_name, s3_key, ExtraArgs=extra_args)
            logger.info(f"Uploaded {local_path} to {s3_key}")
            return self.get_object_url(s3_key)
            
        except ClientError as e:
            logger.error(f"Failed to upload {local_path}: {e}")
            raise
    
    def delete_object(self, s3_key: str):
        """Delete object from S3"""
        try:
            self.s3_client.delete_object(Bucket=self.bucket_name, Key=s3_key)
            logger.info(f"Deleted {s3_key}")
        except ClientError as e:
            logger.error(f"Failed to delete {s3_key}: {e}")
            raise
    
    def setup_lifecycle_policy(self):
        """Setup S3 lifecycle policy for automatic deletion after 6 months"""
        try:
            lifecycle_config = {
                'Rules': [
                    {
                        'ID': 'VideoAutoDelete',
                        'Status': 'Enabled',
                        'Filter': {'Prefix': 'videos/'},
                        'Expiration': {'Days': 180}  # 6 months
                    },
                    {
                        'ID': 'PlaybackAutoDelete',
                        'Status': 'Enabled',
                        'Filter': {'Prefix': 'playback/'},
                        'Expiration': {'Days': 180}  # 6 months
                    },
                    {
                        'ID': 'SnapshotAutoDelete',
                        'Status': 'Enabled', 
                        'Filter': {'Prefix': 'snapshots/'},
                        'Expiration': {'Days': 180}  # 6 months
                    },
                    {
                        'ID': 'ThumbnailAutoDelete',
                        'Status': 'Enabled',
                        'Filter': {'Prefix': 'thumbnails/'},
                        'Expiration': {'Days': 180}  # 6 months
                    }
                ]
            }
            
            self.s3_client.put_bucket_lifecycle_configuration(
                Bucket=self.bucket_name,
                LifecycleConfiguration=lifecycle_config
            )
            
            logger.info(f"Lifecycle policy configured for bucket {self.bucket_name}")
            return True
            
        except ClientError as e:
            logger.error(f"Failed to setup lifecycle policy: {e}")
            raise
    
    def upload_with_lifecycle_tags(self, local_path: str, s3_key: str, content_type: str = None):
        """Upload file with tags to support lifecycle management"""
        try:
            extra_args = {
                'Tagging': 'AutoDelete=true&CreatedBy=VideoAnalysis'
            }
            if content_type:
                extra_args['ContentType'] = content_type
            
            self.s3_client.upload_file(local_path, self.bucket_name, s3_key, ExtraArgs=extra_args)
            logger.info(f"Uploaded {local_path} to {s3_key} with lifecycle tags")
            return self.get_object_url(s3_key)
            
        except ClientError as e:
            logger.error(f"Failed to upload {local_path} with tags: {e}")
            raise