import { PROGRAM_SECTIONS, programContent } from "@/components/public-program";
import type { EventBranding, MicrositeSection, PublicMicrosite } from "@/lib/types";

function asString(value: unknown, fallback = ""): string {
  return typeof value === "string" ? value : fallback;
}

function asItems(value: unknown): { title?: string; body?: string; name?: string }[] {
  return Array.isArray(value) ? (value as { title?: string; body?: string; name?: string }[]) : [];
}

function asImages(value: unknown): string[] {
  return Array.isArray(value) ? value.filter((item): item is string => typeof item === "string" && item.length > 0) : [];
}

function resolveCtaHref(href: string, publicPath: string): string {
  if (!href || href === "#registration") return `${publicPath}/register`;
  return href;
}

function SectionBlock({
  section,
  branding,
  publicPath,
  live,
}: {
  section: MicrositeSection;
  branding: EventBranding;
  publicPath: string;
  live: React.ReactNode;
}) {
  const content = section.content ?? {};
  const title = asString(content.title, section.section_type);

  if (section.section_type === "hero") {
    return (
      <section
        className="relative overflow-hidden px-6 py-24 md:px-16"
        style={{
          background: `linear-gradient(135deg, ${branding.primary_color}, ${branding.secondary_color})`,
          color: branding.background_color,
        }}
      >
        <p className="text-xs uppercase tracking-[0.32em] opacity-80">{asString(content.eyebrow, "Eventora")}</p>
        <h1 className="mt-4 max-w-3xl font-heading text-5xl leading-tight md:text-6xl">
          {asString(content.headline)}
        </h1>
        <p className="mt-5 max-w-2xl text-lg opacity-90">{asString(content.subheadline)}</p>
        {asString(content.cta_label) ? (
          <a
            href={resolveCtaHref(asString(content.cta_href, "#registration"), publicPath)}
            className="mt-8 inline-flex rounded-full px-5 py-3 text-sm font-medium"
            style={{ background: branding.background_color, color: branding.primary_color }}
          >
            {asString(content.cta_label)}
          </a>
        ) : null}
      </section>
    );
  }

  if (section.section_type === "footer") {
    return (
      <footer className="border-t px-6 py-10 text-sm md:px-16" style={{ borderColor: `${branding.primary_color}22` }}>
        {asString(content.text)}
      </footer>
    );
  }

  return (
    <section id={section.section_type} className="px-6 py-16 md:px-16">
      <h2 className="font-heading text-3xl" style={{ color: branding.primary_color }}>
        {title}
      </h2>
      {asString(content.body) ? <p className="mt-4 max-w-3xl text-base leading-7">{asString(content.body)}</p> : null}
      {asString(content.name) || asString(content.address) ? (
        <div className="mt-4 space-y-1">
          <p className="font-medium">{asString(content.name)}</p>
          <p>{asString(content.address)}</p>
        </div>
      ) : null}
      {live}
      {!live && asItems(content.items).length ? (
        <div className="mt-8 grid gap-4 md:grid-cols-3">
          {asItems(content.items).map((item, index) => (
            <article key={`${section.id}-${index}`} className="rounded-2xl border bg-white/50 p-5">
              <h3 className="font-heading text-xl">{item.title || item.name}</h3>
              {item.body ? <p className="mt-2 text-sm leading-6 opacity-80">{item.body}</p> : null}
            </article>
          ))}
        </div>
      ) : null}
      {asImages(content.images).length ? (
        <div className="mt-8 grid gap-4 md:grid-cols-3">
          {asImages(content.images).map((image) => (
            // eslint-disable-next-line @next/next/no-img-element
            <img key={image} src={image} alt="" className="h-48 w-full rounded-2xl object-cover" />
          ))}
        </div>
      ) : null}
    </section>
  );
}

export function MicrositeView({ data }: { data: PublicMicrosite }) {
  const { branding, page, event } = data;
  return (
    <div
      className="min-h-screen"
      style={{
        background: branding.background_color,
        color: branding.text_color,
        fontFamily: `${branding.body_font}, sans-serif`,
      }}
    >
      <header className="flex items-center justify-between px-6 py-5 md:px-16">
        <div>
          <p className="text-xs uppercase tracking-[0.28em]" style={{ color: branding.secondary_color }}>
            {event.venue || "Eventora"}
          </p>
          <p className="font-heading text-xl">{event.title}</p>
        </div>
        <nav className="hidden gap-4 text-sm md:flex">
          {data.pages.map((item) => (
            <a key={item.slug} href={item.slug === "home" ? data.event.public_path : `${data.event.public_path}/${item.slug}`}>
              {item.title}
            </a>
          ))}
          <a href={`${data.event.public_path}/register`}>Register</a>
        </nav>
      </header>
      {page.sections.map((section) => (
        <SectionBlock
          key={section.id}
          section={section}
          branding={branding}
          publicPath={data.event.public_path}
          live={
            PROGRAM_SECTIONS.includes(section.section_type)
              ? programContent(section.section_type, data.program, event.slug, event.timezone)
              : null
          }
        />
      ))}
    </div>
  );
}
