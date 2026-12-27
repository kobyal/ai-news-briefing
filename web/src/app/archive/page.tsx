import { readFileSync } from "node:fs";
import { join } from "node:path";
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
        <div aria-hidden="true" style={{ position: "absolute", left: -9999, top: -9999, width: 1, height: 1, overflow: "hidden" }}>
          <h1>AI Briefing archive</h1>
          <ul>
            {dates.map((d) => (
              <li key={d}><a href={`/${d}/`}>{d}</a></li>
            ))}
          </ul>
        </div>
      )}
      <ArchiveClient />
    </>
  );
}
