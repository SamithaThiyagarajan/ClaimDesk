// End-to-end verification of the ops desk workflow against the real backend:
// filing (via the customer app's own payload builder) -> queue -> detail ->
// status updates (incl. stale 409) -> notes privacy in customer tracking ->
// estimate replacement -> terminal blocking. Resets the DB at start and end.
//
// Usage: node scripts/verify-ops.mjs   (backend must be running on :8000)

import { buildClaimPayload } from '../../customer-app/src/payload.js';
import { readFileSync } from 'node:fs';

const BASE = process.env.VERIFY_API_URL || 'http://localhost:8000';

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

async function PATCH(path, payload) {
  const res = await fetch(`${BASE}${path}`, {
    method: 'PATCH',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify(payload),
  });
  return { status: res.status, body: await res.json().catch(() => null) };
}

async function PUT(path, payload) {
  const res = await fetch(`${BASE}${path}`, {
    method: 'PUT',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify(payload),
  });
  return { status: res.status, body: await res.json().catch(() => null) };
}

function accidentState(policyNo, regNo, withDocs) {
  return {
    claimType: 'accident',
    policyNo,
    regInput: regNo,
    incidentDate: '2026-12-10',
    description: 'Reversed into a pole in a mall parking lot; the rear bumper cracked.',
    licence: true,
    alcohol: false,
    commercial: false,
    cause: 'collision',
    garageId: 'G-01',
    estimate: [
      { item: 'Rear bumper', partType: 'plastic', amount: '7000' },
      { item: 'Labour', partType: 'labour', amount: '2000' },
    ],
    skipEstimate: false,
    documents: withDocs ? ['RC', 'DRIVING_LICENCE', 'REPAIR_ESTIMATE', 'PHOTOS'] : ['RC'],
  };
}

// ---------- 0. Reset for a deterministic run ----------
console.log('\n== Reset ==');
const reset0 = await POST('/api/admin/reset', {});
check('reset to seed state', reset0.status === 200 && reset0.body?.counts?.claims === 13);

// ---------- 1. File two claims like the customer app would ----------
console.log('\n== Filing (customer path) ==');
const x = await POST('/api/claims', buildClaimPayload(accidentState('MP-1006', 'KA-03-LM-4321', true)));
check('claim X (complete docs) files as MANUAL_REVIEW', x.status === 200 && x.body?.status === 'MANUAL_REVIEW', x.body?.claim_id);
const y = await POST('/api/claims', buildClaimPayload(accidentState('MP-1010', 'KA-05-UV-5566', false)));
check('claim Y (missing docs) files as DOCS_PENDING', y.status === 200 && y.body?.status === 'DOCS_PENDING', y.body?.claim_id);

// ---------- 2. Queue: newly filed claims appear ----------
console.log('\n== Queue ==');
const qSearch = await GET(`/api/claims?q=${x.body.claim_id}`);
check(
  'newly filed claim X appears via claim-ID search',
  qSearch.status === 200 && qSearch.body?.items?.some((c) => c.claim_id === x.body.claim_id)
);
const qPolicy = await GET(`/api/claims?q=MP-1010`);
check(
  'newly filed claim Y appears via policy search',
  qPolicy.body?.items?.some((c) => c.claim_id === y.body.claim_id)
);
const qAll = await GET('/api/claims?limit=500');
check('queue total grew to 15 (13 seed + 2 new)', qAll.body?.total === 15, `total=${qAll.body?.total}`);
const qItem = qAll.body.items.find((c) => c.claim_id === x.body.claim_id);
check(
  'queue item carries all display fields',
  ['policy_no', 'holder_first_name', 'claim_type', 'status', 'flags', 'hours_in_status', 'missing_documents_count', 'estimate_total_inr', 'garage_network'].every(
    (k) => k in qItem
  )
);
check(
  'default order is the backend attention order (reviews before DOCS_PENDING)',
  (() => {
    const reviewIdx = qAll.body.items.findIndex((c) => c.status === 'MANUAL_REVIEW' || c.status === 'SENIOR_REVIEW');
    const docsIdx = qAll.body.items.findIndex((c) => c.status === 'DOCS_PENDING');
    return reviewIdx !== -1 && docsIdx !== -1 && reviewIdx < docsIdx;
  })()
);
const qNewest = await GET('/api/claims?sort=newest&limit=5');
check(
  'sort=newest puts the freshly filed claim first',
  qNewest.body?.items?.[0]?.claim_id === y.body.claim_id
);
const qDocs = await GET('/api/claims?status=DOCS_PENDING&limit=500');
check(
  'status filter isolates DOCS_PENDING claims (incl. Y)',
  qDocs.body?.items?.length > 0 && qDocs.body.items.every((c) => c.status === 'DOCS_PENDING')
);
const qType = await GET('/api/claims?claim_type=theft&limit=500');
check(
  'claim type filter isolates theft claims',
  qType.body?.items?.length > 0 && qType.body.items.every((c) => c.claim_type === 'theft')
);
const qFlag = await GET('/api/claims?flags=NONEXISTENT_FLAG&limit=500');
check('flag filter accepted (0 matches for a flag nobody has)', qFlag.status === 200 && qFlag.body?.items?.length === 0);

// ---------- 3. Claim detail ----------
console.log('\n== Claim detail ==');
const detailX = await GET(`/api/claims/${x.body.claim_id}`);
check('detail returns 200', detailX.status === 200);
check(
  'policy + vehicle details present',
  detailX.body?.policy?.policy_no === 'MP-1006' && detailX.body?.policy?.vehicle?.reg_no === 'KA-03-LM-4321'
);
check(
  'declarations present (licence/alcohol/commercial/cause)',
  ['driver_had_valid_licence', 'alcohol_involved', 'commercial_use', 'cause'].every(
    (k) => k in detailX.body?.declarations || {}
  )
);
check(
  'estimate breakdown with positions',
  detailX.body?.estimate?.length === 2 && 'position' in detailX.body.estimate[0]
);
check('estimate_total_inr = 9000 (7000 + 2000)', detailX.body?.estimate_total_inr === 9000);
check(
  'Level 2 fields present but not invented (flags empty, payable null)',
  detailX.body?.flags?.length === 0 && detailX.body?.estimated_payable_inr === null
);
check(
  'audit history starts with the real filing event',
  detailX.body?.history?.length >= 1 &&
    detailX.body.history[0].event_type === 'CLAIM_CREATED'
);

// ---------- 4. Status updates ----------
console.log('\n== Status updates ==');
const meta = await GET('/api/meta');
check(
  'meta transition matrix drives actions (DOCS_PENDING -> [MANUAL_REVIEW])',
  JSON.stringify(meta.body?.status_transitions?.DOCS_PENDING) === JSON.stringify(['MANUAL_REVIEW'])
);

// 4a. happy path: use expected_status = the status currently displayed
const moveY = await PATCH(`/api/claims/${y.body.claim_id}/status`, {
  to_status: 'MANUAL_REVIEW',
  expected_status: 'DOCS_PENDING',
  reason: 'Customer brought the remaining documents to the branch.',
  actor: 'ops',
});
check('DOCS_PENDING -> MANUAL_REVIEW succeeds', moveY.status === 200 && moveY.body?.status === 'MANUAL_REVIEW');

// 4b. stale expected_status -> 409
const staleY = await PATCH(`/api/claims/${y.body.claim_id}/status`, {
  to_status: 'SENIOR_REVIEW',
  expected_status: 'DOCS_PENDING',
  reason: 'Stale on purpose.',
  actor: 'ops',
});
check('stale expected_status is rejected with 409', staleY.status === 409, staleY.body?.detail || '');

// 4c. automated status as target -> 422
const autoY = await PATCH(`/api/claims/${y.body.claim_id}/status`, {
  to_status: 'FAST_TRACK_APPROVED',
  expected_status: 'MANUAL_REVIEW',
  reason: 'Should not be allowed.',
  actor: 'ops',
});
check('hand-assigning an automated status is rejected (422)', autoY.status === 422);

// 4d. rejection without reason -> 422; with reason -> 200; then terminal
const rejectNoReason = await PATCH(`/api/claims/${y.body.claim_id}/status`, {
  to_status: 'REJECTED',
  expected_status: 'MANUAL_REVIEW',
  reason: '',
  actor: 'ops',
});
check('rejection without a reason is rejected (422)', rejectNoReason.status === 422);
const rejectY = await PATCH(`/api/claims/${y.body.claim_id}/status`, {
  to_status: 'REJECTED',
  expected_status: 'MANUAL_REVIEW',
  reason: 'Exclusion applies: mechanical breakdown, confirmed with garage.',
  actor: 'ops',
});
check('rejection with a reason succeeds', rejectY.status === 200 && rejectY.body?.status === 'REJECTED');

// 4e. terminal claim blocks every mutation with 409
const termStatus = await PATCH(`/api/claims/${y.body.claim_id}/status`, {
  to_status: 'MANUAL_REVIEW',
  expected_status: 'REJECTED',
  reason: 'Reopen attempt.',
  actor: 'ops',
});
check('status change on terminal claim -> 409', termStatus.status === 409);
const termNote = await POST(`/api/claims/${y.body.claim_id}/notes`, {
  text: 'Should not land.',
  actor: 'ops',
});
check('note on terminal claim -> 409', termNote.status === 409);
const termEst = await PUT(`/api/claims/${y.body.claim_id}/estimate`, {
  estimate: [{ item: 'X', part_type: 'metal', amount_inr: 1 }],
  actor: 'ops',
});
check('estimate replacement on terminal claim -> 409', termEst.status === 409);

// ---------- 5. Notes: private vs shared, checked at the API level ----------
console.log('\n== Notes privacy (customer tracking) ==');
const privateNote = await POST(`/api/claims/${x.body.claim_id}/notes`, {
  text: 'INTERNAL-OPS: estimate looks high for a bumper, double-check with the garage.',
  actor: 'ops',
  visible_to_customer: false,
});
check('private note accepted', privateNote.status === 200);
const sharedNote = await POST(`/api/claims/${x.body.claim_id}/notes`, {
  text: 'CUSTOMER-VISIBLE: We have scheduled an inspection at your garage for tomorrow.',
  actor: 'ops',
  visible_to_customer: true,
});
check('shared note accepted', sharedNote.status === 200);
const trackX1 = await GET(`/api/claims/${x.body.claim_id}/track?policy_no=MP-1006`);
const trackJson = JSON.stringify(trackX1.body);
check('private note ABSENT from the actual tracking response', !trackJson.includes('INTERNAL-OPS'));
check('shared note PRESENT in the customer timeline', trackJson.includes('CUSTOMER-VISIBLE: We have scheduled an inspection'));

// ---------- 6. Status change shows up in customer tracking ----------
console.log('\n== Status change reflected in tracking ==');
const moveX = await PATCH(`/api/claims/${x.body.claim_id}/status`, {
  to_status: 'SENIOR_REVIEW',
  expected_status: 'MANUAL_REVIEW',
  reason: 'Estimate above fast-track threshold; needs senior sign-off.',
  actor: 'ops',
});
check('MANUAL_REVIEW -> SENIOR_REVIEW succeeds', moveX.status === 200);
const trackX2 = await GET(`/api/claims/${x.body.claim_id}/track?policy_no=MP-1006`);
check(
  'customer tracking shows the new status with backend wording',
  trackX2.body?.status === 'SENIOR_REVIEW' &&
    trackX2.body?.status_message === 'A senior claims specialist is reviewing your claim.'
);
check(
  'status change appears in the customer timeline',
  trackX2.body?.timeline?.some((ev) => ev.to_status === 'SENIOR_REVIEW')
);

// ---------- 7. Estimate replacement ----------
console.log('\n== Estimate replacement ==');
const estNew = await PUT(`/api/claims/${x.body.claim_id}/estimate`, {
  estimate: [
    { item: 'Rear bumper', part_type: 'plastic', amount_inr: 8000 },
    { item: 'Paint', part_type: 'paint', amount_inr: 3000 },
    { item: 'Labour', part_type: 'labour', amount_inr: 2500 },
  ],
  actor: 'ops',
});
check('estimate replacement succeeds', estNew.status === 200 && estNew.body?.estimate_total_inr === 13500);
const detailX2 = await GET(`/api/claims/${x.body.claim_id}`);
check(
  'detail reflects the replaced estimate',
  detailX2.body?.estimate_total_inr === 13500 && detailX2.body?.estimate?.length === 3
);

// ---------- 8. UI contract assertions (source-level) ----------
console.log('\n== UI contract (source-level) ==');
const apiSrc = readFileSync(new URL('../src/api.js', import.meta.url), 'utf8');
const detailSrc = readFileSync(new URL('../src/ClaimDetail.jsx', import.meta.url), 'utf8');
check(
  'ops sends expected_status with every status update',
  apiSrc.includes('expected_status: expectedStatus')
);
check(
  'ops reads allowed transitions from GET /api/meta (not hard-coded)',
  detailSrc.includes('status_transitions') && detailSrc.includes('meta?.status_transitions')
);
check(
  'ops blocks actions on terminal statuses from /api/meta',
  detailSrc.includes('terminal_statuses')
);
{
  const queueSrc = readFileSync(new URL('../src/Queue.jsx', import.meta.url), 'utf8');
  const labelsSrc = readFileSync(new URL('../src/labels.js', import.meta.url), 'utf8');
  const noHardcodedSLA = [apiSrc, detailSrc, queueSrc, labelsSrc].every(
    (s) => !/\b48\b/.test(s) && !/REVIEW_SLA|SLA_HOURS/.test(s)
  );
  check('no SLA threshold hard-coded in the React sources', noHardcodedSLA);
}
{
  const detailSrc2 = readFileSync(new URL('../src/ClaimDetail.jsx', import.meta.url), 'utf8');
  check(
    'note visibility labelled "Internal only" / "Visible to customer"',
    detailSrc2.includes('Internal only') && detailSrc2.includes('Visible to customer')
  );
}

// ---------- 9. Reset ----------
console.log('\n== Reset ==');
const reset1 = await POST('/api/admin/reset', {});
check('reset back to the 13 seed claims', reset1.status === 200 && reset1.body?.counts?.claims === 13);

console.log(`\n${failures === 0 ? 'ALL CHECKS PASSED' : `${failures} CHECK(S) FAILED`}`);
process.exit(failures === 0 ? 0 : 1);
