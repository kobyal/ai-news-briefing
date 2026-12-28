import { readFileSync, readdirSync } from "node:fs";
import { join } from "node:path";
import type { HotTopic } from "@/lib/types";
import { getDomain } from "@/lib/utils";

export interface SeoStory {
  story_id?: string;
  headline?: string;
  summary?: string;
  vendor?: string;
  headline_he?: string;
  summary_he?: string;
}

export interface SeoSnapshot {
  date: string;
  tldr: string[];
  tldr_he: string[];
  stories: SeoStory[];
  hot: HotTopic[];
}

// Read the latest daily JSON at build time so the static HTML contains
// today's headlines + summaries — Bing, GPTBot, ClaudeBot, Perplexity,
// and other crawlers that don't execute JS otherwise see only the
// "Loading..." spinner emitted by the client component below.
// With `date`, reads only that edition (the /[date]/ pages).
export function loadLatestSnapshot(date?: string): SeoSnapshot {
  try {
    const dataDir = join(process.cwd(), "..", "docs", "data");
    const files = readdirSync(dataDir)
      .filter((f) => date ? f === `${date}.json` : /^\d{4}-\d{2}-\d{2}\.json$/.test(f))
      .sort()
      .reverse();
    for (const f of files) {
      try {
        const raw = JSON.parse(readFileSync(join(dataDir, f), "utf8")) as {
          date?: string;
          briefing?: { tldr?: string[]; news_items?: SeoStory[] };
          briefing_he?: { tldr_he?: string[] };
          hot?: HotTopic[];
        };
        const stories = raw.briefing?.news_items || [];
        if (stories.length > 0) {
          return {
            date: raw.date || f.replace(/\.json$/, ""),
            tldr: raw.briefing?.tldr || [],
            tldr_he: raw.briefing_he?.tldr_he || [],
            stories,
            hot: raw.hot || [],
          };
        }
      } catch {
        /* try next file */
      }
    }
  } catch {
    /* fall through */
  }
  return { date: "", tldr: [], tldr_he: [], stories: [], hot: [] };
}

// Off-screen but in the DOM so search/AI crawlers can read it. The same
// headlines + summaries become visible once the client component hydrates
// and renders <BriefingPage> — so this is progressive enhancement of the
// same content, not cloaking.
export function SeoSnapshotBlock({ snapshot, lang = "en", title }: { snapshot: SeoSnapshot; lang?: "en" | "he"; title?: string }) {
  if (snapshot.stories.length === 0) return null;
  const isHe = lang === "he";
  const t = isHe
    ? {
        h1: "AI Briefing — מודיעין AI יומי",
        intro:
          "הסיכום היומי של החדשות החשובות ביותר ב-AI: פריצות דרך, השקות, מימון ורגולציה — לתעשייה, מפתחים, מייסדים ומשקיעים.",
        tldrLabel: "תקציר",
        hotLabel: "על מה מדברים היום",
        storiesLabel: "הסיפורים של היום",
        vendorLabel: "ספק",
      }
    : {
        h1: "AI News Today — Your Daily AI Briefing",
        intro:
          "The day's most important AI news: breakthroughs, releases, funding, and policy — curated for developers, founders, and investors.",
        tldrLabel: "TL;DR",
        hotLabel: "What's hot today",
        storiesLabel: "Today's Stories",
        vendorLabel: "Vendor",
      };
  const tldrList = isHe ? snapshot.tldr_he : snapshot.tldr;
  const pickHeadline = (s: SeoStory) => (isHe && s.headline_he) ? s.headline_he : s.headline;
  const pickSummary  = (s: SeoStory) => (isHe && s.summary_he)  ? s.summary_he  : s.summary;
  return (
    <div
      aria-hidden="true"
      lang={lang}
      dir={isHe ? "rtl" : "ltr"}
      style={{
        position: "absolute",
        left: -9999,
        top: -9999,
        width: 1,
        height: 1,
        overflow: "hidden",
      }}
    >
      <h1>{title ?? t.h1}</h1>
      {snapshot.date && (
        <p>
          <time dateTime={snapshot.date}>{snapshot.date}</time>
        </p>
      )}
      <p>{t.intro}</p>
      {tldrList.length > 0 && (
        <section>
          <h2>{t.tldrLabel}</h2>
          <ul>
            {tldrList.map((line, i) => (
              <li key={i}>{line}</li>
            ))}
          </ul>
        </section>
      )}
      {snapshot.hot.length > 0 && (
        <section>
          <h2>🔥 {t.hotLabel}</h2>
          <ul>
            {snapshot.hot.slice(0, 8).map((h) => (
              <li key={h.topic}>
                {(isHe && h.topic_he) || h.topic}
                {h.links.slice(0, 2).map((l) => (
                  <span key={l.url}> <a href={l.url} rel="noopener noreferrer">{getDomain(l.url)}</a></span>
                ))}
              </li>
            ))}
          </ul>
        </section>
      )}
      <section>
        <h2>{t.storiesLabel}</h2>
        {snapshot.stories.map((s, i) => (
          <article key={s.story_id || i}>
            <h3>{pickHeadline(s)}</h3>
            {s.vendor && <p>{t.vendorLabel}: {s.vendor}</p>}
            {pickSummary(s) && <p>{pickSummary(s)}</p>}
          </article>
        ))}
      </section>
    </div>
  );
}

// Off-screen but in the static HTML, for crawlers and agents on pages whose
// visible content is rendered client-side (same reasoning as SeoSnapshotBlock).
export function CrawlerOnly({ children, lang }: { children: React.ReactNode; lang?: string }) {
  return (
    <div aria-hidden="true" lang={lang}
         style={{ position: "absolute", left: -9999, top: -9999, width: 1, height: 1, overflow: "hidden" }}>
      {children}
    </div>
  );
}
