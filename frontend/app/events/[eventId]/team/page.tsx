"use client";

import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { useParams } from "next/navigation";
import { toast } from "sonner";
import { Button } from "@/components/ui/button";
import { Input } from "@/components/ui/input";
import { api, ApiError } from "@/lib/api";
import type { Member } from "@/lib/types";

export default function EventTeamPage() {
  const params = useParams<{ eventId: string }>();
  const queryClient = useQueryClient();
  const members = useQuery({
    queryKey: ["event-members", params.eventId],
    queryFn: () => api<Member[]>(`/api/v1/events/${params.eventId}/members`),
  });
  const addMember = useMutation({
    mutationFn: (payload: { email: string; role_code: string }) =>
      api(`/api/v1/events/${params.eventId}/members`, { method: "POST", body: JSON.stringify(payload) }),
    onSuccess: () => {
      queryClient.invalidateQueries({ queryKey: ["event-members", params.eventId] });
      toast.success("Member added");
    },
    onError: (error) => toast.error(error instanceof ApiError ? error.message : "Unable to add member"),
  });

  return (
    <div className="space-y-6">
      <div>
        <p className="text-xs uppercase tracking-[0.24em] text-muted-foreground">Access</p>
        <h1 className="mt-2 font-heading text-4xl">Event team</h1>
      </div>
      <form
        className="flex max-w-2xl flex-wrap gap-2 rounded-3xl border bg-card p-4"
        onSubmit={(formEvent) => {
          formEvent.preventDefault();
          const form = new FormData(formEvent.currentTarget);
          addMember.mutate({ email: String(form.get("email")), role_code: String(form.get("role_code")) });
        }}
      >
        <Input name="email" type="email" placeholder="Member email" required />
        <Input name="role_code" defaultValue="event_admin" />
        <Button type="submit">Add member</Button>
      </form>
      {members.isLoading ? <p>Loading team...</p> : null}
      {members.error ? <p className="text-destructive">Unable to load event members.</p> : null}
      {members.data?.length ? (
        <ul className="space-y-2">
          {members.data.map((member) => (
            <li key={member.id} className="rounded-2xl border bg-card p-4">
              {member.full_name} · {member.email} · {member.roles.join(", ")}
            </li>
          ))}
        </ul>
      ) : null}
    </div>
  );
}
