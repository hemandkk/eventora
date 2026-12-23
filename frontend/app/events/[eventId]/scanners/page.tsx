"use client";

import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { useParams } from "next/navigation";
import { useState } from "react";
import { toast } from "sonner";
import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { Input } from "@/components/ui/input";
import { Label } from "@/components/ui/label";
import { selectClass, type AccessPointList } from "@/lib/access";
import { api, ApiError } from "@/lib/api";
import { loadError } from "@/lib/onsite";

type Scanner = {
  id: string;
  name: string;
  access_point_name: string | null;
  counter_name: string | null;
  state: "paired" | "waiting" | "expired" | "revoked";
  last_seen_at: string | null;
  pairing_code?: string;
};

const STATE_LABELS = {
  paired: "Paired",
  waiting: "Waiting for device",
  expired: "Needs a new code",
  revoked: "Revoked",
};

export default function ScannersPage() {
  const params = useParams<{ eventId: string }>();
  const queryClient = useQueryClient();
  const base = `/api/v1/events/${params.eventId}`;
  const [pointId, setPointId] = useState("");
  const [issued, setIssued] = useState<Scanner | null>(null);
  const scanners = useQuery({
    queryKey: ["scanners", params.eventId],
    queryFn: () => api<Scanner[]>(`${base}/scanners`),
    refetchInterval: 5000,
  });
  const points = useQuery({
    queryKey: ["access-points", params.eventId],
    queryFn: () => api<AccessPointList>(`${base}/access-points`),
  });
  const act = useMutation({
    mutationFn: ({ path, body }: { path: string; body?: unknown }) =>
      api<Scanner>(`${base}/${path}`, { method: "POST", body: body ? JSON.stringify(body) : undefined }),
    onSuccess: (scanner) => {
      setIssued(scanner.pairing_code ? scanner : null);
      queryClient.invalidateQueries({ queryKey: ["scanners", params.eventId] });
    },
    onError: (error) => toast.error(error instanceof ApiError ? error.message : "Something went wrong"),
  });

  if (scanners.isLoading) return <p>Loading scanners...</p>;
  if (!scanners.data) return <p className="text-destructive">{loadError(scanners.error, "scanner management")}</p>;
  const counters =
    points.data?.access_points.find((item) => item.id === pointId)?.counters.filter((c) => c.status === "active") ?? [];

  return (
    <div className="space-y-8">
      <div>
        <p className="text-xs uppercase tracking-[0.24em] text-muted-foreground">Venue</p>
        <h1 className="mt-2 font-heading text-4xl">Scanners</h1>
        <p className="mt-2 text-muted-foreground">
          Pair phones or tablets so they can scan without a staff login. On the device, open{" "}
          <span className="font-medium">/scanner</span> and enter the code.
        </p>
      </div>

      <form
        className="grid gap-4 rounded-3xl border bg-card p-6 shadow-sm md:grid-cols-3"
        onSubmit={(event) => {
          event.preventDefault();
          const form = event.currentTarget;
          const data = new FormData(form);
          act.mutate({
            path: "scanners",
            body: {
              name: String(data.get("name")),
              access_point_id: pointId || null,
              counter_id: data.get("counter") || null,
            },
          });
          form.reset();
          setPointId("");
        }}
      >
        <div className="space-y-2">
          <Label htmlFor="name">Device name</Label>
          <Input id="name" name="name" required maxLength={80} />
        </div>
        <label className="space-y-2 text-sm">
          Scans at
          <select id="point" className={selectClass} value={pointId} onChange={(event) => setPointId(event.target.value)}>
            <option value="">Main entrance check-in</option>
            {points.data?.access_points.map((item) => (
              <option key={item.id} value={item.id}>
                {item.name}
              </option>
            ))}
          </select>
        </label>
        <label className="space-y-2 text-sm">
          Counter
          <select name="counter" className={selectClass} disabled={!counters.length}>
            <option value="">No specific counter</option>
            {counters.map((item) => (
              <option key={item.id} value={item.id}>
                {item.name}
              </option>
            ))}
          </select>
        </label>
        <div className="md:col-span-3">
          <Button type="submit">Add scanner</Button>
        </div>
      </form>

      {issued ? (
        <div className="rounded-3xl border-2 border-primary bg-card p-6">
          <p className="text-sm">Pairing code for {issued.name}. It is shown only now and lasts ten minutes.</p>
          <p className="font-mono text-4xl tracking-[0.3em]">{issued.pairing_code}</p>
        </div>
      ) : null}

      <div className="space-y-3">
        {scanners.data.length === 0 ? <p className="text-muted-foreground">No scanners yet.</p> : null}
        {scanners.data.map((scanner) => (
          <div key={scanner.id} className="flex flex-wrap items-center justify-between gap-3 rounded-2xl border bg-card p-4">
            <div>
              <p className="font-medium">
                {scanner.name} <Badge variant={scanner.state === "paired" ? "default" : "secondary"}>{STATE_LABELS[scanner.state]}</Badge>
              </p>
              <p className="text-sm text-muted-foreground">
                {[scanner.access_point_name ?? "Main entrance check-in", scanner.counter_name].filter(Boolean).join(" · ")}
                {scanner.last_seen_at ? ` · last seen ${new Date(scanner.last_seen_at).toLocaleString()}` : ""}
              </p>
            </div>
            <div className="flex gap-2">
              <Button variant="outline" onClick={() => act.mutate({ path: `scanners/${scanner.id}/code` })}>
                New code
              </Button>
              {scanner.state !== "revoked" ? (
                <Button variant="ghost" onClick={() => act.mutate({ path: `scanners/${scanner.id}/revoke` })}>
                  Revoke
                </Button>
              ) : null}
            </div>
          </div>
        ))}
      </div>
    </div>
  );
}
