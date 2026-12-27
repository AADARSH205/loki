import type { NextConfig } from "next";

const nextConfig: NextConfig = {
  serverExternalPackages: ["better-sqlite3", "playwright-core", "sharp", "unpdf", "mammoth", "exceljs", "jszip"],
};

export default nextConfig;
