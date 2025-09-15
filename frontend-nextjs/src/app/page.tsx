/**
 * Main Application Page - Video Analysis Platform
 * 
 * This is the primary React component that orchestrates the entire video analysis workflow.
 * It manages the application state and coordinates between all major components.
 * 
 * Component Workflow:
 * 1. Initially shows VideoUpload component for file/URL input
 * 2. After upload, displays VideoPlayer with the uploaded video
 * 3. Shows VideoProgress component to track processing status
 * 4. Once analysis completes, enables ChatBot for Q&A interaction
 * 5. Provides option to upload a new video and restart the process
 * 
 * State Management:
 * - currentVideo: The selected video source (file or URL)
 * - videoId: Backend identifier for the uploaded video
 * - isAnalysisComplete: Flag indicating if AI processing is finished
 * - videoBlobUrlRef: Reference for cleanup of blob URLs
 * 
 * Key Features:
 * - Proper cleanup of blob URLs to prevent memory leaks
 * - S3 presigned URL handling for secure video streaming
 * - Progressive UI that guides user through the analysis workflow
 * - Integration with backend APIs for video processing status
 * - Responsive design with distinct sections for video and chat
 * 
 * This component serves as the main entry point and state coordinator
 * for the entire video analysis user experience.
 */

'use client';

import { useState, useEffect, useRef } from 'react';
import VideoUpload from '@/components/VideoUpload/VideoUpload';
import VideoPlayer from '@/components/VideoPlayer/VideoPlayer';
import VideoProgress from '@/components/VideoProgress/VideoProgress';
import ChatBot from '@/components/ChatBot/ChatBot';
import type { VideoSource } from '@/types';
import styles from './page.module.css';

export default function Home() {
  const [currentVideo, setCurrentVideo] = useState<VideoSource | null>(null);
  const [videoId, setVideoId] = useState<string | null>(null);
  const [isAnalysisComplete, setIsAnalysisComplete] = useState(false);
  const videoBlobUrlRef = useRef<string | null>(null);

  const handleVideoSelect = (video: VideoSource, videoId: string) => {
    // Clean up previous blob URL if it exists
    if (videoBlobUrlRef.current) {
      console.log('Cleaning up previous blob URL:', videoBlobUrlRef.current);
      URL.revokeObjectURL(videoBlobUrlRef.current);
      videoBlobUrlRef.current = null;
    }
    
    setIsAnalysisComplete(false);
    
    // For file uploads, now use the S3 presigned URL instead of blob URL
    console.log('Setting video with S3 URL:', video.src);
    setCurrentVideo(video);
    
    // Use the real video ID from the backend
    setVideoId(videoId);
  };

  const handleAnalysisComplete = () => {
    setIsAnalysisComplete(true);
  };

  // Cleanup blob URL on component unmount only
  useEffect(() => {
    return () => {
      if (videoBlobUrlRef.current) {
        URL.revokeObjectURL(videoBlobUrlRef.current);
      }
    };
  }, []); // Empty dependency array - only cleanup on unmount


  return (
    <div className={styles.app}>
      <header className={styles.appHeader}>
        <h1>🎬 Video Analysis Platform</h1>
        <p>Upload your video and get AI-powered insights with OpenAI & Anthropic</p>
      </header>

      <main className={styles.appMain}>
        <div className={styles.container}>
          {!currentVideo ? (
            <VideoUpload onVideoSelect={handleVideoSelect} />
          ) : (
            <>
              <div className={styles.videoSection}>
                <VideoPlayer videoSource={currentVideo} />
                {videoId && !isAnalysisComplete && (
                  <VideoProgress 
                    videoId={videoId} 
                    onAnalysisComplete={handleAnalysisComplete}
                  />
                )}
              </div>
              
              <div className={styles.chatSection}>
                {isAnalysisComplete ? (
                  <>
                    <div className={styles.readyBanner}>
                      <h3>🎉 Your video is ready for analysis!</h3>
                      <p>Ask any question about your video content below.</p>
                    </div>
                    <ChatBot 
                      hasVideo={!!currentVideo} 
                      videoId={videoId}
                      isReady={isAnalysisComplete}
                    />
                  </>
                ) : (
                  <div className={styles.waitingMessage}>
                    <h3>🔄 Processing your video...</h3>
                    <p>We're analyzing your video with AI. Chat will be available once processing is complete.</p>
                  </div>
                )}
              </div>
              
              <div className={styles.newVideoSection}>
                <button 
                  className={styles.newVideoBtn}
                  onClick={() => {
                    // Clean up blob URL when uploading new video
                    if (videoBlobUrlRef.current) {
                      URL.revokeObjectURL(videoBlobUrlRef.current);
                      videoBlobUrlRef.current = null;
                    }
                    setCurrentVideo(null);
                    setVideoId(null);
                    setIsAnalysisComplete(false);
                  }}
                >
                  📹 Upload New Video
                </button>
              </div>
            </>
          )}
        </div>
      </main>

      <footer className={styles.appFooter}>
        <p>&copy; 2024 Video Analysis Platform. Powered by OpenAI Whisper & Anthropic Claude.</p>
      </footer>
    </div>
  );
}