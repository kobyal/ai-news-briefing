import type { Metadata } from "next";
import { CrawlerOnly, loadLatestSnapshot } from "@/lib/seo-snapshot";
import { HotTopicsCrawler } from "@/components/briefing/HotTopics";
import { PULSE_TAB } from "@/lib/pulse-tab";
import PulseClient from "./PulseClient";

const title = "What the AI Community Is Talking About Today — AI Briefing";
const description = "Today's hot AI topics from builder WhatsApp groups, LinkedIn and X, what people are saying, and this week's notable AI events.";

export const metadata: Metadata = {
  title,
  description,
  alternates: { canonical: `https://aibriefing.dev${PULSE_TAB.href}` },
  openGraph: {
    title,
    description,
    url: `https://aibriefing.dev${PULSE_TAB.href}`,
    siteName: "AI Briefing",
    type: "website",
    images: [{ url: "/og.png", width: 1200, height: 630 }],
  },
};

export default function PulsePage() {
  const hot = loadLatestSnapshot().hot;
  return (
    <>
      {hot.length > 0 && (
        <CrawlerOnly>
          <HotTopicsCrawler topics={hot} />
        </CrawlerOnly>
      )}
      <PulseClient />
    </>
  );
}
