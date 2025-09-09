'use client';

import { useState } from 'react';
import VideoUpload from '@/components/VideoUpload/VideoUpload';
import VideoPlayer from '@/components/VideoPlayer/VideoPlayer';
import ChatBot from '@/components/ChatBot/ChatBot';
import type { VideoSource } from '@/types';
import styles from './page.module.css';

export default function Home() {
  const [currentVideo, setCurrentVideo] = useState<VideoSource | null>(null);

  const handleVideoSelect = (video: VideoSource) => {
    setCurrentVideo(video);
  };

  return (
    <div className={styles.app}>
      <header className={styles.appHeader}>
        <h1>Video Analysis Platform</h1>
        <p>Upload your video and get AI-powered insights</p>
      </header>

      <main className={styles.appMain}>
        <div className={styles.container}>
          <VideoUpload onVideoSelect={handleVideoSelect} />
          
          <div className={styles.contentSection}>
            <VideoPlayer videoSource={currentVideo} />
            <ChatBot hasVideo={!!currentVideo} />
          </div>
        </div>
      </main>

      <footer className={styles.appFooter}>
        <p>&copy; 2024 Video Analysis Platform. AI-powered video insights.</p>
      </footer>
    </div>
  );
}