// Display copy only. Decision-relevant data (statuses, transitions, terminal
// lists, SLA ordering) comes from the backend — this file only provides short
// labels and tones so the queue reads quickly.

export const CLAIM_TYPE_LABELS = {
  accident: 'Accident',
  theft: 'Theft',
  flood: 'Flood',
  glass: 'Glass',
};

// Full status names — ops staff know the workflow vocabulary.
export const STATUS_TONES = {
  DOCS_PENDING: 'amber',
  MANUAL_REVIEW: 'blue',
  SENIOR_REVIEW: 'blue',
  APPROVED: 'green',
  FAST_TRACK_APPROVED: 'green',
  SETTLED: 'green',
  REJECT_RECOMMENDED: 'purple',
  CUSTOMER_CONFIRMATION_PENDING: 'amber',
  REJECTED: 'red',
  AUTO_CLOSED: 'neutral',
};

// Flag names come from the rules (B2 + R1/R2); unknown flags render as-is.
export const FLAG_LABELS = {
  EARLY_CLAIM: 'Early claim',
  LATE_INTIMATION: 'Late intimation',
  DUPLICATE_SUSPECTED: 'Duplicate suspected',
  TOTAL_LOSS_CANDIDATE: 'Total loss candidate',
  HIGH_VALUE: 'High value',
  ZERO_DEP_EXHAUSTED: 'Zero-dep exhausted',
  NCB_ADVISORY: 'NCB advisory',
  POLICY_INACTIVE: 'Policy inactive',
  EXCLUSION: 'Exclusion',
};

export const PART_TYPE_LABELS = {
  plastic: 'Plastic / bumper',
  rubber: 'Rubber',
  fibreglass: 'Fibreglass',
  glass: 'Glass',
  paint: 'Paint',
  labour: 'Labour',
  metal: 'Metal panel',
  total: 'Total loss',
};

export const EVENT_TYPE_LABELS = {
  CLAIM_CREATED: 'Claim filed',
  STATUS_CHANGED: 'Status changed',
  DOCUMENTS_SUBMITTED: 'Documents submitted',
  NOTE: 'Note',
  ESTIMATE_UPDATED: 'Estimate updated',
};

export function formatINR(amount) {
  if (amount == null) return '—';
  return new Intl.NumberFormat('en-IN', {
    style: 'currency',
    currency: 'INR',
    maximumFractionDigits: 0,
  }).format(amount);
}

// hours_in_status from the backend -> compact human text (display only).
export function formatHours(hours) {
  if (hours == null) return '—';
  if (hours < 1) return `${Math.max(1, Math.round(hours * 60))}m`;
  if (hours < 72) return `${Math.round(hours)}h`;
  return `${Math.floor(hours / 24)}d ${Math.round(hours % 24)}h`;
}

// IST timestamps arrive without a timezone suffix; format parts as-is.
export function formatTimestamp(ts) {
  if (!ts) return '';
  const [datePart, timePart] = String(ts).split('T');
  const [y, m, d] = datePart.split('-');
  const months = ['Jan', 'Feb', 'Mar', 'Apr', 'May', 'Jun', 'Jul', 'Aug', 'Sep', 'Oct', 'Nov', 'Dec'];
  const month = months[Number(m) - 1] || m;
  return timePart ? `${d} ${month} ${y}, ${timePart.slice(0, 5)}` : `${d} ${month} ${y}`;
}
