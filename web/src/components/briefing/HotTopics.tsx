"use client";

import type { HotTopic } from "@/lib/types";
import { getDomain } from "@/lib/utils";

// "What's hot" — topics the AI community is talking about today (WhatsApp
// groups, LinkedIn, X), from the external drop described in shared/hot_topics.py.
// Renders nothing when there's no file for the day.
export function HotTopics({ topics, isHe }: { topics?: HotTopic[]; isHe: boolean }) {
  if (!topics?.length) return null;
  return (
    <section className="mb-7" dir={isHe ? "rtl" : "ltr"}>
      <h2 className="text-[13px] font-bold uppercase tracking-wide mb-3" style={{ color: "var(--text-secondary)" }}>
        🔥 {isHe ? "על מה מדברים היום" : "What's hot today"}
      </h2>
      <ul className="flex flex-wrap gap-2">
        {topics.slice(0, 8).map((t) => (
          <li key={t.topic} className="rounded-xl px-3 py-2 text-[13px]"
              style={{ background: "var(--bg-card, #fff)", border: "1px solid rgba(0,0,0,0.08)", maxWidth: "100%" }}>
            <span className="font-semibold" style={{ color: "var(--text-primary)" }}>
              {(isHe && t.topic_he) || t.topic}
            </span>
            {t.links.slice(0, 2).map((l) => (
              <a key={l.url} href={l.url} target="_blank" rel="noopener noreferrer"
                 className="ms-2 text-[11px] underline" style={{ color: "var(--accent-primary)" }}>
                {getDomain(l.url)}
              </a>
            ))}
          </li>
        ))}
      </ul>
    </section>
  );
}
