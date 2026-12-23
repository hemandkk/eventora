"use client";

import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { useParams } from "next/navigation";
import { toast } from "sonner";
import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { Card, CardContent, CardHeader, CardTitle } from "@/components/ui/card";
import { Input } from "@/components/ui/input";
import { Label } from "@/components/ui/label";
import { api, ApiError } from "@/lib/api";
import type { TicketTemplate } from "@/lib/payments";
import type { RegistrationPackage } from "@/lib/types";

export default function PackagesPage() {
  const params = useParams<{ eventId: string }>();
  const queryClient = useQueryClient();
  const packages = useQuery({
    queryKey: ["packages", params.eventId],
    queryFn: () => api<RegistrationPackage[]>(`/api/v1/events/${params.eventId}/packages`),
  });
  const templates = useQuery({
    queryKey: ["ticket-templates", params.eventId],
    queryFn: () => api<TicketTemplate[]>(`/api/v1/events/${params.eventId}/ticket-templates`),
  });
  const setTemplate = useMutation({
    mutationFn: ({ packageId, templateId }: { packageId: string; templateId: string | null }) =>
      api(`/api/v1/events/${params.eventId}/packages/${packageId}`, {
        method: "PATCH",
        body: JSON.stringify({ ticket_template_id: templateId }),
      }),
    onSuccess: () => {
      queryClient.invalidateQueries({ queryKey: ["packages", params.eventId] });
      toast.success("Ticket design updated");
    },
    onError: (error) => toast.error(error instanceof ApiError ? error.message : "Unable to update package"),
  });
  const create = useMutation({
    mutationFn: (payload: Record<string, unknown>) =>
      api(`/api/v1/events/${params.eventId}/packages`, { method: "POST", body: JSON.stringify(payload) }),
    onSuccess: () => {
      queryClient.invalidateQueries({ queryKey: ["packages", params.eventId] });
      toast.success("Package created");
    },
    onError: (error) => toast.error(error instanceof ApiError ? error.message : "Unable to create package"),
  });

  return (
    <div className="space-y-8">
      <div>
        <p className="text-xs uppercase tracking-[0.24em] text-muted-foreground">Catalog</p>
        <h1 className="mt-2 font-heading text-4xl">Packages</h1>
      </div>
      <form
        className="grid gap-4 rounded-3xl border bg-card p-6 shadow-sm md:grid-cols-2"
        onSubmit={(formEvent) => {
          formEvent.preventDefault();
          const form = new FormData(formEvent.currentTarget);
          const price = Number(form.get("price") || 0);
          create.mutate({
            name: String(form.get("name")),
            package_type: price > 0 ? "paid" : "free",
            price,
            companion_limit: Number(form.get("companion_limit") || 0),
            min_group_size: Number(form.get("min_group_size") || 1),
            max_group_size: Number(form.get("max_group_size") || 1),
            quantity: form.get("quantity") ? Number(form.get("quantity")) : null,
            entitlements: ["admission"],
          });
          formEvent.currentTarget.reset();
        }}
      >
        <div className="space-y-2">
          <Label htmlFor="name">Name</Label>
          <Input id="name" name="name" required />
        </div>
        <div className="space-y-2">
          <Label htmlFor="price">Price</Label>
          <Input id="price" name="price" type="number" min="0" step="0.01" defaultValue="0" />
        </div>
        <div className="space-y-2">
          <Label htmlFor="companion_limit">Companion limit</Label>
          <Input id="companion_limit" name="companion_limit" type="number" min="0" defaultValue="0" />
        </div>
        <div className="space-y-2">
          <Label htmlFor="quantity">Quantity</Label>
          <Input id="quantity" name="quantity" type="number" min="1" placeholder="Unlimited" />
        </div>
        <div className="space-y-2">
          <Label htmlFor="min_group_size">Minimum group size</Label>
          <Input id="min_group_size" name="min_group_size" type="number" min="1" defaultValue="1" />
        </div>
        <div className="space-y-2">
          <Label htmlFor="max_group_size">Maximum group size</Label>
          <Input id="max_group_size" name="max_group_size" type="number" min="1" defaultValue="1" />
        </div>
        <div className="md:col-span-2">
          <Button type="submit">Create package</Button>
        </div>
      </form>
      <div className="grid gap-4 md:grid-cols-2">
        {packages.data?.map((item) => (
          <Card key={item.id}>
            <CardHeader className="flex flex-row items-center justify-between">
              <CardTitle>{item.name}</CardTitle>
              <Badge>{item.package_type}</Badge>
            </CardHeader>
            <CardContent className="space-y-1 text-sm">
              <p>
                {item.currency} {item.price}
              </p>
              <p>
                Sold {item.sold_count}
                {item.quantity ? ` / ${item.quantity}` : ""}
              </p>
              <p>Companions up to {item.companion_limit}</p>
              <p>Entitlements: {item.entitlements.join(", ") || "none"}</p>
              {templates.data ? (
                <label className="block pt-2">
                  <span className="text-muted-foreground">Ticket design</span>
                  <select
                    className="mt-1 h-9 w-full rounded-lg border bg-background px-3 text-sm"
                    value={item.ticket_template_id ?? ""}
                    onChange={(event) =>
                      setTemplate.mutate({ packageId: item.id, templateId: event.target.value || null })
                    }
                  >
                    <option value="">Event default</option>
                    {templates.data.map((template) => (
                      <option key={template.id} value={template.id}>
                        {template.name}
                      </option>
                    ))}
                  </select>
                </label>
              ) : null}
            </CardContent>
          </Card>
        ))}
      </div>
    </div>
  );
}
