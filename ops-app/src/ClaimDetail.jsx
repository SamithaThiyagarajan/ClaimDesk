import { useCallback, useEffect, useState } from 'react';
import { api, ApiError } from './api.js';
import {
  CLAIM_TYPE_LABELS,
  EVENT_TYPE_LABELS,
  PART_TYPE_LABELS,
  formatINR,
  formatTimestamp,
} from './labels.js';
import Notice from './components/Notice.jsx';
import Field from './components/Field.jsx';
import StatusPill from './components/StatusPill.jsx';
import FlagList from './components/FlagList.jsx';
import { DOCUMENT_LABELS } from './docLabels.js';

function Card({ title, children, aside }) {
  return (
    <div className="card detail__card">
      <div className="detail__card-head">
        <h2>{title}</h2>
        {aside}
      </div>
      {children}
    </div>
  );
}

function Row({ label, value }) {
  return (
    <div className="review-row">
      <span className="review-row__label">{label}</span>
      <span className="review-row__value">{value}</span>
    </div>
  );
}

function DocChips({ codes, tone }) {
  if (codes.length === 0) return <span className="muted">None</span>;
  return (
    <div className="chip-row">
      {codes.map((code) => (
        <span key={code} className={`chip ${tone}`}>
          {DOCUMENT_LABELS[code]?.name || code}
        </span>
      ))}
    </div>
  );
}

function EstimateEditor({ claim, meta, onSaved, onNotify }) {
  const [lines, setLines] = useState(
    claim.estimate.map((l) => ({ item: l.item, partType: l.part_type, amount: String(l.amount_inr) }))
  );
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState(null);

  function update(i, patch) {
    setLines((ls) => ls.map((l, idx) => (idx === i ? { ...l, ...patch } : l)));
  }

  async function save() {
    if (busy) return;
    setBusy(true);
    setError(null);
    try {
      await api.updateEstimate(claim.claim_id, lines);
      onNotify('Estimate updated.');
      onSaved();
    } catch (err) {
      setError(err.message);
    } finally {
      setBusy(false);
    }
  }

  const total = lines.reduce((sum, l) => sum + (Number(l.amount) || 0), 0);

  return (
    <div>
      {lines.map((line, i) => (
        <div className="est-line" key={i}>
          <input
            className="input est-line__item"
            type="text"
            placeholder="Part or service"
            aria-label={`Part or service (line ${i + 1})`}
            value={line.item}
            onChange={(e) => update(i, { item: e.target.value })}
          />
          <select
            className="input est-line__type"
            aria-label={`Part type (line ${i + 1})`}
            value={line.partType}
            onChange={(e) => update(i, { partType: e.target.value })}
          >
            <option value="">Part type…</option>
            {meta.part_types.map((pt) => (
              <option key={pt} value={pt}>
                {PART_TYPE_LABELS[pt] || pt}
              </option>
            ))}
          </select>
          <input
            className="input est-line__amount"
            type="number"
            min="0"
            step="1"
            placeholder="₹"
            aria-label={`Amount in rupees (line ${i + 1})`}
            value={line.amount}
            onChange={(e) => update(i, { amount: e.target.value })}
          />
          <button
            type="button"
            className="est-line__remove"
            aria-label={`Remove line ${i + 1}`}
            onClick={() => setLines((ls) => ls.filter((_, idx) => idx !== i))}
          >
            ✕
          </button>
        </div>
      ))}
      <div className="detail__estimate-actions">
        <button
          type="button"
          className="btn btn--secondary btn--small"
          onClick={() => setLines((ls) => [...ls, { item: '', partType: '', amount: '' }])}
        >
          + Add line
        </button>
        <button type="button" className="btn btn--primary btn--small" onClick={save} disabled={busy}>
          {busy ? (
            <>
              <span className="spinner spinner--on-dark" aria-hidden="true" /> Saving…
            </>
          ) : (
            `Save estimate (${formatINR(total)})`
          )}
        </button>
      </div>
      {error ? <Notice kind="error">{error}</Notice> : null}
    </div>
  );
}

export default function ClaimDetail({ claimId, meta, onBack }) {
  const [claim, setClaim] = useState(null);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState(null);

  // Status action state
  const [target, setTarget] = useState('');
  const [reason, setReason] = useState('');
  const [statusBusy, setStatusBusy] = useState(false);
  const [statusError, setStatusError] = useState(null);

  // Note state
  const [noteText, setNoteText] = useState('');
  const [noteVisible, setNoteVisible] = useState(false);
  const [noteBusy, setNoteBusy] = useState(false);
  const [noteError, setNoteError] = useState(null);

  // Estimate editor state
  const [editingEstimate, setEditingEstimate] = useState(false);
  const [estimateNotice, setEstimateNotice] = useState(null);

  // Shared feedback banner
  const [flash, setFlash] = useState(null);

  const refresh = useCallback(
    async (keepForm = true) => {
      setError(null);
      try {
        const data = await api.claimDetail(claimId);
        setClaim(data);
        if (!keepForm) {
          setTarget('');
          setReason('');
        }
        return data;
      } catch (err) {
        setError(err.message);
        return null;
      }
    },
    [claimId]
  );

  useEffect(() => {
    let cancelled = false;
    (async () => {
      setLoading(true);
      setClaim(null);
      await refresh(false);
      if (!cancelled) setLoading(false);
    })();
    return () => {
      cancelled = true;
    };
  }, [refresh]);

  if (loading) {
    return (
      <div className="detail">
        <div className="card detail__loading" role="status">
          <span className="spinner" aria-hidden="true" /> Loading claim…
        </div>
      </div>
    );
  }

  if (error && !claim) {
    return (
      <div className="detail">
        <button className="btn btn--secondary" onClick={onBack}>
          ← Back to queue
        </button>
        <Notice kind="error" title="The claim could not be loaded.">
          <p>{error}</p>
          <button className="btn btn--secondary" onClick={() => refresh(false)}>
            Try again
          </button>
        </Notice>
      </div>
    );
  }

  if (!claim) return null;

  const isTerminal = meta?.terminal_statuses?.includes(claim.status);
  const transitions = isTerminal ? [] : meta?.status_transitions?.[claim.status] || [];
  const reasonRequired = target === 'REJECTED';

  async function applyStatus() {
    if (statusBusy || !target) return;
    if (reasonRequired && !reason.trim()) {
      setStatusError('A reason is required when rejecting a claim.');
      return;
    }
    setStatusBusy(true);
    setStatusError(null);
    try {
      const res = await api.updateStatus(claim.claim_id, {
        toStatus: target,
        // Optimistic locking: send the status currently on screen. A stale
        // value (someone moved the claim first) comes back as 409.
        expectedStatus: claim.status,
        reason,
      });
      setFlash(`Status updated: ${res.previous_status} → ${res.status}.`);
      setTarget('');
      setReason('');
      await refresh(false);
    } catch (err) {
      if (err instanceof ApiError && err.status === 409) {
        setStatusError(
          'This claim changed while you were working — another user updated it first. The details below have been refreshed; review the current status and try again.'
        );
        await refresh(true);
      } else {
        setStatusError(err.message);
      }
    } finally {
      setStatusBusy(false);
    }
  }

  async function submitNote() {
    if (noteBusy) return;
    if (!noteText.trim()) {
      setNoteError('Note text must not be empty.');
      return;
    }
    setNoteBusy(true);
    setNoteError(null);
    try {
      await api.addNote(claim.claim_id, { text: noteText, visibleToCustomer: noteVisible });
      setFlash(
        noteVisible
          ? 'Note added and shared with the customer.'
          : 'Internal note added (not visible to the customer).'
      );
      setNoteText('');
      setNoteVisible(false);
      await refresh();
    } catch (err) {
      setNoteError(err.message);
    } finally {
      setNoteBusy(false);
    }
  }

  return (
    <div className="detail">
      <div className="detail__topbar">
        <button className="btn btn--secondary btn--small" onClick={onBack}>
          ← Back to queue
        </button>
        <button
          className="btn btn--secondary btn--small"
          onClick={() => refresh()}
          disabled={loading}
        >
          ⟳ Refresh
        </button>
      </div>

      {flash ? (
        <Notice kind="info" role="status">
          {flash}
          <button
            className="link-btn detail__flash-dismiss"
            onClick={() => setFlash(null)}
            aria-label="Dismiss message"
          >
            Dismiss
          </button>
        </Notice>
      ) : null}

      <div className="card detail__header">
        <div>
          <div className="detail__id">{claim.claim_id}</div>
          <div className="detail__sub">
            {CLAIM_TYPE_LABELS[claim.claim_type] || claim.claim_type} · incident{' '}
            {claim.incident_date} · reported {formatTimestamp(claim.reported_at)}
          </div>
        </div>
        <div className="detail__header-right">
          <StatusPill status={claim.status} />
          <span className="muted">since {formatTimestamp(claim.status_updated_at)}</span>
        </div>
      </div>

      {isTerminal ? (
        <Notice kind="info" title="Terminal claim">
          This claim is {claim.status.replace(/_/g, ' ').toLowerCase()} — no further
          changes (status, notes, estimate) are possible.
        </Notice>
      ) : null}

      <div className="detail__grid">
        <Card title="Policy & vehicle">
          <Row label="Policy" value={claim.policy.policy_no} />
          <Row label="Holder" value={`${claim.policy.holder_first_name} · ${claim.policy.city}`} />
          <Row
            label="Vehicle"
            value={`${claim.policy.vehicle.make_model} (${claim.policy.vehicle.reg_no})`}
          />
          <Row label="First registration" value={claim.policy.vehicle.first_registration_date} />
          <Row label="IDV" value={formatINR(claim.policy.idv_inr)} />
          <Row
            label="Cover period"
            value={`${claim.policy.start_date} → ${claim.policy.end_date}`}
          />
          <Row label="Zero-dep addon" value={claim.policy.zero_dep_addon ? 'Yes' : 'No'} />
          <Row label="NCB" value={`${claim.policy.ncb_percent}%`} />
          <Row label="Base OD premium" value={formatINR(claim.policy.base_od_premium_inr)} />
        </Card>

        <Card title="Incident & declarations">
          <Row label="Description" value={claim.description} />
          <Row label="Licence valid" value={claim.declarations.driver_had_valid_licence ? 'Yes' : 'No'} />
          <Row label="Alcohol involved" value={claim.declarations.alcohol_involved ? 'Yes' : 'No'} />
          <Row label="Commercial use" value={claim.declarations.commercial_use ? 'Yes' : 'No'} />
          <Row label="Cause" value={claim.declarations.cause} />
        </Card>

        <Card title="Garage">
          <Row label="Garage" value={`${claim.garage.name}, ${claim.garage.city}`} />
          <Row
            label="Network"
            value={claim.garage.network ? 'Network · cashless' : 'Non-network · reimbursement'}
          />
        </Card>

        <Card title="Documents">
          <Row label="Submitted" value={<DocChips codes={claim.documents_submitted} tone="chip--ok" />} />
          <Row
            label="Missing"
            value={
              <DocChips
                codes={claim.missing_documents}
                tone="chip--missing"
              />
            }
          />
        </Card>

        <Card
          title="Estimate & financials"
          aside={
            !isTerminal ? (
              <button
                className="link-btn"
                onClick={() => setEditingEstimate((v) => !v)}
              >
                {editingEstimate ? 'Cancel editing' : 'Edit estimate'}
              </button>
            ) : null
          }
        >
          {claim.estimate.length === 0 ? (
            <p className="muted">
              No estimate lines{isTerminal ? '' : ' — the garage or ops can add them'}.
            </p>
          ) : editingEstimate ? (
            <EstimateEditor
              claim={claim}
              meta={meta}
              onSaved={() => {
                setEditingEstimate(false);
                refresh();
              }}
              onNotify={setFlash}
            />
          ) : (
            <>
              {claim.estimate.map((line) => (
                <Row
                  key={line.position}
                  label={`${line.item} · ${PART_TYPE_LABELS[line.part_type] || line.part_type}`}
                  value={formatINR(line.amount_inr)}
                />
              ))}
              <Row label="Estimate total" value={<strong>{formatINR(claim.estimate_total_inr)}</strong>} />
            </>
          )}
          <div className="detail__money">
            <Row
              label="Estimated payable"
              value={
                claim.estimated_payable_inr != null ? (
                  formatINR(claim.estimated_payable_inr)
                ) : (
                  <span className="muted">Not calculated yet</span>
                )
              }
            />
            <Row
              label="Approved amount"
              value={
                claim.approved_amount_inr != null ? (
                  <strong>{formatINR(claim.approved_amount_inr)}</strong>
                ) : (
                  <span className="muted">—</span>
                )
              }
            />
          </div>
        </Card>

        <Card
          title="Triage decision"
          aside={claim.matched_rule_id ? <span className="pill pill--blue">{claim.matched_rule_id}</span> : null}
        >
          {claim.matched_rule_id ? (
            <>
              <p className="detail__decision-reason">{claim.decision_reason}</p>
              {claim.decision_breakdown && (
                <>
                  {claim.decision_breakdown.lines?.length > 0 && (
                    <>
                      {claim.decision_breakdown.lines.map((line, i) => (
                        <Row
                          key={i}
                          label={`${line.item} · ${PART_TYPE_LABELS[line.part_type] || line.part_type}`}
                          value={
                            line.depreciation_percent > 0
                              ? `${formatINR(line.amount_inr)} − ${line.depreciation_percent}% dep → ${formatINR(line.after_depreciation_inr)}`
                              : formatINR(line.after_depreciation_inr)
                          }
                        />
                      ))}
                      <Row
                        label="Total after depreciation"
                        value={formatINR(claim.decision_breakdown.total_after_depreciation_inr)}
                      />
                    </>
                  )}
                  {claim.decision_breakdown.basis?.startsWith('theft') && (
                    <Row label="Basis" value={`IDV ${formatINR(claim.decision_breakdown.idv_inr)} (theft, M-2)`} />
                  )}
                  <Row label="Deductible (M-3)" value={`− ${formatINR(claim.decision_breakdown.deductible_inr)}`} />
                  {claim.decision_breakdown.zero_dep_applied && (
                    <Row label="Zero-dep addon" value="Applied — no depreciation (M-5)" />
                  )}
                  {claim.decision_breakdown.car_age_months != null &&
                    !claim.decision_breakdown.basis?.startsWith('theft') && (
                      <Row
                        label="Vehicle age at incident"
                        value={`${claim.decision_breakdown.car_age_months} full month(s)`}
                      />
                    )}
                  {claim.decision_breakdown.ncb_at_stake_inr > 0 && (
                    <Row label="NCB at stake (M-9)" value={formatINR(claim.decision_breakdown.ncb_at_stake_inr)} />
                  )}
                  <Row
                    label="Estimated payable"
                    value={<strong>{formatINR(claim.estimated_payable_inr)}</strong>}
                  />
                </>
              )}
            </>
          ) : (
            <p className="muted">
              Not evaluated by the triage engine (seed claim — its recorded
              outcome is preserved exactly as supplied).
            </p>
          )}
        </Card>

        <Card
          title="Notifications outbox"
          aside={<span className="muted">{claim.notifications.length} queued</span>}
        >
          {claim.notifications.length === 0 ? (
            <p className="muted">
              No notifications queued (a recommended rejection waits for human
              confirmation before the customer is told — rule B4).
            </p>
          ) : (
            <ul className="detail__outbox">
              {claim.notifications.map((n, i) => (
                <li key={i}>
                  <span className="badge badge--shared">{n.template}</span>
                  <span className="muted">
                    {' '}to {n.recipient} · {formatTimestamp(n.created_at)}
                    {n.payload?.estimated_payable_inr != null &&
                      ` · ₹${n.payload.estimated_payable_inr.toLocaleString('en-IN')}`}
                    {n.payload?.ncb_at_stake_inr != null &&
                      ` · NCB ₹${n.payload.ncb_at_stake_inr.toLocaleString('en-IN')}`}
                    {n.payload?.missing_documents?.length > 0 &&
                      ` · ${n.payload.missing_documents.join(', ')}`}
                  </span>
                </li>
              ))}
            </ul>
          )}
          <p className="muted detail__flags-note">
            Outbox records only (B4) — nothing is really sent; rejections are never automated.
          </p>
        </Card>

        <Card title="Risk flags">
          <FlagList flags={claim.flags} emptyText="No flags set." />
          <p className="muted detail__flags-note">
            Flags are computed by the triage engine on filing and re-evaluation.
          </p>
        </Card>

        <Card title="Actions">
          {isTerminal ? (
            <p className="muted">No actions available for a terminal claim.</p>
          ) : transitions.length === 0 ? (
            <p className="muted">
              No manual transitions are defined from {claim.status} — allowed
              transitions come from the backend.
            </p>
          ) : (
            <>
              <Field
                label="Move status to"
                htmlFor="action-status"
                hint={`Allowed from ${claim.status} (backend transition matrix).`}
              >
                <select
                  id="action-status"
                  className="input"
                  value={target}
                  onChange={(e) => {
                    setTarget(e.target.value);
                    setStatusError(null);
                  }}
                >
                  <option value="">Choose…</option>
                  {transitions.map((t) => (
                    <option key={t} value={t}>
                      {t.replace(/_/g, ' ')}
                    </option>
                  ))}
                </select>
              </Field>
              <Field
                label="Reason"
                htmlFor="action-reason"
                hint={reasonRequired ? 'Required for rejection.' : 'Optional — recorded in the audit trail.'}
                error={reasonRequired && !reason.trim() && statusError ? statusError : null}
              >
                <textarea
                  id="action-reason"
                  className="input input--area"
                  rows={2}
                  value={reason}
                  onChange={(e) => setReason(e.target.value)}
                  placeholder={reasonRequired ? 'Explain the rejection reason…' : 'e.g. Verified with garage.'}
                />
              </Field>
              {statusError && !reasonRequired ? (
                <Notice kind="error" title="Update not applied.">
                  <p>{statusError}</p>
                </Notice>
              ) : null}
              <button
                className="btn btn--primary"
                onClick={applyStatus}
                disabled={statusBusy || !target}
              >
                {statusBusy ? (
                  <>
                    <span className="spinner spinner--on-dark" aria-hidden="true" /> Applying…
                  </>
                ) : (
                  `Update status${target ? ` to ${target.replace(/_/g, ' ')}` : ''}`
                )}
              </button>
            </>
          )}

          <div className="detail__note-form">
            <h3 className="detail__note-title">Add note</h3>
            <Field htmlFor="action-note">
              <textarea
                id="action-note"
                className="input input--area"
                rows={2}
                value={noteText}
                onChange={(e) => setNoteText(e.target.value)}
                placeholder="e.g. Called garage — estimate confirmed."
              />
            </Field>
            <label className="check-row">
              <input
                type="checkbox"
                checked={noteVisible}
                onChange={(e) => setNoteVisible(e.target.checked)}
              />
              Visible to customer
            </label>
            <p className="muted detail__note-visibility">
              {noteVisible
                ? 'Will appear on the customer’s tracking timeline.'
                : 'Internal only — the customer never sees it.'}
            </p>
            {noteError ? <Notice kind="error">{noteError}</Notice> : null}
            <button className="btn btn--secondary" onClick={submitNote} disabled={noteBusy}>
              {noteBusy ? (
                <>
                  <span className="spinner" aria-hidden="true" /> Saving…
                </>
              ) : (
                'Add note'
              )}
            </button>
          </div>
        </Card>

        <Card title="Audit history" aside={<span className="muted">{claim.history.length} events</span>}>
          {claim.history.length === 0 ? (
            <p className="muted">No events recorded.</p>
          ) : (
            <ol className="timeline timeline--ops">
              {claim.history.map((event, i) => (
                <li key={`${event.timestamp}-${i}`}>
                  <span className="timeline__time">
                    {formatTimestamp(event.timestamp)} · {EVENT_TYPE_LABELS[event.event_type] || event.event_type} · {event.actor}
                  </span>
                  <span className="timeline__text">{event.text}</span>
                  <span
                    className={`badge ${event.visible_to_customer ? 'badge--shared' : 'badge--private'}`}
                  >
                    {event.visible_to_customer ? 'Visible to customer' : 'Internal only'}
                  </span>
                </li>
              ))}
            </ol>
          )}
        </Card>
      </div>
    </div>
  );
}
