import { CAUSE_OPTIONS } from '../labels.js';
import { istToday } from '../payload.js';
import Field from '../components/Field.jsx';

const QUESTIONS = [
  {
    key: 'licence',
    text: 'Did the driver have a valid driving licence at the time of the incident?',
  },
  {
    key: 'alcohol',
    text: 'Was alcohol involved in the incident?',
  },
  {
    key: 'commercial',
    text: 'Was the vehicle being used for commercial purposes?',
  },
];

// Yes/No radios start unanswered — answers are never preselected.
function DeclarationQuestion({ questionKey, text, value, onChange }) {
  return (
    <fieldset className="decl">
      <legend className="decl__text">{text}</legend>
      <div className="decl__options">
        {[['true', 'Yes'], ['false', 'No']].map(([val, label]) => (
          <label key={val} className={`decl__option${value === (val === 'true') ? ' is-selected' : ''}`}>
            <input
              type="radio"
              name={`decl-${questionKey}`}
              value={val}
              checked={value === (val === 'true')}
              onChange={() => onChange(val === 'true')}
            />
            {label}
          </label>
        ))}
      </div>
    </fieldset>
  );
}

export default function StepIncident({ state, setState }) {
  const today = istToday();
  const causeOptions = CAUSE_OPTIONS[state.claimType] || [];

  function set(field, value) {
    setState((s) => ({ ...s, [field]: value }));
  }

  return (
    <div>
      <h1 className="step-title">Tell us about the incident</h1>
      <p className="step-sub">
        The essentials are enough — our team will ask if anything more is needed.
      </p>

      <Field label="Date of incident" htmlFor="incident-date" required>
        <input
          id="incident-date"
          className="input input--date"
          type="date"
          max={today}
          value={state.incidentDate}
          onChange={(e) => set('incidentDate', e.target.value)}
        />
      </Field>

      <Field
        label="What happened?"
        htmlFor="incident-desc"
        hint="One or two sentences are fine — for example: “Reversed into a pole in a parking lot; the rear bumper cracked.”"
        required
      >
        <textarea
          id="incident-desc"
          className="input input--area"
          rows={4}
          value={state.description}
          onChange={(e) => set('description', e.target.value)}
        />
      </Field>

      <div className="section">
        <h2 className="section__title">Required questions</h2>
        <p className="section__sub">
          We have to ask these on every claim. Please answer them as they were at
          the time of the incident.
        </p>
        {QUESTIONS.map((q) => (
          <DeclarationQuestion
            key={q.key}
            questionKey={q.key}
            text={q.text}
            value={state[q.key]}
            onChange={(v) => set(q.key, v)}
          />
        ))}
      </div>

      <div className="section">
        <h2 className="section__title">What caused it?</h2>
        <div className="type-grid type-grid--stack">
          {causeOptions.map((opt) => {
            const selected = state.cause === opt.value;
            return (
              <button
                key={opt.value}
                type="button"
                className={`option-card${selected ? ' is-selected' : ''}`}
                onClick={() => set('cause', opt.value)}
                aria-pressed={selected}
              >
                <span className="option-card__title">{opt.label}</span>
                {opt.hint ? <span className="option-card__desc">{opt.hint}</span> : null}
              </button>
            );
          })}
        </div>
      </div>
    </div>
  );
}
