import { CLAIM_TYPE_LABELS, CAUSE_OPTIONS, DOCUMENT_LABELS, PART_TYPE_LABELS, formatINR } from '../labels.js';
import { buildClaimPayload, estimateTotal } from '../payload.js';
import Notice from '../components/Notice.jsx';

function ReviewSection({ title, onEdit, children }) {
  return (
    <div className="review-section">
      <div className="review-section__head">
        <h2>{title}</h2>
        <button type="button" className="link-btn" onClick={onEdit}>
          Edit
        </button>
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

function yesNo(value) {
  return value ? 'Yes' : 'No';
}

export default function StepReview({ state, meta, garages, goTo, onSubmit, submitting, submitError }) {
  const payload = buildClaimPayload(state);
  const policy = state.policy;
  const garage = garages?.find((g) => g.garage_id === state.garageId);
  // Missing = required for this claim type (from /api/meta) minus what the
  // customer ticked. Shown explicitly so there are no surprises after filing.
  const missingDocs = (meta.required_documents[state.claimType] || []).filter(
    (code) => !state.documents.includes(code)
  );

  return (
    <div>
      <h1 className="step-title">Review and submit</h1>
      <p className="step-sub">
        Check the details below. You can go back to change anything — nothing is
        lost.
      </p>

      <ReviewSection title="Claim type" onEdit={() => goTo(0)}>
        <Row label="Type" value={CLAIM_TYPE_LABELS[state.claimType]?.title || state.claimType} />
      </ReviewSection>

      <ReviewSection title="Policy & vehicle" onEdit={() => goTo(1)}>
        <Row label="Policy number" value={payload.policy_no} />
        <Row label="Vehicle" value={policy ? `${policy.vehicle.make_model} (${policy.vehicle.reg_no})` : '—'} />
        <Row label="Insured" value={policy ? `${policy.holder_first_name} · ${policy.city}` : '—'} />
      </ReviewSection>

      <ReviewSection title="Incident" onEdit={() => goTo(2)}>
        <Row label="Date" value={payload.incident_date} />
        <Row label="Description" value={payload.description} />
        <Row label="Cause" value={CAUSE_OPTIONS[state.claimType]?.find((o) => o.value === state.cause)?.label || state.cause} />
        <Row label="Driver had valid licence" value={yesNo(payload.declarations.driver_had_valid_licence)} />
        <Row label="Alcohol involved" value={yesNo(payload.declarations.alcohol_involved)} />
        <Row label="Commercial use" value={yesNo(payload.declarations.commercial_use)} />
      </ReviewSection>

      <ReviewSection title="Garage & estimate" onEdit={() => goTo(3)}>
        <Row
          label="Garage"
          value={garage ? `${garage.name}, ${garage.city} (${garage.network ? 'Network · cashless' : 'Non-network · reimbursement'})` : state.garageId}
        />
        {state.claimType === 'theft' ? (
          <Row label="Repair estimate" value="Not applicable for theft claims" />
        ) : payload.estimate.length === 0 ? (
          <Row label="Repair estimate" value="Not added — can be shared later" />
        ) : (
          <>
            {payload.estimate.map((line, i) => (
              <Row
                key={i}
                label={line.item}
                value={`${PART_TYPE_LABELS[line.part_type] || line.part_type} · ${formatINR(line.amount_inr)}`}
              />
            ))}
            <Row label="Estimated total" value={formatINR(estimateTotal(state))} />
          </>
        )}
      </ReviewSection>

      <ReviewSection title="Documents" onEdit={() => goTo(4)}>
        {state.documents.length === 0 ? (
          <Row label="Sharing now" value="None yet" />
        ) : (
          <>
            <Row label="Sharing now" value={`${state.documents.length} document${state.documents.length === 1 ? '' : 's'}`} />
            <div className="chip-row">
              {state.documents.map((code) => (
                <span key={code} className="chip chip--ok">
                  {DOCUMENT_LABELS[code]?.name || code}
                </span>
              ))}
            </div>
          </>
        )}

        {missingDocs.length > 0 ? (
          <div className="review-missing">
            <div className="chip-row">
              {missingDocs.map((code) => (
                <span key={code} className="chip chip--missing">
                  {DOCUMENT_LABELS[code]?.name || code}
                </span>
              ))}
            </div>
            <p className="review-missing__note">
              You can still submit your claim without{' '}
              {missingDocs.length === 1 ? 'this document' : 'these documents'} —
              just arrange {missingDocs.length === 1 ? 'it' : 'them'} afterwards and
              our team will follow up to collect {missingDocs.length === 1 ? 'it' : 'them'}.
            </p>
          </div>
        ) : (
          <p className="review-missing__note review-missing__note--ok">
            All required documents are included — nothing else is needed right now.
          </p>
        )}
      </ReviewSection>

      {submitError ? (
        <Notice kind="error" title="Your claim was not submitted.">
          <p>{submitError}</p>
          <p>You can try again — nothing was lost.</p>
        </Notice>
      ) : null}

      <div className="wizard__nav wizard__nav--submit">
        <button className="btn btn--secondary" onClick={() => goTo(4)} disabled={submitting}>
          ← Back
        </button>
        <button className="btn btn--primary btn--large" onClick={onSubmit} disabled={submitting}>
          {submitting ? (
            <>
              <span className="spinner spinner--on-dark" aria-hidden="true" /> Submitting…
            </>
          ) : (
            'Submit claim'
          )}
        </button>
      </div>
      <p className="submit-note">
        Submitting files your claim with our team. You'll get your claim ID
        immediately.
      </p>
    </div>
  );
}
