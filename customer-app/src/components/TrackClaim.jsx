import { useCallback, useEffect, useState } from 'react';
import { api, ApiError } from '../api.js';
import { CLAIM_TYPE_LABELS, DOCUMENT_LABELS, formatINR, formatTimestamp } from '../labels.js';
import Notice from './Notice.jsx';
import Field from './Field.jsx';
import StatusPill from './StatusPill.jsx';

// One friendly message for both "no such claim" and "not your policy" — this
// screen can't be used to probe which claim IDs exist. The underlying API
// still distinguishes 404 vs 403; the UI deliberately does not.
const NOT_FOUND_MESSAGE = 'We couldn\u2019t find a claim matching those details.';

export default function TrackClaim({ initialClaimId = '', initialPolicyNo = '', autoSearch = false, onBack }) {
  const [claimId, setClaimId] = useState(initialClaimId);
  const [policyNo, setPolicyNo] = useState(initialPolicyNo);
  const [meta, setMeta] = useState(null);
  const [claim, setClaim] = useState(null);
  const [searching, setSearching] = useState(false);
  const [searchError, setSearchError] = useState(null);
  const [selectedDocs, setSelectedDocs] = useState([]);
  const [submittingDocs, setSubmittingDocs] = useState(false);
  const [docsFeedback, setDocsFeedback] = useState(null);

  const loadMeta = useCallback(async () => {
    try {
      setMeta(await api.meta());
    } catch {
      // Meta only gates the terminal-status display; tracking still works.
    }
  }, []);

  const runSearch = useCallback(
    async (cid, pid) => {
      if (searching) return;
      setSearching(true);
      setSearchError(null);
      setClaim(null);
      setDocsFeedback(null);
      setSelectedDocs([]);
      try {
        const data = await api.trackClaim(cid, pid);
        setClaim(data);
      } catch (err) {
        setSearchError(
          err instanceof ApiError && (err.status === 404 || err.status === 403)
            ? NOT_FOUND_MESSAGE
            : err.message
        );
      } finally {
        setSearching(false);
      }
    },
    [searching]
  );

  useEffect(() => {
    loadMeta();
    // Coming from the filing success screen: the details are already known,
    // so fetch the claim immediately instead of making the customer re-type.
    if (autoSearch && initialClaimId && initialPolicyNo) {
      runSearch(initialClaimId, initialPolicyNo);
    }
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, []);

  function submitForm(e) {
    e.preventDefault();
    if (!claimId.trim() || !policyNo.trim()) return;
    runSearch(claimId, policyNo);
  }

  function toggleDoc(code) {
    setSelectedDocs((sel) =>
      sel.includes(code) ? sel.filter((d) => d !== code) : [...sel, code]
    );
  }

  async function submitDocs() {
    if (submittingDocs || selectedDocs.length === 0 || !claim) return;
    setSubmittingDocs(true);
    setDocsFeedback(null);
    try {
      const res = await api.submitDocuments(claim.claim_id, policyNo, selectedDocs);
      setDocsFeedback(
        res.missing_documents.length === 0
          ? 'All documents received — your claim is now with our team for review.'
          : `Received ${selectedDocs.length} document${selectedDocs.length === 1 ? '' : 's'}. Still needed: ${res.missing_documents
              .map((c) => DOCUMENT_LABELS[c]?.name || c)
              .join(', ')}.`
      );
      setSelectedDocs([]);
      // Re-fetch so the status, checklist and timeline all reflect the submission.
      setClaim(await api.trackClaim(claim.claim_id, policyNo));
    } catch (err) {
      setDocsFeedback(err.message);
    } finally {
      setSubmittingDocs(false);
    }
  }

  const isTerminal = Boolean(claim && meta?.terminal_statuses?.includes(claim.status));
  const missing = claim?.documents?.missing || [];
  const submitted = claim?.documents?.submitted || [];
  const required = claim?.documents?.required || [];
  // Financial figures appear only when the customer-safe API provides them.
  const showEstimate = Boolean(claim && claim.estimate_total_inr > 0);
  const showSettled = claim?.settled_amount_inr != null;
  // Level 2: the engine's payout appears only where the rules tell the
  // customer the amount (fast-track approval; the NCB decision).
  const showPayout = claim?.estimated_payable_inr != null;
  const showNcbStake = claim?.status === 'CUSTOMER_CONFIRMATION_PENDING' && claim?.ncb_at_stake_inr != null;

  return (
    <div className="track">
      <div className="card track__search">
        <h1 className="step-title">Track a claim</h1>
        <p className="step-sub">
          Enter your claim ID and policy number to see where your claim stands.
        </p>
        <form onSubmit={submitForm}>
          <div className="policy-form__row">
            <Field label="Claim ID" htmlFor="track-claim-id" required>
              <input
                id="track-claim-id"
                className="input"
                type="text"
                autoComplete="off"
                placeholder="e.g. CL-0117"
                value={claimId}
                onChange={(e) => setClaimId(e.target.value)}
              />
            </Field>
            <Field label="Policy number" htmlFor="track-policy-no" required>
              <input
                id="track-policy-no"
                className="input"
                type="text"
                autoComplete="off"
                placeholder="e.g. MP-1001"
                value={policyNo}
                onChange={(e) => setPolicyNo(e.target.value)}
              />
            </Field>
          </div>
          {searchError ? <Notice kind="error">{searchError}</Notice> : null}
          <button
            className="btn btn--primary"
            type="submit"
            disabled={searching || !claimId.trim() || !policyNo.trim()}
          >
            {searching ? (
              <>
                <span className="spinner spinner--on-dark" aria-hidden="true" /> Checking…
              </>
            ) : (
              'Track claim'
            )}
          </button>
        </form>
      </div>

      {claim && (
        <div className="track__result">
          <div className="card track__status" aria-live="polite">
            <div className="track__status-head">
              <div>
                <span className="track__claim-id">{claim.claim_id}</span>
                <span className="track__claim-meta">
                  {CLAIM_TYPE_LABELS[claim.claim_type]?.title || claim.claim_type} ·{' '}
                  {claim.policy.vehicle.make_model} ({claim.policy.vehicle.reg_no})
                </span>
              </div>
              <StatusPill status={claim.status} />
            </div>
            <p className="track__message">{claim.status_message}</p>
            <h2 className="track__subhead">
              {claim.next_steps.some((s) => /action is needed/i.test(s))
                ? 'What happens next'
                : 'What you can do now'}
            </h2>
            <ul className="track__steps">
              {claim.next_steps.map((step) => (
                <li key={step}>{step}</li>
              ))}
            </ul>
            <p className="track__updated">
              Status last updated {formatTimestamp(claim.status_updated_at)}
            </p>
          </div>

          {claim.status === 'CUSTOMER_CONFIRMATION_PENDING' && (
            <Notice kind="info" title="Your decision is needed">
              <p>
                Sometimes the no-claim bonus you'd lose by claiming is worth more
                than the payout itself. Based on your policy:
              </p>
              {claim.estimated_payable_inr != null && (
                <p>
                  Estimated payout: <strong>{formatINR(claim.estimated_payable_inr)}</strong>
                  {claim.ncb_at_stake_inr != null && (
                    <> · No-claim bonus at stake: <strong>{formatINR(claim.ncb_at_stake_inr)}</strong></>
                  )}
                </p>
              )}
              <p>
                There's nothing to click here: your claims team will contact you,
                and they record your decision with you directly.
              </p>
            </Notice>
          )}

          <div className="card track__docs">
            <h2 className="track__subhead">Documents</h2>
            <div className="chip-row track__doc-chips">
              {required.map((code) => (
                <span
                  key={code}
                  className={`chip ${submitted.includes(code) ? 'chip--ok' : 'chip--missing'}`}
                >
                  {DOCUMENT_LABELS[code]?.name || code}
                  {submitted.includes(code) ? ' ✓' : ''}
                </span>
              ))}
            </div>

            {missing.length === 0 ? (
              <Notice kind="info">
                Everything we need has been received. No action required.
              </Notice>
            ) : isTerminal ? (
              <Notice kind="info">
                This claim is closed, so documents can no longer be added here.
                Please contact our support team.
              </Notice>
            ) : (
              <>
                <p className="track__docs-missing-title">
                  Still needed from you:
                </p>
                <div className="doc-list doc-list--tight">
                  {missing.map((code) => {
                    const copy = DOCUMENT_LABELS[code] || { name: code, detail: '' };
                    const checked = selectedDocs.includes(code);
                    return (
                      <label key={code} className={`doc-row${checked ? ' is-checked' : ''}`}>
                        <input
                          type="checkbox"
                          checked={checked}
                          onChange={() => toggleDoc(code)}
                        />
                        <span className="doc-row__body">
                          <span className="doc-row__name">{copy.name}</span>
                          <span className="doc-row__detail">{copy.detail}</span>
                        </span>
                      </label>
                    );
                  })}
                </div>
                {docsFeedback ? (
                  <Notice kind={docsFeedback.startsWith('Received') || docsFeedback.startsWith('All documents') ? 'info' : 'error'}>
                    {docsFeedback}
                  </Notice>
                ) : null}
                <button
                  className="btn btn--primary"
                  onClick={submitDocs}
                  disabled={submittingDocs || selectedDocs.length === 0}
                >
                  {submittingDocs ? (
                    <>
                      <span className="spinner spinner--on-dark" aria-hidden="true" /> Sending…
                    </>
                  ) : (
                    `Confirm ${selectedDocs.length > 0 ? `${selectedDocs.length} ` : ''}document${selectedDocs.length === 1 ? '' : 's'} sent`
                  )}
                </button>
                <p className="track__docs-hint">
                  Tick what you can now share — you can submit the rest later; the
                  checklist updates immediately.
                </p>
              </>
            )}
          </div>

          {(showEstimate || showSettled || showPayout) && (
            <div className="card track__money">
              <h2 className="track__subhead">Amounts</h2>
              {showPayout && (
                <div className="review-row">
                  <span className="review-row__label">
                    {claim.status === 'CUSTOMER_CONFIRMATION_PENDING'
                      ? 'Estimated payout if you claim'
                      : 'Estimated payout'}
                  </span>
                  <span className="review-row__value review-row__value--strong">
                    {formatINR(claim.estimated_payable_inr)}
                    {showNcbStake && (
                      <span className="track__payout-context">
                        {' '}· NCB at stake {formatINR(claim.ncb_at_stake_inr)}
                      </span>
                    )}
                  </span>
                </div>
              )}
              {showSettled && (
                <div className="review-row">
                  <span className="review-row__label">Approved amount</span>
                  <span className="review-row__value review-row__value--strong">
                    {formatINR(claim.settled_amount_inr)}
                  </span>
                </div>
              )}
              {showEstimate && (
                <div className="review-row">
                  <span className="review-row__label">Repair estimate total</span>
                  <span className="review-row__value">{formatINR(claim.estimate_total_inr)}</span>
                </div>
              )}
              <p className="track__money-note">
                {showPayout
                  ? 'Calculated by our automated checks from your policy terms; our team confirms the final amount.'
                  : 'Final payout, if any, is confirmed by our team after review and depends on your policy terms.'}
              </p>
            </div>
          )}

          <div className="card track__timeline-card">
            <h2 className="track__subhead">Claim history</h2>
            {claim.timeline.length === 0 ? (
              <p className="track__empty">No updates yet — new events will appear here.</p>
            ) : (
              <ol className="timeline">
                {claim.timeline.map((event, i) => (
                  <li key={`${event.timestamp}-${i}`}>
                    <span className="timeline__time">{formatTimestamp(event.timestamp)}</span>
                    <span className="timeline__text">{event.text}</span>
                  </li>
                ))}
              </ol>
            )}
          </div>

          <div className="track__where">
            <div className="card track__where-card">
              <h2 className="track__subhead">Incident</h2>
              <div className="review-row">
                <span className="review-row__label">Date of incident</span>
                <span className="review-row__value">{claim.incident_date}</span>
              </div>
              <div className="review-row">
                <span className="review-row__label">Reported</span>
                <span className="review-row__value">{formatTimestamp(claim.reported_at)}</span>
              </div>
            </div>
            <div className="card track__where-card">
              <h2 className="track__subhead">Garage</h2>
              <div className="review-row">
                <span className="review-row__label">Garage</span>
                <span className="review-row__value">
                  {claim.garage.name || '—'}
                  {claim.garage.name ? `, ${claim.garage.city}` : ''}
                </span>
              </div>
              <div className="review-row">
                <span className="review-row__label">Type</span>
                <span className="review-row__value">
                  {claim.garage.network ? 'Network · cashless' : 'Non-network · reimbursement'}
                </span>
              </div>
            </div>
          </div>
        </div>
      )}

      {!claim && !searching && !searchError && (
        <Notice kind="info">
          Your claim ID was shown when you filed the claim (it looks like CL-0117).
          It's also in the confirmation from our team.
        </Notice>
      )}

      <div className="wizard__nav track__nav">
        <button className="btn btn--secondary" onClick={onBack}>
          ← Back to home
        </button>
      </div>
    </div>
  );
}
