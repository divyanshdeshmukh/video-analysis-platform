'use client';

import React, { useState, useRef } from 'react';
import type { ChangeEvent } from 'react';
import type { VideoSource } from '@/types';
import styles from './VideoUpload.module.css';

interface VideoUploadProps {
  onVideoSelect: (video: VideoSource) => void;
}

const VideoUpload: React.FC<VideoUploadProps> = ({ onVideoSelect }) => {
  const [videoUrl, setVideoUrl] = useState('');
  const [uploadError, setUploadError] = useState('');
  const fileInputRef = useRef<HTMLInputElement>(null);

  const handleFileUpload = (event: ChangeEvent<HTMLInputElement>) => {
    const file = event.target.files?.[0];
    if (!file) return;

    if (file.type !== 'video/mp4' && file.type !== 'video/webm' && file.type !== 'video/ogg') {
      setUploadError('Please select a valid video file (MP4, WebM, or OGG)');
      return;
    }

    const video = document.createElement('video');
    video.preload = 'metadata';
    
    video.onloadedmetadata = () => {
      window.URL.revokeObjectURL(video.src);
      
      if (video.duration > 180) { // 3 minutes = 180 seconds
        setUploadError('Video must be 3 minutes or less');
        return;
      }

      setUploadError('');
      const videoSrc = URL.createObjectURL(file);
      onVideoSelect({
        type: 'file',
        src: videoSrc,
        file: file
      });
    };

    video.src = URL.createObjectURL(file);
  };

  const handleUrlSubmit = () => {
    if (!videoUrl.trim()) {
      setUploadError('Please enter a video URL');
      return;
    }

    // Basic URL validation
    try {
      new URL(videoUrl);
    } catch {
      setUploadError('Please enter a valid URL');
      return;
    }

    setUploadError('');
    onVideoSelect({
      type: 'url',
      src: videoUrl
    });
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
          />
          <button onClick={handleClearFile} className={styles.clearBtn}>
            Clear
          </button>
          <p className={styles.uploadInfo}>Max duration: 3 minutes</p>
        </div>

        <div className={styles.urlDivider}>OR</div>

        <div className={styles.urlUpload}>
          <h3>Paste Video URL</h3>
          <div className={styles.urlInputGroup}>
            <input
              type="url"
              placeholder="https://example.com/video.mp4"
              value={videoUrl}
              onChange={(e) => setVideoUrl(e.target.value)}
              className={styles.urlInput}
            />
            <button onClick={handleUrlSubmit} className={styles.submitBtn}>
              Load Video
            </button>
          </div>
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