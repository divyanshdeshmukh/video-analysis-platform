import type { Metadata } from 'next'
import './globals.css'

export const metadata: Metadata = {
  title: 'Video Analysis Platform',
  description: 'AI-powered video analysis with interactive chat functionality',
}

export default function RootLayout({
  children,
}: {
  children: React.ReactNode
}) {
  return (
    <html lang="en">
      <body>{children}</body>
    </html>
  )
}