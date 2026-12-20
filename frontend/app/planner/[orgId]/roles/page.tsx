"use client";

export const instant = false;


import { useQuery } from "@tanstack/react-query";
import { useParams } from "next/navigation";
import { api } from "@/lib/api";

type Role = { id: string; name: string; code: string; permission_codes: string[] };

export default function PlannerRolesPage() {
  const params = useParams<{ orgId: string }>();
  const query = useQuery({
    queryKey: ["roles", params.orgId],
    queryFn: () => api<Role[]>(`/api/v1/organizations/${params.orgId}/roles`),
  });

  if (query.isLoading) return <p>Loading roles...</p>;

  return (
    <div className="space-y-4">
      <h1 className="text-2xl font-semibold">Roles</h1>
      <ul className="space-y-3">
        {query.data?.map((role) => (
          <li key={role.id} className="rounded-lg border bg-background p-4">
            <p className="font-medium">{role.name}</p>
            <p className="text-sm text-muted-foreground">{role.code}</p>
            <p className="mt-2 text-xs text-muted-foreground">{role.permission_codes.join(", ")}</p>
          </li>
        ))}
      </ul>
    </div>
  );
}
