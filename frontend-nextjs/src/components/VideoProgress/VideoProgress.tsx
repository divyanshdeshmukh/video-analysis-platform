'use client';

import React, { useState, useEffect } from 'react';
import type { VideoSource } from '@/types';
import styles from './VideoProgress.module.css';

interface VideoProgressProps {
  videoId: string;
  onAnalysisComplete: () => void;
}

interface ProgressData {
  video_id: string;
  status: string;
  stage: string;
  overall_progress: number;
  current_stage_progress: number;
  message: string;
  is_ready: boolean;
  error?: string;
}

const VideoProgress: React.FC<VideoProgressProps> = ({ videoId, onAnalysisComplete }) => {
  const [progress, setProgress] = useState<ProgressData | null>(null);
  const [isPolling, setIsPolling] = useState(true);

  useEffect(() => {
    if (!videoId || !isPolling) return;

    const pollProgress = async () => {
      try {
        const response = await fetch(`/api/video/${videoId}/progress/`);
        if (response.ok) {
          const data: ProgressData = await response.json();
          setProgress(data);

          // Stop polling if complete or error
          if (data.is_ready || data.error) {
            setIsPolling(false);
            if (data.is_ready) {
              onAnalysisComplete();
            }
          }
        }
      } catch (error) {
        console.error('Error fetching progress:', error);
      }
    };

    // Poll every 2 seconds
    const interval = setInterval(pollProgress, 2000);
    
    // Initial fetch
    pollProgress();

    return () => clearInterval(interval);
  }, [videoId, isPolling, onAnalysisComplete]);

  if (!progress) {
    return (
      <div className={styles.progressContainer}>
        <div className={styles.progressHeader}>
          <h3>Initializing Video Analysis...</h3>
        </div>
        <div className={styles.progressBar}>
          <div className={styles.progressFill} style={{ width: '0%' }} />
        </div>
      </div>
    );
  }

  const getStageDisplayName = (stage: string) => {
    const stageNames: { [key: string]: string } = {
      'validation': 'Validating Video',
      'download': 'Downloading Video',
      'audio_extraction': 'Extracting Audio',
      'transcription': 'Generating Transcript',
      'snapshots': 'Capturing Screenshots',
      'upload': 'Uploading to Cloud',
      'ai_analysis': 'AI Analysis in Progress',
      'completed': 'Analysis Complete',
      'error': 'Processing Error'
    };
    return stageNames[stage] || stage;
  };

  const getProgressColor = () => {
    if (progress.error) return '#ff4757';
    if (progress.is_ready) return '#2ed573';
    if (progress.overall_progress > 70) return '#ffa502';
    return '#3742fa';
  };

  return (
    <div className={styles.progressContainer}>
      <div className={styles.progressHeader}>
        <h3>{progress.is_ready ? '🎉 Analysis Complete!' : '🔄 Processing Video...'}</h3>
        <p className={styles.stageName}>{getStageDisplayName(progress.stage)}</p>
      </div>

      <div className={styles.progressBar}>
        <div 
          className={styles.progressFill}
          style={{ 
            width: `${progress.overall_progress}%`,
            backgroundColor: getProgressColor()
          }}
        />
        <span className={styles.progressText}>
          {progress.overall_progress}%
        </span>
      </div>

      <div className={styles.progressMessage}>
        {progress.error ? (
          <span className={styles.errorMessage}>❌ {progress.error}</span>
        ) : progress.is_ready ? (
          <span className={styles.successMessage}>
            ✅ Your video is ready! You can now ask questions about it.
          </span>
        ) : (
          <span className={styles.statusMessage}>{progress.message}</span>
        )}
      </div>

      {progress.is_ready && (
        <div className={styles.readyNotification}>
          <div className={styles.notificationContent}>
            <h4>🚀 Video Analysis Complete!</h4>
            <p>Your video has been processed and is ready for AI-powered Q&A.</p>
            <ul className={styles.features}>
              <li>✅ Transcript generated with timestamps</li>
              <li>✅ Screenshots captured every second</li>
              <li>✅ AI analysis completed</li>
              <li>✅ Ready for intelligent questions</li>
            </ul>
          </div>
        </div>
      )}

      {!progress.is_ready && !progress.error && (
        <div className={styles.processingSteps}>
          <div className={styles.stepsList}>
            <div className={`${styles.step} ${['validation', 'download'].includes(progress.stage) ? styles.active : progress.overall_progress > 15 ? styles.completed : ''}`}>
              <span className={styles.stepNumber}>1</span>
              <span className={styles.stepLabel}>Video Validation</span>
            </div>
            <div className={`${styles.step} ${['transcription'].includes(progress.stage) ? styles.active : progress.overall_progress > 35 ? styles.completed : ''}`}>
              <span className={styles.stepNumber}>2</span>
              <span className={styles.stepLabel}>Audio Transcription</span>
            </div>
            <div className={`${styles.step} ${['snapshots', 'upload'].includes(progress.stage) ? styles.active : progress.overall_progress > 70 ? styles.completed : ''}`}>
              <span className={styles.stepNumber}>3</span>
              <span className={styles.stepLabel}>Screenshot Extraction</span>
            </div>
            <div className={`${styles.step} ${progress.stage === 'ai_analysis' ? styles.active : progress.overall_progress === 100 ? styles.completed : ''}`}>
              <span className={styles.stepNumber}>4</span>
              <span className={styles.stepLabel}>AI Analysis</span>
            </div>
          </div>
        </div>
      )}
    </div>
  );
};

export default VideoProgress;