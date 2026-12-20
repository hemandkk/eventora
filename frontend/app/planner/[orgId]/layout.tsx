"use client";

import { useParams } from "next/navigation";
import { AppShell } from "@/components/app-shell";

export default function PlannerLayout({ children }: { children: React.ReactNode }) {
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
