import React from 'react';
import './globals.css';
import { AuthProvider } from '../contexts/AuthContext';

export const metadata = { title: 'Neighborhood Library Hub' };

export default function RootLayout({ children }: { children: React.ReactNode }) {
  return (
    <html lang="en">
      <body className="antialiased min-h-screen bg-gray-50 text-gray-900">
        <AuthProvider>{children}</AuthProvider>
      </body>
    </html>
  );
}
