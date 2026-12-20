"use client";

import { useQuery } from "@tanstack/react-query";
import { api } from "@/lib/api";

export default function PlatformAuditPage() {
  const query = useQuery({
    queryKey: ["platform-audit"],
    queryFn: () => api<{ items: Array<{ id: string; action: string; created_at: string }> }>("/api/v1/platform/audit-logs"),
  });

  if (query.isLoading) return <p>Loading audit logs...</p>;
  if (!query.data?.items.length) return <p className="text-muted-foreground">No audit events yet.</p>;

  return (
    <div className="space-y-4">
      <h1 className="text-2xl font-semibold">Audit logs</h1>
      <ul className="space-y-2">
        {query.data.items.map((item) => (
          <li key={item.id} className="rounded-lg border bg-background p-3 text-sm">
            {item.action} · {new Date(item.created_at).toLocaleString()}
          </li>
        ))}
      </ul>
    </div>
  );
}
