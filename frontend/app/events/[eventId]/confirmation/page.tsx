"use client";

import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { useParams } from "next/navigation";
import { useState } from "react";
import { toast } from "sonner";
import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { Input } from "@/components/ui/input";
import { Label } from "@/components/ui/label";
import { api, apiBlob, ApiError } from "@/lib/api";

type Template = { subject: string; heading: string; body: string; include_qr: boolean; version_number: number };
type Delivery = { id: string; recipient: string; subject: string; status: string; attempts: number };

const onError = (error: unknown) => toast.error(error instanceof ApiError ? error.message : "Something went wrong");

export default function ConfirmationDesignerPage() {
  const params = useParams<{ eventId: string }>();
  const queryClient = useQueryClient();
  const base = `/api/v1/events/${params.eventId}`;
  const [preview, setPreview] = useState<string | null>(null);
  const template = useQuery({
    queryKey: ["confirmation-template", params.eventId],
    queryFn: () => api<Template>(`${base}/confirmation-template`),
    refetchOnWindowFocus: false,
  });
  const deliveries = useQuery({
    queryKey: ["notifications", params.eventId],
    queryFn: () => api<Delivery[]>(`${base}/notifications`),
  });
  const save = useMutation({
    mutationFn: (payload: unknown) =>
      api<Template>(`${base}/confirmation-template`, { method: "PUT", body: JSON.stringify(payload) }),
    onSuccess: (data) => {
      queryClient.setQueryData(["confirmation-template", params.eventId], data);
      toast.success(`Saved version ${data.version_number}`);
    },
    onError,
  });
  const retry = useMutation({
    mutationFn: (id: string) => api(`${base}/notifications/${id}/retry`, { method: "POST" }),
    onSuccess: () => queryClient.invalidateQueries({ queryKey: ["notifications", params.eventId] }),
    onError,
  });

  if (template.isLoading) return <p>Loading confirmation design...</p>;
  if (!template.data) return <p className="text-destructive">You do not have access to confirmation designs.</p>;

  const values = (form: HTMLFormElement) => {
    const data = new FormData(form);
    return {
      subject: String(data.get("subject")),
      heading: String(data.get("heading")),
      body: String(data.get("body")),
      include_qr: data.get("include_qr") === "on",
    };
  };

  return (
    <div className="space-y-8">
      <div>
        <p className="text-xs uppercase tracking-[0.24em] text-muted-foreground">Design</p>
        <h1 className="mt-2 font-heading text-4xl">Confirmation</h1>
        <p className="mt-2 text-muted-foreground">
          Used for the confirmation email and the downloadable PDF. Variables: {"{{attendee_name}} {{event_name}} {{registration_id}}"}
          ; the PDF also supports {"{{attendee_id}} {{ticket_id}} {{package}} {{date}} {{venue}}"}.
        </p>
      </div>
      <form
        key={template.data.version_number}
        className="space-y-4 rounded-3xl border bg-card p-6 shadow-sm"
        onSubmit={(event) => {
          event.preventDefault();
          save.mutate(values(event.currentTarget));
        }}
      >
        <div className="space-y-2">
          <Label htmlFor="subject">Email subject</Label>
          <Input id="subject" name="subject" defaultValue={template.data.subject} required />
        </div>
        <div className="space-y-2">
          <Label htmlFor="heading">Heading</Label>
          <Input id="heading" name="heading" defaultValue={template.data.heading} required />
        </div>
        <div className="space-y-2">
          <Label htmlFor="body">Message</Label>
          <textarea
            id="body"
            name="body"
            rows={6}
            className="w-full rounded-lg border bg-background px-3 py-2 text-sm"
            defaultValue={template.data.body}
            required
          />
        </div>
        <label className="flex items-center gap-2 text-sm">
          <input type="checkbox" name="include_qr" defaultChecked={template.data.include_qr} />
          Include ticket QR codes in the PDF
        </label>
        <div className="flex gap-2">
          <Button type="submit" disabled={save.isPending}>
            Save new version
          </Button>
          <Button
            type="button"
            variant="outline"
            onClick={async (event) => {
              try {
                const blob = await apiBlob(`${base}/confirmation-template/preview`, {
                  method: "POST",
                  body: JSON.stringify(values(event.currentTarget.form!)),
                });
                setPreview((old) => {
                  if (old) URL.revokeObjectURL(old);
                  return URL.createObjectURL(blob);
                });
              } catch (error) {
                onError(error);
              }
            }}
          >
            Preview
          </Button>
        </div>
      </form>
      {preview ? (
        // eslint-disable-next-line @next/next/no-img-element
        <img src={preview} alt="Confirmation preview with sample data" className="max-w-md rounded-2xl border" />
      ) : null}
      <section className="space-y-3">
        <h2 className="font-heading text-2xl">Email delivery log</h2>
        {deliveries.data?.length === 0 ? <p className="text-muted-foreground">No emails yet.</p> : null}
        {deliveries.data?.map((item) => (
          <div key={item.id} className="flex flex-wrap items-center justify-between gap-2 rounded-2xl border bg-card p-3 text-sm">
            <span>
              {item.recipient} · {item.subject}
            </span>
            <span className="flex items-center gap-2">
              <Badge>{item.status}</Badge>
              {item.status === "failed" || item.status === "queued" ? (
                <Button variant="outline" onClick={() => retry.mutate(item.id)}>
                  Retry
                </Button>
              ) : null}
            </span>
          </div>
        ))}
        <p className="text-sm text-muted-foreground">
          &quot;logged&quot; means no SMTP server is configured, so the email was written to the API log instead.
        </p>
      </section>
    </div>
  );
}
