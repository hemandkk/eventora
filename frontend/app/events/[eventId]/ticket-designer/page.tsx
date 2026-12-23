"use client";

import { useQuery, useQueryClient } from "@tanstack/react-query";
import { useParams } from "next/navigation";
import { useState } from "react";
import { toast } from "sonner";
import { LayoutDesigner } from "@/components/layout-designer";
import { Input } from "@/components/ui/input";
import { Label } from "@/components/ui/label";
import { api } from "@/lib/api";
import type { TicketTemplate } from "@/lib/payments";

function Editor({ eventId, template, onSaved }: { eventId: string; template: TicketTemplate; onSaved: (id: string) => void }) {
  const [name, setName] = useState(template.name);
  const base = `/api/v1/events/${eventId}/ticket-templates`;

  const save = (asNew: boolean) => async (layout: TicketTemplate["layout"]) => {
    const saved = await api<TicketTemplate>(asNew ? base : `${base}/${template.id}`, {
      method: asNew ? "POST" : "PUT",
      body: JSON.stringify({ name: asNew ? `${name} copy` : name, category: template.category, layout }),
    });
    toast.success(`Saved ${saved.name}, version ${saved.version_number}`);
    onSaved(saved.id);
  };

  return (
    <div className="space-y-6">
      <div className="max-w-sm space-y-1">
        <Label htmlFor="template-name">Design name</Label>
        <Input id="template-name" value={name} onChange={(event) => setName(event.target.value)} />
      </div>
      <LayoutDesigner
        initial={template.layout}
        elementTypes={["text", "qr", "image", "shape"]}
        previewPath={`${base}/preview`}
        actions={[
          { label: "Save new version", save: save(false) },
          { label: "Save as new design", save: save(true) },
        ]}
      />
    </div>
  );
}

export default function TicketDesignerPage() {
  const params = useParams<{ eventId: string }>();
  const queryClient = useQueryClient();
  const [chosen, setChosen] = useState<string | null>(null);
  const templates = useQuery({
    queryKey: ["ticket-templates", params.eventId],
    queryFn: () => api<TicketTemplate[]>(`/api/v1/events/${params.eventId}/ticket-templates`),
    refetchOnWindowFocus: false,
  });

  if (templates.isLoading) return <p>Loading designs...</p>;
  if (!templates.data) return <p className="text-destructive">You do not have access to ticket designs.</p>;
  const template = templates.data.find((item) => item.id === chosen) ?? templates.data[0];

  return (
    <div className="space-y-8">
      <div>
        <p className="text-xs uppercase tracking-[0.24em] text-muted-foreground">Design</p>
        <h1 className="mt-2 font-heading text-4xl">Ticket designer</h1>
      </div>
      <div className="max-w-sm space-y-1">
        <Label htmlFor="design">Design</Label>
        <select
          id="design"
          className="h-9 w-full rounded-lg border bg-background px-3 text-sm"
          value={template.id}
          onChange={(event) => setChosen(event.target.value)}
        >
          {templates.data.map((item) => (
            <option key={item.id} value={item.id}>
              {item.name} (v{item.version_number}){item.is_default ? " · default" : ""}
            </option>
          ))}
        </select>
      </div>
      <Editor
        key={`${template.id}-${template.version_number}`}
        eventId={params.eventId}
        template={template}
        onSaved={async (id) => {
          await queryClient.invalidateQueries({ queryKey: ["ticket-templates", params.eventId] });
          setChosen(id);
        }}
      />
      <p className="text-sm text-muted-foreground">
        Tickets already issued keep the version they were issued with. Reissue a ticket to apply a new design.
      </p>
    </div>
  );
}
