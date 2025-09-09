import boto3
import uuid
from botocore.exceptions import ClientError
from django.conf import settings
import logging

logger = logging.getLogger('video_analysis')

class S3Service:
    def __init__(self):
        self.s3_client = boto3.client(
            's3',
            aws_access_key_id=settings.AWS_ACCESS_KEY_ID,
            aws_secret_access_key=settings.AWS_SECRET_ACCESS_KEY,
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