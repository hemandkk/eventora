import type { Metadata } from "next";
import { API_URL, when } from "@/lib/program";

type Verified = { name: string; event: string; issued_at: string };

export const metadata: Metadata = { title: "Certificate check", robots: { index: false } };

export default async function CertificatePage({ params }: { params: Promise<{ serial: string }> }) {
  const { serial } = await params;
  const response = await fetch(`${API_URL}/api/v1/public/certificates/${encodeURIComponent(serial)}`, {
    cache: "no-store",
  });
  if (!response.ok && response.status !== 404) throw new Error("Unable to check the certificate");
  const data = response.ok ? ((await response.json()) as Verified) : null;

  return (
    <main className="mx-auto max-w-md space-y-3 p-8">
      <h1 className="font-heading text-4xl">{data ? "Certificate is genuine" : "No certificate found"}</h1>
      {data ? (
        <>
          <p className="text-lg">{data.name}</p>
          <p>{data.event}</p>
          <p className="text-sm text-muted-foreground">Issued {when(data.issued_at)}</p>
        </>
      ) : (
        <p>Check the code {serial} against the one printed on the certificate.</p>
      )}
    </main>
  );
}
