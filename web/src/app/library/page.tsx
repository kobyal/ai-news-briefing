import { readFileSync } from "node:fs";
import { join } from "node:path";
import LibraryClient from "./LibraryClient";

// LibraryClient fetches library.json in the browser, so the static HTML used to
// say "0 documents". This build-time list gives crawlers and agents every
// write-up (off-screen, same pattern as SeoSnapshotBlock).
function loadCollections(): { title: string; items: { slug: string; title: string }[] }[] {
  try {
    const m = JSON.parse(readFileSync(join(process.cwd(), "..", "docs", "data", "library.json"), "utf8"));
    return (m.collections ?? []).filter((c: { items?: unknown[] }) => c.items?.length);
  } catch {
    return [];
  }
}

export default function LibraryPage() {
  const collections = loadCollections();
  const total = collections.reduce((n, c) => n + c.items.length, 0);
  return (
    <>
      {total > 0 && (
        <div aria-hidden="true" style={{ position: "absolute", left: -9999, top: -9999, width: 1, height: 1, overflow: "hidden" }}>
          <p>{total} documents</p>
          {collections.map((c) => (
            <section key={c.title}>
              <h2>{c.title}</h2>
              <ul>
                {c.items.map((i) => (
                  <li key={i.slug}><a href={`/library/${i.slug}/`}>{i.title}</a></li>
                ))}
              </ul>
            </section>
          ))}
        </div>
      )}
      <LibraryClient />
    </>
  );
}
