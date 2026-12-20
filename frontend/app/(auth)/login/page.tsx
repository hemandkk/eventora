"use client";

import Link from "next/link";
import { useRouter } from "next/navigation";
import { useState } from "react";
import { LoginForm } from "@/components/auth-form";
import { Card, CardContent, CardDescription, CardHeader, CardTitle } from "@/components/ui/card";
import { api, ApiError } from "@/lib/api";
import type { User, Workspace } from "@/lib/types";

export default function LoginPage() {
  const router = useRouter();
  const [error, setError] = useState<string | null>(null);
  const [pending, setPending] = useState(false);

  async function onSubmit(values: { email: string; password: string }) {
    setPending(true);
    setError(null);
    try {
      const result = await api<{ user: User | null; mfa_required: boolean }>("/api/v1/auth/login", {
        method: "POST",
        body: JSON.stringify(values),
      });
      if (result.mfa_required) {
        router.push("/mfa");
        return;
      }
      const workspaces = await api<{ items: Workspace[] }>("/api/v1/workspaces");
      if (workspaces.items.length === 1) {
        await api("/api/v1/workspaces/select", {
          method: "POST",
          body: JSON.stringify({
            type: workspaces.items[0].type,
            organization_id: workspaces.items[0].type === "organization" ? workspaces.items[0].id : undefined,
            event_id: workspaces.items[0].type === "event" ? workspaces.items[0].id : undefined,
          }),
        });
        router.push(workspaces.items[0].href);
        return;
      }
      router.push("/workspaces");
    } catch (err) {
      setError(err instanceof ApiError ? err.message : "Unable to sign in");
    } finally {
      setPending(false);
    }
  }

  return (
    <div className="flex min-h-screen items-center justify-center bg-muted/40 p-4">
      <Card className="w-full max-w-md">
        <CardHeader>
          <CardTitle>Sign in to Eventora</CardTitle>
          <CardDescription>Use your workspace account to continue.</CardDescription>
        </CardHeader>
        <CardContent className="space-y-4">
          <LoginForm onSubmit={onSubmit} error={error} pending={pending} />
          <p className="text-sm text-muted-foreground">
            <Link href="/forgot-password" className="underline">
              Forgot password?
            </Link>
          </p>
        </CardContent>
      </Card>
    </div>
  );
}
