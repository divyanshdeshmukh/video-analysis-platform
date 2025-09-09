'use client';

import React, { useState, useRef, useEffect } from 'react';
import type { ChatMessage } from '@/types';
import styles from './ChatBot.module.css';

interface ChatBotProps {
  hasVideo: boolean;
}

const ChatBot: React.FC<ChatBotProps> = ({ hasVideo }) => {
  const [messages, setMessages] = useState<ChatMessage[]>([
    {
      id: '1',
      type: 'bot',
      content: hasVideo 
        ? 'Hi! I can help you analyze and answer questions about your video. What would you like to know?'
        : 'Hi! Please upload a video first, then I can help you analyze it and answer questions about it.',
      timestamp: new Date()
    }
  ]);
  const [inputMessage, setInputMessage] = useState('');
  const [isLoading, setIsLoading] = useState(false);
  const messagesEndRef = useRef<HTMLDivElement>(null);
  const inputRef = useRef<HTMLInputElement>(null);

  const scrollToBottom = () => {
    messagesEndRef.current?.scrollIntoView({ behavior: 'smooth' });
  };

  useEffect(() => {
    scrollToBottom();
  }, [messages]);

  useEffect(() => {
    // Update the initial bot message when video status changes
    setMessages([{
      id: '1',
      type: 'bot',
      content: hasVideo 
        ? 'Hi! I can help you analyze and answer questions about your video. What would you like to know?'
        : 'Hi! Please upload a video first, then I can help you analyze it and answer questions about it.',
      timestamp: new Date()
    }]);
  }, [hasVideo]);

  const handleSendMessage = async () => {
    if (!inputMessage.trim() || !hasVideo) return;

    const userMessage: ChatMessage = {
      id: Date.now().toString(),
      type: 'user',
      content: inputMessage.trim(),
      timestamp: new Date()
    };

    setMessages(prev => [...prev, userMessage]);
    setInputMessage('');
    setIsLoading(true);

    // Simulate API call delay - replace this with actual API call later
    setTimeout(() => {
      const botResponse: ChatMessage = {
        id: (Date.now() + 1).toString(),
        type: 'bot',
        content: 'I understand your question about the video. However, I need to be connected to an AI service to analyze the video content. This will be implemented by the backend team.',
        timestamp: new Date()
      };
      
      setMessages(prev => [...prev, botResponse]);
      setIsLoading(false);
    }, 1500);
  };

  const handleKeyPress = (e: React.KeyboardEvent) => {
    if (e.key === 'Enter' && !e.shiftKey) {
      e.preventDefault();
      handleSendMessage();
    }
  };

  const formatTime = (date: Date): string => {
    return date.toLocaleTimeString([], { hour: '2-digit', minute: '2-digit' });
  };

  return (
    <div className={styles.chatbotContainer}>
      <div className={styles.chatbotHeader}>
        <h3>Video Assistant</h3>
        <div className={`${styles.statusIndicator} ${hasVideo ? styles.active : styles.inactive}`}>
          {hasVideo ? 'Ready to help' : 'Waiting for video'}
        </div>
      </div>

      <div className={styles.messagesContainer}>
        {messages.map((message) => (
          <div key={message.id} className={`${styles.message} ${styles[message.type]}`}>
            <div className={styles.messageContent}>
              {message.content}
            </div>
            <div className={styles.messageTime}>
              {formatTime(message.timestamp)}
            </div>
          </div>
        ))}
        
        {isLoading && (
          <div className={`${styles.message} ${styles.bot}`}>
            <div className={styles.messageContent}>
              <div className={styles.typingIndicator}>
                <span></span>
                <span></span>
                <span></span>
              </div>
            </div>
          </div>
        )}
        
        <div ref={messagesEndRef} />
      </div>

      <div className={styles.inputContainer}>
        <input
          ref={inputRef}
          type="text"
          value={inputMessage}
          onChange={(e) => setInputMessage(e.target.value)}
          onKeyPress={handleKeyPress}
          placeholder={hasVideo ? 'Ask me anything about your video...' : 'Upload a video to start chatting'}
          disabled={!hasVideo || isLoading}
          className={styles.messageInput}
        />
        <button
          onClick={handleSendMessage}
          disabled={!inputMessage.trim() || !hasVideo || isLoading}
          className={styles.sendButton}
          title="Send message"
        >
          ➤
        </button>
      </div>
    </div>
  );
};

export default ChatBot;