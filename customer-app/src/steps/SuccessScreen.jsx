import { useState } from 'react';
import StatusPill from '../components/StatusPill.jsx';
import Notice from '../components/Notice.jsx';
import { DOCUMENT_LABELS, formatINR } from '../labels.js';

// Next-step copy per status a newly filed claim can land in after the Level 2
// triage engine runs. REJECT_RECOMMENDED is worded neutrally on purpose: the
// backend never tells the customer about a rejection before a human confirms
// it (rules B4). Anything unexpected still renders, with the raw status.
const NEXT_STEPS = {
  DOCS_PENDING: [
    'Arrange the missing documents listed above.',
    'Our team will contact you to collect them.',
    'Keep your claim ID handy and quote it in any communication.',
  ],
  MANUAL_REVIEW: [
    'Our claims team is reviewing your claim now.',
    'We will contact you if anything more is needed.',
    'Keep your claim ID handy and quote it in any communication.',
  ],
  SENIOR_REVIEW: [
    'Your claim needs a senior specialist\u2019s sign-off.',
    'No action is needed from you right now.',
    'Keep your claim ID handy and quote it in any communication.',
  ],
  FAST_TRACK_APPROVED: [
    'Automated checks approved your claim on fast track.',
    'Our team will process the payment and contact you.',
    'Keep your claim ID handy and quote it in any communication.',
  ],
  REJECT_RECOMMENDED: [
    'Our team is completing final verification of your claim.',
    'We will contact you with the outcome \u2014 no action is needed now.',
  ],
  CUSTOMER_CONFIRMATION_PENDING: [
    'Our team will call you to discuss whether claiming is the best choice for you.',
    'Your decision decides whether the claim proceeds.',
  ],
};

// The payout figure appears only where the rules tell the customer the amount
// (fast-track approval; the NCB decision). DOCS_PENDING amounts stay
// provisional and private.
const PAYOUT_LABEL = {
  FAST_TRACK_APPROVED: 'Estimated payout (fast track)',
  CUSTOMER_CONFIRMATION_PENDING: 'Estimated payout if you claim',
};

export default function SuccessScreen({ result, onHome, onAnother, onTrack }) {
  const [copied, setCopied] = useState(false);
  const steps =
    NEXT_STEPS[result.status] || [
      'Our team will review your claim and contact you.',
      'Keep your claim ID handy and quote it in any communication.',
    ];
  const missing = result.missing_documents || [];
  const payoutLabel = PAYOUT_LABEL[result.status];
  const showPayout = Boolean(payoutLabel && result.estimated_payable_inr != null);
  const showNcbStake = result.status === 'CUSTOMER_CONFIRMATION_PENDING' && result.ncb_at_stake_inr != null;

  async function copyId() {
    try {
      await navigator.clipboard.writeText(result.claim_id);
      setCopied(true);
      setTimeout(() => setCopied(false), 2000);
    } catch {
      // Clipboard unavailable (e.g. insecure context) — the ID is selectable.
    }
  }

  return (
    <div className="success">
      <div className="card success__card">
        <span className="success__badge" aria-hidden="true">✓</span>
        <h1 className="success__title">Your claim has been filed</h1>
        <p className="success__sub">Save this claim ID — it's how you and our team find your claim.</p>

        <div className="success__id-box">
          <span className="success__id">{result.claim_id}</span>
          <button className="btn btn--secondary btn--small" onClick={copyId}>
            {copied ? 'Copied ✓' : 'Copy'}
          </button>
        </div>

        <div className="success__status">
          <span className="success__status-label">Current status:</span>
          <StatusPill status={result.status} />
        </div>

        <div className="success__block">
          <h2>Missing documents</h2>
          {missing.length === 0 ? (
            <p className="success__none">None — all required documents were received. 🎉</p>
          ) : (
            <div className="chip-row">
              {missing.map((code) => (
                <span key={code} className="chip chip--missing">
                  {DOCUMENT_LABELS[code]?.name || code}
                </span>
              ))}
            </div>
          )}
        </div>

        {showPayout && (
          <div className="success__block">
            <h2>Amount</h2>
            <p className="success__payout">
              {payoutLabel}: <strong>{formatINR(result.estimated_payable_inr)}</strong>
              {showNcbStake && (
                <> · No-claim bonus at stake: <strong>{formatINR(result.ncb_at_stake_inr)}</strong></>
              )}
            </p>
            <p className="success__payout-note">
              Calculated by our automated checks from your policy terms; our team
              confirms the final amount.
            </p>
          </div>
        )}

        <div className="success__block">
          <h2>What happens next</h2>
          <ul className="success__steps">
            {steps.map((step) => (
              <li key={step}>{step}</li>
            ))}
          </ul>
        </div>

        <Notice kind="info">
          You don't need to do anything else right now. Our team will reach out if
          anything is missing.
        </Notice>

        <div className="wizard__nav">
          <button className="btn btn--primary" onClick={() => onTrack(result.claim_id)}>
            Track this claim
          </button>
          <button className="btn btn--secondary" onClick={onHome}>
            Back to home
          </button>
        </div>
        <div className="wizard__nav">
          <button className="btn btn--secondary" onClick={onAnother}>
            File another claim
          </button>
        </div>
      </div>
    </div>
  );
}
