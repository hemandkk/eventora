"use client";

import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import Link from "next/link";
import { useState } from "react";
import { toast } from "sonner";
import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { Dialog, DialogContent, DialogHeader, DialogTitle, DialogTrigger } from "@/components/ui/dialog";
import { Input } from "@/components/ui/input";
import { Label } from "@/components/ui/label";
import { Table, TableBody, TableCell, TableHead, TableHeader, TableRow } from "@/components/ui/table";
import { api, ApiError } from "@/lib/api";
import type { Organization } from "@/lib/types";

export default function PlannersPage() {
  const queryClient = useQueryClient();
  const [search, setSearch] = useState("");
  const [open, setOpen] = useState(false);
  const [inviteLink, setInviteLink] = useState<string | null>(null);
  const query = useQuery({
    queryKey: ["planners", search],
    queryFn: () =>
      api<{ items: Organization[]; total: number }>(
        `/api/v1/platform/organizations?search=${encodeURIComponent(search)}`,
      ),
  });

  const create = useMutation({
    mutationFn: (payload: Record<string, string>) =>
      api<{ organization: Organization; owner_invitation_token: string | null }>("/api/v1/platform/organizations", {
        method: "POST",
        body: JSON.stringify(payload),
      }),
    onSuccess: (data) => {
      queryClient.invalidateQueries({ queryKey: ["planners"] });
      setOpen(false);
      if (data.owner_invitation_token) {
        setInviteLink(`/invitations/accept?token=${data.owner_invitation_token}`);
      }
      toast.success("Planner created");
    },
    onError: (error) => toast.error(error instanceof ApiError ? error.message : "Unable to create planner"),
  });

  return (
    <div className="space-y-6">
      <div className="flex flex-col gap-3 md:flex-row md:items-center md:justify-between">
        <h1 className="text-2xl font-semibold">Planners</h1>
        <Dialog open={open} onOpenChange={setOpen}>
          <DialogTrigger className="inline-flex h-9 items-center rounded-lg bg-primary px-3 text-sm text-primary-foreground">
            Create planner
          </DialogTrigger>
          <DialogContent>
            <DialogHeader>
              <DialogTitle>Create planner organization</DialogTitle>
            </DialogHeader>
            <form
              className="space-y-3"
              onSubmit={(event) => {
                event.preventDefault();
                const form = new FormData(event.currentTarget);
                create.mutate({
                  name: String(form.get("name")),
                  owner_name: String(form.get("owner_name")),
                  owner_email: String(form.get("owner_email")),
                  email: String(form.get("owner_email")),
                });
              }}
            >
              <div className="space-y-2">
                <Label htmlFor="name">Organization name</Label>
                <Input id="name" name="name" required />
              </div>
              <div className="space-y-2">
                <Label htmlFor="owner_name">Owner name</Label>
                <Input id="owner_name" name="owner_name" required />
              </div>
              <div className="space-y-2">
                <Label htmlFor="owner_email">Owner email</Label>
                <Input id="owner_email" name="owner_email" type="email" required />
              </div>
              <Button type="submit" disabled={create.isPending}>
                {create.isPending ? "Creating..." : "Create"}
              </Button>
            </form>
          </DialogContent>
        </Dialog>
      </div>
      <Input placeholder="Search planners" value={search} onChange={(e) => setSearch(e.target.value)} />
      {inviteLink ? (
        <p className="text-sm">
          Owner invitation:{" "}
          <Link className="underline" href={inviteLink}>
            {inviteLink}
          </Link>
        </p>
      ) : null}
      {query.isLoading ? <p>Loading planners...</p> : null}
      {query.data?.items.length === 0 ? <p className="text-muted-foreground">No planners yet.</p> : null}
      {query.data && query.data.items.length > 0 ? (
        <Table>
          <TableHeader>
            <TableRow>
              <TableHead>Name</TableHead>
              <TableHead>Status</TableHead>
              <TableHead>Slug</TableHead>
            </TableRow>
          </TableHeader>
          <TableBody>
            {query.data.items.map((org) => (
              <TableRow key={org.id}>
                <TableCell>
                  <Link className="underline" href={`/platform/planners/${org.id}`}>
                    {org.name}
                  </Link>
                </TableCell>
                <TableCell>
                  <Badge variant="secondary">{org.status}</Badge>
                </TableCell>
                <TableCell>{org.slug}</TableCell>
              </TableRow>
            ))}
          </TableBody>
        </Table>
      ) : null}
    </div>
  );
}
