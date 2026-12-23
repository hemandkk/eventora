"use client";

import { useQuery, useQueryClient } from "@tanstack/react-query";
import { toast } from "sonner";
import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { api, ApiError } from "@/lib/api";
import { clock, RESULT_LABELS, type ScanResult } from "@/lib/onsite";

type Count = { name: string; count: number };
type PointStats = {
  id: string;
  name: string;
  capacity: number | null;
  used: number;
  people: number;
  eligible: number;
  remaining: number;
  duplicates: number;
  denied: number;
  unverified: number;
  counters: Count[];
  packages: Count[];
  hourly: { hour: string; count: number }[];
  recent: ScanResult[];
};

function List({ title, rows }: { title: string; rows: { label: string; count: number }[] }) {
  return (
    <div className="space-y-1 text-sm">
      <p className="font-medium">{title}</p>
      {rows.length === 0 ? <p className="text-muted-foreground">Nothing yet.</p> : null}
      {rows.map((row) => (
        <p key={row.label} className="flex justify-between">
          <span>{row.label}</span>
          <span>{row.count}</span>
        </p>
      ))}
    </div>
  );
}

/** Live counts for meals and other access points. */
export function AccessLive({ eventId }: { eventId: string }) {
  const queryClient = useQueryClient();
  const base = `/api/v1/events/${eventId}`;
  const query = useQuery({
    queryKey: ["access-live", eventId],
    queryFn: () => api<{ access_points: PointStats[]; can_reverse: boolean }>(`${base}/access-live`),
    refetchInterval: 5000,
  });

  async function reverse(scan: ScanResult) {
    const reason = window.prompt(`Reason for giving ${scan.attendee_name} this use back`);
    if (!reason) return;
    try {
      await api(`${base}/access-scans/${scan.id}/reverse`, { method: "POST", body: JSON.stringify({ reason }) });
      queryClient.invalidateQueries({ queryKey: ["access-live", eventId] });
    } catch (error) {
      toast.error(error instanceof ApiError ? error.message : "Unable to reverse");
    }
  }

  if (!query.data?.access_points.length) return null;

  return (
    <div className="space-y-4">
      <h2 className="font-heading text-3xl">Access points and meals</h2>
      {query.data.access_points.map((point) => (
        <section key={point.id} className="space-y-4 rounded-3xl border bg-card p-6 shadow-sm">
          <h3 className="font-heading text-2xl">{point.name}</h3>
          <dl className="grid grid-cols-2 gap-3 md:grid-cols-5">
            {(
              [
                ["Served", point.capacity ? `${point.used} / ${point.capacity}` : point.used],
                ["People", `${point.people} / ${point.eligible}`],
                ["Still entitled", point.remaining],
                ["Repeat attempts", point.duplicates],
                ["All denied", point.denied],
              ] as const
            ).map(([label, value]) => (
              <div key={label}>
                <dt className="text-xs uppercase tracking-wider text-muted-foreground">{label}</dt>
                <dd className="font-heading text-3xl">{value}</dd>
              </div>
            ))}
          </dl>
          {point.unverified ? (
            <p className="text-sm text-destructive">
              {point.unverified} scan(s) were taken offline and never verified.
            </p>
          ) : null}
          <div className="grid gap-4 md:grid-cols-3">
            <List title="By counter" rows={point.counters.map((item) => ({ label: item.name, count: item.count }))} />
            <List title="By package" rows={point.packages.map((item) => ({ label: item.name, count: item.count }))} />
            <List
              title="By hour"
              rows={point.hourly.map((item) => ({
                label: new Date(item.hour).toLocaleString([], { weekday: "short", hour: "2-digit", minute: "2-digit" }),
                count: item.count,
              }))}
            />
          </div>
          {point.recent.map((scan) => (
            <div key={scan.id} className="flex flex-wrap items-center justify-between gap-2 border-t pt-2 text-sm">
              <span>
                {clock(scan.scanned_at)} · {scan.attendee_name ?? "Unknown code"} · {scan.station}
              </span>
              <span className="flex items-center gap-2">
                <Badge variant={scan.result === "granted" ? "default" : "destructive"}>
                  {scan.reversed ? "Reversed" : RESULT_LABELS[scan.result]}
                </Badge>
                {query.data.can_reverse && scan.result === "granted" && !scan.reversed ? (
                  <Button size="sm" variant="ghost" onClick={() => reverse(scan)}>
                    Reverse
                  </Button>
                ) : null}
              </span>
            </div>
          ))}
        </section>
      ))}
    </div>
  );
}
