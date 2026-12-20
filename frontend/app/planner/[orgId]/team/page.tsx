"use client";


import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { useParams } from "next/navigation";
import { useState } from "react";
import { toast } from "sonner";
import { Button } from "@/components/ui/button";
import { Input } from "@/components/ui/input";
import { Label } from "@/components/ui/label";
import { api, ApiError } from "@/lib/api";
import type { Member } from "@/lib/types";

export default function PlannerTeamPage() {
  const params = useParams<{ orgId: string }>();
  const queryClient = useQueryClient();
  const [inviteLink, setInviteLink] = useState<string | null>(null);
  const members = useQuery({
    queryKey: ["members", params.orgId],
    queryFn: () => api<Member[]>(`/api/v1/organizations/${params.orgId}/members`),
  });
  const invite = useMutation({
    mutationFn: (payload: { email: string; role_code: string }) =>
      api<{ dev_token?: string | null }>(`/api/v1/organizations/${params.orgId}/invitations`, {
        method: "POST",
        body: JSON.stringify(payload),
      }),
    onSuccess: (data) => {
      queryClient.invalidateQueries({ queryKey: ["members", params.orgId] });
      if (data.dev_token) setInviteLink(`/invitations/accept?token=${data.dev_token}`);
      toast.success("Invitation sent");
    },
    onError: (error) => toast.error(error instanceof ApiError ? error.message : "Unable to invite member"),
  });

  return (
    <div className="space-y-6">
      <h1 className="text-2xl font-semibold">Team</h1>
      <form
        className="grid max-w-xl gap-3"
        onSubmit={(event) => {
          event.preventDefault();
          const form = new FormData(event.currentTarget);
          invite.mutate({ email: String(form.get("email")), role_code: String(form.get("role_code")) });
        }}
      >
        <div className="space-y-2">
          <Label htmlFor="email">Invite email</Label>
          <Input id="email" name="email" type="email" required />
        </div>
        <div className="space-y-2">
          <Label htmlFor="role_code">Role code</Label>
          <Input id="role_code" name="role_code" defaultValue="planner_staff" required />
        </div>
        <Button type="submit">Send invitation</Button>
      </form>
      {inviteLink ? <p className="text-sm">Development invitation: {inviteLink}</p> : null}
      {members.isLoading ? <p>Loading team...</p> : null}
      {members.error ? <p className="text-destructive">Unable to load team members.</p> : null}
      {members.data?.length ? (
        <ul className="space-y-2">
          {members.data.map((member) => (
            <li key={member.id} className="rounded-lg border bg-background p-3">
              {member.full_name} · {member.email} · {member.roles.join(", ")}
            </li>
          ))}
        </ul>
      ) : null}
      {members.data && members.data.length === 0 ? (
        <p className="text-muted-foreground">No team members yet.</p>
      ) : null}
    </div>
  );
}
