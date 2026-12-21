"use client";

import { Input } from "@/components/ui/input";
import { Label } from "@/components/ui/label";
import { Textarea } from "@/components/ui/textarea";
import type { FormField } from "@/lib/types";

export type PersonDraft = {
  full_name: string;
  email: string;
  phone: string;
  company: string;
  designation: string;
  country: string;
  answers: Record<string, string>;
};

export function emptyPerson(): PersonDraft {
  return { full_name: "", email: "", phone: "", company: "", designation: "", country: "", answers: {} };
}

const CORE_KEYS = new Set(["full_name", "email", "phone", "company", "designation", "country"]);

export function personPayload(person: PersonDraft) {
  return {
    full_name: person.full_name,
    email: person.email || null,
    phone: person.phone || null,
    company: person.company || null,
    designation: person.designation || null,
    country: person.country || null,
    answers: person.answers,
  };
}

export function RegistrationFields({
  prefix,
  person,
  onChange,
  fields,
  role,
}: {
  prefix: string;
  person: PersonDraft;
  onChange: (updater: (current: PersonDraft) => PersonDraft) => void;
  fields: FormField[];
  role: "primary" | "companion";
}) {
  const visible = fields.filter(
    (field) =>
      field.applies_to === "both" ||
      field.applies_to === role ||
      ["heading", "description", "divider"].includes(field.field_type),
  );

  function setCore(key: keyof PersonDraft, value: string) {
    onChange((current) => ({ ...current, [key]: value }));
  }

  return (
    <div className="space-y-4">
      {visible.map((field) => {
        if (field.field_type === "heading") {
          return (
            <h3 key={field.field_key} className="font-heading text-2xl">
              {field.label}
            </h3>
          );
        }
        if (field.field_type === "description") {
          return (
            <p key={field.field_key} className="text-sm text-muted-foreground">
              {field.label}
            </p>
          );
        }
        if (field.field_type === "divider") {
          return <hr key={field.field_key} />;
        }
        const value = CORE_KEYS.has(field.field_key)
          ? String(person[field.field_key as keyof PersonDraft] ?? "")
          : (person.answers[field.field_key] ?? "");
        const setValue = (next: string) => {
          if (CORE_KEYS.has(field.field_key)) {
            setCore(field.field_key as keyof PersonDraft, next);
          } else {
            onChange((current) => ({ ...current, answers: { ...current.answers, [field.field_key]: next } }));
          }
        };
        return (
          <div key={`${prefix}-${field.field_key}`} className="space-y-2">
            <Label htmlFor={`${prefix}-${field.field_key}`}>
              {field.label}
              {field.required ? " *" : ""}
            </Label>
            {field.field_type === "textarea" ? (
              <Textarea
                id={`${prefix}-${field.field_key}`}
                value={value}
                required={field.required}
                onChange={(event) => setValue(event.target.value)}
              />
            ) : field.field_type === "dropdown" || field.field_type === "radio" ? (
              <select
                id={`${prefix}-${field.field_key}`}
                value={value}
                required={field.required}
                className="h-9 w-full rounded-lg border bg-background px-3 text-sm"
                onChange={(event) => setValue(event.target.value)}
              >
                <option value="">Select</option>
                {field.options.map((option) => (
                  <option key={option} value={option}>
                    {option}
                  </option>
                ))}
              </select>
            ) : field.field_type === "checkbox" ? (
              <label className="flex items-center gap-2 text-sm">
                <input
                  type="checkbox"
                  checked={value === "yes"}
                  onChange={(event) => setValue(event.target.checked ? "yes" : "")}
                />
                {field.label}
              </label>
            ) : (
              <Input
                id={`${prefix}-${field.field_key}`}
                type={field.field_type === "email" ? "email" : field.field_type === "number" ? "number" : "text"}
                value={value}
                required={field.required}
                onChange={(event) => setValue(event.target.value)}
              />
            )}
          </div>
        );
      })}
    </div>
  );
}
