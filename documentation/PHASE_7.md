# Phase 7 — Advanced event features

Exit criterion: an organizer can manage program, partners, photography, and attendee engagement.

## What was built

| Area | Page | Notes |
| --- | --- | --- |
| Speakers and schedule | `/events/{id}/program` | Draft or published. A session can scan attendance, with a seat limit. |
| Sponsors, partners, exhibitors | `/events/{id}/partners` | Logos, booth passes by ticket code, booth QR, visit count. |
| Booth page | `/e/{slug}/booth/{code}` | Opened from the booth QR. |
| Gallery | `/events/{id}/gallery` | Albums for the team, registered attendees, or the public. Multi-file upload. Video links. |
| Public gallery | `/e/{slug}/gallery` | Public albums only. |
| Certificates and feedback | `/events/{id}/engagement` | One certificate design per event; rating, text, and choice questions. |
| Attendee area | the private registration page | Face matching opt-in, matched photos, gallery, certificates, feedback. |
| Certificate check | `/certificates/{code}` | Confirms a printed verification code. |

Published speakers, sessions, sponsors, exhibitors, and partners appear in the matching microsite sections. Those sections are hidden by default; turn them on in the microsite builder.

## Face matching

- Off until an organizer turns it on. Each person opts in with a selfie and can withdraw.
- Runs on this server with OpenCV YuNet (detection) and SFace (recognition). Nothing is sent elsewhere.
- Only an encrypted face template of consenting people is stored. The selfie is not kept, and faces in event photos are discarded after comparison.
- Withdrawal, switching the feature off, merging the attendee, or the retention date deletes the template and matches (TC-018).
- Matches are shown only for albums shared with attendees. Matching is never used for admission.

Download the models once: `cd backend && uv run python -m app.modules.program.fetch_models`. The Docker image does this at build time. Without them the feature reports itself unavailable.

## Permissions

New: `program.manage`, `partner.manage`, `photo.upload`, `photo.manage`, `feedback.manage`, `certificate.manage`. Planner owner and admin and event owner and admin get all. Speaker managers, sponsor managers, and media managers get their area; photographers can upload and delete their own photos; marketing managers manage feedback.

## Differences from the approved architecture

- There is no `photo_faces` table, so no biometric data exists for people who did not opt in. The cost is that opting in rescans earlier photos.
- Photographers are event members with the `photographer` role; there is no `photographers` table.
- Sponsors and partners share the `sponsors` table.
- Images are stored in PostgreSQL until object storage is available.
- Rescanning after opt-in runs inside the API process, not a Celery worker.

## Limits

- Face matching accuracy has only been spot-checked on OpenCV sample images. Test it on real event photos and get a privacy review (DPDP) before using it.
- The registrant gives consent for companions, confirming they are that person or their guardian. Age is not checked.
- Retention is enforced at API startup and whenever face features are used, not by a scheduler.
- A restart during a rescan leaves it unfinished; opting in again repeats it.
- Videos are links only.
- Exhibitor lead scanning is not built. Booth visits are anonymous page views and are not rate limited.
- A package created after a session's attendance was switched on must be added to it on the access page.
- No emails are sent for certificates or schedule changes.

## Verification

- `backend/tests/test_phase7.py`: program and partner publishing, session capacity, booth passes, TC-018, retention, certificates, feedback, photographer limits, tenant isolation. The face tests replace the models with a stand-in.
- Real models: the same sample face, altered, scored 0.87; a different person 0.10; the match threshold is 0.40.
- Browser: speaker, session, sponsor, exhibitor, booth pass, album upload, opt-in (one of three photos matched), certificate, feedback, public website. Consent withdrawal and the booth page were not tried in the browser.
