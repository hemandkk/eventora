export const API_URL = process.env.NEXT_PUBLIC_API_URL ?? "http://localhost:8000";

export type Imaged = { id: string; has_image: boolean; version: number };

export type Speaker = Imaged & {
  name: string;
  designation: string | null;
  organization: string | null;
  bio: string | null;
  links: { label: string; url: string }[];
  published: boolean;
  sort_order: number;
};

export type Session = {
  id: string;
  title: string;
  description: string | null;
  starts_at: string;
  ends_at: string;
  hall: string | null;
  capacity: number | null;
  published: boolean;
  access_point_id: string | null;
  speakers: { id: string; name: string }[];
};

export type Sponsor = Imaged & {
  kind: "sponsor" | "partner";
  name: string;
  category: string | null;
  website: string | null;
  published: boolean;
  sort_order: number;
};

export type Exhibitor = Imaged & {
  name: string;
  booth: string | null;
  description: string | null;
  website: string | null;
  published: boolean;
};

export type ExhibitorAdmin = Exhibitor & {
  staff_limit: number;
  visits: number;
  booth_url: string;
  booth_qr: string;
  staff: { id: string; name: string; ticket_code: string | null }[];
};

export type PublicProgram = {
  speakers: Speaker[];
  sessions: Session[];
  sponsors: Sponsor[];
  partners: Sponsor[];
  exhibitors: Exhibitor[];
};

export type Photo = { id: string; caption: string | null; width: number; height: number; mine?: boolean };

export type Album = {
  id: string;
  name: string;
  description: string | null;
  visibility: "draft" | "attendees" | "public";
  allow_download: boolean;
  videos: { title: string; url: string }[];
  photo_count: number;
};

export type Question = {
  id: string;
  label: string;
  type: "rating" | "text" | "choice";
  required: boolean;
  options: string[];
};

export function publicImage(slug: string, kind: string, item: Imaged): string {
  return `${API_URL}/api/v1/public/events/${slug}/images/${kind}/${item.id}?v=${item.version}`;
}

export function when(value: string, timeZone?: string): string {
  return new Intl.DateTimeFormat("en-IN", { dateStyle: "medium", timeStyle: "short", timeZone }).format(
    new Date(value),
  );
}

/** ISO time to the value a datetime-local input expects, in the browser's zone. */
export function localInput(value: string | null | undefined): string {
  if (!value) return "";
  const date = new Date(value);
  return new Date(date.getTime() - date.getTimezoneOffset() * 60_000).toISOString().slice(0, 16);
}
