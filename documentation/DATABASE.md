# Eventora Database Design

Status: Phase 7 schema implemented  
Version: 1.7  
Date: 2026-12-23

PostgreSQL, SQLAlchemy 2.x, Alembic. This is the logical schema. Phase 1 tables are created by migration `992cdcffd41c_phase1_foundation`. Phase 2 tables and `events.published_at` are created by migration `c3a8f1d02b47_phase2_events_microsites`. Phase 3 attendee, registration, form, package, and import tables are created by migration `d4b9e2f13c58_phase3_registration`. Phase 4 payment, ticket, credential, confirmation, and delivery tables are created by migration `1375c7c2ae5e_phase4_payments_tickets`; all carry `organization_id` and `event_id` with forced row-level security. Raw QR tokens are not stored. Phase 5 check-in, badge, and photo tables are created by migration `333dec39bb45_phase5_onsite`, with the same tenant columns and forced row-level security. Phase 6 access, counter, entitlement, reversal, and scanner tables are created by migration `24bc305a4563_phase6_access`, again with tenant columns and forced row-level security. Phase 7 program, partner, gallery, face, certificate, and feedback tables are created by migration `23fae9be295c_phase7_program_media`, with the same tenant columns and forced row-level security. Later phases may add columns, but they must preserve the relationships and tenant boundaries defined here.

## 1. Design principles

- Normalized relational tables for core entities
- JSONB only for form answers, theme configuration, template layout, and provider metadata
- UUID primary keys internally
- Human-readable codes unique per event: `ATT-`, `REG-`, `TKT-`
- Tenant-owned rows carry `organization_id`
- Event-owned rows also carry `event_id`
- Composite foreign keys prevent cross-event references
- Common audit columns where applicable: `created_at`, `updated_at`, `created_by`, `updated_by`, `deleted_at`
- Financial, scan, audit, and ticket-issue rows are append-only
- Timestamps stored in UTC
- Soft delete for operational records; financial and scan history retained

## 2. Core ER diagram

```mermaid
erDiagram
  users ||--o{ organization_members : joins
  organizations ||--o{ organization_members : has
  organizations ||--o{ events : owns
  events ||--o{ event_members : has
  users ||--o{ event_members : assigned
  roles ||--o{ role_permissions : grants
  permissions ||--o{ role_permissions : included
  users ||--o{ user_role_assignments : holds
  roles ||--o{ user_role_assignments : assigned

  events ||--o{ attendees : scopes
  attendees ||--|| attendee_profiles : has
  events ||--o{ registrations : has
  registrations ||--o{ registration_participants : includes
  attendees ||--o{ registration_participants : participates
  registrations ||--o{ payments : billed
  registration_participants ||--o{ tickets : issued
  attendees ||--o{ tickets : holds
  attendees ||--o{ attendee_credentials : identifiedBy
  attendees ||--o{ access_entitlements : eligible
  access_points ||--o{ access_counters : has
  access_entitlements ||--o{ access_scans : consumedBy
```

## 3. Tenant boundaries

```text
organization_id
  └── event_id
        ├── attendee_id
        ├── registration_id
        ├── ticket_id
        ├── payment_id
        └── access_point_id
```

Rules:

- `events.organization_id` is required and immutable after creation except through an audited platform operation
- Child event tables include both `organization_id` and `event_id`
- References such as registration → attendee use composite keys `(event_id, attendee_id)`
- RLS is enabled on critical tenant tables
- Application queries still filter by tenant context; RLS is a second layer

RLS candidates: `attendees`, `attendee_profiles`, `registrations`, `registration_participants`, `form_responses`, `payments`, `tickets`, `attendee_credentials`, `access_scans`, `event_photos`, `attendee_consents`, `import_rows`

## 4. Identity and tenancy

### users

Platform login accounts.

- `id`, `email`, `password_hash`, `full_name`, `phone`
- `email_verified_at`, `is_active`, `mfa_enabled`
- `last_login_at`, `created_at`, `updated_at`, `deleted_at`
- Unique: `email`

### user_sessions

Redis is the session source of truth. This table stores durable session metadata for listing and revocation.

- `id`, `user_id`, `session_token_hash`, `ip_address`, `user_agent`
- `created_at`, `expires_at`, `revoked_at`, `last_seen_at`

### login_history

- `id`, `user_id`, `email_attempted`, `success`, `failure_reason`
- `ip_address`, `user_agent`, `created_at`

### mfa_factors

- `id`, `user_id`, `type`, `secret_encrypted`, `verified_at`, `created_at`

### email_tokens

- `id`, `user_id`, `purpose`, `token_hash`, `expires_at`, `consumed_at`

Purposes: email verification, password reset, invitation acceptance.

### invitations

- `id`, `organization_id`, `event_id` nullable, `email`, `role_id`
- `invited_by`, `token_hash`, `expires_at`, `accepted_at`, `status`

### organizations

Planner tenants.

- `id`, `name`, `slug`, `logo_key`, `description`
- `contact_name`, `email`, `phone`, `address`, `country`, `website`, `tax_info`
- `status`: active, inactive, suspended, archived
- `created_at`, `updated_at`, `deleted_at`
- Unique: `slug`

### organization_members

- `id`, `organization_id`, `user_id`, `status`, `created_at`
- Unique: `(organization_id, user_id)`

### events

- `id`, `organization_id`, `title`, `slug`, `timezone`
- `starts_at`, `ends_at`, `venue`, `location`, `description`
- `category`, `event_type`, `visibility`, `status`, `published_at`
- `created_at`, `updated_at`, `deleted_at`
- Unique: public `slug`
- FK: `organization_id`

### event_members

- `id`, `organization_id`, `event_id`, `user_id`, `status`
- Unique: `(event_id, user_id)`

### roles

- `id`, `scope`: platform, organization, event
- `organization_id` nullable, `event_id` nullable
- `code`, `name`, `is_system`, `is_custom`

### permissions

- `id`, `code`, `name`, `module`
- Unique: `code`
- Examples: `registration.view`, `attendee.export`, `access.scan`

### role_permissions

- `role_id`, `permission_id`
- Unique: `(role_id, permission_id)`

### user_role_assignments

- `id`, `user_id`, `role_id`
- `scope_type`, `organization_id`, `event_id`
- `starts_at`, `ends_at`, `assigned_by`, `created_at`

### audit_logs

- `id`, `organization_id`, `event_id`, `actor_user_id`
- `action`, `resource_type`, `resource_id`
- `ip_address`, `user_agent`, `metadata` JSONB, `created_at`
- Append-only

## 5. SaaS billing

### subscription_plans

- `id`, `code`, `name`, `description`, `is_active`

### plan_features

- `id`, `plan_id`, `feature_code`, `limit_value`, `is_enabled`

### subscriptions

- `id`, `organization_id`, `plan_id`, `status`
- `trial_ends_at`, `current_period_start`, `current_period_end`, `grace_ends_at`

### subscription_invoices

- `id`, `organization_id`, `subscription_id`, `amount`, `currency`, `status`

### usage_counters

- `id`, `organization_id`, `metric`, `period`, `value`

Platform billing tables are separate from event `payments`.

## 6. Event configuration

### event_settings

- `id`, `event_id`, `organization_id`, `registration_open`, `approval_required`
- `contact_email`, `contact_phone`
- `config` JSONB for extensible non-core settings
- Unique: `event_id`

### event_branding

- `id`, `event_id`, `organization_id`, `theme_id`
- colors, fonts
- `logo_url`, `banner_url`, `thumbnail_url`, `favicon_url`
- Unique: `event_id`

### microsite_themes

- `id`, `scope`: global, planner, event
- `organization_id`, `event_id`, `code`, `name`, `description`, `layout` JSONB, `is_system`
- Unique: `(scope, code)`
- Seeded global themes: `atelier`, `harbor`, `nocturne`, `pulse`

### microsite_pages

- `id`, `organization_id`, `event_id`, `slug`, `title`, `status`, `sort_order`
- SEO fields: `seo_title`, `seo_description`, `seo_image_url`, `canonical_url`, `robots_index`
- Unique: `(event_id, slug)`

### microsite_sections

- `id`, `organization_id`, `event_id`, `page_id`, `section_type`, `sort_order`, `content` JSONB, `is_visible`

### event_domains

Later phase. Custom domains mapped to events.

## 7. Universal attendee identity

### attendees

Person identity within one event.

- `id`, `organization_id`, `event_id`, `attendee_code`
- `status`: active, merged, revoked
- `merged_into_attendee_id` nullable
- Unique: `(event_id, attendee_code)`
- Unique: `(event_id, id)` for composite FKs

Email and phone are not unique.

### attendee_profiles

- `attendee_id`, `event_id`, `organization_id`
- `full_name`, `email`, `email_normalized`, `phone`, `phone_normalized`
- `company`, `designation`, `country`, `photo_key`
- `custom_attributes` JSONB
- Indexes: `(event_id, email_normalized)`, `(event_id, phone_normalized)`

### attendee_notes

- Internal notes, permission-controlled

### attendee_consents

- `id`, `attendee_id`, `event_id`, `consent_type`, `granted`
- `granted_at`, `withdrawn_at`, `source`, `policy_version`
- Types include photo, biometric, marketing, networking

### attendee_match_candidates

- Duplicate review queue
- `id`, `event_id`, `left_attendee_id`, `right_attendee_id`
- `signals` JSONB, `score`, `status`: pending, reused, created_new, skipped

### attendee_merges

- Audited merge records preserving source and target IDs

## 8. Registration

### registration_packages

- `id`, `organization_id`, `event_id`, `name`, `package_type`
- `price`, `currency`, `quantity`, `sold_count`
- `sales_start_at`, `sales_end_at`, `max_per_user`
- `min_group_size`, `max_group_size`, `companion_limit`
- `tax_config` JSONB, `visibility`, `status`, `ticket_template_id`

### package_entitlements

- `id`, `package_id`, `entitlement_type`, `access_point_id` nullable
- `quantity`, `scan_limit`

### registration_forms

- `id`, `event_id`, `name`, `current_version_id`

### form_versions

- `id`, `form_id`, `version_number`, `published_at`, `schema_snapshot` JSONB

### form_fields

- `id`, `form_version_id`, `field_key`, `field_type`, `label`
- `required`, `validation` JSONB, `conditions` JSONB, `sort_order`
- `package_id` nullable, `applies_to`: primary, companion, both

### registrations

Booking transaction, not a person.

- `id`, `organization_id`, `event_id`, `registration_code`
- `package_id`, `primary_attendee_id`
- `registration_type`, `status`, `payment_status`
- `form_version_id`, `source`, `created_by_user_id`
- `external_registration_id`, `idempotency_key`
- Unique: `(event_id, registration_code)`
- Unique: `(event_id, source, external_registration_id)` where external ID is present
- Unique: `(event_id, idempotency_key)` where present

### registration_participants

- `id`, `registration_id`, `event_id`, `attendee_id`
- `role`: primary, companion
- Unique: `(registration_id, attendee_id)`
- Composite FK: `(event_id, attendee_id)` → `attendees(event_id, id)`

### form_responses

- `id`, `registration_id`, `participant_id`, `form_version_id`
- `answers` JSONB
- Historical answers remain bound to the submitted form version

### registration_status_history

- Append-only status changes

### discount_codes

- Event-scoped codes, limits, validity window

## 9. Import

### import_jobs

- `id`, `organization_id`, `event_id`, `file_name`, `source`
- `imported_by`, `status`, totals for success, failure, skip, duplicate
- `created_at`, `completed_at`

### import_rows

- `id`, `import_job_id`, `row_number`, `raw_data` JSONB
- `status`, `error_messages`, `attendee_id`, `registration_id`

### import_templates

- Saved column mappings per event or organization

### external_identities

- `id`, `event_id`, `entity_type`, `entity_id`
- `source`, `external_id`
- Unique: `(event_id, source, entity_type, external_id)`

## 10. Payments

### payment_gateway_connections

- `id`, `organization_id`, `event_id`, `provider`
- `mode`: test, live
- `credentials_encrypted`, `is_active`

### event_payment_settings

- Bank account, UPI, instructions, enabled methods
- Sensitive account fields encrypted

### payments

- `id`, `organization_id`, `event_id`, `registration_id`
- `amount`, `currency`, `method`, `status`, `verification_status`
- `provider`, `provider_payment_id`, `provider_order_id`
- `external_reference`, `import_job_id`, `paid_at`
- Unique provider payment IDs where present
- Append-only corrections through refunds and adjustment records

### payment_receipts

- Manual payment evidence files

### refunds

- `id`, `payment_id`, `amount`, `status`, `reason`, `created_by`

### webhook_events

- `id`, `provider`, `provider_event_id`, `payload_hash`, `processed_at`
- Unique: `(provider, provider_event_id)`

## 11. Tickets and credentials

### ticket_templates

- `id`, `event_id`, `name`, `category`, `current_version_id`

### ticket_template_versions

- Immutable layout snapshots

### tickets

- `id`, `organization_id`, `event_id`, `ticket_code`
- `attendee_id`, `registration_id`, `participant_id`, `package_id`
- `template_version_id`, `status`
- Unique: `(event_id, ticket_code)`

### attendee_credentials

- `id`, `event_id`, `attendee_id`, `ticket_id`
- `credential_type`: qr, barcode, rfid, nfc
- `token_hash`, `status`, `issued_at`, `revoked_at`
- Unique: `token_hash`
- Raw tokens are not stored

### confirmation_templates

- Email and confirmation layouts with versioning (one row per version, latest wins)

### notification_deliveries

- `registration_id`, `kind`, `recipient`, `subject`, `body`, `status`, `attempts`, `last_error`, `sent_at`

### badge_templates, printed_badges

- `badge_templates`: one row per saved layout version
- `printed_badges`: ticket, attendee, template, staff member, time

### attendee_photos

- One re-encoded JPEG per attendee, stored in PostgreSQL until object storage is available

### check_ins

- `participant_id`, `ticket_id`, `attendee_id`, `scan_id`, `checked_in_by`, `undone_at`, `undone_by`, `undo_reason`
- Unique on `participant_id` while `undone_at` is null

## 12. Access control and meals

### access_points

- `id`, `event_id`, `name`, `kind`, `location`
- `opens_at`, `closes_at`, `capacity` (total uses), `status`
- Unique: `(event_id, name)`

### access_rules

- `access_point_id`, `package_id`, `uses`
- Unique: `(access_point_id, package_id)`

### access_counters

- `id`, `access_point_id`, `name`, `status`

### access_entitlements

- `access_point_id`, `participant_id`, `attendee_id`, `used`
- `override_uses` (replaces the package rule; 0 blocks), `override_reason`
- Unique: `(access_point_id, participant_id)`
- Created on first use; row-level locking target during scans

### access_reversals

- `scan_id` (unique), `reversed_by`, `reason`

### scanner_devices

- `name`, `access_point_id` (null is the main entrance), `counter_id`, `status`
- `pairing_code_hash`, `pairing_expires_at`, `token_hash`, `token_expires_at`
- `enrolled_by`, `last_seen_at`

### access_scans

- `id`, `event_id`, `attendee_id`, `ticket_id`
- `access_point_id`, `counter_id`, `device_id`, `staff_user_id`, `station`, `method`
- `result`, `denial_reason`, `idempotency_key`, `scanned_at`, `captured_at` (offline capture time)
- Unique: `(event_id, idempotency_key)`
- Indexes: `(event_id, access_point_id, scanned_at)`, `(event_id, attendee_id)`
- Append-only

### meals

- A meal sitting is an access point of kind `meal`; there are no separate meal tables

## 13. Program, media, and operations

Program: `speakers`, `program_sessions` (optional `access_point_id` for attendance), `session_speakers`, `sponsors` (`kind` sponsor or partner), `exhibitors` (`booth_code`, `visits`, `staff_limit`), `exhibitor_staff` (by participant)

Media: `photo_albums` (`visibility`, `allow_download`, `videos`), `event_photos` (re-encoded image and thumbnail, EXIF removed)

Privacy: `face_profiles` (encrypted template of a consenting attendee, `expires_at`), `face_matches`; consent history is in `attendee_consents` with type `biometric`

Engagement: `certificate_settings`, `certificates` (one per participant, unique `serial`), `feedback_forms`, `feedback_responses` (one per form and participant)

Operations: `notification_templates`, `notification_logs`, `unsubscribe_preferences`, `tasks`, `task_comments`, `vendors`, `expenses`, `budgets`, `ai_providers`, `ai_usage_logs`, `ai_prompt_templates`

Biometric tables are private, consent-gated, and deleted according to retention policy.

## 14. Required indexes and constraints

- All tenant and event foreign keys indexed
- Attendee normalized email and phone search indexes
- Credential token hash unique index
- Scan indexes on event, access point, and timestamp
- Payment provider reference indexes
- Import external ID unique constraints
- Check constraints for status enums and non-negative quantities
- `sold_count <= quantity` enforced in transactions; quantity null means unlimited

## 15. Phase 1 tables

Migration `992cdcffd41c_phase1_foundation` creates:

- `users`, `user_sessions`, `login_history`, `mfa_factors`, `email_tokens`, `invitations`
- `organizations`, `organization_members`
- `events`, `event_members`
- `roles`, `permissions`, `role_permissions`, `user_role_assignments`
- `audit_logs`

Row-level security is enabled and forced on `organizations`, `events`, `event_members`, `invitations`, and `audit_logs`. `organization_members` is intentionally left without RLS because policies that query it would recurse. Application authorization still checks membership.

Authenticated requests set `app.user_id` and `app.is_platform`. Unauthenticated flows and seeding set `app.bypass_rls=on`.

## 16. Phase 2 tables

Migration `c3a8f1d02b47_phase2_events_microsites` adds `events.published_at` and creates:

- `microsite_themes`
- `event_settings`
- `event_branding`
- `microsite_pages`
- `microsite_sections`

Row-level security is enabled and forced on `event_settings`, `event_branding`, `microsite_pages`, `microsite_sections`, and `microsite_themes`. Global themes remain readable because `organization_id` is null. Public microsite reads use the unauthenticated bypass path and return published content only.

Later phases add the remaining tables without changing these ownership rules.
