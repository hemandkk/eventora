"use client";

import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { useParams } from "next/navigation";
import { toast } from "sonner";
import { Button } from "@/components/ui/button";
import { Input } from "@/components/ui/input";
import { Label } from "@/components/ui/label";
import { api, ApiError } from "@/lib/api";
import type { EventBranding, ThemeItem } from "@/lib/types";

export default function EventBrandingPage() {
  const params = useParams<{ eventId: string }>();
  const queryClient = useQueryClient();
  const branding = useQuery({
    queryKey: ["event-branding", params.eventId],
    queryFn: () => api<EventBranding>(`/api/v1/events/${params.eventId}/branding`),
  });
  const themes = useQuery({
    queryKey: ["themes"],
    queryFn: () => api<ThemeItem[]>("/api/v1/microsite-themes"),
  });
  const save = useMutation({
    mutationFn: (payload: Partial<EventBranding> & { theme_code?: string }) =>
      api(`/api/v1/events/${params.eventId}/branding`, { method: "PATCH", body: JSON.stringify(payload) }),
    onSuccess: () => {
      queryClient.invalidateQueries({ queryKey: ["event-branding", params.eventId] });
      toast.success("Branding updated");
    },
    onError: (error) => toast.error(error instanceof ApiError ? error.message : "Unable to save branding"),
  });

  if (!branding.data) return <p>Loading branding...</p>;

  return (
    <div className="space-y-8">
      <div>
        <p className="text-xs uppercase tracking-[0.24em] text-muted-foreground">Visual identity</p>
        <h1 className="mt-2 font-heading text-4xl">Branding</h1>
        <p className="mt-2 max-w-2xl text-muted-foreground">Choose a theme, then refine colors and image URLs for this event website.</p>
      </div>
      <div className="grid gap-4 md:grid-cols-2">
        {(themes.data ?? []).map((theme) => (
          <button
            key={theme.code}
            type="button"
            onClick={() => save.mutate({ theme_code: theme.code })}
            className={`rounded-2xl border p-4 text-left ${branding.data?.theme_code === theme.code ? "border-primary" : ""}`}
            style={{ background: theme.layout.background_color, color: theme.layout.text_color }}
          >
            <p className="font-heading text-2xl">{theme.name}</p>
            <p className="mt-2 text-sm opacity-80">{theme.description}</p>
          </button>
        ))}
      </div>
      <form
        className="grid max-w-3xl gap-4 rounded-3xl border bg-card p-6 shadow-sm md:grid-cols-2"
        onSubmit={(event) => {
          event.preventDefault();
          const form = new FormData(event.currentTarget);
          save.mutate({
            primary_color: String(form.get("primary_color")),
            secondary_color: String(form.get("secondary_color")),
            background_color: String(form.get("background_color")),
            text_color: String(form.get("text_color")),
            logo_url: String(form.get("logo_url")) || null,
            banner_url: String(form.get("banner_url")) || null,
          });
        }}
      >
        {(["primary_color", "secondary_color", "background_color", "text_color"] as const).map((field) => (
          <div key={field} className="space-y-2">
            <Label htmlFor={field}>{field.replace("_", " ")}</Label>
            <Input id={field} name={field} defaultValue={branding.data[field]} />
          </div>
        ))}
        <div className="space-y-2 md:col-span-2">
          <Label htmlFor="logo_url">Logo URL</Label>
          <Input id="logo_url" name="logo_url" defaultValue={branding.data.logo_url ?? ""} />
        </div>
        <div className="space-y-2 md:col-span-2">
          <Label htmlFor="banner_url">Banner URL</Label>
          <Input id="banner_url" name="banner_url" defaultValue={branding.data.banner_url ?? ""} />
        </div>
        <Button type="submit">Save branding</Button>
      </form>
    </div>
  );
}
