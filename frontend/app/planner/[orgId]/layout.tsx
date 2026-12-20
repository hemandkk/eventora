"use client";

export const instant = false;


import { Suspense } from "react";
import { useParams } from "next/navigation";
import { AppShell } from "@/components/app-shell";

function PlannerShell({ children }: { children: React.ReactNode }) {
  const params = useParams<{ orgId: string }>();
  const base = `/planner/${params.orgId}`;
  return (
    <AppShell
      title="Planner"
      nav={[
        { href: base, label: "Dashboard" },
        { href: `${base}/profile`, label: "Organization" },
        { href: `${base}/team`, label: "Team" },
        { href: `${base}/roles`, label: "Roles" },
        { href: `${base}/events`, label: "Events" },
      ]}
    >
      {children}
    </AppShell>
  );
}

export default function PlannerLayout({ children }: { children: React.ReactNode }) {
  return (
    <Suspense fallback={<p className="p-8">Loading planner...</p>}>
      <PlannerShell>{children}</PlannerShell>
    </Suspense>
  );
}
