import { CrawlerOnly, loadLatestSnapshot } from "@/lib/seo-snapshot";
import { getDomain } from "@/lib/utils";
import MainPageClient from "./MainPageClient";

export default function MainPage() {
  const hot = loadLatestSnapshot().hot;
  return (
    <>
      {hot.length > 0 && (
        <CrawlerOnly>
          <section>
            <h2>🔥 What&apos;s hot today</h2>
            <ul>
              {hot.slice(0, 8).map((h) => (
                <li key={h.topic}>
                  {h.topic}
                  {h.links.slice(0, 2).map((l) => (
                    <span key={l.url}> <a href={l.url} rel="noopener noreferrer">{getDomain(l.url)}</a></span>
                  ))}
                </li>
              ))}
            </ul>
          </section>
        </CrawlerOnly>
      )}
      <MainPageClient />
    </>
  );
}
