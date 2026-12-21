import type { Metadata } from "next";
import { notFound } from "next/navigation";
import { MicrositeView } from "@/components/microsite-view";
import { fetchPublicMicrosite } from "@/lib/public-api";

type PageProps = { params: Promise<{ slug: string }> };

export async function generateMetadata({ params }: PageProps): Promise<Metadata> {
  const { slug } = await params;
  const data = await fetchPublicMicrosite(slug);
  if (!data) return { title: "Event not found" };
  return {
    title: data.seo.title,
    description: data.seo.description ?? undefined,
    robots: data.seo.robots_index ? { index: true, follow: true } : { index: false, follow: false },
    alternates: { canonical: data.seo.canonical_url },
    openGraph: {
      title: data.seo.title,
      description: data.seo.description ?? undefined,
      images: data.seo.image_url ? [data.seo.image_url] : undefined,
    },
  };
}

export default async function PublicEventPage({ params }: PageProps) {
  const { slug } = await params;
  const data = await fetchPublicMicrosite(slug);
  if (!data) notFound();
  return <MicrositeView data={data} />;
}
