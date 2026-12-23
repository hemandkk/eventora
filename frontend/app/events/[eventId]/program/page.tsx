"use client";

import { useQuery } from "@tanstack/react-query";
import { useParams } from "next/navigation";
import { useState } from "react";
import { card, Check, Field, ImagePicker, PageTitle, useSave } from "@/components/manage";
import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { Input } from "@/components/ui/input";
import { Textarea } from "@/components/ui/textarea";
import { api } from "@/lib/api";
import { loadError } from "@/lib/onsite";
import { API_URL, localInput, when, type Session, type Speaker } from "@/lib/program";

type Program = { speakers: Speaker[]; sessions: Session[]; can_manage: boolean };

const text = (data: FormData, key: string) => String(data.get(key) ?? "").trim() || null;

function SpeakerForm({ speaker, onSave }: { speaker?: Speaker; onSave: (body: unknown) => Promise<unknown> }) {
  return (
    <form
      className="grid gap-3 md:grid-cols-2"
      onSubmit={async (event) => {
        event.preventDefault();
        const form = event.currentTarget;
        const data = new FormData(form);
        const link = text(data, "link");
        await onSave({
          name: text(data, "name"),
          designation: text(data, "designation"),
          organization: text(data, "organization"),
          bio: text(data, "bio"),
          links: link ? [{ label: "Profile", url: link }] : [],
          published: data.has("published"),
          sort_order: Number(data.get("sort_order") || 0),
        });
        if (!speaker) form.reset();
      }}
    >
      <Field label="Name">
        <Input name="name" required maxLength={120} defaultValue={speaker?.name} />
      </Field>
      <Field label="Designation">
        <Input name="designation" maxLength={120} defaultValue={speaker?.designation ?? ""} />
      </Field>
      <Field label="Organization">
        <Input name="organization" maxLength={120} defaultValue={speaker?.organization ?? ""} />
      </Field>
      <Field label="Profile link">
        <Input name="link" type="url" defaultValue={speaker?.links[0]?.url ?? ""} />
      </Field>
      <Field label="Biography" wide>
        <Textarea name="bio" maxLength={4000} defaultValue={speaker?.bio ?? ""} />
      </Field>
      <Field label="Order">
        <Input name="sort_order" type="number" defaultValue={speaker?.sort_order ?? 0} />
      </Field>
      <Check name="published" label="Show on the event website" defaultChecked={speaker?.published} />
      <div className="md:col-span-2">
        <Button type="submit">{speaker ? "Save speaker" : "Add speaker"}</Button>
      </div>
    </form>
  );
}

function SessionForm({
  session,
  speakers,
  onSave,
}: {
  session?: Session;
  speakers: Speaker[];
  onSave: (body: unknown) => Promise<unknown>;
}) {
  return (
    <form
      className="grid gap-3 md:grid-cols-2"
      onSubmit={async (event) => {
        event.preventDefault();
        const form = event.currentTarget;
        const data = new FormData(form);
        const capacity = text(data, "capacity");
        await onSave({
          title: text(data, "title"),
          description: text(data, "description"),
          starts_at: new Date(String(data.get("starts_at"))).toISOString(),
          ends_at: new Date(String(data.get("ends_at"))).toISOString(),
          hall: text(data, "hall"),
          capacity: capacity ? Number(capacity) : null,
          published: data.has("published"),
          track_attendance: data.has("track_attendance"),
          speaker_ids: data.getAll("speaker"),
        });
        if (!session) form.reset();
      }}
    >
      <Field label="Title" wide>
        <Input name="title" required maxLength={160} defaultValue={session?.title} />
      </Field>
      <Field label="Starts">
        <Input name="starts_at" type="datetime-local" required defaultValue={localInput(session?.starts_at)} />
      </Field>
      <Field label="Ends">
        <Input name="ends_at" type="datetime-local" required defaultValue={localInput(session?.ends_at)} />
      </Field>
      <Field label="Hall">
        <Input name="hall" maxLength={120} defaultValue={session?.hall ?? ""} />
      </Field>
      <Field label="Seats">
        <Input name="capacity" type="number" min={1} defaultValue={session?.capacity ?? ""} />
      </Field>
      <Field label="Description" wide>
        <Textarea name="description" maxLength={4000} defaultValue={session?.description ?? ""} />
      </Field>
      {speakers.length ? (
        <fieldset className="flex flex-wrap gap-4 text-sm md:col-span-2">
          <legend className="mb-1 font-medium">Speakers</legend>
          {speakers.map((speaker) => (
            <label key={speaker.id} className="flex items-center gap-2">
              <input
                type="checkbox"
                name="speaker"
                value={speaker.id}
                defaultChecked={session?.speakers.some((item) => item.id === speaker.id)}
              />
              {speaker.name}
            </label>
          ))}
        </fieldset>
      ) : null}
      <Check name="published" label="Show on the event website" defaultChecked={session?.published} />
      <Check
        name="track_attendance"
        label="Scan attendance at the door"
        defaultChecked={Boolean(session?.access_point_id)}
      />
      <div className="md:col-span-2">
        <Button type="submit">{session ? "Save session" : "Add session"}</Button>
      </div>
    </form>
  );
}

export default function ProgramPage() {
  const { eventId } = useParams<{ eventId: string }>();
  const base = `/api/v1/events/${eventId}`;
  const [editing, setEditing] = useState<string | null>(null);
  const query = useQuery({ queryKey: ["program", eventId], queryFn: () => api<Program>(`${base}/program`) });
  const save = useSave(["program", eventId]);

  if (query.isLoading) return <p>Loading program...</p>;
  if (!query.data) return <p className="text-destructive">{loadError(query.error, "the program")}</p>;
  const { speakers, sessions, can_manage: canManage } = query.data;

  const put = (kind: string, id: string | null) => async (body: unknown) => {
    await save.mutateAsync({ path: `${base}/${kind}${id ? `/${id}` : ""}`, method: id ? "PUT" : "POST", body });
    setEditing(null);
  };
  const remove = (kind: string, id: string, name: string) => {
    if (window.confirm(`Delete ${name}?`)) {
      save.mutate({ path: `${base}/program-items/${kind}/${id}`, method: "DELETE" });
    }
  };
  const actions = (kind: string, id: string, name: string) =>
    canManage ? (
      <div className="flex items-center gap-2">
        <Button variant="outline" size="sm" onClick={() => setEditing(editing === id ? null : id)}>
          {editing === id ? "Close" : "Edit"}
        </Button>
        <Button variant="ghost" size="sm" onClick={() => remove(kind, id, name)}>
          Delete
        </Button>
      </div>
    ) : null;

  return (
    <div className="space-y-10">
      <PageTitle kicker="Program" title="Speakers and schedule">
        Published items appear in the Speakers and Agenda sections of the event website. Turn those sections on under
        Microsite.
      </PageTitle>

      <section className="space-y-3">
        <h2 className="font-heading text-2xl">Schedule</h2>
        {sessions.length === 0 ? <p className="text-muted-foreground">No sessions yet.</p> : null}
        {sessions.map((session) => (
          <div key={session.id} className="space-y-4 rounded-2xl border bg-card p-4">
            <div className="flex flex-wrap items-center justify-between gap-3">
              <div>
                <p className="font-medium">
                  {session.title} {session.published ? null : <Badge variant="secondary">Draft</Badge>}{" "}
                  {session.access_point_id ? <Badge variant="outline">Attendance</Badge> : null}
                </p>
                <p className="text-sm text-muted-foreground">
                  {[when(session.starts_at), session.hall, session.speakers.map((item) => item.name).join(", ")]
                    .filter(Boolean)
                    .join(" · ")}
                </p>
              </div>
              {actions("sessions", session.id, session.title)}
            </div>
            {editing === session.id ? (
              <SessionForm session={session} speakers={speakers} onSave={put("sessions", session.id)} />
            ) : null}
          </div>
        ))}
        {canManage ? (
          <div className={card}>
            <SessionForm speakers={speakers} onSave={put("sessions", null)} />
          </div>
        ) : null}
      </section>

      <section className="space-y-3">
        <h2 className="font-heading text-2xl">Speakers</h2>
        {speakers.length === 0 ? <p className="text-muted-foreground">No speakers yet.</p> : null}
        {speakers.map((speaker) => (
          <div key={speaker.id} className="space-y-4 rounded-2xl border bg-card p-4">
            <div className="flex flex-wrap items-center justify-between gap-3">
              <div className="flex items-center gap-3">
                {speaker.has_image ? (
                  // eslint-disable-next-line @next/next/no-img-element
                  <img
                    src={`${API_URL}${base}/images/speakers/${speaker.id}?v=${speaker.version}`}
                    alt=""
                    className="size-12 rounded-full object-cover"
                  />
                ) : null}
                <div>
                  <p className="font-medium">
                    {speaker.name} {speaker.published ? null : <Badge variant="secondary">Draft</Badge>}
                  </p>
                  <p className="text-sm text-muted-foreground">
                    {[speaker.designation, speaker.organization].filter(Boolean).join(", ")}
                  </p>
                </div>
              </div>
              <div className="flex items-center gap-3">
                {canManage ? (
                  <ImagePicker
                    label="Photo"
                    onPick={(form) =>
                      save.mutate({ path: `${base}/images/speakers/${speaker.id}`, method: "PUT", body: form })
                    }
                  />
                ) : null}
                {actions("speakers", speaker.id, speaker.name)}
              </div>
            </div>
            {editing === speaker.id ? <SpeakerForm speaker={speaker} onSave={put("speakers", speaker.id)} /> : null}
          </div>
        ))}
        {canManage ? (
          <div className={card}>
            <SpeakerForm onSave={put("speakers", null)} />
          </div>
        ) : null}
      </section>
    </div>
  );
}
