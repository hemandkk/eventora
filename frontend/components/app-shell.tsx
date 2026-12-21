"use client";

import Link from "next/link";
import { usePathname, useRouter } from "next/navigation";
import { Button } from "@/components/ui/button";
import { api } from "@/lib/api";
import { cn } from "@/lib/utils";

type NavItem = { href: string; label: string };

export function AppShell({
  title,
  nav,
  children,
}: {
  title: string;
  nav: NavItem[];
  children: React.ReactNode;
}) {
  const pathname = usePathname();
  const router = useRouter();

  async function logout() {
    await api("/api/v1/auth/logout", { method: "POST" });
    router.push("/login");
  }

  return (
    <div className="min-h-screen bg-background">
      <div className="flex min-h-screen">
        <aside className="hidden w-72 shrink-0 bg-sidebar px-5 py-6 text-sidebar-foreground md:flex md:flex-col">
          <div className="mb-10">
            <p className="text-[11px] uppercase tracking-[0.28em] text-sidebar-primary">Eventora</p>
            <h1 className="mt-2 font-heading text-2xl">{title}</h1>
          </div>
          <nav className="space-y-1">
            {nav.map((item) => {
              const nested = nav.some((other) => other.href !== item.href && other.href.startsWith(`${item.href}/`));
              const active = pathname === item.href || (!nested && pathname.startsWith(`${item.href}/`));
              return (
                <Link
                  key={item.href}
                  href={item.href}
                  className={cn(
                    "block rounded-xl px-3 py-2.5 text-sm transition-colors hover:bg-sidebar-accent",
                    active && "bg-sidebar-accent font-medium text-sidebar-primary",
                  )}
                >
                  {item.label}
                </Link>
              );
            })}
          </nav>
          <div className="mt-auto rounded-2xl border border-sidebar-border bg-sidebar-accent/60 p-4 text-sm text-sidebar-foreground/80">
            Independent event websites, membership, and operations in one workspace.
          </div>
        </aside>
        <div className="flex min-w-0 flex-1 flex-col">
          <header className="flex items-center justify-between border-b bg-card/80 px-4 py-3 backdrop-blur md:px-8">
            <div className="md:hidden">
              <p className="text-[11px] uppercase tracking-[0.24em] text-muted-foreground">Eventora</p>
              <p className="font-heading text-lg">{title}</p>
            </div>
            <div className="ml-auto flex items-center gap-2">
              <Button variant="outline" onClick={() => router.push("/workspaces")}>
                Workspaces
              </Button>
              <Button variant="ghost" onClick={logout}>
                Log out
              </Button>
            </div>
          </header>
          <nav className="flex gap-2 overflow-x-auto border-b bg-card px-4 py-2 md:hidden">
            {nav.map((item) => {
              const nested = nav.some((other) => other.href !== item.href && other.href.startsWith(`${item.href}/`));
              const active = pathname === item.href || (!nested && pathname.startsWith(`${item.href}/`));
              return (
                <Link
                  key={item.href}
                  href={item.href}
                  className={cn(
                    "shrink-0 rounded-full border px-3 py-1.5 text-sm",
                    active ? "border-primary bg-primary text-primary-foreground" : "bg-background",
                  )}
                >
                  {item.label}
                </Link>
              );
            })}
          </nav>
          <main className="flex-1 p-4 md:p-8">{children}</main>
        </div>
      </div>
    </div>
  );
}
