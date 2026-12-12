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
check('status is MANUAL_REVIEW (no missing docs)', a.body?.status === 'MANUAL_REVIEW');
check('missing_documents is empty', Array.isArray(a.body?.missing_documents) && a.body.missing_documents.length === 0);
check('flags and payout are Level 2 fields (empty/null)', Array.isArray(a.body?.flags) && a.body.flags.length === 0 && a.body.estimated_payable_inr === null);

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

// ---------- 8. Reset to seed state ----------
console.log('\n== Reset ==');
const reset = await POST('/api/admin/reset', {});
check(
  'database reset back to the 13 seed claims',
  reset.status === 200 && reset.body?.counts?.claims === 13,
  JSON.stringify(reset.body?.counts || {})
);

console.log(`\n${failures === 0 ? 'ALL CHECKS PASSED' : `${failures} CHECK(S) FAILED`}`);
process.exit(failures === 0 ? 0 : 1);
