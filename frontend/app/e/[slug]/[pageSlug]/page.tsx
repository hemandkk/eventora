import type { Metadata } from "next";
import { notFound } from "next/navigation";
import { MicrositeView } from "@/components/microsite-view";
import { fetchPublicMicrosite } from "@/lib/public-api";

type PageProps = { params: Promise<{ slug: string; pageSlug: string }> };

export async function generateMetadata({ params }: PageProps): Promise<Metadata> {
  const { slug, pageSlug } = await params;
  const data = await fetchPublicMicrosite(slug, pageSlug);
  if (!data) return { title: "Event not found" };
  return {
    title: data.seo.title,
    description: data.seo.description ?? undefined,
    robots: data.seo.robots_index ? { index: true, follow: true } : { index: false, follow: false },
  };
}

export default async function PublicEventInnerPage({ params }: PageProps) {
  const { slug, pageSlug } = await params;
  const data = await fetchPublicMicrosite(slug, pageSlug);
  if (!data) notFound();
  return <MicrositeView data={data} />;
}
