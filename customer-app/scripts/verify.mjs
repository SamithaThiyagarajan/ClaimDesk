// End-to-end verification of the customer app's actual filing path.
//
// It imports the SAME pure helpers the wizard UI uses (src/payload.js) and
// drives the real backend, then resets the database to seed state.
//
// Usage: node scripts/verify.mjs   (backend must be running on :8000)

import {
  buildClaimPayload,
  normalizeRegistration,
  istToday,
  isFutureIncidentDate,
} from '../src/payload.js';

const BASE = process.env.VERIFY_API_URL || 'http://localhost:8000';

// The one friendly message the UI shows for both 404 and 403 on tracking.
const NOT_FOUND_MESSAGE = 'We couldn\u2019t find a claim matching those details.';

let failures = 0;
function check(name, ok, extra = '') {
  console.log(`${ok ? 'PASS' : 'FAIL'}  ${name}${extra ? `  — ${extra}` : ''}`);
  if (!ok) failures += 1;
}

async function GET(path) {
  const res = await fetch(`${BASE}${path}`);
  return { status: res.status, body: await res.json().catch(() => null) };
}

async function POST(path, payload) {
  const res = await fetch(`${BASE}${path}`, {
    method: 'POST',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify(payload),
  });
  return { status: res.status, body: await res.json().catch(() => null) };
}

function wizardState(overrides) {
  return {
    claimType: 'accident',
    policyNo: 'MP-1006',
    regInput: 'ka-03- lm-4321', // lowercase + a stray space — tests normalization (dashes kept)
    policy: null,
    incidentDate: istToday(),
    description: 'Reversed into a pole in a mall parking lot; the rear bumper cracked.',
    licence: true,
    alcohol: false,
    commercial: false,
    cause: 'collision',
    garageId: 'G-01',
    estimate: [
      { item: 'Rear bumper', partType: 'plastic', amount: '7000' },
      { item: 'Paint', partType: 'paint', amount: '3000' },
      { item: 'Labour', partType: 'labour', amount: '2000' },
    ],
    skipEstimate: false,
    documents: ['RC', 'DRIVING_LICENCE', 'REPAIR_ESTIMATE', 'PHOTOS'],
    ...overrides,
  };
}

// ---------- 1. Metadata & garages ----------
console.log('\n== Meta & garages ==');
const meta = await GET('/api/meta');
check('GET /api/meta returns 200', meta.status === 200);
check(
  'claim types come from meta (accident, theft, flood, glass)',
  JSON.stringify(meta.body.claim_types) === JSON.stringify(['accident', 'theft', 'flood', 'glass'])
);
check(
  'required documents for theft include FIR and BOTH_KEYS',
  JSON.stringify(meta.body.required_documents.theft) ===
    JSON.stringify(['RC', 'DRIVING_LICENCE', 'FIR', 'BOTH_KEYS'])
);
check('part types include plastic/glass/paint/labour/metal/total', ['plastic', 'glass', 'paint', 'labour', 'metal', 'total'].every((p) => meta.body.part_types.includes(p)));

const garages = await GET('/api/garages');
check('GET /api/garages returns 11 garages', garages.status === 200 && garages.body.length === 11);
check(
  'garages carry a network flag',
  garages.body.every((g) => typeof g.network === 'boolean' && g.garage_id && g.name)
);

// ---------- 2. Policy lookup + normalization ----------
console.log('\n== Policy lookup ==');
const norm = normalizeRegistration('ka-03- lm-4321');
check('normalization: uppercase, spaces stripped, dashes kept', norm === 'KA-03-LM-4321', norm);

const lookup = await GET(
  `/api/policies/lookup?policy_no=MP-1006&reg_no=${encodeURIComponent(norm)}`
);
check(
  'lookup succeeds with normalized lowercase reg',
  lookup.status === 200 &&
    lookup.body.policy_no === 'MP-1006' &&
    lookup.body.vehicle.reg_no === 'KA-03-LM-4321' &&
    lookup.body.vehicle.make_model === 'Maruti Baleno'
);
check(
  'lookup returns policy + vehicle details for display',
  typeof lookup.body.idv_inr === 'number' &&
    lookup.body.start_date === '2026-07-01' &&
    typeof lookup.body.zero_dep_addon === 'boolean'
);

const mismatch = await GET('/api/policies/lookup?policy_no=MP-1006&reg_no=KA-01-AB-1234');
check('lookup with wrong registration returns 400', mismatch.status === 400, mismatch.body?.detail || '');
const unknown = await GET('/api/policies/lookup?policy_no=MP-9999&reg_no=KA-01-AB-1234');
check('lookup with unknown policy number returns 404', unknown.status === 404, unknown.body?.detail || '');

// ---------- 3. Date helpers ----------
console.log('\n== Date handling ==');
check(`IST today computes to the scenario date (got ${istToday()})`, istToday() === '2026-12-12');
check('future incident date is blocked', isFutureIncidentDate('2026-12-13') === true);
check('today is allowed as incident date', isFutureIncidentDate('2026-12-12') === false);
check('past incident date is allowed', isFutureIncidentDate('2026-11-01') === false);

// ---------- 4. Scenario A: complete accident claim ----------
console.log('\n== Scenario A: complete accident claim ==');
const a = await POST('/api/claims', buildClaimPayload(wizardState()));
check('files successfully (200)', a.status === 200, JSON.stringify(a.body));
check('returns a generated claim ID (CL-…)', /^CL-\d{4}$/.test(a.body?.claim_id || ''), a.body?.claim_id);
// Level 2 triage: MP-1006 (no zero-dep) -> 7000*50% + 3000*75% + 2000 - 1000
// = 6750 <= 25000 at network garage G-01, above the NCB stake (4000) -> R7.
check('status is FAST_TRACK_APPROVED (engine rule R7)', a.body?.status === 'FAST_TRACK_APPROVED');
check('missing_documents is empty', Array.isArray(a.body?.missing_documents) && a.body.missing_documents.length === 0);
check('flags empty and engine payout is 6750', Array.isArray(a.body?.flags) && a.body.flags.length === 0 && a.body.estimated_payable_inr === 6750);
check(
  'notifications are the B4 outbox entries (ACK + APPROVED)',
  JSON.stringify(a.body?.notifications) === JSON.stringify(['ACK', 'APPROVED']),
  JSON.stringify(a.body?.notifications)
);

// ---------- 5. Scenario B: incomplete-document accident claim ----------
console.log('\n== Scenario B: incomplete documents, estimate skipped ==');
const bState = wizardState({
  policyNo: 'MP-1010',
  regInput: 'KA-05-UV-5566',
  description: 'Side mirror glass cracked by a flying stone on the highway.',
  garageId: 'G-04',
  skipEstimate: true,
  estimate: [{ item: '', partType: '', amount: '' }],
  documents: ['RC', 'PHOTOS'],
});
const bPayload = buildClaimPayload(bState);
check('skipped estimate submits an empty list', Array.isArray(bPayload.estimate) && bPayload.estimate.length === 0);
const b = await POST('/api/claims', bPayload);
check('files successfully (200) despite missing documents', b.status === 200, JSON.stringify(b.body));
check('status is DOCS_PENDING', b.body?.status === 'DOCS_PENDING');
check(
  'missing documents are DRIVING_LICENCE + REPAIR_ESTIMATE',
  JSON.stringify(b.body?.missing_documents) === JSON.stringify(['DRIVING_LICENCE', 'REPAIR_ESTIMATE'])
);

// ---------- 6. Scenario C: theft claim (no repair estimate) ----------
console.log('\n== Scenario C: theft claim ==');
const cState = wizardState({
  claimType: 'theft',
  policyNo: 'MP-1011',
  regInput: 'GJ-01-WX-7788',
  description: 'Car stolen from the office parking lot last night.',
  cause: 'theft',
  garageId: 'G-10',
  skipEstimate: false,
  estimate: [{ item: '', partType: '', amount: '' }],
  documents: ['RC', 'FIR'],
});
const cPayload = buildClaimPayload(cState);
check('theft payload sends no repair estimate', Array.isArray(cPayload.estimate) && cPayload.estimate.length === 0);
check('theft payload keeps the required declarations', cPayload.declarations.driver_had_valid_licence === true && cPayload.declarations.cause === 'theft');
const c = await POST('/api/claims', cPayload);
check('theft claim files successfully (200)', c.status === 200, JSON.stringify(c.body));
check('status is DOCS_PENDING', c.body?.status === 'DOCS_PENDING');
check(
  'missing documents are DRIVING_LICENCE + BOTH_KEYS (no REPAIR_ESTIMATE for theft)',
  JSON.stringify(c.body?.missing_documents) === JSON.stringify(['DRIVING_LICENCE', 'BOTH_KEYS'])
);

// ---------- 7. Incorrect policy details ----------
console.log('\n== Incorrect policy details ==');
const d = await POST('/api/claims', buildClaimPayload(wizardState({ regInput: 'KA-03-LM-9999' })));
check('filing with wrong registration is rejected (422)', d.status === 422, d.body?.detail || '');
check('error message is human-readable', typeof d.body?.detail === 'string' && /does not match/i.test(d.body.detail));

const e = await POST('/api/claims', buildClaimPayload(wizardState({ policyNo: 'MP-9999' })));
check('filing with unknown policy is rejected (422)', e.status === 422, e.body?.detail || '');

// ---------- 8. Tracking ----------
console.log('\n== Tracking: valid claim ==');
const trackA = await GET(`/api/claims/${a.body.claim_id}/track?policy_no=MP-1006`);
check('valid claim ID + policy returns 200', trackA.status === 200);
check(
  'status_message is a ready-to-display sentence from the backend',
  typeof trackA.body?.status_message === 'string' && trackA.body.status_message.length > 10,
  trackA.body?.status_message || ''
);
check(
  'next_steps is a non-empty backend-provided list',
  Array.isArray(trackA.body?.next_steps) && trackA.body.next_steps.length > 0
);
check(
  'document checklist matches /api/meta for accident',
  JSON.stringify(trackA.body?.documents?.required) === JSON.stringify(meta.body.required_documents.accident)
);
check(
  'timeline shows exactly the real filing event (nothing invented)',
  trackA.body?.timeline?.length === 1 &&
    trackA.body.timeline[0].to_status === 'FAST_TRACK_APPROVED' &&
    /filed/i.test(trackA.body.timeline[0].text)
);
check(
  'estimate total is the sum of submitted lines (12000)',
  trackA.body?.estimate_total_inr === 12000
);
check('settled amount is null before approval', trackA.body?.settled_amount_inr === null);
// Level 2, customer-safe: the fast-track payout is shown (B4 tells the
// customer the amount), NCB stake is not relevant here, internals stay hidden.
check(
  'engine payout is visible on fast track (6750)',
  trackA.body?.estimated_payable_inr === 6750 && trackA.body?.ncb_at_stake_inr === null
);
check(
  'no internal fields leak (flags, rule id, decision data, reminders, declarations)',
  !['flags', 'approved_amount_inr', 'reminders_sent', 'missing_documents', 'declarations',
    'matched_rule_id', 'decision_reason', 'decision_breakdown'].some(
    (k) => k in trackA.body
  )
);

console.log('\n== Tracking: errors are identical for the customer ==');
const trackWrongId = await GET('/api/claims/CL-9999/track?policy_no=MP-1006');
check('unknown claim ID returns 404', trackWrongId.status === 404);
const trackWrongPolicy = await GET(`/api/claims/${a.body.claim_id}/track?policy_no=MP-1001`);
check("someone else's policy number returns 403", trackWrongPolicy.status === 403);
{
  // The UI maps both codes to one friendly message (privacy in the browser).
  // Assert that mapping really exists in the component source (the apostrophe
  // is written as a \u2019 escape there, so check the distinctive tail).
  const { readFileSync } = await import('node:fs');
  const src = readFileSync(new URL('../src/components/TrackClaim.jsx', import.meta.url), 'utf8');
  check(
    'UI maps 404 and 403 to the same friendly message',
    src.includes('find a claim matching those details') &&
      src.includes('err.status === 404 || err.status === 403'),
    NOT_FOUND_MESSAGE
  );
}

console.log('\n== Tracking: note visibility (privacy at the API level) ==');
const privateNote = await POST(`/api/claims/${a.body.claim_id}/notes`, {
  text: 'INTERNAL-PRIVATE: estimate looks inflated, verify with garage.',
  actor: 'ops',
  visible_to_customer: false,
});
check('ops can add a private note', privateNote.status === 200);
const sharedNote = await POST(`/api/claims/${a.body.claim_id}/notes`, {
  text: 'SHARED: We have received your repair estimate and added it to your claim.',
  actor: 'ops',
  visible_to_customer: true,
});
check('ops can add a customer-shared note', sharedNote.status === 200);
const trackNotes = await GET(`/api/claims/${a.body.claim_id}/track?policy_no=MP-1006`);
const trackNotesJson = JSON.stringify(trackNotes.body);
check(
  'private note is ABSENT from the actual tracking response, not just hidden in UI',
  !trackNotesJson.includes('INTERNAL-PRIVATE')
);
check(
  'shared note appears in the customer timeline',
  trackNotesJson.includes('SHARED: We have received your repair estimate')
);
check(
  'timeline grew only by the shared note (2 events total)',
  trackNotes.body?.timeline?.length === 2
);

console.log('\n== Tracking: document submission ==');
const trackB = await GET(`/api/claims/${b.body.claim_id}/track?policy_no=MP-1010`);
check('incomplete claim shows its missing documents', JSON.stringify(trackB.body?.documents?.missing) === JSON.stringify(['DRIVING_LICENCE', 'REPAIR_ESTIMATE']));
const docsBad = await POST(`/api/claims/${b.body.claim_id}/documents`, {
  documents: ['PASSPORT'],
  actor: 'customer',
  policy_no: 'MP-1010',
});
check('unknown document identifier is rejected (422)', docsBad.status === 422);
const docsNoPolicy = await POST(`/api/claims/${b.body.claim_id}/documents`, {
  documents: ['RC'],
  actor: 'customer',
});
check('customer submission without policy_no is rejected (422)', docsNoPolicy.status === 422);
const docsWrongPolicy = await POST(`/api/claims/${b.body.claim_id}/documents`, {
  documents: ['RC'],
  actor: 'customer',
  policy_no: 'MP-1001',
});
check('customer submission with wrong policy_no is rejected (403)', docsWrongPolicy.status === 403);
const docsOk = await POST(`/api/claims/${b.body.claim_id}/documents`, {
  documents: ['DRIVING_LICENCE', 'REPAIR_ESTIMATE'],
  actor: 'customer',
  policy_no: 'MP-1010',
});
check('valid submission returns 200', docsOk.status === 200, JSON.stringify(docsOk.body));
// Level 2 re-evaluation: the checklist is complete but the estimate is EMPTY,
// so the engine prices the payout at 0 — below the NCB at stake (25% x 30000
// = 7500) — and rule R6 hands the decision to the customer.
check(
  'checklist complete -> engine re-evaluates to CUSTOMER_CONFIRMATION_PENDING (R6)',
  docsOk.body?.status === 'CUSTOMER_CONFIRMATION_PENDING'
);
check('missing list is now empty', docsOk.body?.missing_documents.length === 0);
const trackBAfter = await GET(`/api/claims/${b.body.claim_id}/track?policy_no=MP-1010`);
check(
  'refreshed tracking reflects the submission and the engine decision',
  trackBAfter.body?.documents?.missing.length === 0 &&
    trackBAfter.body?.documents?.submitted.includes('DRIVING_LICENCE') &&
    trackBAfter.body?.status === 'CUSTOMER_CONFIRMATION_PENDING'
);
check(
  'the NCB advisory figures reach the customer (payout 0, NCB stake 7500)',
  trackBAfter.body?.estimated_payable_inr === 0 && trackBAfter.body?.ncb_at_stake_inr === 7500
);
check(
  'submission events are visible in the timeline',
  trackBAfter.body?.timeline?.some((ev) => /document/i.test(ev.text))
);

console.log('\n== Tracking: theft claim ==');
const trackC = await GET(`/api/claims/${c.body.claim_id}/track?policy_no=MP-1011`);
check(
  'theft checklist asks for FIR + BOTH_KEYS, not repair estimate',
  JSON.stringify(trackC.body?.documents?.required) === JSON.stringify(meta.body.required_documents.theft)
);
check('theft with no estimate hides amounts (total 0)', trackC.body?.estimate_total_inr === 0);

// ---------- 9. Reset to seed state ----------
console.log('\n== Reset ==');
const reset = await POST('/api/admin/reset', {});
check(
  'database reset back to the 13 seed claims',
  reset.status === 200 && reset.body?.counts?.claims === 13,
  JSON.stringify(reset.body?.counts || {})
);

console.log(`\n${failures === 0 ? 'ALL CHECKS PASSED' : `${failures} CHECK(S) FAILED`}`);
process.exit(failures === 0 ? 0 : 1);
