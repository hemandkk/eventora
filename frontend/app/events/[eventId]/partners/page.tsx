"use client";

import { useQuery } from "@tanstack/react-query";
import { useParams } from "next/navigation";
import { useState } from "react";
import { card, Check, Field, ImagePicker, PageTitle, useSave } from "@/components/manage";
import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { Input } from "@/components/ui/input";
import { Textarea } from "@/components/ui/textarea";
import { selectClass } from "@/lib/access";
import { api } from "@/lib/api";
import { loadError } from "@/lib/onsite";
import { API_URL, type ExhibitorAdmin, type Sponsor } from "@/lib/program";

type Partners = { sponsors: Sponsor[]; exhibitors: ExhibitorAdmin[]; can_manage: boolean };

const text = (data: FormData, key: string) => String(data.get(key) ?? "").trim() || null;

function SponsorForm({ sponsor, onSave }: { sponsor?: Sponsor; onSave: (body: unknown) => Promise<unknown> }) {
  return (
    <form
      className="grid gap-3 md:grid-cols-2"
      onSubmit={async (event) => {
        event.preventDefault();
        const form = event.currentTarget;
        const data = new FormData(form);
        await onSave({
          kind: data.get("kind"),
          name: text(data, "name"),
          category: text(data, "category"),
          website: text(data, "website"),
          sort_order: Number(data.get("sort_order") || 0),
          published: data.has("published"),
        });
        if (!sponsor) form.reset();
      }}
    >
      <Field label="Name">
        <Input name="name" required maxLength={120} defaultValue={sponsor?.name} />
      </Field>
      <Field label="Type">
        <select name="kind" className={selectClass} defaultValue={sponsor?.kind ?? "sponsor"}>
          <option value="sponsor">Sponsor</option>
          <option value="partner">Partner</option>
        </select>
      </Field>
      <Field label="Category (for example Gold)">
        <Input name="category" maxLength={60} defaultValue={sponsor?.category ?? ""} />
      </Field>
      <Field label="Website">
        <Input name="website" type="url" defaultValue={sponsor?.website ?? ""} />
      </Field>
      <Field label="Order">
        <Input name="sort_order" type="number" defaultValue={sponsor?.sort_order ?? 0} />
      </Field>
      <Check name="published" label="Show on the event website" defaultChecked={sponsor?.published} />
      <div className="md:col-span-2">
        <Button type="submit">{sponsor ? "Save" : "Add sponsor or partner"}</Button>
      </div>
    </form>
  );
}

function ExhibitorForm({
  exhibitor,
  onSave,
}: {
  exhibitor?: ExhibitorAdmin;
  onSave: (body: unknown) => Promise<unknown>;
}) {
  return (
    <form
      className="grid gap-3 md:grid-cols-2"
      onSubmit={async (event) => {
        event.preventDefault();
        const form = event.currentTarget;
        const data = new FormData(form);
        await onSave({
          name: text(data, "name"),
          booth: text(data, "booth"),
          website: text(data, "website"),
          description: text(data, "description"),
          staff_limit: Number(data.get("staff_limit") || 0),
          published: data.has("published"),
        });
        if (!exhibitor) form.reset();
      }}
    >
      <Field label="Exhibitor name">
        <Input name="name" required maxLength={120} defaultValue={exhibitor?.name} />
      </Field>
      <Field label="Booth number">
        <Input name="booth" maxLength={40} defaultValue={exhibitor?.booth ?? ""} />
      </Field>
      <Field label="Website">
        <Input name="website" type="url" defaultValue={exhibitor?.website ?? ""} />
      </Field>
      <Field label="Staff passes">
        <Input name="staff_limit" type="number" min={0} max={100} defaultValue={exhibitor?.staff_limit ?? 5} />
      </Field>
      <Field label="Description" wide>
        <Textarea name="description" maxLength={4000} defaultValue={exhibitor?.description ?? ""} />
      </Field>
      <Check name="published" label="Show on the event website" defaultChecked={exhibitor?.published} />
      <div className="md:col-span-2">
        <Button type="submit">{exhibitor ? "Save exhibitor" : "Add exhibitor"}</Button>
      </div>
    </form>
  );
}

export default function PartnersPage() {
  const { eventId } = useParams<{ eventId: string }>();
  const base = `/api/v1/events/${eventId}`;
  const [editing, setEditing] = useState<string | null>(null);
  const query = useQuery({ queryKey: ["partners", eventId], queryFn: () => api<Partners>(`${base}/partners`) });
  const save = useSave(["partners", eventId]);

  if (query.isLoading) return <p>Loading partners...</p>;
  if (!query.data) return <p className="text-destructive">{loadError(query.error, "partners")}</p>;
  const { sponsors, exhibitors, can_manage: canManage } = query.data;

  const put = (kind: string, id: string | null) => async (body: unknown) => {
    await save.mutateAsync({ path: `${base}/${kind}${id ? `/${id}` : ""}`, method: id ? "PUT" : "POST", body });
    setEditing(null);
  };
  const header = (kind: "sponsors" | "exhibitors", item: Sponsor | ExhibitorAdmin, detail: string) => (
    <div className="flex flex-wrap items-center justify-between gap-3">
      <div className="flex items-center gap-3">
        {item.has_image ? (
          // eslint-disable-next-line @next/next/no-img-element
          <img
            src={`${API_URL}${base}/images/${kind}/${item.id}?v=${item.version}`}
            alt=""
            className="h-12 w-20 object-contain"
          />
        ) : null}
        <div>
          <p className="font-medium">
            {item.name} {item.published ? null : <Badge variant="secondary">Draft</Badge>}
          </p>
          <p className="text-sm text-muted-foreground">{detail}</p>
        </div>
      </div>
      {canManage ? (
        <div className="flex items-center gap-3">
          <ImagePicker
            label="Logo"
            onPick={(form) => save.mutate({ path: `${base}/images/${kind}/${item.id}`, method: "PUT", body: form })}
          />
          <Button variant="outline" size="sm" onClick={() => setEditing(editing === item.id ? null : item.id)}>
            {editing === item.id ? "Close" : "Edit"}
          </Button>
          <Button
            variant="ghost"
            size="sm"
            onClick={() => {
              if (window.confirm(`Delete ${item.name}?`)) {
                save.mutate({ path: `${base}/program-items/${kind}/${item.id}`, method: "DELETE" });
              }
            }}
          >
            Delete
          </Button>
        </div>
      ) : null}
    </div>
  );

  return (
    <div className="space-y-10">
      <PageTitle kicker="Partners" title="Sponsors and exhibitors">
        Published entries appear in the Sponsors and Partners sections of the event website.
      </PageTitle>

      <section className="space-y-3">
        <h2 className="font-heading text-2xl">Sponsors and partners</h2>
        {sponsors.length === 0 ? <p className="text-muted-foreground">None yet.</p> : null}
        {sponsors.map((sponsor) => (
          <div key={sponsor.id} className="space-y-4 rounded-2xl border bg-card p-4">
            {header("sponsors", sponsor, [sponsor.kind === "partner" ? "Partner" : "Sponsor", sponsor.category].filter(Boolean).join(" · "))}
            {editing === sponsor.id ? <SponsorForm sponsor={sponsor} onSave={put("sponsors", sponsor.id)} /> : null}
          </div>
        ))}
        {canManage ? (
          <div className={card}>
            <SponsorForm onSave={put("sponsors", null)} />
          </div>
        ) : null}
      </section>

      <section className="space-y-3">
        <h2 className="font-heading text-2xl">Exhibitors</h2>
        {exhibitors.length === 0 ? <p className="text-muted-foreground">No exhibitors yet.</p> : null}
        {exhibitors.map((exhibitor) => (
          <div key={exhibitor.id} className="space-y-4 rounded-2xl border bg-card p-4">
            {header(
              "exhibitors",
              exhibitor,
              canManage
                ? [exhibitor.booth, `${exhibitor.visits} booth page visits`].filter(Boolean).join(" · ")
                : (exhibitor.booth ?? ""),
            )}
            {editing === exhibitor.id ? (
              <ExhibitorForm exhibitor={exhibitor} onSave={put("exhibitors", exhibitor.id)} />
            ) : null}
            {canManage ? (
              <div className="flex flex-wrap gap-6 border-t pt-4">
                <a href={exhibitor.booth_qr} download={`booth-${exhibitor.name}.png`} className="text-center text-sm">
                  {/* eslint-disable-next-line @next/next/no-img-element */}
                  <img src={exhibitor.booth_qr} alt={`Booth QR for ${exhibitor.name}`} className="size-28" />
                  <span className="underline">Download booth QR</span>
                </a>
                <div className="min-w-64 flex-1 space-y-2 text-sm">
                  <p className="font-medium">
                    Staff passes: {exhibitor.staff.length} of {exhibitor.staff_limit}
                  </p>
                  {exhibitor.staff.map((person) => (
                    <p key={person.id} className="flex items-center gap-2">
                      {person.name} · {person.ticket_code ?? "no active ticket"}
                      <Button
                        variant="ghost"
                        size="sm"
                        onClick={() => save.mutate({ path: `${base}/exhibitor-passes/${person.id}`, method: "DELETE" })}
                      >
                        Remove
                      </Button>
                    </p>
                  ))}
                  <form
                    className="flex gap-2"
                    onSubmit={(event) => {
                      event.preventDefault();
                      const form = event.currentTarget;
                      save.mutate(
                        {
                          path: `${base}/exhibitors/${exhibitor.id}/passes`,
                          body: { ticket_code: new FormData(form).get("ticket_code") },
                        },
                        { onSuccess: () => form.reset() },
                      );
                    }}
                  >
                    <Input name="ticket_code" aria-label="Ticket code" placeholder="Ticket code" required minLength={3} />
                    <Button type="submit" variant="outline">
                      Give pass
                    </Button>
                  </form>
                </div>
              </div>
            ) : null}
          </div>
        ))}
        {canManage ? (
          <div className={card}>
            <ExhibitorForm onSave={put("exhibitors", null)} />
          </div>
        ) : null}
      </section>
    </div>
  );
}
