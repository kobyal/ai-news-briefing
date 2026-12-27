import type { Metadata } from "next";
import { Inter, Space_Grotesk } from "next/font/google";
import Script from "next/script";
import "./globals.css";
import { LangProvider } from "@/context/LangContext";
import { SwipeNavigator } from "@/components/SwipeNavigator";
import { AnalyticsEvents } from "@/components/AnalyticsEvents";

const GA_ID = "G-9XQE5GN7FT";

const inter = Inter({ subsets: ["latin"], variable: "--font-inter" });
const spaceGrotesk = Space_Grotesk({
  subsets: ["latin"],
  variable: "--font-display",
  weight: ["500", "600", "700"],
});

export const metadata: Metadata = {
  metadataBase: new URL("https://aibriefing.dev"),
  // Homepage / default title — targets the head terms a daily AI-news site
  // should own ("AI news today", "AI briefing"). Section and story pages set
  // their own titles (story pages append " — AI Briefing" branding directly,
  // see story/[id]/page.tsx).
  // Brand first: "ai briefing" is a top query (GSC 2026-12: pos 6.6, 0 clicks).
  title: "AI Briefing — Daily AI News Today: OpenAI, Anthropic, Google & More",
  description:
    "AI Briefing is a free daily AI news briefing: the day's most important model releases, research, funding and product launches from OpenAI, Anthropic, Google DeepMind, Meta and more, in English and Hebrew.",
  // Without an explicit canonical, WhatsApp/iMessage/Slack unfurlers were
  // showing the CloudFront origin (d2p40aowelo4td.cloudfront.net) when the
  // user shared an aibriefing.dev/story?id=… link — they fall back to the
  // origin URL when no og:url / canonical is present.
  alternates: {
    canonical: "/",
    languages: {
      en: "https://aibriefing.dev/",
      he: "https://aibriefing.dev/he/",
    },
  },
  openGraph: {
    title: "AI Briefing — Daily AI News Today",
    description: "The day's most important AI news in one briefing — releases, research and launches from OpenAI, Anthropic, Google DeepMind, Meta and more.",
    url: "https://aibriefing.dev",
    siteName: "AI Briefing",
    type: "website",
    images: [{ url: "/og.png", width: 1200, height: 630, alt: "AI Briefing" }],
  },
  twitter: {
    card: "summary_large_image",
    title: "AI Briefing — Daily AI News Today",
    description: "The day's most important AI news in one briefing — releases, research and launches from OpenAI, Anthropic, Google DeepMind, Meta and more.",
    images: ["/og.png"],
  },
};

export default function RootLayout({
  children,
}: {
  children: React.ReactNode;
}) {
  return (
    <html lang="en" suppressHydrationWarning>
      <head>
        <link rel="alternate" type="application/rss+xml" title="AI Briefing" href="/feed.xml" />
        <link rel="alternate" type="application/feed+json" title="AI Briefing" href="/feed.json" />
        <script
          type="application/ld+json"
          dangerouslySetInnerHTML={{ __html: JSON.stringify({
            "@context": "https://schema.org",
            "@graph": [
              {
                "@type": "WebSite",
                "@id": "https://aibriefing.dev/#website",
                "name": "AI Briefing",
                "alternateName": ["aibriefing.dev", "AI Daily Briefing"],
                "url": "https://aibriefing.dev",
                "inLanguage": ["en", "he"],
                "publisher": { "@id": "https://aibriefing.dev/#organization" },
                "description": "Your daily digest of AI news from Anthropic, OpenAI, Google, and more",
              },
              {
                "@type": "NewsMediaOrganization",
                "@id": "https://aibriefing.dev/#organization",
                "name": "AI Briefing",
                "sameAs": ["https://blog.aibriefing.dev"],
                "url": "https://aibriefing.dev",
                "description": "Daily AI intelligence for developers, founders, investors, and technical leaders.",
                "logo": {
                  "@type": "ImageObject",
                  "url": "https://aibriefing.dev/og.png",
                  "width": 1200,
                  "height": 630,
                },
                "knowsAbout": ["Artificial Intelligence", "Machine Learning", "Large Language Models", "AI Research"],
              },
            ],
          }) }}
        />
        <Script src={`https://www.googletagmanager.com/gtag/js?id=${GA_ID}`} strategy="afterInteractive" />
        <Script id="ga4-init" strategy="afterInteractive">{`
          window.dataLayer = window.dataLayer || [];
          function gtag(){dataLayer.push(arguments);}
          gtag('js', new Date());
          gtag('config', '${GA_ID}');
        `}</Script>
      </head>
      <body className={`${inter.variable} ${spaceGrotesk.variable} ${inter.className} min-h-screen flex flex-col`}>
        <LangProvider>
          <SwipeNavigator />
          <AnalyticsEvents />
          {children}
        </LangProvider>
      </body>
    </html>
  );
}
