import type { Metadata } from "next";

// /main/lens/?id=… is one static page whose content depends on the query, and
// lens ids expire with each editorial — expired ids were Google soft 404s
// (GSC 2026-12: 16). Keep it out of the index; the lenses are on /main/.
export const metadata: Metadata = {
  robots: { index: false, follow: true },
};

export default function LensLayout({ children }: { children: React.ReactNode }) {
  return children;
}
