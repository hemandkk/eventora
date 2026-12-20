"use client";

import { AppShell } from "@/components/app-shell";

export default function PlatformLayout({ children }: { children: React.ReactNode }) {
  return (
    <AppShell
      title="Platform"
      nav={[
        { href: "/platform", label: "Dashboard" },
        { href: "/platform/planners", label: "Planners" },
        { href: "/platform/audit", label: "Audit logs" },
      ]}
    >
      {children}
    </AppShell>
  );
}
