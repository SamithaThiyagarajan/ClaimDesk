# Decision Log

ClaimDesk — ACKO AI-led Buildathon, 12 Dec 2026.

Format per `templates/decision-log.docx`: `HH:MM: I chose X over Y because Z.`

*Note on compilation: these eight entries were consolidated retrospectively at
submission time from the retained session exports (`data/session*.json`) and
Git history; no times were invented. Each HH:MM is a real, verifiable moment —
either the session message that first records the choice (`decision`) or the
commit/export that shipped it (`milestone`, with the working session in which
the choice was made named inline). Related choices made together are
consolidated into a single entry.*

12:15 (decision): I chose two independent frontends — customer :3000, ops :3001 — over one combined app because the brief builds "two separate apps" for two very different users; they share exactly one FastAPI backend and one SQLite database, so a claim filed in the customer app appears in the ops queue instantly.

12:33 (decision): I chose a modular monolith (routes → services → models) over microservices, and SQLite over a server database, because the demo scale is tiny and one file-based deployable keeps every state change transactional and rebuildable from the organizer's seed data.

12:48 (milestone — first session export): I chose incremental stages with isolated verification — per-test temporary databases, the official checker only against throwaway instances, a session export after each reviewed stage — over big-bang building because "a level only counts if the level below it works"; the staged plan was set in the 12:15 kickoff (Level 1 first, later levels compatible), and the practice repeated at the 13:29, 15:27 and 16:51 exports.

13:19 (decision, shipped in commit 4b247f9 at 13:26): I chose attention-based queue ordering (overdue reviews → other reviews → settlement → customer-dependent → terminal) over newest-first because I noticed an already-approved claim awaiting settlement outranked an overdue manual review — the ops desk must surface what needs action now; in the same backend stage I chose server-owned status transitions (transition matrix plus optimistic `expected_status` locking) and server-side customer privacy filtering over frontend-enforced rules, because the judges test the API directly with hidden claims and the tracking payload must never expose flags, reminders, SLA state or internal events.

14:18 (milestone — commit cd7b925): I chose claim-type-first filing with meta-driven dynamic document checklists over a fixed policy-first form, and allowed submitting with documents missing (B1) to complete the checklist later, because the claim type determines everything downstream (required documents, theft skipping repair estimates); the filing design was reviewed in the browser at 14:15 and one review-screen improvement was requested before this commit.

16:11 (milestone — commit c3413c6): I chose a pure deterministic rules engine — no LLM, no database access inside evaluation — over AI-based triage because the problem statement says Level 2 "is plain code" and it must be correct on claims I have never seen; I chose explainable persistence (matched rule ID, human-readable reason, full financial breakdown, ops-only TRIAGE audit events) because the level is judged on "can someone see why it did what it did"; and I chose a re-evaluation policy that never overwrites human decisions — only automation-owned statuses may move, human-held reviews keep their status, approved/terminal claims and seed data are frozen. Choices were recorded in the 13:34–16:11 working session, and the engine was verified standalone against all 7 practice claims and every seed payout before being wired in.

16:44 (milestone — commit 710238f): I chose idempotent SLA processing — one action per claim per run, breach notifications deduplicated per status stay, every timestamp taken from the supplied `now` — over naive scheduled writes because repeated runs must never double-remind, re-close or re-alert; SLA_BREACH goes only to the ops lead and never onto the customer timeline.

16:44 (milestone — commit 710238f): I chose an opt-in background scheduler (default off, minimum 5-minute interval, never firing at startup) over always-on scheduling because tests and the judges' checker reset the database underneath the server; the on-demand `POST /api/admin/run-sla` the judges call shares the same serialized service and stays deterministic. Choices were recorded in the 16:11–16:44 SLA session.
