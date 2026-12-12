// Display copy only. Every business value (claim types, required documents,
// part types) comes from GET /api/meta — this file only gives those codes
// customer-friendly names.
//
// Cause options: the organizer's rules never enumerate causes; the only
// values appearing in the rules or supplied data are "collision" and
// "mechanical_breakdown" (M-6 exclusion, practice/seed claims). Those two are
// offered for the types they fit. For theft and flood, "collision" would be a
// false answer, so the honest free-text values "theft" / "flood" are offered
// (the API contract defines cause as free text, min length 1).

export const CLAIM_TYPE_LABELS = {
  accident: {
    title: 'Accident or collision',
    blurb: 'The car was damaged in a crash — it hit something, or something hit it.',
  },
  theft: {
    title: 'Theft',
    blurb: 'The vehicle has been stolen.',
  },
  flood: {
    title: 'Flood or natural calamity',
    blurb: 'Water, storm or another natural event damaged the car.',
  },
  glass: {
    title: 'Glass-only damage',
    blurb: 'Windshield or window glass is cracked or broken.',
  },
};

export const DOCUMENT_LABELS = {
  RC: {
    name: 'Registration certificate (RC)',
    detail: 'Proof of registration for the vehicle.',
  },
  DRIVING_LICENCE: {
    name: 'Driving licence',
    detail: 'Licence of the person who was driving at the time.',
  },
  REPAIR_ESTIMATE: {
    name: 'Repair estimate',
    detail: 'The garage’s written cost estimate for the repairs.',
  },
  PHOTOS: {
    name: 'Photos of the damage',
    detail: 'Clear photos of the car and the damaged parts.',
  },
  FIR: {
    name: 'Police FIR',
    detail: 'The First Information Report filed with the police.',
  },
  BOTH_KEYS: {
    name: 'Both sets of keys',
    detail: 'Every key or remote that came with the car.',
  },
};

export const PART_TYPE_LABELS = {
  plastic: 'Plastic or bumper part',
  rubber: 'Rubber part (seals, trims)',
  fibreglass: 'Fibreglass part',
  glass: 'Glass (windshield, windows)',
  paint: 'Paint',
  labour: 'Labour / service',
  metal: 'Metal body panel',
  total: 'Full vehicle value (total loss)',
};

export const CAUSE_OPTIONS = {
  accident: [
    {
      value: 'collision',
      label: 'Collision or impact',
      hint: 'Hit another vehicle or object, or something hit the car',
    },
    {
      value: 'mechanical_breakdown',
      label: 'Mechanical or electrical breakdown',
      hint: 'The car failed on its own — no collision involved',
    },
  ],
  flood: [
    {
      value: 'flood',
      label: 'Flood or rising water',
      hint: 'Water entered or damaged the car',
    },
    {
      value: 'collision',
      label: 'Collision or impact',
      hint: 'Hit another vehicle or object, or something hit the car',
    },
    {
      value: 'mechanical_breakdown',
      label: 'Mechanical or electrical breakdown',
      hint: 'The car failed on its own',
    },
  ],
  glass: [
    {
      value: 'collision',
      label: 'Stone chip or impact',
      hint: 'A stone, debris or an impact cracked the glass',
    },
    {
      value: 'mechanical_breakdown',
      label: 'Mechanical or electrical breakdown',
      hint: 'A part failure caused the damage',
    },
  ],
  theft: [
    {
      value: 'theft',
      label: 'The vehicle was stolen',
      hint: 'Confirms what happened — required on every claim',
    },
  ],
};

// Provisional statuses a newly filed claim can get (Stage A). The tracking
// page will carry the full per-status messages from the track API.
export const STATUS_PILLS = {
  DOCS_PENDING: { label: 'Documents needed', tone: 'amber' },
  MANUAL_REVIEW: { label: 'In review', tone: 'blue' },
};

export function formatINR(amount) {
  return new Intl.NumberFormat('en-IN', {
    style: 'currency',
    currency: 'INR',
    maximumFractionDigits: 0,
  }).format(amount);
}
