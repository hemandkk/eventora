"use client";

import { useSearchParams } from "next/navigation";
import { Suspense, useEffect, useState } from "react";
import { Card, CardContent, CardHeader, CardTitle } from "@/components/ui/card";
import { api, ApiError } from "@/lib/api";

function Verify() {
  const params = useSearchParams();
  const token = params.get("token");
  const [message, setMessage] = useState(token ? "Verifying email..." : "Verification token is missing.");

  useEffect(() => {
    if (!token) return;
    api("/api/v1/auth/verify-email", { method: "POST", body: JSON.stringify({ token }) })
      .then(() => setMessage("Email verified. You can sign in."))
      .catch((err) => setMessage(err instanceof ApiError ? err.message : "Verification failed"));
  }, [token]);

  return (
    <Card className="w-full max-w-md">
      <CardHeader>
        <CardTitle>Email verification</CardTitle>
      </CardHeader>
      <CardContent>{message}</CardContent>
    </Card>
  );
}

export default function VerifyEmailPage() {
  return (
    <div className="flex min-h-screen items-center justify-center p-4">
      <Suspense>
        <Verify />
      </Suspense>
    </div>
  );
}
