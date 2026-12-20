"use client";

export const instant = false;


import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { useParams } from "next/navigation";
import { toast } from "sonner";
import { Button } from "@/components/ui/button";
import { Input } from "@/components/ui/input";
import { Label } from "@/components/ui/label";
import { Textarea } from "@/components/ui/textarea";
import { api, ApiError } from "@/lib/api";
import type { Organization } from "@/lib/types";

export default function PlannerProfilePage() {
  const params = useParams<{ orgId: string }>();
  const queryClient = useQueryClient();
  const query = useQuery({
    queryKey: ["org", params.orgId],
    queryFn: () => api<Organization>(`/api/v1/organizations/${params.orgId}`),
  });
  const save = useMutation({
    mutationFn: (payload: Partial<Organization>) =>
      api(`/api/v1/organizations/${params.orgId}`, { method: "PATCH", body: JSON.stringify(payload) }),
    onSuccess: () => {
      queryClient.invalidateQueries({ queryKey: ["org", params.orgId] });
      toast.success("Organization updated");
    },
    onError: (error) => toast.error(error instanceof ApiError ? error.message : "Unable to save"),
  });

  if (!query.data) return <p>Loading organization...</p>;

  return (
    <form
      className="max-w-xl space-y-4"
      onSubmit={(event) => {
        event.preventDefault();
        const form = new FormData(event.currentTarget);
        save.mutate({
          name: String(form.get("name")),
          description: String(form.get("description")),
          contact_name: String(form.get("contact_name")),
          phone: String(form.get("phone")),
        });
      }}
    >
      <h1 className="text-2xl font-semibold">Organization profile</h1>
      <div className="space-y-2">
        <Label htmlFor="name">Name</Label>
        <Input id="name" name="name" defaultValue={query.data.name} />
      </div>
      <div className="space-y-2">
        <Label htmlFor="contact_name">Contact person</Label>
        <Input id="contact_name" name="contact_name" defaultValue={query.data.contact_name ?? ""} />
      </div>
      <div className="space-y-2">
        <Label htmlFor="phone">Phone</Label>
        <Input id="phone" name="phone" defaultValue={query.data.phone ?? ""} />
      </div>
      <div className="space-y-2">
        <Label htmlFor="description">Description</Label>
        <Textarea id="description" name="description" defaultValue={query.data.description ?? ""} />
      </div>
      <Button type="submit">Save</Button>
    </form>
  );
}
