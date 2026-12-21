import type { PublicMicrosite, PublicRegistrationOptions } from "@/lib/types";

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

export async function fetchPublicRegistration(slug: string): Promise<PublicRegistrationOptions | null> {
  const response = await fetch(`${API_URL}/api/v1/public/events/${slug}/registration`, { cache: "no-store" });
  if (response.status === 404) return null;
  if (!response.ok) {
    throw new Error("Unable to load registration");
  }
  return (await response.json()) as PublicRegistrationOptions;
}

export async function submitPublicRegistration(
  slug: string,
  payload: unknown,
  idempotencyKey: string,
): Promise<unknown> {
  const response = await fetch(`${API_URL}/api/v1/public/events/${slug}/registrations`, {
    method: "POST",
    headers: {
      "Content-Type": "application/json",
      "Idempotency-Key": idempotencyKey,
    },
    body: JSON.stringify(payload),
  });
  const data = await response.json().catch(() => ({}));
  if (!response.ok) {
    throw new Error(data.message ?? "Unable to complete registration");
  }
  return data;
}
