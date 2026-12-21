"use client";

import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { useParams } from "next/navigation";
import { useState } from "react";
import { toast } from "sonner";
import { Button } from "@/components/ui/button";
import { Input } from "@/components/ui/input";
import { Label } from "@/components/ui/label";
import { api, ApiError } from "@/lib/api";
import type { FormField, RegistrationForm } from "@/lib/types";

const FIELD_TYPES = ["text", "email", "phone", "number", "date", "dropdown", "radio", "checkbox", "textarea", "heading", "description", "divider"];

export default function FormsPage() {
  const params = useParams<{ eventId: string }>();
  const formQuery = useQuery({
    queryKey: ["form", params.eventId],
    queryFn: () => api<RegistrationForm>(`/api/v1/events/${params.eventId}/forms`),
  });

  if (formQuery.isLoading) return <p>Loading form...</p>;
  if (!formQuery.data) return <p className="text-destructive">Unable to load the registration form.</p>;
  return <FormEditor key={formQuery.data.version_number ?? 0} eventId={params.eventId} form={formQuery.data} />;
}

function FormEditor({ eventId, form }: { eventId: string; form: RegistrationForm }) {
  const queryClient = useQueryClient();
  const [name, setName] = useState(form.name);
  const [fields, setFields] = useState<FormField[]>(form.fields);
  const save = useMutation({
    mutationFn: () =>
      api(`/api/v1/events/${eventId}/forms`, {
        method: "PUT",
        body: JSON.stringify({
          name,
          fields: fields.map((field, index) => ({ ...field, sort_order: index })),
        }),
      }),
    onSuccess: () => {
      queryClient.invalidateQueries({ queryKey: ["form", eventId] });
      toast.success("Draft form saved as a new version");
    },
    onError: (error) => toast.error(error instanceof ApiError ? error.message : "Unable to save form"),
  });
  const publish = useMutation({
    mutationFn: async () => {
      await save.mutateAsync();
      return api(`/api/v1/events/${eventId}/forms/publish`, { method: "POST" });
    },
    onSuccess: () => {
      queryClient.invalidateQueries({ queryKey: ["form", eventId] });
      toast.success("Form published");
    },
    onError: (error) => toast.error(error instanceof ApiError ? error.message : "Unable to publish form"),
  });

  return (
    <div className="space-y-8">
      <div className="flex flex-wrap items-end justify-between gap-4">
        <div>
          <p className="text-xs uppercase tracking-[0.24em] text-muted-foreground">Version {form.version_number}</p>
          <h1 className="mt-2 font-heading text-4xl">Registration form</h1>
          <p className="mt-2 text-muted-foreground">
            {form.published_at ? "The current draft is published." : "This version is still a draft."}
          </p>
        </div>
        <div className="flex gap-2">
          <Button variant="outline" onClick={() => save.mutate()} disabled={save.isPending}>
            Save draft
          </Button>
          <Button onClick={() => publish.mutate()} disabled={publish.isPending}>
            Publish form
          </Button>
        </div>
      </div>
      <div className="space-y-2">
        <Label htmlFor="form-name">Form name</Label>
        <Input id="form-name" value={name} onChange={(event) => setName(event.target.value)} />
      </div>
      <div className="space-y-4">
        {fields.map((field, index) => (
          <div key={`${field.field_key}-${index}`} className="grid gap-3 rounded-3xl border bg-card p-5 md:grid-cols-2">
            <div className="space-y-2">
              <Label>Label</Label>
              <Input
                value={field.label}
                onChange={(event) =>
                  setFields((current) => current.map((item, itemIndex) => (itemIndex === index ? { ...item, label: event.target.value } : item)))
                }
              />
            </div>
            <div className="space-y-2">
              <Label>Key</Label>
              <Input
                value={field.field_key}
                onChange={(event) =>
                  setFields((current) =>
                    current.map((item, itemIndex) => (itemIndex === index ? { ...item, field_key: event.target.value } : item)),
                  )
                }
              />
            </div>
            <div className="space-y-2">
              <Label>Type</Label>
              <select
                className="h-9 w-full rounded-lg border bg-background px-3 text-sm"
                value={field.field_type}
                onChange={(event) =>
                  setFields((current) =>
                    current.map((item, itemIndex) => (itemIndex === index ? { ...item, field_type: event.target.value } : item)),
                  )
                }
              >
                {FIELD_TYPES.map((type) => (
                  <option key={type} value={type}>
                    {type}
                  </option>
                ))}
              </select>
            </div>
            <div className="space-y-2">
              <Label>Applies to</Label>
              <select
                className="h-9 w-full rounded-lg border bg-background px-3 text-sm"
                value={field.applies_to}
                onChange={(event) =>
                  setFields((current) =>
                    current.map((item, itemIndex) => (itemIndex === index ? { ...item, applies_to: event.target.value } : item)),
                  )
                }
              >
                <option value="both">Primary and companion</option>
                <option value="primary">Primary only</option>
                <option value="companion">Companion only</option>
              </select>
            </div>
            <label className="flex items-center gap-2 text-sm">
              <input
                type="checkbox"
                checked={field.required}
                onChange={(event) =>
                  setFields((current) =>
                    current.map((item, itemIndex) => (itemIndex === index ? { ...item, required: event.target.checked } : item)),
                  )
                }
              />
              Required
            </label>
            <div className="space-y-2">
              <Label>Options, comma separated</Label>
              <Input
                value={field.options.join(", ")}
                onChange={(event) =>
                  setFields((current) =>
                    current.map((item, itemIndex) =>
                      itemIndex === index
                        ? { ...item, options: event.target.value.split(",").map((option) => option.trim()).filter(Boolean) }
                        : item,
                    ),
                  )
                }
              />
            </div>
            <div className="md:col-span-2">
              <Button variant="ghost" onClick={() => setFields((current) => current.filter((_, itemIndex) => itemIndex !== index))}>
                Remove field
              </Button>
            </div>
          </div>
        ))}
      </div>
      <Button
        variant="outline"
        onClick={() =>
          setFields((current) => [
            ...current,
            {
              field_key: `field_${current.length + 1}`,
              field_type: "text",
              label: "New field",
              required: false,
              validation: {},
              conditions: {},
              options: [],
              sort_order: current.length,
              package_id: null,
              applies_to: "both",
            },
          ])
        }
      >
        Add field
      </Button>
    </div>
  );
}
