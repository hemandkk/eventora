"use client";

import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { useParams } from "next/navigation";
import { toast } from "sonner";
import { Button } from "@/components/ui/button";
import { Input } from "@/components/ui/input";
import { Label } from "@/components/ui/label";
import { Textarea } from "@/components/ui/textarea";
import { api, ApiError } from "@/lib/api";
import type { EventItem, EventSettings } from "@/lib/types";

export default function EventSettingsPage() {
  const params = useParams<{ eventId: string }>();
  const queryClient = useQueryClient();
  const event = useQuery({
    queryKey: ["event", params.eventId],
    queryFn: () => api<EventItem>(`/api/v1/events/${params.eventId}`),
  });
  const settings = useQuery({
    queryKey: ["event-settings", params.eventId],
    queryFn: () => api<EventSettings>(`/api/v1/events/${params.eventId}/settings`),
  });
  const save = useMutation({
    mutationFn: async (payload: { event: Partial<EventItem>; settings: Partial<EventSettings> }) => {
      await api(`/api/v1/events/${params.eventId}`, { method: "PATCH", body: JSON.stringify(payload.event) });
      await api(`/api/v1/events/${params.eventId}/settings`, { method: "PATCH", body: JSON.stringify(payload.settings) });
    },
    onSuccess: () => {
      queryClient.invalidateQueries({ queryKey: ["event", params.eventId] });
      queryClient.invalidateQueries({ queryKey: ["event-settings", params.eventId] });
      toast.success("Event settings saved");
    },
    onError: (error) => toast.error(error instanceof ApiError ? error.message : "Unable to save settings"),
  });

  if (!event.data || !settings.data) return <p>Loading settings...</p>;

  return (
    <form
      className="max-w-3xl space-y-5 rounded-3xl border bg-card p-6 shadow-sm"
      onSubmit={(formEvent) => {
        formEvent.preventDefault();
        const form = new FormData(formEvent.currentTarget);
        save.mutate({
          event: {
            title: String(form.get("title")),
            slug: String(form.get("slug")),
            venue: String(form.get("venue")),
            location: String(form.get("location")),
            description: String(form.get("description")),
            visibility: String(form.get("visibility")),
          },
          settings: {
            contact_email: String(form.get("contact_email")) || null,
            contact_phone: String(form.get("contact_phone")) || null,
            registration_open: form.get("registration_open") === "on",
            approval_required: form.get("approval_required") === "on",
          },
        });
      }}
    >
      <h1 className="font-heading text-4xl">Event settings</h1>
      <div className="space-y-2">
        <Label htmlFor="title">Title</Label>
        <Input id="title" name="title" defaultValue={event.data.title} />
      </div>
      <div className="space-y-2">
        <Label htmlFor="slug">Public slug</Label>
        <Input id="slug" name="slug" defaultValue={event.data.slug} />
      </div>
      <div className="grid gap-4 md:grid-cols-2">
        <div className="space-y-2">
          <Label htmlFor="venue">Venue</Label>
          <Input id="venue" name="venue" defaultValue={event.data.venue ?? ""} />
        </div>
        <div className="space-y-2">
          <Label htmlFor="location">Location</Label>
          <Input id="location" name="location" defaultValue={event.data.location ?? ""} />
        </div>
      </div>
      <div className="space-y-2">
        <Label htmlFor="visibility">Visibility</Label>
        <select id="visibility" name="visibility" defaultValue={event.data.visibility} className="h-9 w-full rounded-lg border bg-background px-3 text-sm">
          <option value="public">Public</option>
          <option value="unlisted">Unlisted</option>
          <option value="private">Private</option>
        </select>
      </div>
      <div className="space-y-2">
        <Label htmlFor="description">Description</Label>
        <Textarea id="description" name="description" defaultValue={event.data.description ?? ""} />
      </div>
      <div className="grid gap-4 md:grid-cols-2">
        <div className="space-y-2">
          <Label htmlFor="contact_email">Contact email</Label>
          <Input id="contact_email" name="contact_email" defaultValue={settings.data.contact_email ?? ""} />
        </div>
        <div className="space-y-2">
          <Label htmlFor="contact_phone">Contact phone</Label>
          <Input id="contact_phone" name="contact_phone" defaultValue={settings.data.contact_phone ?? ""} />
        </div>
      </div>
      <label className="flex items-center gap-3 text-sm">
        <input type="checkbox" name="registration_open" defaultChecked={settings.data.registration_open} />
        Registration is open
      </label>
      <label className="flex items-center gap-3 text-sm">
        <input type="checkbox" name="approval_required" defaultChecked={settings.data.approval_required} />
        Require approval for public registrations
      </label>
      <Button type="submit">Save settings</Button>
    </form>
  );
}
