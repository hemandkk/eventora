"use client";

import { useQuery } from "@tanstack/react-query";
import { useParams } from "next/navigation";
import { useState } from "react";
import { toast } from "sonner";
import { card, Check, Field, PageTitle, useSave } from "@/components/manage";
import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { Input } from "@/components/ui/input";
import { Textarea } from "@/components/ui/textarea";
import { selectClass } from "@/lib/access";
import { api } from "@/lib/api";
import { loadError } from "@/lib/onsite";
import type { Question } from "@/lib/program";

type Certificates = {
  settings: {
    title: string;
    body: string;
    signatory: string | null;
    requirement: "checked_in" | "registered";
    released: boolean;
  };
  issued: number;
};

type FeedbackForm = {
  id: string;
  title: string;
  session_id: string | null;
  status: "open" | "closed";
  questions: Question[];
  responses: number;
  results: {
    id: string;
    label: string;
    type: Question["type"];
    answered: number;
    average?: number | null;
    counts?: Record<string, number>;
    comments?: string[];
  }[];
};

type Draft = { label: string; type: Question["type"]; required: boolean; options: string };
const blank: Draft = { label: "", type: "rating", required: false, options: "" };

export default function EngagementPage() {
  const { eventId } = useParams<{ eventId: string }>();
  const base = `/api/v1/events/${eventId}`;
  const [drafts, setDrafts] = useState<Draft[]>([{ ...blank, label: "How was the event?", required: true }]);
  const certificates = useQuery({
    queryKey: ["certificates", eventId],
    queryFn: () => api<Certificates>(`${base}/certificates`),
  });
  const forms = useQuery({
    queryKey: ["feedback", eventId],
    queryFn: () => api<FeedbackForm[]>(`${base}/feedback-forms`),
  });
  const program = useQuery({
    queryKey: ["program", eventId],
    queryFn: () => api<{ sessions: { id: string; title: string }[] }>(`${base}/program`),
  });
  const saveCertificate = useSave(["certificates", eventId]);
  const saveForm = useSave(["feedback", eventId]);

  if (certificates.isLoading || forms.isLoading) return <p>Loading...</p>;
  if (!certificates.data && !forms.data) {
    return <p className="text-destructive">{loadError(forms.error, "certificates and feedback")}</p>;
  }
  const settings = certificates.data?.settings;
  const edit = (index: number, change: Partial<Draft>) =>
    setDrafts(drafts.map((item, position) => (position === index ? { ...item, ...change } : item)));
  const body = (form: FeedbackForm, status: FeedbackForm["status"]) => ({
    title: form.title,
    session_id: form.session_id,
    questions: form.questions,
    status,
  });

  return (
    <div className="space-y-10">
      <PageTitle kicker="After the event" title="Certificates and feedback">
        Attendees use both from their private registration page.
      </PageTitle>

      {settings ? (
        <form
          className={`${card} grid gap-3 md:grid-cols-2`}
          onSubmit={(event) => {
            event.preventDefault();
            const data = new FormData(event.currentTarget);
            saveCertificate.mutate(
              {
                path: `${base}/certificates`,
                method: "PUT",
                body: {
                  title: data.get("title"),
                  body: data.get("body"),
                  signatory: String(data.get("signatory")).trim() || null,
                  requirement: data.get("requirement"),
                  released: data.has("released"),
                },
              },
              { onSuccess: () => toast.success("Certificate settings saved") },
            );
          }}
        >
          <h2 className="font-heading text-2xl md:col-span-2">Certificates</h2>
          <p className="text-sm text-muted-foreground md:col-span-2">{certificates.data?.issued} issued so far.</p>
          <Field label="Title">
            <Input name="title" required maxLength={160} defaultValue={settings.title} />
          </Field>
          <Field label="Signatory">
            <Input name="signatory" maxLength={120} defaultValue={settings.signatory ?? ""} />
          </Field>
          <Field label="Text ({{name}}, {{event}} and {{date}} are filled in)" wide>
            <Textarea name="body" required maxLength={1000} defaultValue={settings.body} />
          </Field>
          <Field label="Who gets one">
            <select name="requirement" className={selectClass} defaultValue={settings.requirement}>
              <option value="checked_in">People who checked in</option>
              <option value="registered">Everyone confirmed</option>
            </select>
          </Field>
          <Check name="released" label="Released: attendees can download" defaultChecked={settings.released} />
          <div className="md:col-span-2">
            <Button type="submit">Save certificate</Button>
          </div>
        </form>
      ) : null}

      {forms.data ? (
        <section className="space-y-3">
          <h2 className="font-heading text-2xl">Feedback</h2>
          {forms.data.length === 0 ? <p className="text-muted-foreground">No feedback forms yet.</p> : null}
          {forms.data.map((form) => (
            <div key={form.id} className="space-y-3 rounded-2xl border bg-card p-4">
              <div className="flex flex-wrap items-center justify-between gap-3">
                <p className="font-medium">
                  {form.title} <Badge variant={form.status === "open" ? "default" : "secondary"}>{form.status}</Badge>{" "}
                  <span className="text-sm font-normal text-muted-foreground">{form.responses} responses</span>
                </p>
                <div className="flex gap-2">
                  <Button
                    variant="outline"
                    size="sm"
                    onClick={() =>
                      saveForm.mutate({
                        path: `${base}/feedback-forms/${form.id}`,
                        method: "PUT",
                        body: body(form, form.status === "open" ? "closed" : "open"),
                      })
                    }
                  >
                    {form.status === "open" ? "Close" : "Open for answers"}
                  </Button>
                  <Button
                    variant="ghost"
                    size="sm"
                    onClick={() => {
                      if (window.confirm(`Delete ${form.title} and its answers?`)) {
                        saveForm.mutate({ path: `${base}/feedback-forms/${form.id}`, method: "DELETE" });
                      }
                    }}
                  >
                    Delete
                  </Button>
                </div>
              </div>
              {form.results.map((result) => (
                <div key={result.id} className="text-sm">
                  <p className="font-medium">{result.label}</p>
                  {result.type === "rating" ? <p>{result.average ? `${result.average} out of 5` : "No ratings"}</p> : null}
                  {result.counts ? (
                    <p>
                      {Object.entries(result.counts)
                        .map(([option, count]) => `${option}: ${count}`)
                        .join(" · ")}
                    </p>
                  ) : null}
                  {result.comments?.map((comment, index) => (
                    <p key={index} className="text-muted-foreground">
                      “{comment}”
                    </p>
                  ))}
                </div>
              ))}
            </div>
          ))}

          <form
            className={`${card} space-y-4`}
            onSubmit={(event) => {
              event.preventDefault();
              const element = event.currentTarget;
              const data = new FormData(element);
              saveForm.mutate(
                {
                  path: `${base}/feedback-forms`,
                  body: {
                    title: data.get("title"),
                    session_id: data.get("session") || null,
                    status: "closed",
                    questions: drafts.map((item, index) => ({
                      id: `q${index + 1}`,
                      label: item.label,
                      type: item.type,
                      required: item.required,
                      options:
                        item.type === "choice"
                          ? item.options.split(",").map((value) => value.trim()).filter(Boolean)
                          : [],
                    })),
                  },
                },
                {
                  onSuccess: () => {
                    element.reset();
                    setDrafts([blank]);
                  },
                },
              );
            }}
          >
            <div className="grid gap-3 md:grid-cols-2">
              <Field label="Form title">
                <Input name="title" required maxLength={160} />
              </Field>
              <Field label="About">
                <select name="session" className={selectClass}>
                  <option value="">The whole event</option>
                  {program.data?.sessions.map((session) => (
                    <option key={session.id} value={session.id}>
                      {session.title}
                    </option>
                  ))}
                </select>
              </Field>
            </div>
            {drafts.map((draft, index) => (
              <div key={index} className="flex flex-wrap items-center gap-2">
                <Input
                  aria-label={`Question ${index + 1}`}
                  placeholder={`Question ${index + 1}`}
                  required
                  maxLength={300}
                  className="min-w-64 flex-1"
                  value={draft.label}
                  onChange={(event) => edit(index, { label: event.target.value })}
                />
                <select
                  aria-label="Answer type"
                  className={`${selectClass} w-36`}
                  value={draft.type}
                  onChange={(event) => edit(index, { type: event.target.value as Question["type"] })}
                >
                  <option value="rating">Rating 1 to 5</option>
                  <option value="text">Text</option>
                  <option value="choice">Choice</option>
                </select>
                {draft.type === "choice" ? (
                  <Input
                    aria-label="Options"
                    placeholder="Options, separated by commas"
                    required
                    value={draft.options}
                    onChange={(event) => edit(index, { options: event.target.value })}
                  />
                ) : null}
                <label className="flex items-center gap-1 text-sm">
                  <input
                    type="checkbox"
                    checked={draft.required}
                    onChange={(event) => edit(index, { required: event.target.checked })}
                  />
                  Required
                </label>
                {drafts.length > 1 ? (
                  <Button type="button" variant="ghost" size="sm" onClick={() => setDrafts(drafts.filter((_, i) => i !== index))}>
                    Remove
                  </Button>
                ) : null}
              </div>
            ))}
            <div className="flex gap-2">
              <Button type="button" variant="outline" onClick={() => setDrafts([...drafts, blank])}>
                Add question
              </Button>
              <Button type="submit">Create form</Button>
            </div>
          </form>
        </section>
      ) : null}
    </div>
  );
}
