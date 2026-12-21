import type { PublicMicrosite } from "@/lib/types";

const API_URL = process.env.NEXT_PUBLIC_API_URL ?? "http://localhost:8000";

export async function fetchPublicMicrosite(slug: string, pageSlug = "home"): Promise<PublicMicrosite | null> {
  const path =
    pageSlug === "home" ? `/api/v1/public/events/${slug}` : `/api/v1/public/events/${slug}/pages/${pageSlug}`;
  const response = await fetch(`${API_URL}${path}`, { cache: "no-store" });
  if (response.status === 404) return null;
  if (!response.ok) {
    throw new Error("Unable to load the public event website");
  }
  return (await response.json()) as PublicMicrosite;
}
