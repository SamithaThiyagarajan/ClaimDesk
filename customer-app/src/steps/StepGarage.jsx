import { PART_TYPE_LABELS, formatINR } from '../labels.js';
import { blankEstimateLine, estimateTotal, lineHasContent } from '../payload.js';
import Field from '../components/Field.jsx';

function GarageOption({ garage, selected, onSelect }) {
  return (
    <button
      type="button"
      className={`option-card option-card--row${selected ? ' is-selected' : ''}`}
      onClick={onSelect}
      aria-pressed={selected}
    >
      <span className="option-card__body">
        <span className="option-card__title">{garage.name}</span>
        <span className="option-card__desc">{garage.city}</span>
      </span>
      <span className={`tag ${garage.network ? 'tag--network' : 'tag--offnetwork'}`}>
        {garage.network ? 'Network · cashless' : 'Non-network · reimbursement'}
      </span>
    </button>
  );
}

function EstimateLine({ line, index, meta, onChange, onRemove, canRemove }) {
  return (
    <div className="est-line">
      <input
        className="input est-line__item"
        type="text"
        placeholder="Part or service, e.g. Rear bumper"
        aria-label={`Part or service name (line ${index + 1})`}
        value={line.item}
        onChange={(e) => onChange(index, { item: e.target.value })}
      />
      <select
        className="input est-line__type"
        aria-label={`Part type (line ${index + 1})`}
        value={line.partType}
        onChange={(e) => onChange(index, { partType: e.target.value })}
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
        placeholder="Amount ₹"
        aria-label={`Amount in rupees (line ${index + 1})`}
        value={line.amount}
        onChange={(e) => onChange(index, { amount: e.target.value })}
      />
      {canRemove ? (
        <button
          type="button"
          className="est-line__remove"
          aria-label={`Remove line ${index + 1}`}
          onClick={onRemove}
        >
          ✕
        </button>
      ) : (
        <span className="est-line__remove est-line__remove--placeholder" aria-hidden="true" />
      )}
    </div>
  );
}

export default function StepGarage({ state, setState, meta, garages }) {
  // Contract limitation: POST /api/claims requires garage_id for EVERY claim
  // type — theft included (API.md body schema; practice claim PC-5 supplies
  // G-10 for a theft). The claim file also stores garage_id as NOT NULL.
  // So theft customers still pick a service location; we never fabricate a
  // garage_id or send one behind their back. The estimate, by contrast, is
  // genuinely optional (empty list allowed), so theft skips it entirely.
  const isTheft = state.claimType === 'theft';
  const policyCity = state.policy?.city;

  // The policyholder's own city first, then network garages, then by name —
  // purely presentational ordering.
  const sorted = [...garages].sort((a, b) => {
    const cityA = a.city === policyCity ? 0 : 1;
    const cityB = b.city === policyCity ? 0 : 1;
    if (cityA !== cityB) return cityA - cityB;
    if (a.network !== b.network) return a.network ? -1 : 1;
    return a.name.localeCompare(b.name);
  });

  function set(field, value) {
    setState((s) => ({ ...s, [field]: value }));
  }

  function updateLine(index, patch) {
    setState((s) => ({
      ...s,
      estimate: s.estimate.map((line, i) => (i === index ? { ...line, ...patch } : line)),
    }));
  }

  function removeLine(index) {
    setState((s) => ({ ...s, estimate: s.estimate.filter((_, i) => i !== index) }));
  }

  const total = estimateTotal(state);
  const filledLines = state.skipEstimate ? 0 : state.estimate.filter(lineHasContent).length;

  return (
    <div>
      <h1 className="step-title">{isTheft ? 'Choose a service location' : 'Where will the car be repaired?'}</h1>

      {isTheft ? (
        <p className="step-sub">
          Every claim file records a garage location. For a theft claim you won't be
          booking any repairs — your claims team will confirm what happens to the
          vehicle and what happens next.
        </p>
      ) : (
        <>
          <p className="step-sub">
            Pick the garage you'd like to use. Not sure yet? Choose the one closest
            to you — it can be changed with your claims team later.
          </p>
          <div className="payment-note">
            <div>
              <strong>Network garage — cashless</strong>
              <p>
                For approved repairs, we settle the bill directly with the garage.
                You may still need to pay your policy's deductions (such as the
                compulsory deductible) and anything not covered.
              </p>
            </div>
            <div>
              <strong>Other garage — reimbursement</strong>
              <p>
                You pay the garage for the repairs, then claim the amount back from
                us. We reimburse eligible repair costs as per your policy terms.
              </p>
            </div>
          </div>
        </>
      )}

      <div className="type-grid type-grid--stack garage-list">
        {sorted.map((garage) => (
          <GarageOption
            key={garage.garage_id}
            garage={garage}
            selected={state.garageId === garage.garage_id}
            onSelect={() => set('garageId', garage.garage_id)}
          />
        ))}
      </div>

      {!isTheft && (
        <div className="section">
          <h2 className="section__title">Repair estimate <span className="section__optional">optional now</span></h2>
          <p className="section__sub">
            If the garage gave you a written estimate, add its parts here. You can
            also file without it — the garage can share it later and our team will
            add it to your claim.
          </p>

          <label className="check-row">
            <input
              type="checkbox"
              checked={state.skipEstimate}
              onChange={(e) => set('skipEstimate', e.target.checked)}
            />
            I don't have a repair estimate yet
          </label>

          {!state.skipEstimate && (
            <>
              {state.estimate.map((line, i) => (
                <EstimateLine
                  key={i}
                  line={line}
                  index={i}
                  meta={meta}
                  onChange={updateLine}
                  onRemove={() => removeLine(i)}
                  canRemove={state.estimate.length > 1 || lineHasContent(line)}
                />
              ))}
              <button
                type="button"
                className="btn btn--secondary btn--small"
                onClick={() => setState((s) => ({ ...s, estimate: [...s.estimate, blankEstimateLine()] }))}
              >
                + Add another part
              </button>
              {filledLines > 0 && (
                <p className="est-total">
                  Estimated total: <strong>{formatINR(total)}</strong>
                </p>
              )}
            </>
          )}
        </div>
      )}
    </div>
  );
}
