"use client";

import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { useParams } from "next/navigation";
import { useState } from "react";
import { toast } from "sonner";
import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { Input } from "@/components/ui/input";
import { Label } from "@/components/ui/label";
import { KIND_LABELS, selectClass, type AccessPoint, type AccessPointList } from "@/lib/access";
import { api, ApiError } from "@/lib/api";
import { loadError } from "@/lib/onsite";
import type { RegistrationPackage } from "@/lib/types";

type Save = (args: { path: string; method: string; body: unknown; done?: string }) => Promise<boolean>;

/** datetime-local inputs work in the browser's time zone. */
function toLocal(value: string | null): string {
  if (!value) return "";
  const date = new Date(value);
  return new Date(date.getTime() - date.getTimezoneOffset() * 60_000).toISOString().slice(0, 16);
}

function when(point: AccessPoint): string {
  const format = (value: string) =>
    new Date(value).toLocaleString([], { dateStyle: "medium", timeStyle: "short" });
  if (point.opens_at && point.closes_at) return `${format(point.opens_at)} to ${format(point.closes_at)}`;
  if (point.opens_at) return `From ${format(point.opens_at)}`;
  if (point.closes_at) return `Until ${format(point.closes_at)}`;
  return "Any time";
}

function PointForm({
  point,
  packages,
  save,
  onDone,
}: {
  point?: AccessPoint;
  packages: RegistrationPackage[];
  save: Save;
  onDone?: () => void;
}) {
  const prefix = point?.id ?? "new";
  return (
    <form
      className="grid gap-4 md:grid-cols-2"
      onSubmit={async (event) => {
        event.preventDefault();
        const form = event.currentTarget;
        const data = new FormData(form);
        const time = (name: string) => {
          const value = String(data.get(name) ?? "");
          return value ? new Date(value).toISOString() : null;
        };
        const saved = await save({
          path: point ? `access-points/${point.id}` : "access-points",
          method: point ? "PUT" : "POST",
          body: {
            name: String(data.get("name")),
            kind: String(data.get("kind")),
            location: String(data.get("location") ?? "") || null,
            opens_at: time("opens_at"),
            closes_at: time("closes_at"),
            capacity: data.get("capacity") ? Number(data.get("capacity")) : null,
            status: String(data.get("status")),
            rules: packages
              .filter((item) => data.get(`package:${item.id}`))
              .map((item) => ({ package_id: item.id, uses: Number(data.get(`uses:${item.id}`) || 1) })),
          },
          done: point ? "Saved" : "Access point added",
        });
        if (saved) {
          if (!point) form.reset();
          onDone?.();
        }
      }}
    >
      <div className="space-y-2">
        <Label htmlFor={`${prefix}-name`}>Name</Label>
        <Input id={`${prefix}-name`} name="name" required maxLength={80} defaultValue={point?.name} placeholder="Lunch, day 1" />
      </div>
      <label className="space-y-2 text-sm">
        Type
        <select name="kind" className={selectClass} defaultValue={point?.kind ?? "meal"}>
          {Object.entries(KIND_LABELS).map(([value, label]) => (
            <option key={value} value={value}>
              {label}
            </option>
          ))}
        </select>
      </label>
      <div className="space-y-2">
        <Label htmlFor={`${prefix}-opens`}>Opens</Label>
        <Input id={`${prefix}-opens`} name="opens_at" type="datetime-local" defaultValue={toLocal(point?.opens_at ?? null)} />
      </div>
      <div className="space-y-2">
        <Label htmlFor={`${prefix}-closes`}>Closes</Label>
        <Input id={`${prefix}-closes`} name="closes_at" type="datetime-local" defaultValue={toLocal(point?.closes_at ?? null)} />
      </div>
      <div className="space-y-2">
        <Label htmlFor={`${prefix}-location`}>Location</Label>
        <Input id={`${prefix}-location`} name="location" maxLength={160} defaultValue={point?.location ?? ""} />
      </div>
      <div className="space-y-2">
        <Label htmlFor={`${prefix}-capacity`}>Total limit</Label>
        <Input id={`${prefix}-capacity`} name="capacity" type="number" min="1" placeholder="Unlimited" defaultValue={point?.capacity ?? ""} />
      </div>
      <label className="space-y-2 text-sm">
        Status
        <select name="status" className={selectClass} defaultValue={point?.status ?? "active"}>
          <option value="active">Open</option>
          <option value="inactive">Closed</option>
        </select>
      </label>
      <fieldset className="space-y-2 md:col-span-2">
        <legend className="text-sm font-medium">Who may enter, and how many times each</legend>
        {packages.map((item) => {
          const rule = point?.rules.find((entry) => entry.package_id === item.id);
          return (
            <div key={item.id} className="flex items-center gap-3 text-sm">
              <label className="flex flex-1 items-center gap-2">
                <input type="checkbox" name={`package:${item.id}`} defaultChecked={Boolean(rule)} />
                {item.name}
              </label>
              <Input
                aria-label={`Uses per person for ${item.name}`}
                name={`uses:${item.id}`}
                type="number"
                min="1"
                max="100"
                className="w-20"
                defaultValue={rule?.uses ?? 1}
              />
            </div>
          );
        })}
      </fieldset>
      <div className="md:col-span-2">
        <Button type="submit">{point ? "Save changes" : "Add access point"}</Button>
      </div>
    </form>
  );
}

function PointCard({
  point,
  packages,
  canConfigure,
  save,
}: {
  point: AccessPoint;
  packages: RegistrationPackage[];
  canConfigure: boolean;
  save: Save;
}) {
  const [panel, setPanel] = useState<"edit" | "override" | null>(null);
  const names = new Map(packages.map((item) => [item.id, item.name]));
  return (
    <div className="space-y-4 rounded-3xl border bg-card p-6 shadow-sm">
      <div className="flex flex-wrap items-start justify-between gap-3">
        <div>
          <h2 className="font-heading text-2xl">
            {point.name} <Badge variant="secondary">{KIND_LABELS[point.kind] ?? point.kind}</Badge>{" "}
            {point.status === "inactive" ? <Badge variant="destructive">Closed</Badge> : null}
          </h2>
          <p className="text-sm text-muted-foreground">
            {[when(point), point.location, point.capacity ? `limit ${point.capacity}` : null].filter(Boolean).join(" · ")}
          </p>
          <p className="text-sm">
            {point.rules.length
              ? point.rules.map((rule) => `${names.get(rule.package_id) ?? "Package"} × ${rule.uses}`).join(", ")
              : "No package is allowed yet."}
          </p>
        </div>
        {canConfigure ? (
          <div className="flex gap-2">
            <Button variant="outline" onClick={() => setPanel(panel === "edit" ? null : "edit")}>
              Edit
            </Button>
            <Button variant="ghost" onClick={() => setPanel(panel === "override" ? null : "override")}>
              Individual access
            </Button>
          </div>
        ) : null}
      </div>

      {panel === "edit" ? <PointForm point={point} packages={packages} save={save} onDone={() => setPanel(null)} /> : null}

      {panel === "override" ? (
        <form
          className="grid gap-3 rounded-2xl border p-4 md:grid-cols-3"
          onSubmit={async (event) => {
            event.preventDefault();
            const form = event.currentTarget;
            const data = new FormData(form);
            const uses = String(data.get("uses"));
            const saved = await save({
              path: `access-points/${point.id}/overrides`,
              method: "PUT",
              body: {
                ticket_code: String(data.get("ticket_code")),
                uses: uses === "" ? null : Number(uses),
                reason: String(data.get("reason")),
              },
              done: "Access updated for this ticket holder",
            });
            if (saved) form.reset();
          }}
        >
          <Input name="ticket_code" aria-label="Ticket code" placeholder="Ticket code" required />
          <Input name="uses" type="number" min="0" max="100" aria-label="Uses" placeholder="Uses (0 blocks, empty resets)" />
          <Input name="reason" aria-label="Reason" placeholder="Reason" required minLength={3} />
          <div className="md:col-span-3">
            <Button type="submit" variant="outline">
              Apply to this person
            </Button>
          </div>
        </form>
      ) : null}

      <div className="flex flex-wrap items-center gap-2 text-sm">
        <span className="text-muted-foreground">Counters:</span>
        {point.counters.length === 0 ? <span>none</span> : null}
        {point.counters.map((counter) => (
          <Button
            key={counter.id}
            size="sm"
            variant={counter.status === "active" ? "outline" : "ghost"}
            disabled={!canConfigure}
            title={counter.status === "active" ? "Switch off" : "Switch on"}
            onClick={() =>
              save({
                path: `access-points/${point.id}/counters/${counter.id}`,
                method: "PUT",
                body: { name: counter.name, status: counter.status === "active" ? "inactive" : "active" },
              })
            }
          >
            {counter.name}
            {counter.status === "inactive" ? " (off)" : ""}
          </Button>
        ))}
        {canConfigure ? (
          <form
            className="flex gap-2"
            onSubmit={async (event) => {
              event.preventDefault();
              const form = event.currentTarget;
              const name = String(new FormData(form).get("counter"));
              if (await save({ path: `access-points/${point.id}/counters`, method: "POST", body: { name } })) form.reset();
            }}
          >
            <Input name="counter" aria-label={`New counter for ${point.name}`} placeholder="New counter" required maxLength={80} />
            <Button type="submit" variant="outline">
              Add
            </Button>
          </form>
        ) : null}
      </div>
    </div>
  );
}

export default function AccessPage() {
  const params = useParams<{ eventId: string }>();
  const queryClient = useQueryClient();
  const base = `/api/v1/events/${params.eventId}`;
  const points = useQuery({
    queryKey: ["access-points", params.eventId],
    queryFn: () => api<AccessPointList>(`${base}/access-points`),
  });
  const packages = useQuery({
    queryKey: ["packages", params.eventId],
    queryFn: () => api<RegistrationPackage[]>(`${base}/packages`),
  });
  const mutation = useMutation({
    mutationFn: ({ path, method, body }: Parameters<Save>[0]) =>
      api(`${base}/${path}`, { method, body: JSON.stringify(body) }),
    onSuccess: (_, variables) => {
      queryClient.invalidateQueries({ queryKey: ["access-points", params.eventId] });
      if (variables.done) toast.success(variables.done);
    },
    onError: (error) => toast.error(error instanceof ApiError ? error.message : "Unable to save"),
  });
  const save: Save = (args) =>
    mutation.mutateAsync(args).then(
      () => true,
      () => false,
    );

  if (points.isLoading) return <p>Loading access points...</p>;
  if (!points.data) return <p className="text-destructive">{loadError(points.error, "access points")}</p>;
  const { access_points: list, can_configure: canConfigure } = points.data;

  return (
    <div className="space-y-8">
      <div>
        <p className="text-xs uppercase tracking-[0.24em] text-muted-foreground">Venue</p>
        <h1 className="mt-2 font-heading text-4xl">Access &amp; meals</h1>
        <p className="mt-2 text-muted-foreground">
          Meals, VIP areas, workshops and other controlled points. All counters of one point share the same count.
        </p>
      </div>
      {canConfigure && packages.data ? (
        <details className="rounded-3xl border bg-card p-6 shadow-sm" open={list.length === 0}>
          <summary className="cursor-pointer font-heading text-2xl">New access point</summary>
          <div className="pt-4">
            <PointForm packages={packages.data} save={save} />
          </div>
        </details>
      ) : null}
      {list.map((point) => (
        <PointCard
          key={point.id}
          point={point}
          packages={packages.data ?? []}
          canConfigure={canConfigure}
          save={save}
        />
      ))}
    </div>
  );
}
