import { readFileSync } from "node:fs";
import { join } from "node:path";
import { CrawlerOnly } from "@/lib/seo-snapshot";
import ArchiveClient from "./ArchiveClient";

// ArchiveClient fetches archive.json in the browser; this build-time list puts
// a link to every edition in the static HTML for crawlers and agents.
function loadDates(): string[] {
  try {
    return JSON.parse(readFileSync(join(process.cwd(), "..", "docs", "data", "archive.json"), "utf8")).dates ?? [];
  } catch {
    return [];
  }
}

export default function ArchivePage() {
  const dates = loadDates();
  return (
    <>
      {dates.length > 0 && (
        <CrawlerOnly>
          <h1>AI Briefing archive</h1>
          <ul>
            {dates.map((d) => (
              <li key={d}><a href={`/${d}/`}>{d}</a></li>
            ))}
          </ul>
        </CrawlerOnly>
      )}
      <ArchiveClient />
    </>
  );
}
