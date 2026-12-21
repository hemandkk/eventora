"use client";

import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { useParams } from "next/navigation";
import { useState } from "react";
import { toast } from "sonner";
import { Button } from "@/components/ui/button";
import { Card, CardContent, CardHeader, CardTitle } from "@/components/ui/card";
import { Input } from "@/components/ui/input";
import { Label } from "@/components/ui/label";
import { Textarea } from "@/components/ui/textarea";
import { api, ApiError } from "@/lib/api";
import type { MicrositePage, MicrositeSection } from "@/lib/types";

type ContentItem = { title?: string; body?: string; name?: string };

function isItemList(value: unknown): value is ContentItem[] {
  return Array.isArray(value);
}

function isStringList(value: unknown): value is string[] {
  return Array.isArray(value) && value.every((item) => typeof item === "string");
}

export default function EventMicrositePage() {
  const params = useParams<{ eventId: string }>();
  const microsite = useQuery({
    queryKey: ["microsite", params.eventId],
    queryFn: () => api<MicrositePage[]>(`/api/v1/events/${params.eventId}/microsite`),
  });
  const home = microsite.data?.[0];

  if (microsite.isLoading) return <p>Loading microsite...</p>;
  if (!home) return <p className="text-destructive">Unable to load the microsite.</p>;
  return <MicrositeEditor key={home.id} eventId={params.eventId} home={home} />;
}

function MicrositeEditor({ eventId, home }: { eventId: string; home: MicrositePage }) {
  const queryClient = useQueryClient();
  const [sections, setSections] = useState<MicrositeSection[]>(home.sections);
  const [seoTitle, setSeoTitle] = useState(home.seo_title ?? "");
  const [seoDescription, setSeoDescription] = useState(home.seo_description ?? "");
  const [robotsIndex, setRobotsIndex] = useState(home.robots_index);

  const save = useMutation({
    mutationFn: async () => {
      await api(`/api/v1/events/${eventId}/microsite/pages/${home.id}`, {
        method: "PATCH",
        body: JSON.stringify({ seo_title: seoTitle, seo_description: seoDescription, robots_index: robotsIndex }),
      });
      await api(`/api/v1/events/${eventId}/microsite/pages/${home.id}/sections`, {
        method: "PUT",
        body: JSON.stringify({ sections }),
      });
    },
    onSuccess: () => {
      queryClient.invalidateQueries({ queryKey: ["microsite", eventId] });
      toast.success("Microsite saved");
    },
    onError: (error) => toast.error(error instanceof ApiError ? error.message : "Unable to save microsite"),
  });

  function patchSection(index: number, updater: (section: MicrositeSection) => MicrositeSection) {
    setSections((current) => current.map((section, currentIndex) => (currentIndex === index ? updater(section) : section)));
  }

  return (
    <div className="space-y-8">
      <div className="flex flex-wrap items-end justify-between gap-4">
        <div>
          <p className="text-xs uppercase tracking-[0.24em] text-muted-foreground">Public website</p>
          <h1 className="mt-2 font-heading text-4xl">Microsite builder</h1>
          <p className="mt-2 max-w-2xl text-muted-foreground">
            Shape homepage sections, highlight cards, and search metadata before publishing.
          </p>
        </div>
        <Button onClick={() => save.mutate()} disabled={save.isPending}>
          {save.isPending ? "Saving..." : "Save microsite"}
        </Button>
      </div>
      <Card>
        <CardHeader>
          <CardTitle className="font-heading text-2xl">Search metadata</CardTitle>
        </CardHeader>
        <CardContent className="grid max-w-3xl gap-4">
          <div className="space-y-2">
            <Label htmlFor="seo_title">SEO title</Label>
            <Input id="seo_title" value={seoTitle} onChange={(event) => setSeoTitle(event.target.value)} />
          </div>
          <div className="space-y-2">
            <Label htmlFor="seo_description">SEO description</Label>
            <Textarea id="seo_description" value={seoDescription} onChange={(event) => setSeoDescription(event.target.value)} />
          </div>
          <label className="flex items-center gap-2 text-sm">
            <input type="checkbox" checked={robotsIndex} onChange={(event) => setRobotsIndex(event.target.checked)} />
            Allow search indexing
          </label>
        </CardContent>
      </Card>
      <div className="space-y-4">
        {sections.map((section, index) => (
          <Card key={section.id}>
            <CardHeader className="flex flex-row items-center justify-between gap-3">
              <CardTitle className="font-heading text-2xl capitalize">{section.section_type}</CardTitle>
              <label className="flex items-center gap-2 text-sm">
                <input
                  type="checkbox"
                  checked={section.is_visible}
                  onChange={(event) => patchSection(index, (current) => ({ ...current, is_visible: event.target.checked }))}
                />
                Visible
              </label>
            </CardHeader>
            <CardContent className="grid gap-4">
              {Object.entries(section.content).map(([key, value]) => {
                if (typeof value === "string") {
                  return (
                    <div key={key} className="space-y-2">
                      <Label htmlFor={`${section.id}-${key}`}>{key.replaceAll("_", " ")}</Label>
                      {value.length > 80 || key === "body" || key === "subheadline" ? (
                        <Textarea
                          id={`${section.id}-${key}`}
                          value={value}
                          onChange={(event) =>
                            patchSection(index, (current) => ({
                              ...current,
                              content: { ...current.content, [key]: event.target.value },
                            }))
                          }
                        />
                      ) : (
                        <Input
                          id={`${section.id}-${key}`}
                          value={value}
                          onChange={(event) =>
                            patchSection(index, (current) => ({
                              ...current,
                              content: { ...current.content, [key]: event.target.value },
                            }))
                          }
                        />
                      )}
                    </div>
                  );
                }
                if (key === "items" && isItemList(value)) {
                  const items = value as ContentItem[];
                  return (
                    <div key={key} className="space-y-3">
                      <div className="flex items-center justify-between">
                        <Label>{key.replaceAll("_", " ")}</Label>
                        <Button
                          type="button"
                          variant="outline"
                          onClick={() =>
                            patchSection(index, (current) => ({
                              ...current,
                              content: {
                                ...current.content,
                                [key]: [...((current.content[key] as ContentItem[]) ?? []), { title: "", body: "" }],
                              },
                            }))
                          }
                        >
                          Add item
                        </Button>
                      </div>
                      {items.length === 0 ? <p className="text-sm text-muted-foreground">No items yet.</p> : null}
                      {items.map((item, itemIndex) => (
                        <div key={`${section.id}-${key}-${itemIndex}`} className="grid gap-3 rounded-2xl border bg-muted/40 p-4 md:grid-cols-[1fr_1.4fr_auto]">
                          <Input
                            value={item.title || item.name || ""}
                            placeholder="Title"
                            onChange={(event) =>
                              patchSection(index, (current) => {
                                const currentItems = [...((current.content[key] as ContentItem[]) ?? [])];
                                currentItems[itemIndex] = { ...currentItems[itemIndex], title: event.target.value };
                                return { ...current, content: { ...current.content, [key]: currentItems } };
                              })
                            }
                          />
                          <Input
                            value={item.body || ""}
                            placeholder="Details"
                            onChange={(event) =>
                              patchSection(index, (current) => {
                                const currentItems = [...((current.content[key] as ContentItem[]) ?? [])];
                                currentItems[itemIndex] = { ...currentItems[itemIndex], body: event.target.value };
                                return { ...current, content: { ...current.content, [key]: currentItems } };
                              })
                            }
                          />
                          <Button
                            type="button"
                            variant="ghost"
                            onClick={() =>
                              patchSection(index, (current) => ({
                                ...current,
                                content: {
                                  ...current.content,
                                  [key]: ((current.content[key] as ContentItem[]) ?? []).filter(
                                    (_, currentIndex) => currentIndex !== itemIndex,
                                  ),
                                },
                              }))
                            }
                          >
                            Remove
                          </Button>
                        </div>
                      ))}
                    </div>
                  );
                }
                if (key === "images" && isStringList(value)) {
                  return (
                    <div key={key} className="space-y-3">
                      <div className="flex items-center justify-between">
                        <Label>{key.replaceAll("_", " ")}</Label>
                        <Button
                          type="button"
                          variant="outline"
                          onClick={() =>
                            patchSection(index, (current) => ({
                              ...current,
                              content: {
                                ...current.content,
                                [key]: [...((current.content[key] as string[]) ?? []), ""],
                              },
                            }))
                          }
                        >
                          Add image URL
                        </Button>
                      </div>
                      {value.map((item, itemIndex) => (
                        <div key={`${section.id}-${key}-${itemIndex}`} className="flex gap-2">
                          <Input
                            value={item}
                            placeholder="https://"
                            onChange={(event) =>
                              patchSection(index, (current) => {
                                const currentItems = [...((current.content[key] as string[]) ?? [])];
                                currentItems[itemIndex] = event.target.value;
                                return { ...current, content: { ...current.content, [key]: currentItems } };
                              })
                            }
                          />
                          <Button
                            type="button"
                            variant="ghost"
                            onClick={() =>
                              patchSection(index, (current) => ({
                                ...current,
                                content: {
                                  ...current.content,
                                  [key]: ((current.content[key] as string[]) ?? []).filter(
                                    (_, currentIndex) => currentIndex !== itemIndex,
                                  ),
                                },
                              }))
                            }
                          >
                            Remove
                          </Button>
                        </div>
                      ))}
                    </div>
                  );
                }
                return null;
              })}
            </CardContent>
          </Card>
        ))}
      </div>
      <Button onClick={() => save.mutate()} disabled={save.isPending}>
        {save.isPending ? "Saving..." : "Save microsite"}
      </Button>
    </div>
  );
}
