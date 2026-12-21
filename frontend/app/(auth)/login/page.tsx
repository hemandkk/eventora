"use client";

import Link from "next/link";
import { useRouter } from "next/navigation";
import { useState } from "react";
import { LoginForm } from "@/components/auth-form";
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
    <div className="grid min-h-screen lg:grid-cols-[1.1fr_0.9fr]">
      <section className="relative hidden overflow-hidden bg-sidebar px-12 py-16 text-sidebar-foreground lg:flex lg:flex-col lg:justify-between">
        <div>
          <p className="text-xs uppercase tracking-[0.32em] text-sidebar-primary">Eventora</p>
          <h1 className="mt-6 max-w-lg font-heading text-5xl leading-tight">Host every event as its own world.</h1>
          <p className="mt-5 max-w-md text-base text-sidebar-foreground/75">
            Planners create branded event websites, invite teams, and keep each tenant isolated from the first sign-in.
          </p>
        </div>
        <p className="text-sm text-sidebar-foreground/60">Cookie sessions · Workspace switching · Event microsites</p>
      </section>
      <section className="flex items-center justify-center p-6">
        <div className="w-full max-w-md rounded-3xl border bg-card p-8 shadow-sm">
          <p className="text-xs uppercase tracking-[0.24em] text-muted-foreground">Welcome back</p>
          <h2 className="mt-2 font-heading text-3xl">Sign in to Eventora</h2>
          <p className="mt-2 text-sm text-muted-foreground">Use your workspace account to continue.</p>
          <div className="mt-8 space-y-4">
            <LoginForm onSubmit={onSubmit} error={error} pending={pending} />
            <p className="text-sm text-muted-foreground">
              <Link href="/forgot-password" className="underline">
                Forgot password?
              </Link>
            </p>
          </div>
        </div>
      </section>
    </div>
  );
}
