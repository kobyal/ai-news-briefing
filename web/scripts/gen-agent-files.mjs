// Build-time generator for the agent-facing files (2026-12-27 agent-readiness).
//
// Runs as part of the npm `prebuild` step, after gen-news-sitemap.mjs, so it
// regenerates on every `next build` (the daily local-cycle.sh frontend build
// runs after publish_data.py has written docs/data/<date>.json). Output, all
// under web/public/ (gitignored) → served from the site root:
//   llms.txt        — site guide for LLMs: today's edition, data endpoints, feeds
//   llms-full.txt   — today's full briefing as markdown
//   feed.xml        — RSS 2.0, one item per story, last FEED_DAYS editions
//   feed.json       — JSON Feed 1.1, same items
//   <date>.md       — every edition in archive.json as markdown

import { readFileSync, writeFileSync, existsSync } from "node:fs";
import { join, dirname } from "node:path";
import { fileURLToPath } from "node:url";

const BASE = "https://aibriefing.dev";
const BLOG = "https://blog.aibriefing.dev";
const FEED_DAYS = 7;

const __dirname = dirname(fileURLToPath(import.meta.url));
const DATA = join(__dirname, "..", "..", "docs", "data");
const PUB = join(__dirname, "..", "public");

const readJson = (p) => JSON.parse(readFileSync(p, "utf8"));

function xmlEscape(s) {
  return String(s ?? "")
    .replace(/&/g, "&amp;")
    .replace(/</g, "&lt;")
    .replace(/>/g, "&gt;")
    .replace(/"/g, "&quot;")
    .replace(/'/g, "&apos;");
}

function urlsOf(item) {
  const u = item.urls;
  return Array.isArray(u) ? u.filter(Boolean) : u ? [u] : [];
}

// "2026-12-27" → "Sunday, December 27, 2026"
function longDate(date) {
  return new Date(`${date}T12:00:00Z`).toLocaleDateString("en-US", {
    weekday: "long", year: "numeric", month: "long", day: "numeric", timeZone: "UTC",
  });
}

function loadDay(date) {
  const p = join(DATA, `${date}.json`);
  if (!existsSync(p)) return null;
  const d = readJson(p);
  return { date, tldr: d.briefing?.tldr ?? [], items: d.briefing?.news_items ?? [] };
}

function editionMarkdown(day) {
  const out = [
    `# AI Briefing — ${longDate(day.date)}`,
    "",
    `Source: ${BASE}/${day.date}/ · JSON: ${BASE}/data/${day.date}.json`,
    "",
  ];
  if (day.tldr.length) {
    out.push("## TL;DR", "", ...day.tldr.map((t) => `- ${t}`), "");
  }
  out.push("## Stories", "");
  for (const it of day.items) {
    out.push(`### ${it.headline}`, "");
    const meta = [it.vendor, it.published_date].filter(Boolean).join(" · ");
    if (meta) out.push(`*${meta}*`, "");
    if (it.summary) out.push(it.summary, "");
    if (it.detail) out.push(it.detail, "");
    if (it.story_id) out.push(`Story page: ${BASE}/story/${it.story_id}/`);
    for (const u of urlsOf(it)) out.push(`Source: ${u}`);
    out.push("");
  }
  return out.join("\n");
}

function feedItems(days) {
  return days.flatMap((day) =>
    day.items.filter((it) => it.story_id && it.headline).map((it) => ({
      id: `${BASE}/story/${it.story_id}/`,
      url: `${BASE}/story/${it.story_id}/`,
      title: it.headline,
      summary: it.summary ?? "",
      date: new Date(`${day.date}T05:00:00Z`),
      vendor: it.vendor ?? "",
      source: urlsOf(it)[0] ?? "",
      image: it.og_image ?? "",
    })),
  );
}

function rss(items) {
  const entries = items.map((i) => `    <item>
      <title>${xmlEscape(i.title)}</title>
      <link>${i.url}</link>
      <guid isPermaLink="true">${i.url}</guid>
      <pubDate>${i.date.toUTCString()}</pubDate>
${i.vendor ? `      <category>${xmlEscape(i.vendor)}</category>\n` : ""}      <description>${xmlEscape(i.summary)}</description>
    </item>`).join("\n");
  return `<?xml version="1.0" encoding="UTF-8"?>
<rss version="2.0" xmlns:atom="http://www.w3.org/2005/Atom">
  <channel>
    <title>AI Briefing — daily AI news</title>
    <link>${BASE}/</link>
    <atom:link href="${BASE}/feed.xml" rel="self" type="application/rss+xml" />
    <description>The day's most important AI news, published daily.</description>
    <language>en</language>
    <lastBuildDate>${new Date().toUTCString()}</lastBuildDate>
${entries}
  </channel>
</rss>
`;
}

function jsonFeed(items) {
  return JSON.stringify({
    version: "https://jsonfeed.org/version/1.1",
    title: "AI Briefing — daily AI news",
    home_page_url: `${BASE}/`,
    feed_url: `${BASE}/feed.json`,
    description: "The day's most important AI news, published daily.",
    language: "en",
    items: items.map((i) => ({
      id: i.id,
      url: i.url,
      title: i.title,
      summary: i.summary,
      date_published: i.date.toISOString(),
      ...(i.source && { external_url: i.source }),
      ...(i.image && { image: i.image }),
      ...(i.vendor && { tags: [i.vendor] }),
    })),
  }, null, 2);
}

function llmsTxt(today, dates, libraryCount) {
  const recent = dates.slice(0, 7).map((d) => `- ${longDate(d)}: ${BASE}/${d}/ · ${BASE}/${d}.md · ${BASE}/data/${d}.json`);
  return `# AI Briefing

> Daily intelligence on the AI industry for developers, founders, investors, and technical leaders.

AI Briefing is a daily news service covering the full AI ecosystem: labs, infrastructure, hardware, finance, law, policy, open source, and the industries being disrupted. Published daily at ${BASE}

Latest edition: ${longDate(today.date)} (${today.items.length} stories) — ${BASE}/${today.date}/
Full text of the latest edition: ${BASE}/llms-full.txt

## Machine-readable

- Latest edition (JSON): ${BASE}/data/latest.json
- Edition by date (JSON): ${BASE}/data/{YYYY-MM-DD}.json
- Edition by date (Markdown): ${BASE}/{YYYY-MM-DD}.md
- List of edition dates: ${BASE}/data/archive.json
- Library index (JSON): ${BASE}/data/library.json
- RSS feed: ${BASE}/feed.xml
- JSON Feed: ${BASE}/feed.json
- Sitemaps: ${BASE}/sitemap.xml · ${BASE}/news-sitemap.xml

## Recent editions

${recent.join("\n")}

## Content

- **Daily stories** — ${BASE}/stories
  Curated AI news with editorial summaries: Anthropic, OpenAI, Google DeepMind, Meta AI, Mistral, xAI, and the broader ecosystem.
- **Editorial** — ${BASE}/main
  Analysis of the defining AI theme, with several analytical lenses and featured stories.
- **Community** — ${BASE}/community
  Hacker News threads, Reddit discussions, X posts and AI events.
- **Media** — ${BASE}/media
  AI videos and podcasts from labs, researchers, and creators.
- **Tools** — ${BASE}/tools
  Trending AI libraries, frameworks, and GitHub repos.
- **Library** — ${BASE}/library
  ${libraryCount} long-form write-ups of conference talks and keynotes (AWS re:Invent, AWS Summits, and more), in English and Hebrew.
- **Blog** — ${BLOG}/ (RSS: ${BLOG}/rss.xml)
  Engineering posts about building with AI.
- **Archive** — ${BASE}/archive
- **Search** — ${BASE}/search

## Story pages

Each story is at ${BASE}/story/{story_id}/ with a headline, summary, detail, source URLs, vendor, and date. Story ids are in the edition JSON (\`briefing.news_items[].story_id\`).

## Languages

English and Hebrew. Hebrew pages are under ${BASE}/he/.
`;
}

function main() {
  const dates = readJson(join(DATA, "archive.json")).dates ?? [];
  const days = dates.map(loadDay).filter(Boolean);
  if (!days.length) {
    console.warn("gen-agent-files: no edition JSON found — skipping");
    return;
  }
  const today = days[0];

  let libraryCount = 0;
  try {
    libraryCount = (readJson(join(DATA, "library.json")).collections ?? [])
      .reduce((n, c) => n + (c.items?.length ?? 0), 0);
  } catch {}

  for (const day of days) writeFileSync(join(PUB, `${day.date}.md`), editionMarkdown(day));
  writeFileSync(join(PUB, "llms-full.txt"), editionMarkdown(today));
  writeFileSync(join(PUB, "llms.txt"), llmsTxt(today, days.map((d) => d.date), libraryCount));
  const items = feedItems(days.slice(0, FEED_DAYS));
  writeFileSync(join(PUB, "feed.xml"), rss(items));
  writeFileSync(join(PUB, "feed.json"), jsonFeed(items));
  console.log(`gen-agent-files: llms.txt, llms-full.txt, feed.xml/json (${items.length} items), ${days.length} edition .md files`);
}

main();
