import { clsx, type ClassValue } from "clsx"
import { twMerge } from "tailwind-merge"

export function cn(...inputs: ClassValue[]) {
  return twMerge(clsx(inputs))
}

const NAMED_ENTITIES: Record<string, string> = { amp: "&", quot: '"', apos: "'", lt: "<", gt: ">", nbsp: " " };

/** Decode HTML entities ("GitHub&#39;s", "&#x2014;", "&amp;") that scraped
 *  titles carry into our JSON. Loops so double-escaped "&amp;#39;" decodes too. */
export function decodeEntities(s: string): string {
  let prev = "";
  while (prev !== s && s.includes("&")) {
    prev = s;
    s = s.replace(/&(#x[0-9a-f]+|#\d+|[a-z]+);/gi, (m, e: string) => {
      if (e[0] === "#") {
        const code = e[1].toLowerCase() === "x" ? parseInt(e.slice(2), 16) : parseInt(e.slice(1), 10);
        return Number.isFinite(code) ? String.fromCodePoint(code) : m;
      }
      return NAMED_ENTITIES[e.toLowerCase()] ?? m;
    });
  }
  return s;
}

/** decodeEntities on every string inside fetched JSON. */
export function decodeDeep<T>(v: T): T {
  if (typeof v === "string") return decodeEntities(v) as T;
  if (Array.isArray(v)) return v.map(decodeDeep) as T;
  if (v && typeof v === "object") {
    return Object.fromEntries(Object.entries(v).map(([k, x]) => [k, decodeDeep(x)])) as T;
  }
  return v;
}

/** "December 26, 2026" → "26 בדצמבר 2026" in Hebrew; unchanged otherwise. */
export function formatStoryDate(date: string | undefined, isHe: boolean): string {
  if (!date || !isHe) return date ?? "";
  const d = new Date(`${date} 12:00`);
  return Number.isNaN(d.getTime()) ? date : d.toLocaleDateString("he-IL", { day: "numeric", month: "long", year: "numeric" });
}

/** "1 source" / "3 sources" (EN), "מקור אחד" / "3 מקורות" (HE). */
export function sourcesLabel(n: number | string, isHe: boolean): string {
  const k = Number(n);
  if (isHe) return k === 1 ? "מקור אחד" : `${n} מקורות`;
  return k === 1 ? "1 source" : `${n} sources`;
}

/** "https://www.example.com/x" → "example.com" (falls back to a 30-char prefix). */
export function getDomain(url: string): string {
  try {
    return new URL(url).hostname.replace(/^www\./, "");
  } catch {
    return url.substring(0, 30);
  }
}
