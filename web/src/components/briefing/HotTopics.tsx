import type { HotTopic } from "@/lib/types";
import { getDomain } from "@/lib/utils";

// "What's hot" — topics the AI community is talking about today (WhatsApp
// groups, LinkedIn, X), from the external drop described in shared/hot_topics.py.
// Ranked cards on /pulse/. Renders nothing when there's no file for the day.
// No hooks, so the server crawler copy (HotTopicsCrawler) shares the helpers.

const SOURCE_LABELS: Record<string, { en: string; he: string; color: string; bg: string }> = {
  whatsapp: { en: "WhatsApp groups", he: "קבוצות וואטסאפ", color: "#15803d", bg: "#f0fdf4" },
  linkedin: { en: "LinkedIn", he: "לינקדאין", color: "#0a66c2", bg: "#eff6ff" },
  x:        { en: "X", he: "X", color: "#0f0f1a", bg: "#f4f4f5" },
};

export function hotTitle(t: HotTopic, isHe: boolean): string {
  return (isHe && t.topic_he) || t.topic;
}

/** One-line "why it matters": the Hebrew summary as given, or the first one or
 *  two sentences of the English one. Hebrew view never falls back to English. */
export function hotWhy(t: HotTopic, isHe: boolean): string {
  const raw = (isHe ? t.summary_he : t.summary) || "";
  const sentences = raw.match(/[^.!?]+[.!?]+(\s|$)/g) || (raw ? [raw] : []);
  let out = sentences[0]?.trim() || "";
  if (sentences[1] && out.length + sentences[1].length < 200) out += " " + sentences[1].trim();
  return out;
}

export function hotSourceLabel(s: NonNullable<HotTopic["sources"]>[number], isHe: boolean): string | null {
  const meta = SOURCE_LABELS[s.type];
  if (!meta) return null;
  const label = isHe ? meta.he : meta.en;
  return s.count ? `${label} · ${s.count}` : label;
}

export function HotTopics({ topics, isHe }: { topics?: HotTopic[]; isHe: boolean }) {
  if (!topics?.length) return null;
  return (
    <ol className="flex flex-col gap-3" style={{ listStyle: "none", padding: 0, margin: 0 }} dir={isHe ? "rtl" : "ltr"}>
      {topics.slice(0, 8).map((t, i) => {
        const why = hotWhy(t, isHe);
        return (
          <li key={t.topic} className="flex gap-4 rounded-2xl px-4 py-4"
              style={{ background: "#fff", border: "1px solid #e8e8f0", boxShadow: "0 1px 2px rgba(15,15,26,0.04)" }}>
            <span aria-hidden="true" className="shrink-0"
                  style={{ fontSize: 34, fontWeight: 900, lineHeight: 1, color: i < 3 ? "#ea580c" : "#c4c4d4", minWidth: 32, textAlign: "center" }}>
              {t.rank ?? i + 1}
            </span>
            <div className="min-w-0 flex-1">
              <h3 style={{ margin: 0, fontSize: 16, fontWeight: 800, color: "#0f0f1a", lineHeight: 1.35 }}>
                {hotTitle(t, isHe)}
              </h3>
              {why && (
                <p style={{ margin: "6px 0 0", fontSize: 13.5, color: "#4b4b63", lineHeight: 1.55 }}>{why}</p>
              )}
              <div className="flex flex-wrap items-center gap-1.5" style={{ marginTop: 10 }}>
                {(t.sources || []).map((s) => {
                  const label = hotSourceLabel(s, isHe);
                  const meta = SOURCE_LABELS[s.type];
                  return label && (
                    <span key={s.type} style={{ fontSize: 11, fontWeight: 700, padding: "2px 9px", borderRadius: 999, color: meta.color, background: meta.bg }}>
                      {label}
                    </span>
                  );
                })}
                {t.links.slice(0, 3).map((l) => (
                  <a key={l.url} href={l.url} target="_blank" rel="noopener noreferrer" title={l.title}
                     className="hover:underline"
                     style={{ fontSize: 11, fontWeight: 600, padding: "2px 9px", borderRadius: 999, border: "1px solid #e4e4f0", color: "#4f46e5", background: "#f7f7fb", direction: "ltr" }}>
                    {getDomain(l.url)}
                  </a>
                ))}
              </div>
            </div>
          </li>
        );
      })}
    </ol>
  );
}

/** Same content as the visible cards, both languages, for the static HTML. */
export function HotTopicsCrawler({ topics }: { topics: HotTopic[] }) {
  if (!topics.length) return null;
  return (
    <>
      {([["en", "🔥 What's hot today"], ["he", "🔥 על מה מדברים היום"]] as const).map(([lang, heading]) => (
        <section key={lang} lang={lang} dir={lang === "he" ? "rtl" : "ltr"}>
          <h2>{heading}</h2>
          <ol>
            {topics.slice(0, 8).map((t) => {
              const isHe = lang === "he";
              const why = hotWhy(t, isHe);
              const srcs = (t.sources || []).map((s) => hotSourceLabel(s, isHe)).filter(Boolean);
              return (
                <li key={t.topic}>
                  <h3>{hotTitle(t, isHe)}</h3>
                  {why && <p>{why}</p>}
                  {srcs.length > 0 && <p>{srcs.join(" · ")}</p>}
                  {t.links.slice(0, 3).map((l) => (
                    <span key={l.url}> <a href={l.url} rel="noopener noreferrer">{getDomain(l.url)}</a></span>
                  ))}
                </li>
              );
            })}
          </ol>
        </section>
      ))}
    </>
  );
}
