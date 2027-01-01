import type { NextConfig } from "next";
import { execSync } from "node:child_process";

const nextConfig: NextConfig = {
  output: "export",
  trailingSlash: true,
  // Stable build ID = git tree hash of web/. The default is random per build and is
  // embedded in every page, so each daily build changed all ~79K pages and the deploy
  // re-uploaded them all (S3 cost review 2027-01-01). null → Next's default.
  generateBuildId: async () => {
    try {
      return execSync("git rev-parse HEAD:web", { cwd: `${__dirname}/..` }).toString().trim();
    } catch {
      return null;
    }
  },
};

export default nextConfig;
