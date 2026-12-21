"use client";

import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { useParams } from "next/navigation";
import { toast } from "sonner";
import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { Card, CardContent, CardHeader, CardTitle } from "@/components/ui/card";
import { Input } from "@/components/ui/input";
import { Label } from "@/components/ui/label";
import { Textarea } from "@/components/ui/textarea";
import { api, ApiError } from "@/lib/api";
import type { AttendeeDetail } from "@/lib/types";

export default function AttendeeDetailPage() {
  const params = useParams<{ eventId: string; attendeeId: string }>();
  const queryClient = useQueryClient();
  const attendee = useQuery({
    queryKey: ["attendee", params.eventId, params.attendeeId],
    queryFn: () => api<AttendeeDetail>(`/api/v1/events/${params.eventId}/attendees/${params.attendeeId}`),
  });
  const save = useMutation({
    mutationFn: (payload: Record<string, string | null>) =>
      api(`/api/v1/events/${params.eventId}/attendees/${params.attendeeId}`, {
        method: "PATCH",
        body: JSON.stringify(payload),
      }),
    onSuccess: () => {
      queryClient.invalidateQueries({ queryKey: ["attendee", params.eventId, params.attendeeId] });
      toast.success("Attendee updated");
    },
    onError: (error) => toast.error(error instanceof ApiError ? error.message : "Unable to update attendee"),
  });
  const addNote = useMutation({
    mutationFn: (body: string) =>
      api(`/api/v1/events/${params.eventId}/attendees/${params.attendeeId}/notes`, {
        method: "POST",
        body: JSON.stringify({ body }),
      }),
    onSuccess: () => {
      queryClient.invalidateQueries({ queryKey: ["attendee", params.eventId, params.attendeeId] });
      toast.success("Note added");
    },
    onError: (error) => toast.error(error instanceof ApiError ? error.message : "Unable to add note"),
  });
  const consent = useMutation({
    mutationFn: (payload: { consent_type: string; granted: boolean }) =>
      api(`/api/v1/events/${params.eventId}/attendees/${params.attendeeId}/consents`, {
        method: "POST",
        body: JSON.stringify(payload),
      }),
    onSuccess: () => {
      queryClient.invalidateQueries({ queryKey: ["attendee", params.eventId, params.attendeeId] });
      toast.success("Consent updated");
    },
    onError: (error) => toast.error(error instanceof ApiError ? error.message : "Unable to update consent"),
  });

  if (attendee.isLoading) return <p>Loading attendee...</p>;
  if (!attendee.data) return <p className="text-destructive">Attendee not found.</p>;
  const photoConsent = attendee.data.consents.find((item) => item.consent_type === "photo");

  return (
    <div className="space-y-8">
      <div className="flex flex-wrap items-start justify-between gap-4">
        <div>
          <p className="text-xs uppercase tracking-[0.24em] text-muted-foreground">{attendee.data.attendee_code}</p>
          <h1 className="mt-2 font-heading text-4xl">{attendee.data.full_name}</h1>
        </div>
        <Badge>{attendee.data.status}</Badge>
      </div>
      <form
        className="grid gap-4 rounded-3xl border bg-card p-6 shadow-sm md:grid-cols-2"
        onSubmit={(formEvent) => {
          formEvent.preventDefault();
          const form = new FormData(formEvent.currentTarget);
          save.mutate({
            full_name: String(form.get("full_name")),
            email: String(form.get("email")) || null,
            phone: String(form.get("phone")) || null,
            company: String(form.get("company")) || null,
            designation: String(form.get("designation")) || null,
            country: String(form.get("country")) || null,
          });
        }}
      >
        {(
          [
            ["full_name", "Full name", attendee.data.full_name],
            ["email", "Email", attendee.data.email ?? ""],
            ["phone", "Phone", attendee.data.phone ?? ""],
            ["company", "Company", attendee.data.company ?? ""],
            ["designation", "Designation", attendee.data.designation ?? ""],
            ["country", "Country", attendee.data.country ?? ""],
          ] as const
        ).map(([name, label, value]) => (
          <div key={name} className="space-y-2">
            <Label htmlFor={name}>{label}</Label>
            <Input id={name} name={name} defaultValue={value} />
          </div>
        ))}
        <div className="md:col-span-2">
          <Button type="submit">Save profile</Button>
        </div>
      </form>
      <div className="grid gap-4 lg:grid-cols-2">
        <Card>
          <CardHeader>
            <CardTitle>Registrations</CardTitle>
          </CardHeader>
          <CardContent className="space-y-2">
            {attendee.data.registrations.length === 0 ? <p className="text-muted-foreground">No registrations.</p> : null}
            {attendee.data.registrations.map((item) => (
              <p key={item.id}>
                {item.registration_code} · {item.role} · {item.status}
              </p>
            ))}
          </CardContent>
        </Card>
        <Card>
          <CardHeader>
            <CardTitle>Photo consent</CardTitle>
          </CardHeader>
          <CardContent className="space-y-3">
            <p>{photoConsent?.granted ? "Granted" : "Not granted"}</p>
            <Button
              variant="outline"
              onClick={() => consent.mutate({ consent_type: "photo", granted: !photoConsent?.granted })}
            >
              {photoConsent?.granted ? "Withdraw consent" : "Grant consent"}
            </Button>
          </CardContent>
        </Card>
      </div>
      <Card>
        <CardHeader>
          <CardTitle>Internal notes</CardTitle>
        </CardHeader>
        <CardContent className="space-y-4">
          <form
            className="space-y-3"
            onSubmit={(formEvent) => {
              formEvent.preventDefault();
              const form = new FormData(formEvent.currentTarget);
              addNote.mutate(String(form.get("body")));
              formEvent.currentTarget.reset();
            }}
          >
            <Textarea name="body" required placeholder="Add an internal note" />
            <Button type="submit">Add note</Button>
          </form>
          {attendee.data.notes.map((note) => (
            <p key={note.id} className="rounded-2xl border p-3 text-sm">
              {note.body}
            </p>
          ))}
        </CardContent>
      </Card>
    </div>
  );
}
