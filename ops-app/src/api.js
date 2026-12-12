// Thin fetch wrapper around the ClaimDesk backend for the ops desk
// (contract: API.md). Base URL configurable via VITE_API_URL.

const BASE_URL = (import.meta.env.VITE_API_URL || 'http://localhost:8000').replace(/\/+$/, '');

export class ApiError extends Error {
  constructor(status, detail) {
    super(detail);
    this.status = status;
  }
}

function friendlyDetail(detail, status) {
  // API.md error format: {"detail": "<message>"}; Pydantic errors may be a list.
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
    throw new ApiError(0, 'Could not reach the ClaimDesk server. Check your connection and try again.');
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

function queueQuery({ q, status, claimType, flags, sort, limit, offset }) {
  const params = new URLSearchParams();
  if (q.trim()) params.set('q', q.trim());
  if (status) params.set('status', status);
  if (claimType) params.set('claim_type', claimType);
  if (flags.trim()) params.set('flags', flags.trim());
  if (sort) params.set('sort', sort);
  if (limit != null) params.set('limit', String(limit));
  if (offset) params.set('offset', String(offset));
  const qs = params.toString();
  return qs ? `?${qs}` : '';
}

export const api = {
  meta: () => request('/api/meta'),
  queue: (filters) => request(`/api/claims${queueQuery(filters)}`),
  claimDetail: (claimId) => request(`/api/claims/${encodeURIComponent(claimId.trim())}`),
  updateStatus: (claimId, { toStatus, expectedStatus, reason }) =>
    request(`/api/claims/${encodeURIComponent(claimId.trim())}/status`, {
      method: 'PATCH',
      body: JSON.stringify({
        to_status: toStatus,
        expected_status: expectedStatus,
        reason: reason ?? '',
        actor: 'ops',
      }),
    }),
  addNote: (claimId, { text, visibleToCustomer }) =>
    request(`/api/claims/${encodeURIComponent(claimId.trim())}/notes`, {
      method: 'POST',
      body: JSON.stringify({
        text,
        actor: 'ops',
        visible_to_customer: visibleToCustomer,
      }),
    }),
  updateEstimate: (claimId, lines) =>
    request(`/api/claims/${encodeURIComponent(claimId.trim())}/estimate`, {
      method: 'PUT',
      body: JSON.stringify({
        estimate: lines.map((l) => ({
          item: l.item.trim(),
          part_type: l.partType,
          amount_inr: Math.round(Number(l.amount)),
        })),
        actor: 'ops',
      }),
    }),
};
