"use client";

import { useQuery, useQueryClient } from "@tanstack/react-query";
import { useParams } from "next/navigation";
import { useEffect, useRef, useState } from "react";
import { toast } from "sonner";
import { Button } from "@/components/ui/button";
import { Input } from "@/components/ui/input";
import { Label } from "@/components/ui/label";
import { api, apiBlob, ApiError } from "@/lib/api";
import type { LayoutElement, TicketLayout, TicketTemplate } from "@/lib/payments";

const VARIABLES =
  "{{attendee_name}} {{attendee_id}} {{event_name}} {{registration_id}} {{ticket_id}} {{package}} {{date}} {{venue}} {{company}}";

const NEW_ELEMENTS: Record<LayoutElement["type"], LayoutElement> = {
  text: { type: "text", x: 60, y: 60, w: 360, h: 40, content: "{{attendee_name}}", font_size: 28, color: "#111827", align: "left" },
  qr: { type: "qr", x: 60, y: 60, w: 200, h: 200 },
  image: { type: "image", x: 60, y: 60, w: 160, h: 100, src: null },
  shape: { type: "shape", x: 60, y: 60, w: 200, h: 40, color: "#0f766e", radius: 0 },
};

function message(error: unknown) {
  return error instanceof ApiError ? error.message : "Something went wrong";
}

function Designer({ eventId, template, onSaved }: { eventId: string; template: TicketTemplate; onSaved: (id: string) => void }) {
  const [name, setName] = useState(template.name);
  const [layout, setLayout] = useState<TicketLayout>(template.layout);
  const [selected, setSelected] = useState<number | null>(null);
  const [preview, setPreview] = useState<string | null>(null);
  const [busy, setBusy] = useState(false);
  const holder = useRef<HTMLDivElement>(null);
  const [scale, setScale] = useState(0.6);
  const drag = useRef<{ index: number; x: number; y: number; startX: number; startY: number } | null>(null);
  const base = `/api/v1/events/${eventId}/ticket-templates`;

  useEffect(() => {
    const node = holder.current;
    if (!node) return;
    const observer = new ResizeObserver(() => setScale(Math.min(node.clientWidth / layout.width, 1)));
    observer.observe(node);
    return () => observer.disconnect();
  }, [layout.width]);

  const patch = (index: number, changes: Partial<LayoutElement>) =>
    setLayout((current) => ({
      ...current,
      elements: current.elements.map((item, i) => (i === index ? { ...item, ...changes } : item)),
    }));

  const move = (index: number, step: number) => {
    const target = index + step;
    if (target < 0 || target >= layout.elements.length) return;
    const elements = [...layout.elements];
    [elements[index], elements[target]] = [elements[target], elements[index]];
    setLayout({ ...layout, elements });
    setSelected(target);
  };

  async function run(action: () => Promise<void>) {
    setBusy(true);
    try {
      await action();
    } catch (error) {
      toast.error(message(error));
    } finally {
      setBusy(false);
    }
  }

  const save = (asNew: boolean) =>
    run(async () => {
      const saved = await api<TicketTemplate>(asNew ? base : `${base}/${template.id}`, {
        method: asNew ? "POST" : "PUT",
        body: JSON.stringify({
          name: asNew ? `${name} copy` : name,
          category: template.category,
          layout,
        }),
      });
      toast.success(`Saved ${saved.name}, version ${saved.version_number}`);
      onSaved(saved.id);
    });

  const active = selected === null ? null : layout.elements[selected];
  const numberField = (label: string, key: "x" | "y" | "w" | "h" | "font_size" | "radius") => (
    <div key={key} className="space-y-1">
      <Label htmlFor={key}>{label}</Label>
      <Input
        id={key}
        type="number"
        value={active?.[key] ?? 0}
        onChange={(event) => patch(selected!, { [key]: Math.max(0, Math.round(Number(event.target.value))) })}
      />
    </div>
  );

  return (
    <div className="space-y-6">
      <div className="flex flex-wrap items-end gap-3">
        <div className="space-y-1">
          <Label htmlFor="template-name">Design name</Label>
          <Input id="template-name" value={name} onChange={(event) => setName(event.target.value)} />
        </div>
        <div className="space-y-1">
          <Label htmlFor="background">Background</Label>
          <Input
            id="background"
            type="color"
            className="w-16"
            value={layout.background}
            onChange={(event) => setLayout({ ...layout, background: event.target.value })}
          />
        </div>
        {(Object.keys(NEW_ELEMENTS) as LayoutElement["type"][]).map((type) => (
          <Button
            key={type}
            variant="outline"
            onClick={() => {
              setLayout({ ...layout, elements: [...layout.elements, NEW_ELEMENTS[type]] });
              setSelected(layout.elements.length);
            }}
          >
            Add {type === "qr" ? "QR" : type}
          </Button>
        ))}
      </div>

      <div ref={holder} className="rounded-3xl border bg-muted/40 p-0 shadow-sm">
        <div style={{ height: layout.height * scale }} className="overflow-hidden">
          <div
            className="relative origin-top-left"
            style={{ width: layout.width, height: layout.height, transform: `scale(${scale})`, background: layout.background }}
            onPointerMove={(event) => {
              const current = drag.current;
              if (!current) return;
              patch(current.index, {
                x: Math.max(0, Math.round(current.x + (event.clientX - current.startX) / scale)),
                y: Math.max(0, Math.round(current.y + (event.clientY - current.startY) / scale)),
              });
            }}
            onPointerUp={() => (drag.current = null)}
            onPointerLeave={() => (drag.current = null)}
          >
            {layout.elements.map((element, index) => (
              <div
                key={index}
                role="button"
                tabIndex={0}
                aria-label={`${element.type} element ${index + 1}`}
                className={`absolute cursor-move touch-none overflow-hidden select-none ${selected === index ? "outline-4 outline-sky-500" : ""}`}
                style={{ left: element.x, top: element.y, width: element.w, height: element.h }}
                onFocus={() => setSelected(index)}
                onPointerDown={(event) => {
                  setSelected(index);
                  drag.current = { index, x: element.x, y: element.y, startX: event.clientX, startY: event.clientY };
                }}
                onKeyDown={(event) => {
                  const steps: Record<string, [number, number]> = {
                    ArrowLeft: [-5, 0],
                    ArrowRight: [5, 0],
                    ArrowUp: [0, -5],
                    ArrowDown: [0, 5],
                  };
                  const step = steps[event.key];
                  if (!step) return;
                  event.preventDefault();
                  patch(index, { x: Math.max(0, element.x + step[0]), y: Math.max(0, element.y + step[1]) });
                }}
              >
                {element.type === "text" ? (
                  <div
                    className="whitespace-pre-wrap"
                    style={{ fontSize: element.font_size, lineHeight: 1.35, color: element.color, textAlign: element.align }}
                  >
                    {element.content}
                  </div>
                ) : element.type === "shape" ? (
                  <div className="size-full" style={{ background: element.color, borderRadius: element.radius }} />
                ) : element.type === "image" && element.src ? (
                  // eslint-disable-next-line @next/next/no-img-element
                  <img src={element.src} alt="" draggable={false} className="max-h-full max-w-full" />
                ) : (
                  <div className="flex size-full items-center justify-center border-4 border-dashed border-gray-400 bg-white text-3xl text-gray-500">
                    {element.type === "qr" ? "QR" : "Image"}
                  </div>
                )}
              </div>
            ))}
          </div>
        </div>
      </div>
      <p className="text-sm text-muted-foreground">
        Drag elements or use the arrow keys. Available variables: {VARIABLES}
      </p>

      {active ? (
        <section className="grid gap-4 rounded-3xl border bg-card p-6 shadow-sm md:grid-cols-4">
          <h2 className="font-heading text-2xl capitalize md:col-span-4">{active.type} element</h2>
          {numberField("X", "x")}
          {numberField("Y", "y")}
          {numberField("Width", "w")}
          {numberField("Height", "h")}
          {active.type === "text" ? (
            <>
              <div className="space-y-1 md:col-span-2">
                <Label htmlFor="content">Text</Label>
                <Input id="content" value={active.content ?? ""} onChange={(event) => patch(selected!, { content: event.target.value })} />
              </div>
              {numberField("Font size", "font_size")}
              <div className="space-y-1">
                <Label htmlFor="align">Alignment</Label>
                <select
                  id="align"
                  className="h-9 w-full rounded-lg border bg-background px-3 text-sm"
                  value={active.align ?? "left"}
                  onChange={(event) => patch(selected!, { align: event.target.value as LayoutElement["align"] })}
                >
                  <option value="left">Left</option>
                  <option value="center">Center</option>
                  <option value="right">Right</option>
                </select>
              </div>
            </>
          ) : null}
          {active.type === "shape" ? numberField("Corner radius", "radius") : null}
          {active.type === "text" || active.type === "shape" ? (
            <div className="space-y-1">
              <Label htmlFor="color">Color</Label>
              <Input id="color" type="color" value={active.color ?? "#111827"} onChange={(event) => patch(selected!, { color: event.target.value })} />
            </div>
          ) : null}
          {active.type === "image" ? (
            <div className="space-y-1 md:col-span-2">
              <Label htmlFor="image">Image or logo (PNG or JPEG, up to 500 KB)</Label>
              <Input
                id="image"
                type="file"
                accept="image/png,image/jpeg"
                onChange={(event) => {
                  const file = event.target.files?.[0];
                  if (!file) return;
                  if (file.size > 500 * 1024) {
                    toast.error("Choose an image of 500 KB or less");
                    return;
                  }
                  const index = selected!;
                  const reader = new FileReader();
                  reader.onload = () => patch(index, { src: String(reader.result) });
                  reader.readAsDataURL(file);
                }}
              />
            </div>
          ) : null}
          <div className="flex flex-wrap items-end gap-2 md:col-span-4">
            <Button variant="outline" onClick={() => move(selected!, 1)}>
              Bring forward
            </Button>
            <Button variant="outline" onClick={() => move(selected!, -1)}>
              Send back
            </Button>
            <Button
              variant="ghost"
              onClick={() => {
                setLayout({ ...layout, elements: layout.elements.filter((_, i) => i !== selected) });
                setSelected(null);
              }}
            >
              Delete element
            </Button>
          </div>
        </section>
      ) : null}

      <div className="flex flex-wrap gap-2">
        <Button disabled={busy} onClick={() => save(false)}>
          Save new version
        </Button>
        <Button disabled={busy} variant="outline" onClick={() => save(true)}>
          Save as new design
        </Button>
        <Button
          disabled={busy}
          variant="outline"
          onClick={() =>
            run(async () => {
              const blob = await apiBlob(`${base}/preview`, { method: "POST", body: JSON.stringify(layout) });
              setPreview((old) => {
                if (old) URL.revokeObjectURL(old);
                return URL.createObjectURL(blob);
              });
            })
          }
        >
          Preview
        </Button>
      </div>
      <p className="text-sm text-muted-foreground">
        Tickets already issued keep the version they were issued with. Reissue a ticket to apply a new design.
      </p>
      {preview ? (
        // eslint-disable-next-line @next/next/no-img-element
        <img src={preview} alt="Ticket preview with sample data" className="max-w-full rounded-2xl border" />
      ) : null}
    </div>
  );
}

export default function TicketDesignerPage() {
  const params = useParams<{ eventId: string }>();
  const queryClient = useQueryClient();
  const [chosen, setChosen] = useState<string | null>(null);
  const templates = useQuery({
    queryKey: ["ticket-templates", params.eventId],
    queryFn: () => api<TicketTemplate[]>(`/api/v1/events/${params.eventId}/ticket-templates`),
    refetchOnWindowFocus: false,
  });

  if (templates.isLoading) return <p>Loading designs...</p>;
  if (!templates.data) return <p className="text-destructive">You do not have access to ticket designs.</p>;
  const template = templates.data.find((item) => item.id === chosen) ?? templates.data[0];

  return (
    <div className="space-y-8">
      <div>
        <p className="text-xs uppercase tracking-[0.24em] text-muted-foreground">Design</p>
        <h1 className="mt-2 font-heading text-4xl">Ticket designer</h1>
      </div>
      <div className="max-w-sm space-y-1">
        <Label htmlFor="design">Design</Label>
        <select
          id="design"
          className="h-9 w-full rounded-lg border bg-background px-3 text-sm"
          value={template.id}
          onChange={(event) => setChosen(event.target.value)}
        >
          {templates.data.map((item) => (
            <option key={item.id} value={item.id}>
              {item.name} (v{item.version_number}){item.is_default ? " · default" : ""}
            </option>
          ))}
        </select>
      </div>
      <Designer
        key={`${template.id}-${template.version_number}`}
        eventId={params.eventId}
        template={template}
        onSaved={async (id) => {
          await queryClient.invalidateQueries({ queryKey: ["ticket-templates", params.eventId] });
          setChosen(id);
        }}
      />
    </div>
  );
}
