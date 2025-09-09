# Video Analysis Platform - Next.js Frontend

A Next.js TypeScript application for video analysis with AI-powered chat functionality.

## Features

- **Video Upload**: Upload video files (max 3 minutes) or paste video URLs
- **Video Player**: Full-featured video player with:
  - Play/pause controls
  - Progress bar with seek functionality
  - Volume control
  - Playback speed adjustment (0.25x to 2x)
  - Fullscreen mode
- **AI Chat Bot**: Interactive chatbot interface for video analysis (ready for backend integration)
- **Responsive Design**: Mobile-friendly layout with CSS Modules

## Project Structure

```
frontend-nextjs/
├── src/
│   ├── app/
│   │   ├── layout.tsx         (Root layout)
│   │   ├── page.tsx           (Home page)
│   │   ├── page.module.css    (Page styles)
│   │   └── globals.css        (Global styles)
│   ├── components/
│   │   ├── VideoUpload/
│   │   │   ├── VideoUpload.tsx
│   │   │   └── VideoUpload.module.css
│   │   ├── VideoPlayer/
│   │   │   ├── VideoPlayer.tsx
│   │   │   └── VideoPlayer.module.css
│   │   └── ChatBot/
│   │       ├── ChatBot.tsx
│   │       └── ChatBot.module.css
│   └── types/
│       └── index.ts           (TypeScript definitions)
├── public/
├── package.json
├── tsconfig.json
├── next.config.js
└── README.md
```

## Getting Started

### Prerequisites

- Node.js (v18 or higher)
- npm or yarn

### Installation

1. Navigate to the frontend directory:
   ```bash
   cd frontend-nextjs
   ```

2. Install dependencies:
   ```bash
   npm install
   ```

3. Start the development server:
   ```bash
   npm run dev
   ```

4. Open your browser and visit `http://localhost:3000`

### Available Scripts

- `npm run dev` - Start development server (port 3000)
- `npm run build` - Build for production
- `npm run start` - Start production server
- `npm run lint` - Run Next.js linter

## Usage

1. **Upload Video**: Click "Choose file" to upload a video (max 3 minutes) or paste a video URL
2. **Play Video**: The video will appear in the player with full controls
3. **Chat with AI**: Use the chatbot to ask questions about the video (backend integration required)

## Key Next.js Features Used

- **App Router** - Modern routing system with `src/app` directory
- **Client Components** - `'use client'` directive for interactive components
- **CSS Modules** - Scoped styling with `.module.css` files
- **TypeScript** - Full TypeScript support with proper path aliases (`@/`)
- **Built-in Optimization** - Automatic code splitting and optimization

## Backend Integration Notes

The chatbot is ready for backend integration. The chat component:
- Sends user messages via the `handleSendMessage` function
- Currently shows a placeholder response
- Ready to connect to your AI API endpoint
- Includes loading states and error handling

To integrate with your backend:
1. Replace the setTimeout mock in `ChatBot.tsx` with actual API calls
2. Add your AI service endpoint configuration
3. Consider using Next.js API routes (`/api/`) for backend endpoints
4. Implement proper error handling for API failures

## Tech Stack

- **Next.js 15** - React framework with App Router
- **React 19** - UI library
- **TypeScript** - Type safety and better development experience
- **CSS Modules** - Component-scoped styling
- **HTML5 Video API** - Video playback functionality

## Next.js Advantages

- **Server-Side Rendering (SSR)** - Better SEO and initial page load
- **Static Generation** - Pre-rendered pages for better performance
- **API Routes** - Built-in backend API capabilities
- **Automatic Code Splitting** - Optimized bundle sizes
- **Image Optimization** - Built-in image optimization
- **Hot Reload** - Fast development experience

## Browser Support

- Chrome (recommended)
- Firefox
- Safari
- Edge

## Deployment

The application can be deployed to:
- **Vercel** (recommended) - Zero-config deployment
- **Netlify** - Static site hosting
- **AWS Amplify** - Full-stack deployment
- **Any Node.js hosting** - Using `npm run build` and `npm start`

## Contributing

1. Follow the Next.js App Router conventions
2. Use TypeScript for type safety
3. Use CSS Modules for component styling
4. Place client components in `/src/components/`
5. Follow the established naming conventions