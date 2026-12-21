"use client";

import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import Link from "next/link";
import { useParams } from "next/navigation";
import { useState } from "react";
import { toast } from "sonner";
import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { Input } from "@/components/ui/input";
import { Label } from "@/components/ui/label";
import { Table, TableBody, TableCell, TableHead, TableHeader, TableRow } from "@/components/ui/table";
import { api, ApiError } from "@/lib/api";
import type { Attendee } from "@/lib/types";

export default function AttendeesPage() {
  const params = useParams<{ eventId: string }>();
  const queryClient = useQueryClient();
  const [query, setQuery] = useState("");
  const attendees = useQuery({
    queryKey: ["attendees", params.eventId, query],
    queryFn: () => api<Attendee[]>(`/api/v1/events/${params.eventId}/attendees${query ? `?q=${encodeURIComponent(query)}` : ""}`),
  });
  const create = useMutation({
    mutationFn: (payload: Record<string, string | null>) =>
      api(`/api/v1/events/${params.eventId}/attendees`, { method: "POST", body: JSON.stringify(payload) }),
    onSuccess: () => {
      queryClient.invalidateQueries({ queryKey: ["attendees", params.eventId] });
      toast.success("Attendee saved");
    },
    onError: (error) => toast.error(error instanceof ApiError ? error.message : "Unable to save attendee"),
  });

  return (
    <div className="space-y-8">
      <div className="flex flex-wrap items-end justify-between gap-4">
        <div>
          <p className="text-xs uppercase tracking-[0.24em] text-muted-foreground">Identity</p>
          <h1 className="mt-2 font-heading text-4xl">Attendees</h1>
        </div>
        <Input
          className="max-w-xs"
          placeholder="Search name, email, phone, code"
          value={query}
          onChange={(event) => setQuery(event.target.value)}
        />
      </div>
      <form
        className="grid gap-4 rounded-3xl border bg-card p-6 shadow-sm md:grid-cols-2"
        onSubmit={(formEvent) => {
          formEvent.preventDefault();
          const form = new FormData(formEvent.currentTarget);
          create.mutate({
            full_name: String(form.get("full_name")),
            email: String(form.get("email")) || null,
            phone: String(form.get("phone")) || null,
            company: String(form.get("company")) || null,
          });
          formEvent.currentTarget.reset();
        }}
      >
        <div className="space-y-2">
          <Label htmlFor="full_name">Full name</Label>
          <Input id="full_name" name="full_name" required />
        </div>
        <div className="space-y-2">
          <Label htmlFor="email">Email</Label>
          <Input id="email" name="email" type="email" />
        </div>
        <div className="space-y-2">
          <Label htmlFor="phone">Phone</Label>
          <Input id="phone" name="phone" />
        </div>
        <div className="space-y-2">
          <Label htmlFor="company">Company</Label>
          <Input id="company" name="company" />
        </div>
        <div className="md:col-span-2">
          <Button type="submit" disabled={create.isPending}>
            Add attendee
          </Button>
        </div>
      </form>
      <div className="rounded-3xl border bg-card p-4 shadow-sm">
        {attendees.isLoading ? <p>Loading attendees...</p> : null}
        {attendees.data?.length === 0 ? <p className="p-4 text-muted-foreground">No attendees yet.</p> : null}
        {attendees.data?.length ? (
          <Table>
            <TableHeader>
              <TableRow>
                <TableHead>Code</TableHead>
                <TableHead>Name</TableHead>
                <TableHead>Email</TableHead>
                <TableHead>Company</TableHead>
                <TableHead>Status</TableHead>
              </TableRow>
            </TableHeader>
            <TableBody>
              {attendees.data.map((attendee) => (
                <TableRow key={attendee.id}>
                  <TableCell>
                    <Link className="underline" href={`/events/${params.eventId}/attendees/${attendee.id}`}>
                      {attendee.attendee_code}
                    </Link>
                  </TableCell>
                  <TableCell>{attendee.full_name}</TableCell>
                  <TableCell>{attendee.email || "—"}</TableCell>
                  <TableCell>{attendee.company || "—"}</TableCell>
                  <TableCell>
                    <Badge variant="secondary">{attendee.status}</Badge>
                  </TableCell>
                </TableRow>
              ))}
            </TableBody>
          </Table>
        ) : null}
      </div>
    </div>
  );
}
