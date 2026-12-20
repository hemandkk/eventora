"use client";

export const instant = false;


import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { useParams } from "next/navigation";
import { toast } from "sonner";
import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { Card, CardContent, CardHeader, CardTitle } from "@/components/ui/card";
import { api, ApiError } from "@/lib/api";
import type { EventItem, Member, Organization } from "@/lib/types";

export default function PlannerDetailPage() {
  const params = useParams<{ orgId: string }>();
  const queryClient = useQueryClient();
  const org = useQuery({
    queryKey: ["platform-org", params.orgId],
    queryFn: () => api<Organization>(`/api/v1/platform/organizations/${params.orgId}`),
  });
  const users = useQuery({
    queryKey: ["platform-org-users", params.orgId],
    queryFn: () => api<Member[]>(`/api/v1/platform/organizations/${params.orgId}/users`),
  });
  const events = useQuery({
    queryKey: ["platform-org-events", params.orgId],
    queryFn: () => api<EventItem[]>(`/api/v1/platform/organizations/${params.orgId}/events`),
  });

  const suspend = useMutation({
    mutationFn: () => api(`/api/v1/platform/organizations/${params.orgId}/suspend`, { method: "POST" }),
    onSuccess: () => {
      queryClient.invalidateQueries({ queryKey: ["platform-org", params.orgId] });
      toast.success("Planner suspended");
    },
    onError: (error) => toast.error(error instanceof ApiError ? error.message : "Unable to suspend planner"),
  });
  const activate = useMutation({
    mutationFn: () => api(`/api/v1/platform/organizations/${params.orgId}/activate`, { method: "POST" }),
    onSuccess: () => {
      queryClient.invalidateQueries({ queryKey: ["platform-org", params.orgId] });
      toast.success("Planner activated");
    },
  });

  if (org.isLoading) return <p>Loading planner...</p>;
  if (!org.data) return <p className="text-destructive">Planner not found.</p>;

  return (
    <div className="space-y-6">
      <div className="flex items-center justify-between">
        <div>
          <h1 className="text-2xl font-semibold">{org.data.name}</h1>
          <Badge variant="secondary">{org.data.status}</Badge>
        </div>
        <div className="flex gap-2">
          <Button variant="outline" onClick={() => activate.mutate()}>
            Activate
          </Button>
          <Button variant="destructive" onClick={() => suspend.mutate()}>
            Suspend
          </Button>
        </div>
      </div>
      <Card>
        <CardHeader>
          <CardTitle>Users</CardTitle>
        </CardHeader>
        <CardContent>
          {users.data?.length ? (
            <ul className="space-y-2">
              {users.data.map((member) => (
                <li key={member.id}>
                  {member.full_name} · {member.email} · {member.roles.join(", ") || "No role"}
                </li>
              ))}
            </ul>
          ) : (
            <p className="text-muted-foreground">No active users yet. The owner must accept the invitation.</p>
          )}
        </CardContent>
      </Card>
      <Card>
        <CardHeader>
          <CardTitle>Events</CardTitle>
        </CardHeader>
        <CardContent>
          {events.data?.length ? (
            <ul className="space-y-2">
              {events.data.map((event) => (
                <li key={event.id}>{event.title}</li>
              ))}
            </ul>
          ) : (
            <p className="text-muted-foreground">No events yet.</p>
          )}
        </CardContent>
      </Card>
    </div>
  );
}
