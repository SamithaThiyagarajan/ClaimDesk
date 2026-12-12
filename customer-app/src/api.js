// Thin fetch wrapper around the ClaimDesk backend (contract: API.md).
// The base URL is configurable via VITE_API_URL and defaults to localhost:8000.

const BASE_URL = (import.meta.env.VITE_API_URL || 'http://localhost:8000').replace(/\/+$/, '');

export class ApiError extends Error {
  constructor(status, detail) {
    super(detail);
    this.status = status;
  }
}

function friendlyDetail(detail, status) {
  // Error format (API.md): {"detail": "<human-readable message>"}. Pydantic
  // primitive-type errors return a list of objects instead of a string.
  if (typeof detail === 'string') return detail;
  if (Array.isArray(detail)) {
    return detail
      .map((e) => {
        const field = Array.isArray(e.loc)
          ? e.loc.filter((p) => p !== 'body' && typeof p !== 'number').join('.')
          : '';
        return field ? `${field}: ${e.msg}` : e.msg;
      })
      .join('; ');
  }
  return `Request failed (${status}).`;
}

async function request(path, options = {}) {
  let res;
  try {
    res = await fetch(`${BASE_URL}${path}`, {
      headers: { 'Content-Type': 'application/json' },
      ...options,
    });
  } catch {
    throw new ApiError(
      0,
      'Could not reach the ClaimDesk server. Check your connection and try again.'
    );
  }
  if (res.ok) return res.json();
  let detail;
  try {
    const body = await res.json();
    detail = friendlyDetail(body?.detail, res.status);
  } catch {
    detail = `Request failed (${res.status}).`;
  }
  throw new ApiError(res.status, detail);
}

export const api = {
  meta: () => request('/api/meta'),
  garages: () => request('/api/garages'),
  lookupPolicy: (policyNo, regNo) =>
    request(
      `/api/policies/lookup?policy_no=${encodeURIComponent(policyNo)}&reg_no=${encodeURIComponent(regNo)}`
    ),
  fileClaim: (payload) =>
    request('/api/claims', { method: 'POST', body: JSON.stringify(payload) }),
  trackClaim: (claimId, policyNo) =>
    request(
      `/api/claims/${encodeURIComponent(claimId.trim())}/track?policy_no=${encodeURIComponent(policyNo.trim())}`
    ),
  submitDocuments: (claimId, policyNo, documents) =>
    request(`/api/claims/${encodeURIComponent(claimId.trim())}/documents`, {
      method: 'POST',
      body: JSON.stringify({ documents, actor: 'customer', policy_no: policyNo.trim() }),
    }),
};
