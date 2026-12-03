import type { Metadata } from 'next';
import './globals.css';
import { ThemeProvider } from '@/context/ThemeContext';

export const dynamic = 'force-dynamic';

export const metadata: Metadata = {
  title: 'Aarka AI — Advanced Conversational Intelligence',
  description:
    'Aarka AI — High-precision conversational AI powered by multi-model reasoning, institutional finance, and live code synthesis.',
  icons: {
    icon: '/favicon.ico',
  },
  openGraph: {
    title: 'Aarka AI',
    description: 'High-precision conversational AI powered by multi-model reasoning.',
    siteName: 'Aarka AI',
    type: 'website',
  },
  twitter: {
    card: 'summary',
    title: 'Aarka AI',
    description: 'High-precision conversational AI powered by multi-model reasoning.',
  },
};

export default function RootLayout({
  children,
}: {
  children: React.ReactNode;
}) {
  return (
    <html lang="en" className="light" data-theme="light" suppressHydrationWarning>
      <head>
        <link rel="preconnect" href="https://fonts.googleapis.com" />
        <link rel="preconnect" href="https://fonts.gstatic.com" crossOrigin="anonymous" />
        <link
          href="https://fonts.googleapis.com/css2?family=Inter:wght@400;500;600;700&family=JetBrains+Mono:wght@400;500;600&family=Plus+Jakarta+Sans:wght@400;500;600;700;800&display=swap"
          rel="stylesheet"
        />
      </head>
      <body className="font-sans light bg-[var(--bg-primary)] text-[var(--text-primary)] antialiased min-h-screen overflow-hidden" data-theme="light" suppressHydrationWarning>
        {/* Pre-hydration script to permanently enforce light theme and reset any old dark cache */}
        <script
          dangerouslySetInnerHTML={{
            __html: `(function(){try{localStorage.setItem('aarka-theme','light');localStorage.setItem('aarkaa-theme','light');var d=document.documentElement;var b=document.body;d.classList.remove('dark');d.classList.add('light');d.setAttribute('data-theme','light');if(b){b.classList.remove('dark');b.classList.add('light');b.setAttribute('data-theme','light')}}catch(e){}})();`,
          }}
        />
        <ThemeProvider>
          {children}
        </ThemeProvider>
      </body>
    </html>
  );
}
