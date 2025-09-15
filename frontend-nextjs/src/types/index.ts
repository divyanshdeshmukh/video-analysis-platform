/**
 * TypeScript Type Definitions for Video Analysis Platform
 * 
 * This file contains all the TypeScript interfaces and type definitions used
 * throughout the React frontend application. These types ensure type safety
 * and provide clear contracts for data structures.
 * 
 * Core Types:
 * - VideoSource: Represents a video file upload input
 * - ChatMessage: Structure for chat conversation messages
 * - VideoPlayerControls: State interface for video player controls
 * 
 * These types are used across components to maintain consistency
 * and catch type errors at compile time, improving code reliability
 * and developer experience.
 */

export interface VideoSource {
  type: 'file';
  src: string;
  file?: File;
}

export interface ChatMessage {
  id: string;
  type: 'user' | 'bot';
  content: string;
  timestamp: Date;
}

export interface VideoPlayerControls {
  isPlaying: boolean;
  currentTime: number;
  duration: number;
  volume: number;
  playbackRate: number;
}