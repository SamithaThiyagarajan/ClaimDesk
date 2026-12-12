// Pure helpers shared by the wizard UI and scripts/verify.mjs (the end-to-end
// verification script files the exact same payloads this module builds).

// Consistent with the backend's verify_registration: comparison is
// case-insensitive with spaces removed — dashes must be kept, because the
// backend removes only spaces before comparing.
export function normalizeRegistration(value) {
  return String(value || '').trim().toUpperCase().replace(/\s+/g, '');
}

// The organizer's scenario date is "treat today as 12 Dec 2026"; computing
// the current date in Asia/Kolkata (IST) matches it on the real demo day and
// stays correct on any other day.
export function istToday(now = new Date()) {
  return new Intl.DateTimeFormat('en-CA', { timeZone: 'Asia/Kolkata' }).format(now);
}

// ISO dates compare correctly as strings. Same-day incidents are allowed;
// only strictly future dates are blocked.
export function isFutureIncidentDate(dateStr, today = istToday()) {
  return Boolean(dateStr) && dateStr > today;
}

export function blankEstimateLine() {
  return { item: '', partType: '', amount: '' };
}

// A line the customer typed anything into — fully empty lines are dropped
// rather than blocking submission.
export function lineHasContent(line) {
  return Boolean(line.item.trim() || line.partType || String(line.amount).trim());
}

export function blankWizardState() {
  return {
    step: 0,
    claimType: '',
    policyNo: '',
    regInput: '',
    policy: null, // verified lookup response
    incidentDate: '',
    description: '',
    licence: null, // true / false / null (null = not answered)
    alcohol: null,
    commercial: null,
    cause: '',
    garageId: '',
    estimate: [blankEstimateLine()],
    skipEstimate: false,
    documents: [], // document codes ticked by the customer
    result: null, // POST /api/claims response after filing
  };
}

// Maps wizard state to the exact POST /api/claims body (contract: API.md).
// reported_at and claim_id are omitted — the server generates them.
export function buildClaimPayload(state) {
  const lines = state.skipEstimate
    ? []
    : state.estimate
        .filter(lineHasContent)
        .map((line) => ({
          item: line.item.trim(),
          part_type: line.partType,
          amount_inr: Math.round(Number(line.amount)),
        }));
  return {
    policy_no: state.policyNo.trim(),
    claim_type: state.claimType,
    incident_date: state.incidentDate,
    garage_id: state.garageId,
    description: state.description.trim(),
    declarations: {
      driver_had_valid_licence: state.licence,
      alcohol_involved: state.alcohol,
      commercial_use: state.commercial,
      cause: state.cause,
    },
    documents_submitted: state.documents,
    estimate: lines,
    vehicle_reg_no: normalizeRegistration(state.regInput),
  };
}

export function estimateTotal(state) {
  return state.skipEstimate
    ? 0
    : state.estimate.reduce((sum, line) => sum + (Number(line.amount) || 0), 0);
}
