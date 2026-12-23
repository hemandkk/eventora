"use client";

import { useParams } from "next/navigation";
import { useEffect, useRef, useState } from "react";
import { API_URL, publicImage, type Exhibitor } from "@/lib/program";

type Booth = { event: { title: string; slug: string }; exhibitor: Exhibitor };

export default function BoothPage() {
  const { slug, code } = useParams<{ slug: string; code: string }>();
  const [booth, setBooth] = useState<Booth | null>(null);
  const [failed, setFailed] = useState(false);
  const sent = useRef(false);

  useEffect(() => {
    // Counts one visit, even when React runs effects twice in development.
    if (sent.current) return;
    sent.current = true;
    fetch(`${API_URL}/api/v1/public/events/${slug}/booths/${code}/visit`, { method: "POST" })
      .then(async (response) => {
        if (!response.ok) throw new Error();
        setBooth(await response.json());
      })
      .catch(() => setFailed(true));
  }, [slug, code]);

  if (failed) return <main className="p-8 text-destructive">This booth page is not available.</main>;
  if (!booth) return <main className="p-8">Loading booth...</main>;
  const item = booth.exhibitor;

  return (
    <main className="min-h-screen bg-muted/40 px-6 py-12">
      <div className="mx-auto max-w-md space-y-4 rounded-3xl border bg-card p-6 shadow-sm">
        <p className="text-xs uppercase tracking-[0.24em] text-muted-foreground">
          {booth.event.title}
          {item.booth ? ` · Booth ${item.booth}` : ""}
        </p>
        {item.has_image ? (
          // eslint-disable-next-line @next/next/no-img-element
          <img src={publicImage(slug, "exhibitors", item)} alt="" className="h-24 object-contain" />
        ) : null}
        <h1 className="font-heading text-4xl">{item.name}</h1>
        {item.description ? <p className="leading-7">{item.description}</p> : null}
        {item.website ? (
          <a href={item.website} target="_blank" rel="noreferrer" className="block underline">
            Visit website
          </a>
        ) : null}
      </div>
    </main>
  );
}
