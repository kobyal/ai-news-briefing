"use client";

import { useEffect, useState } from "react";
import { Header } from "@/components/layout/Header";
import { Footer } from "@/components/layout/Footer";
import { HotTopics } from "@/components/briefing/HotTopics";
import { XAvatar, formatNumber, parseEngagement } from "@/components/briefing/TwitterSection";
import { EventCard, localToday } from "@/components/EventsSection";
import { fetchArchive, fetchDayData } from "@/lib/api";
import { bucketOf, fetchEvents, type EventItem } from "@/lib/events";
import { useLang } from "@/context/LangContext";
import { PULSE_TAB } from "@/lib/pulse-tab";
import type { DayData } from "@/lib/types";

const POST_MAX_AGE_DAYS = 7;

interface Post {
  platform: "x" | "linkedin";
  name: string;
  handle?: string;
  role?: string;
  text: string;
  url?: string;
  likes: number;
}

// Top X + LinkedIn posts of the last week by likes. Hebrew view keeps only
// posts that have a Hebrew translation (the site never mixes in English).
function topPosts(data: DayData, isHe: boolean): Post[] {
  const cutoff = Date.parse(`${data.date}T00:00:00Z`) - POST_MAX_AGE_DAYS * 86_400_000;
  const fresh = (d?: string) => !d || !(Date.parse(d) < cutoff);
  const posts: Post[] = [];
  // eslint-disable-next-line @typescript-eslint/no-explicit-any
  for (const p of (data.twitter?.people || []) as any[]) {
    const text = isHe ? p.post_he : p.post;
    if (!text || !fresh(p.date)) continue;
    posts.push({ platform: "x", name: p.name, handle: p.handle, role: [p.role, p.org].filter(Boolean).join(", "),
      text, url: p.url, likes: parseEngagement(p.engagement || "").likes });
  }
  for (const p of data.linkedin_posts || []) {
    const text = isHe ? p.post_he : p.post;
    if (!text || !fresh(p.date)) continue;
    posts.push({ platform: "linkedin", name: p.author, role: p.title, text, url: p.url, likes: p.likes || 0 });
  }
  return posts.sort((a, b) => b.likes - a.likes).slice(0, 3);
}

// Major events first, then the rest of this week, chronological within each.
function pickEvents(events: EventItem[], today: string): EventItem[] {
  const upcoming = events.filter((e) => e.date >= today);
  const major = upcoming.filter((e) => e.scale === "major");
  const week = upcoming.filter((e) => e.scale !== "major" && bucketOf(e, today) === "this_week");
  return [...major, ...week].slice(0, 4);
}

function SectionHead({ title, isHe, allHref }: { title: string; isHe: boolean; allHref?: string }) {
  return (
    <div className="flex items-center gap-3 mb-4">
      <h2 style={{ fontFamily: "var(--font-display)", fontSize: "18px", fontWeight: 800, color: "var(--text-primary)", margin: 0, whiteSpace: "nowrap" }}>
        {title}
      </h2>
      <div style={{ flex: 1, height: "1px", background: "var(--border-subtle, #e4e4f0)" }} />
      {allHref && (
        <a href={allHref} className="hover:underline" style={{ fontSize: 13, fontWeight: 700, color: "#4f46e5", whiteSpace: "nowrap" }}>
          {isHe ? "הכל ←" : "All →"}
        </a>
      )}
    </div>
  );
}

function PostCard({ post, isHe }: { post: Post; isHe: boolean }) {
  return (
    <a href={post.url} target="_blank" rel="noopener noreferrer"
       className="flex flex-col gap-3 rounded-2xl p-4 hover:shadow-md transition-shadow"
       style={{ background: "#fff", border: "1px solid #e8e8f0", textDecoration: "none", minWidth: 0 }}>
      <div className="flex items-center gap-3">
        <XAvatar name={post.name} handle={post.platform === "x" ? post.handle : undefined} size={40} />
        <div className="min-w-0 flex-1">
          <div style={{ fontSize: 14, fontWeight: 800, color: "#0f0f1a", lineHeight: 1.25 }}>{post.name}</div>
          {post.role && (
            <div className="truncate" style={{ fontSize: 11.5, color: "#6b6b8a" }}>{post.role}</div>
          )}
        </div>
        <span aria-label={post.platform} style={{ fontSize: 12, fontWeight: 800, color: post.platform === "x" ? "#0f0f1a" : "#0a66c2" }}>
          {post.platform === "x" ? "𝕏" : "in"}
        </span>
      </div>
      <p style={{ margin: 0, fontSize: 13.5, color: "#33334d", lineHeight: 1.55, display: "-webkit-box", WebkitLineClamp: 4, WebkitBoxOrient: "vertical", overflow: "hidden" }}>
        {post.text}
      </p>
      {post.likes > 0 && (
        <div style={{ fontSize: 12, fontWeight: 700, color: "#e11d48" }}>♥ {formatNumber(post.likes)} {isHe ? "לייקים" : "likes"}</div>
      )}
    </a>
  );
}

export default function PulseClient() {
  const { isHe } = useLang();
  const [data, setData] = useState<DayData | null>(null);
  const [archive, setArchive] = useState<string[]>([]);
  const [events, setEvents] = useState<EventItem[]>([]);
  const [loaded, setLoaded] = useState(false);

  useEffect(() => {
    let alive = true;
    fetchArchive().then(async (dates) => {
      const day = dates[0] ? await fetchDayData(dates[0]) : null;
      if (!alive) return;
      setArchive(dates);
      setData(day);
      setLoaded(true);
    });
    fetchEvents().then((feed) => { if (alive && feed) setEvents(pickEvents(feed.events, localToday())); });
    return () => { alive = false; };
  }, []);

  const posts = data ? topPosts(data, isHe) : [];

  return (
    <div className="min-h-screen" style={{ background: "var(--bg-base)" }}>
      <Header date={data?.date || ""} archive={archive} />
      <main className="max-w-5xl mx-auto px-4 sm:px-6 pb-12 pt-8" dir={isHe ? "rtl" : "ltr"}>
        <h1 className="mb-2" style={{ fontFamily: "var(--font-display)", fontSize: "24px", fontWeight: 800, color: "var(--text-primary)" }}>
          {isHe ? PULSE_TAB.he : PULSE_TAB.en}
        </h1>
        <p className="mb-8 text-[13px]" style={{ color: "#9a9ab8" }}>
          {isHe ? "על מה מדברים היום בקבוצות, בלינקדאין וב-X · מה אומרים · אירועים בולטים"
                : "What builders are talking about today in groups, on LinkedIn and X · what people are saying · notable events"}
        </p>

        {loaded && !data?.hot?.length && (
          <p className="mb-10 text-[13px]" style={{ color: "#9a9ab8" }}>{isHe ? "עוד אין נושאים חמים להיום." : "No hot topics for today yet."}</p>
        )}
        {(data?.hot?.length ?? 0) > 0 && (
          <section className="mb-12">
            <SectionHead title={isHe ? "🔥 על מה מדברים היום" : "🔥 What's hot today"} isHe={isHe} />
            <HotTopics topics={data!.hot} isHe={isHe} />
          </section>
        )}

        {posts.length > 0 && (
          <section className="mb-12">
            <SectionHead title={isHe ? "מה אומרים" : "What people are saying"} isHe={isHe} allHref="/community/" />
            <div className="grid gap-3" style={{ gridTemplateColumns: "repeat(auto-fill, minmax(260px, 1fr))" }}>
              {posts.map((p) => <PostCard key={p.url || p.name} post={p} isHe={isHe} />)}
            </div>
          </section>
        )}

        {events.length > 0 && (
          <section className="mb-12">
            <SectionHead title={isHe ? "אירועים בולטים השבוע" : "Notable events this week"} isHe={isHe} allHref="/community/" />
            <div className="rounded-2xl overflow-hidden" style={{ background: "#fff", border: "1px solid #e8e8f0" }}>
              {events.map((ev) => <EventCard key={ev.id} ev={ev} isHe={isHe} />)}
            </div>
          </section>
        )}
      </main>
      <Footer />
    </div>
  );
}
