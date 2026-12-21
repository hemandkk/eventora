"use client";

import { Suspense } from "react";
import { useParams } from "next/navigation";
import { AppShell } from "@/components/app-shell";

function EventShell({ children }: { children: React.ReactNode }) {
  const params = useParams<{ eventId: string }>();
  const base = `/events/${params.eventId}`;
  return (
    <AppShell
      title="Event"
      nav={[
        { href: base, label: "Overview" },
        { href: `${base}/settings`, label: "Settings" },
        { href: `${base}/branding`, label: "Branding" },
        { href: `${base}/microsite`, label: "Microsite" },
        { href: `${base}/registrations`, label: "Registrations" },
        { href: `${base}/attendees`, label: "Attendees" },
        { href: `${base}/duplicates`, label: "Duplicates" },
        { href: `${base}/packages`, label: "Packages" },
        { href: `${base}/forms`, label: "Forms" },
        { href: `${base}/imports`, label: "Imports" },
        { href: `${base}/team`, label: "Team" },
      ]}
    >
      {children}
    </AppShell>
  );
}

export default function EventLayout({ children }: { children: React.ReactNode }) {
  return <Suspense fallback={<p className="p-8">Loading event...</p>}>{<EventShell>{children}</EventShell>}</Suspense>;
}
