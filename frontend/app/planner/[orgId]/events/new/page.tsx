"use client";

import { useMutation, useQuery } from "@tanstack/react-query";
import { useParams, useRouter } from "next/navigation";
import { useMemo, useState } from "react";
import { toast } from "sonner";
import { Button } from "@/components/ui/button";
import { Card, CardContent } from "@/components/ui/card";
import { Input } from "@/components/ui/input";
import { Label } from "@/components/ui/label";
import { Textarea } from "@/components/ui/textarea";
import { api, ApiError } from "@/lib/api";
import type { EventItem, ThemeItem } from "@/lib/types";

const STEPS = ["Basics", "Branding", "Team", "Settings"];

export default function EventWizardPage() {
  const params = useParams<{ orgId: string }>();
  const router = useRouter();
  const [step, setStep] = useState(0);
  const [form, setForm] = useState({
    title: "",
    slug: "",
    timezone: "Asia/Kolkata",
    description: "",
    venue: "",
    location: "",
    category: "conference",
    event_type: "in_person",
    visibility: "public",
    theme_code: "atelier",
    admin_email: "",
    contact_email: "",
    contact_phone: "",
  });
  const themes = useQuery({
    queryKey: ["themes"],
    queryFn: () => api<ThemeItem[]>("/api/v1/microsite-themes"),
  });
  const selectedTheme = useMemo(
    () => themes.data?.find((theme) => theme.code === form.theme_code),
    [form.theme_code, themes.data],
  );
  const create = useMutation({
    mutationFn: () =>
      api<EventItem>(`/api/v1/organizations/${params.orgId}/events`, {
        method: "POST",
        body: JSON.stringify({
          ...form,
          slug: form.slug || undefined,
          admin_email: form.admin_email || undefined,
          contact_email: form.contact_email || undefined,
        }),
      }),
    onSuccess: (event) => {
      toast.success("Event created");
      if (event.admin_invitation_token) {
        toast.message(`Development invitation: /invitations/accept?token=${event.admin_invitation_token}`);
      }
      router.push(`/events/${event.id}`);
    },
    onError: (error) => toast.error(error instanceof ApiError ? error.message : "Unable to create event"),
  });

  function update<K extends keyof typeof form>(key: K, value: (typeof form)[K]) {
    setForm((current) => ({ ...current, [key]: value }));
  }

  return (
    <div className="mx-auto max-w-4xl space-y-8">
      <div>
        <p className="text-xs uppercase tracking-[0.24em] text-muted-foreground">Creation wizard</p>
        <h1 className="mt-2 font-heading text-4xl">New event</h1>
      </div>
      <div className="grid gap-2 md:grid-cols-4">
        {STEPS.map((label, index) => (
          <button
            key={label}
            type="button"
            onClick={() => setStep(index)}
            className={`rounded-2xl border px-4 py-3 text-left text-sm ${index === step ? "border-primary bg-card" : "bg-muted/40"}`}
          >
            <span className="block text-xs text-muted-foreground">Step {index + 1}</span>
            {label}
          </button>
        ))}
      </div>
      <Card>
        <CardContent className="space-y-5 pt-2">
          {step === 0 ? (
            <>
              <div className="space-y-2">
                <Label htmlFor="title">Event title</Label>
                <Input id="title" value={form.title} onChange={(event) => update("title", event.target.value)} required />
              </div>
              <div className="space-y-2">
                <Label htmlFor="slug">Public slug</Label>
                <Input id="slug" value={form.slug} onChange={(event) => update("slug", event.target.value)} placeholder="harbor-leadership-forum" />
              </div>
              <div className="grid gap-4 md:grid-cols-2">
                <div className="space-y-2">
                  <Label htmlFor="venue">Venue</Label>
                  <Input id="venue" value={form.venue} onChange={(event) => update("venue", event.target.value)} />
                </div>
                <div className="space-y-2">
                  <Label htmlFor="location">Location</Label>
                  <Input id="location" value={form.location} onChange={(event) => update("location", event.target.value)} />
                </div>
              </div>
              <div className="space-y-2">
                <Label htmlFor="description">Description</Label>
                <Textarea id="description" value={form.description} onChange={(event) => update("description", event.target.value)} />
              </div>
            </>
          ) : null}
          {step === 1 ? (
            <div className="grid gap-4 md:grid-cols-2">
              {(themes.data ?? []).map((theme) => (
                <button
                  key={theme.code}
                  type="button"
                  onClick={() => update("theme_code", theme.code)}
                  className={`rounded-2xl border p-4 text-left ${form.theme_code === theme.code ? "border-primary" : ""}`}
                  style={{ background: theme.layout.background_color, color: theme.layout.text_color }}
                >
                  <p className="font-heading text-2xl">{theme.name}</p>
                  <p className="mt-2 text-sm opacity-80">{theme.description}</p>
                </button>
              ))}
              {selectedTheme ? <p className="md:col-span-2 text-sm text-muted-foreground">Selected theme: {selectedTheme.name}</p> : null}
            </div>
          ) : null}
          {step === 2 ? (
            <div className="space-y-2">
              <Label htmlFor="admin_email">Primary event admin email</Label>
              <Input
                id="admin_email"
                type="email"
                value={form.admin_email}
                onChange={(event) => update("admin_email", event.target.value)}
                placeholder="Optional. You remain the event owner."
              />
            </div>
          ) : null}
          {step === 3 ? (
            <>
              <div className="space-y-2">
                <Label htmlFor="visibility">Visibility</Label>
                <select
                  id="visibility"
                  className="h-9 w-full rounded-lg border bg-background px-3 text-sm"
                  value={form.visibility}
                  onChange={(event) => update("visibility", event.target.value)}
                >
                  <option value="public">Public</option>
                  <option value="unlisted">Unlisted</option>
                  <option value="private">Private</option>
                </select>
              </div>
              <div className="grid gap-4 md:grid-cols-2">
                <div className="space-y-2">
                  <Label htmlFor="contact_email">Contact email</Label>
                  <Input id="contact_email" value={form.contact_email} onChange={(event) => update("contact_email", event.target.value)} />
                </div>
                <div className="space-y-2">
                  <Label htmlFor="contact_phone">Contact phone</Label>
                  <Input id="contact_phone" value={form.contact_phone} onChange={(event) => update("contact_phone", event.target.value)} />
                </div>
              </div>
            </>
          ) : null}
          <div className="flex justify-between pt-4">
            <Button type="button" variant="outline" disabled={step === 0} onClick={() => setStep((value) => value - 1)}>
              Back
            </Button>
            {step < STEPS.length - 1 ? (
              <Button type="button" onClick={() => setStep((value) => value + 1)} disabled={step === 0 && form.title.trim().length < 2}>
                Continue
              </Button>
            ) : (
              <Button type="button" onClick={() => create.mutate()} disabled={create.isPending || form.title.trim().length < 2}>
                {create.isPending ? "Creating..." : "Create event"}
              </Button>
            )}
          </div>
        </CardContent>
      </Card>
    </div>
  );
}
