"use client";

import { useQuery, useQueryClient } from "@tanstack/react-query";
import { useParams } from "next/navigation";
import { toast } from "sonner";
import { LayoutDesigner } from "@/components/layout-designer";
import { api } from "@/lib/api";
import { loadError } from "@/lib/onsite";
import type { TicketLayout } from "@/lib/payments";

type BadgeTemplate = { layout: TicketLayout; version_number: number };

export default function BadgeDesignerPage() {
  const params = useParams<{ eventId: string }>();
  const queryClient = useQueryClient();
  const base = `/api/v1/events/${params.eventId}/badge-template`;
  const template = useQuery({
    queryKey: ["badge-template", params.eventId],
    queryFn: () => api<BadgeTemplate>(base),
    refetchOnWindowFocus: false,
  });

  if (template.isLoading) return <p>Loading badge design...</p>;
  if (!template.data) return <p className="text-destructive">{loadError(template.error, "badge designs")}</p>;
  const { layout, version_number } = template.data;

  return (
    <div className="space-y-8">
      <div>
        <p className="text-xs uppercase tracking-[0.24em] text-muted-foreground">Design</p>
        <h1 className="mt-2 font-heading text-4xl">Badge designer</h1>
        <p className="mt-2 text-muted-foreground">
          {version_number ? `Version ${version_number}` : "Standard design"} · {layout.width / 150} ×{" "}
          {layout.height / 150} inches when printed at actual size.
        </p>
      </div>
      <LayoutDesigner
        key={version_number}
        initial={layout}
        elementTypes={["text", "qr", "photo", "image", "shape"]}
        previewPath={`${base}/preview`}
        actions={[
          {
            label: "Save new version",
            save: async (next) => {
              const saved = await api<BadgeTemplate>(base, { method: "PUT", body: JSON.stringify({ layout: next }) });
              queryClient.setQueryData(["badge-template", params.eventId], saved);
              toast.success(`Saved version ${saved.version_number}`);
            },
          },
        ]}
      />
    </div>
  );
}
