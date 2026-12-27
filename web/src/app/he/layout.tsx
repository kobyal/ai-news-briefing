import type { Metadata } from "next";
import { LangProvider } from "@/context/LangContext";

export const metadata: Metadata = {
  title: "AI Briefing — מודיעין AI יומי",
  description:
    "הסיכום היומי של חדשות ה-AI החשובות ביותר מ-Anthropic, OpenAI, Google ועוד — לתעשייה, מפתחים, מייסדים ומשקיעים.",
  alternates: {
    canonical: "https://aibriefing.dev/he/",
    languages: {
      en: "https://aibriefing.dev/",
      he: "https://aibriefing.dev/he/",
    },
  },
  openGraph: {
    title: "AI Briefing — מודיעין AI יומי",
    description:
      "הסיכום היומי של חדשות ה-AI החשובות ביותר מ-Anthropic, OpenAI, Google ועוד.",
    url: "https://aibriefing.dev/he/",
    siteName: "AI Briefing",
    locale: "he_IL",
    type: "website",
    images: [{ url: "/og.png", width: 1200, height: 630, alt: "AI Briefing" }],
  },
  twitter: {
    card: "summary_large_image",
    title: "AI Briefing — מודיעין AI יומי",
    description:
      "הסיכום היומי של חדשות ה-AI החשובות ביותר מ-Anthropic, OpenAI, Google ועוד.",
    images: ["/og.png"],
  },
};

export default function HeLayout({ children }: { children: React.ReactNode }) {
  // The root <html> is lang="en" (one root layout for the whole static export):
  // mark the Hebrew subtree, and flip <html lang> for crawlers that run JS.
  // dir stays per-component (each sets its own rtl) so the shared header/grid
  // layout doesn't mirror.
  return (
    <LangProvider initialLang="he">
      <script dangerouslySetInnerHTML={{ __html: "document.documentElement.lang='he'" }} />
      <div lang="he">{children}</div>
    </LangProvider>
  );
}
