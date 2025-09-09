'use client';

import React, { useRef, useState, useEffect } from 'react';
import type { VideoSource, VideoPlayerControls } from '@/types';
import styles from './VideoPlayer.module.css';

interface VideoPlayerProps {
  videoSource: VideoSource | null;
}

const VideoPlayer: React.FC<VideoPlayerProps> = ({ videoSource }) => {
  const videoRef = useRef<HTMLVideoElement>(null);
  const [controls, setControls] = useState<VideoPlayerControls>({
    isPlaying: false,
    currentTime: 0,
    duration: 0,
    volume: 1,
    playbackRate: 1
  });
  const [showControls, setShowControls] = useState(true);

  useEffect(() => {
    const video = videoRef.current;
    if (!video) return;

    const updateTime = () => {
      setControls(prev => ({
        ...prev,
        currentTime: video.currentTime,
        duration: video.duration || 0
      }));
    };

    const updatePlayState = () => {
      setControls(prev => ({
        ...prev,
        isPlaying: !video.paused
      }));
    };

    video.addEventListener('timeupdate', updateTime);
    video.addEventListener('loadedmetadata', updateTime);
    video.addEventListener('play', updatePlayState);
    video.addEventListener('pause', updatePlayState);

    return () => {
      video.removeEventListener('timeupdate', updateTime);
      video.removeEventListener('loadedmetadata', updateTime);
      video.removeEventListener('play', updatePlayState);
      video.removeEventListener('pause', updatePlayState);
    };
  }, [videoSource]);

  const togglePlayPause = () => {
    const video = videoRef.current;
    if (!video) return;

    if (video.paused) {
      video.play();
    } else {
      video.pause();
    }
  };

  const handleSeek = (e: React.ChangeEvent<HTMLInputElement>) => {
    const video = videoRef.current;
    if (!video) return;

    const time = parseFloat(e.target.value);
    video.currentTime = time;
  };

  const handleVolumeChange = (e: React.ChangeEvent<HTMLInputElement>) => {
    const video = videoRef.current;
    if (!video) return;

    const volume = parseFloat(e.target.value);
    video.volume = volume;
    setControls(prev => ({ ...prev, volume }));
  };

  const handleSpeedChange = (speed: number) => {
    const video = videoRef.current;
    if (!video) return;

    video.playbackRate = speed;
    setControls(prev => ({ ...prev, playbackRate: speed }));
  };

  const formatTime = (seconds: number): string => {
    const mins = Math.floor(seconds / 60);
    const secs = Math.floor(seconds % 60);
    return `${mins}:${secs.toString().padStart(2, '0')}`;
  };

  const toggleFullscreen = () => {
    const video = videoRef.current;
    if (!video) return;

    if (document.fullscreenElement) {
      document.exitFullscreen();
    } else {
      video.requestFullscreen();
    }
  };

  if (!videoSource) {
    return (
      <div className={styles.videoPlayerPlaceholder}>
        <div className={styles.placeholderContent}>
          <div className={styles.placeholderIcon}>📹</div>
          <p>Upload a video or paste a video URL to start playing</p>
        </div>
      </div>
    );
  }

  return (
    <div className={styles.videoPlayerContainer}>
      <div 
        className={styles.videoWrapper}
        onMouseEnter={() => setShowControls(true)}
        onMouseLeave={() => setShowControls(true)}
      >
        <video
          ref={videoRef}
          src={videoSource.src}
          className={styles.videoElement}
          onClick={togglePlayPause}
        />
        
        {showControls && (
          <div className={styles.videoControls}>
            <div className={styles.controlsRow}>
              <button 
                className={`${styles.controlBtn} ${styles.playPause}`}
                onClick={togglePlayPause}
                title={controls.isPlaying ? 'Pause' : 'Play'}
              >
                {controls.isPlaying ? '⏸️' : '▶️'}
              </button>

              <div className={styles.timeDisplay}>
                {formatTime(controls.currentTime)} / {formatTime(controls.duration)}
              </div>

              <div className={styles.progressContainer}>
                <input
                  type="range"
                  min="0"
                  max={controls.duration || 0}
                  value={controls.currentTime}
                  onChange={handleSeek}
                  className={styles.progressSlider}
                />
              </div>

              <div className={styles.volumeContainer}>
                <span className={styles.volumeIcon}>🔊</span>
                <input
                  type="range"
                  min="0"
                  max="1"
                  step="0.1"
                  value={controls.volume}
                  onChange={handleVolumeChange}
                  className={styles.volumeSlider}
                />
              </div>

              <div className={styles.speedContainer}>
                <select 
                  value={controls.playbackRate} 
                  onChange={(e) => handleSpeedChange(parseFloat(e.target.value))}
                  className={styles.speedSelect}
                >
                  <option value={0.25}>0.25x</option>
                  <option value={0.5}>0.5x</option>
                  <option value={0.75}>0.75x</option>
                  <option value={1}>1x</option>
                  <option value={1.25}>1.25x</option>
                  <option value={1.5}>1.5x</option>
                  <option value={2}>2x</option>
                </select>
              </div>

              <button 
                className={`${styles.controlBtn} ${styles.fullscreen}`}
                onClick={toggleFullscreen}
                title="Fullscreen"
              >
                ⛶
              </button>
            </div>
          </div>
        )}
      </div>
    </div>
  );
};

export default VideoPlayer;