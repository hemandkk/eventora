# Eventora Phase 2 — Event management

Status: Implemented  
Version: 1.0  
Date: 2026-12-21

Phase 2 lets a planner create an independent event website, edit branding and homepage sections, and publish it.

## Goal

A planner can create and publish an independent event website.

## Delivered

- Planner event list and four-step creation wizard
- Unique public slug, theme selection, optional event admin invite, and contact settings
- Event settings and branding, including URL-based logo and banner fields
- Global microsite themes: Atelier, Harbor, Nocturne, Pulse
- Section-based homepage builder with SEO title, description, and indexing
- Public routes `/e/{slug}` and `/e/{slug}/{pageSlug}`
- Sitemap entries for published public pages
- Publish and unpublish controls
- Tenant isolation tests for branding and microsite access

## Public website rules

- Draft or unpublished events are not publicly readable
- Private events are not publicly readable
- Publishing a private event changes visibility to public
- Unlisted published events are reachable by URL and omitted from the sitemap

## Out of scope

- Registration, attendees, forms, and packages
- Payments and tickets
- File uploads to object storage
- Custom domains
- Phase 3 work

## Verification

- Backend tests cover wizard creation, publish, public read, duplicate slug rejection, and cross-tenant denial
- Local browser verification created Harbor Leadership Forum, saved microsite copy, published the site, and opened `/e/harbor-leadership-forum`
