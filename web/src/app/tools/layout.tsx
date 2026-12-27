import type { Metadata } from "next";
import { readFileSync } from "node:fs";
import { join } from "node:path";
import { CrawlerOnly } from "@/lib/seo-snapshot";

export const metadata: Metadata = {
  title: "Hot AI Tools — Trending AI Repos, Models & Packages | AI Briefing",
  description: "The most-starred AI tools, libraries, and GitHub repos from the past week — ranked by developer momentum.",
  alternates: { canonical: "https://aibriefing.dev/tools/" },
  openGraph: {
    title: "Hot AI Tools — Trending AI Repos, Models & Packages | AI Briefing",
    description: "The most-starred AI tools, libraries, and GitHub repos from the past week — ranked by developer momentum.",
    url: "https://aibriefing.dev/tools/",
    siteName: "AI Briefing",
    type: "website",
    images: [{ url: "/og.png", width: 1200, height: 630 }],
  },
};

const jsonLd = {
  "@context": "https://schema.org",
  "@type": "CollectionPage",
  "name": "Trending AI Tools & Packages",
  "description": "Most-starred AI tools, libraries, and GitHub repos ranked by developer momentum.",
  "url": "https://aibriefing.dev/tools/",
  "isPartOf": { "@type": "WebSite", "name": "AI Briefing", "url": "https://aibriefing.dev" },
};

// The page renders "Loading..." until its data arrives, so crawlers saw no
// tools at all. List them from the build-time hot_tools.json.
const SECTIONS: [string, string][] = [
  ["hf_models", "Trending Hugging Face models"], ["hf_spaces", "Trending Hugging Face Spaces"],
  ["docker", "Most-pulled Docker images"], ["pypi", "Trending PyPI packages"], ["npm", "Trending npm packages"],
];
type Tool = { name?: string; id?: string; url?: string; description?: string };
function loadTools(): [string, Tool[]][] {
  try {
    const d = JSON.parse(readFileSync(join(process.cwd(), "..", "docs", "data", "hot_tools.json"), "utf8"));
    return SECTIONS.map(([k, label]) => [label, (d[k] ?? []) as Tool[]]);
  } catch {
    return [];
  }
}

export default function ToolsLayout({ children }: { children: React.ReactNode }) {
  return (
    <>
      <script type="application/ld+json" dangerouslySetInnerHTML={{ __html: JSON.stringify(jsonLd) }} />
      <CrawlerOnly>
        <h1>Hot AI Tools: Trending AI Repos, Models &amp; Packages</h1>
        <p>The AI tools, libraries and models developers are picking up right now: fast-rising GitHub repos, trending Hugging Face models, and the most-pulled Docker images and PyPI and npm packages for LLMs, agents and inference. Refreshed daily.</p>
        {loadTools().map(([label, tools]) => tools.length > 0 && (
          <section key={label}>
            <h2>{label}</h2>
            <ul>
              {tools.map((t, i) => (
                <li key={t.url || i}>{t.url ? <a href={t.url}>{t.name || t.id}</a> : (t.name || t.id)}{t.description ? ` — ${t.description}` : ""}</li>
              ))}
            </ul>
          </section>
        ))}
      </CrawlerOnly>
      {children}
    </>
  );
}
