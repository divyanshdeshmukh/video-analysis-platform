/**
 * Video Upload Component - Handles File Upload
 * 
 * This component provides secure file upload functionality for the video analysis platform.
 * 
 * File Upload Workflow:
 * 1. User selects video file through file input
 * 2. Client-side validation (file type, duration limit)
 * 3. Request presigned upload URL from backend
 * 4. Direct upload to S3 using presigned URL
 * 5. Confirm upload with backend to start processing
 * 6. Return playback URL for video player
 * 
 * Features:
 * - File type validation (video/* only)
 * - Duration validation (3 minute limit)
 * - Progress indicators during upload
 * - Error handling and user feedback
 * - Direct S3 upload for scalability
 * - Separate playback URLs to avoid processing interference
 * 
 * Security:
 * - Uses presigned URLs for secure S3 uploads
 * - Content-Type validation on both client and server
 * - File size restrictions to prevent abuse
 * 
 * This component is the entry point for all video content in the platform.
 */

'use client';

import React, { useState, useRef } from 'react';
import type { ChangeEvent } from 'react';
import type { VideoSource } from '@/types';
import styles from './VideoUpload.module.css';

interface VideoUploadProps {
  onVideoSelect: (video: VideoSource, videoId: string) => void;
}

const VideoUpload: React.FC<VideoUploadProps> = ({ onVideoSelect }) => {
  const [uploadError, setUploadError] = useState('');
  const [isUploading, setIsUploading] = useState(false);
  const fileInputRef = useRef<HTMLInputElement>(null);

  const handleFileUpload = async (event: ChangeEvent<HTMLInputElement>) => {
    const file = event.target.files?.[0];
    if (!file) return;

    if (!file.type.startsWith('video/')) {
      setUploadError('Please select a valid video file');
      return;
    }

    setIsUploading(true);
    setUploadError('');

    try {
      // Validate video duration first
      const video = document.createElement('video');
      video.preload = 'metadata';
      const tempVideoUrl = URL.createObjectURL(file);
      
      await new Promise((resolve, reject) => {
        video.onloadedmetadata = () => {
          URL.revokeObjectURL(tempVideoUrl);
          if (video.duration > 180) { // 3 minutes = 180 seconds
            reject(new Error('Video must be 3 minutes or less'));
          } else {
            resolve(true);
          }
        };
        video.onerror = () => reject(new Error('Invalid video file'));
        video.src = tempVideoUrl;
      });

      // Step 1: Get presigned upload URL
      const uploadResponse = await fetch('/api/video/upload/', {
        method: 'POST',
        headers: {
          'Content-Type': 'application/json',
        },
        body: JSON.stringify({
          filename: file.name,
          content_type: file.type,
          file_size: file.size
        })
      });

      if (!uploadResponse.ok) {
        throw new Error('Failed to get upload URL');
      }

      const uploadData = await uploadResponse.json();
      const { presigned_url, video_id } = uploadData;

      // Step 2: Upload to S3 using presigned URL
      const s3Response = await fetch(presigned_url, {
        method: 'PUT',
        body: file,
        headers: {
          'Content-Type': file.type,
        }
      });

      if (!s3Response.ok) {
        throw new Error('Failed to upload video');
      }

      // Step 3: Confirm upload with backend
      const confirmResponse = await fetch('/api/video/confirm/', {
        method: 'POST',
        headers: {
          'Content-Type': 'application/json',
        },
        body: JSON.stringify({
          video_id: video_id
        })
      });

      if (!confirmResponse.ok) {
        throw new Error('Failed to confirm upload');
      }

      const confirmData = await confirmResponse.json();

      // Call onVideoSelect with the playback URL from S3
      onVideoSelect({
        type: 'file',
        src: confirmData.playback_url,
        file: file
      }, video_id);

    } catch (error: any) {
      setUploadError(error.message || 'Upload failed');
    } finally {
      setIsUploading(false);
    }
  };


  const handleClearFile = () => {
    if (fileInputRef.current) {
      fileInputRef.current.value = '';
    }
    setUploadError('');
  };

  return (
    <div className={styles.videoUpload}>
      <h2>Upload Video</h2>
      
      <div className={styles.uploadSection}>
        <div className={styles.fileUpload}>
          <h3>Upload File</h3>
          <input
            ref={fileInputRef}
            type="file"
            accept="video/*"
            onChange={handleFileUpload}
            className={styles.fileInput}
            disabled={isUploading}
          />
          <button onClick={handleClearFile} className={styles.clearBtn} disabled={isUploading}>
            Clear
          </button>
          {isUploading && (
            <p className={styles.uploadProgress}>🔄 Uploading video...</p>
          )}
          <p className={styles.uploadInfo}>Max duration: 3 minutes</p>
        </div>
      </div>

      {uploadError && (
        <div className={styles.errorMessage}>
          {uploadError}
        </div>
      )}
    </div>
  );
};

export default VideoUpload;