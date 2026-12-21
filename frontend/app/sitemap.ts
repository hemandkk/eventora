import type { MetadataRoute } from "next";

const API_URL = process.env.NEXT_PUBLIC_API_URL ?? "http://localhost:8000";
const FRONTEND_URL = process.env.NEXT_PUBLIC_FRONTEND_URL ?? "http://localhost:3000";

export default async function sitemap(): Promise<MetadataRoute.Sitemap> {
  const response = await fetch(`${API_URL}/api/v1/public/sitemap`, { cache: "no-store" });
  if (!response.ok) return [];
  const data = (await response.json()) as { items: { path: string }[] };
  return data.items.map((item) => ({
    url: `${FRONTEND_URL}${item.path}`,
    changeFrequency: "weekly",
    priority: item.path.split("/").length > 3 ? 0.6 : 0.8,
  }));
}
