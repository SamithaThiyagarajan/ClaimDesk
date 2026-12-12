import { CLAIM_TYPE_LABELS } from '../labels.js';
import Notice from '../components/Notice.jsx';

export default function StepClaimType({ state, setState, meta }) {
  function choose(type) {
    // Changing the claim type resets the answers that depend on it (cause
    // options and the document checklist differ per type). Estimate lines are
    // generic and stay.
    setState((s) => ({
      ...s,
      claimType: type,
      cause: '',
      documents: [],
    }));
  }

  return (
    <div>
      <h1 className="step-title">What happened to your vehicle?</h1>
      <p className="step-sub">Pick the option closest to your situation — you can't get this wrong.</p>

      <div className="type-grid">
        {meta.claim_types.map((type) => {
          const copy = CLAIM_TYPE_LABELS[type] || { title: type, blurb: '' };
          const selected = state.claimType === type;
          return (
            <button
              key={type}
              type="button"
              className={`option-card${selected ? ' is-selected' : ''}`}
              onClick={() => choose(type)}
              aria-pressed={selected}
            >
              <span className="option-card__title">{copy.title}</span>
              <span className="option-card__desc">{copy.blurb}</span>
            </button>
          );
        })}
      </div>

      {!state.claimType ? (
        <Notice kind="info">Choose one to continue — everything else can be edited later.</Notice>
      ) : (
        <Notice kind="info">
          Selected: <strong>{CLAIM_TYPE_LABELS[state.claimType]?.title || state.claimType}</strong>. You
          can change this by going back.
        </Notice>
      )}
    </div>
  );
}
