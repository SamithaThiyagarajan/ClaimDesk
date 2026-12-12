import { DOCUMENT_LABELS } from '../labels.js';
import Notice from '../components/Notice.jsx';

export default function StepDocuments({ state, setState, meta }) {
  const required = meta.required_documents[state.claimType] || [];
  const ticked = state.documents.length;

  function toggle(code) {
    setState((s) => ({
      ...s,
      documents: s.documents.includes(code)
        ? s.documents.filter((d) => d !== code)
        : [...s.documents, code],
    }));
  }

  return (
    <div>
      <h1 className="step-title">Which documents do you have?</h1>
      <p className="step-sub">
        Tick what you can share now. You can still file your claim if some are
        missing — we'll list exactly what's needed and follow up.
      </p>

      <div className="doc-list">
        {required.map((code) => {
          const copy = DOCUMENT_LABELS[code] || { name: code, detail: '' };
          const checked = state.documents.includes(code);
          return (
            <label key={code} className={`doc-row${checked ? ' is-checked' : ''}`}>
              <input
                type="checkbox"
                checked={checked}
                onChange={() => toggle(code)}
              />
              <span className="doc-row__body">
                <span className="doc-row__name">{copy.name}</span>
                <span className="doc-row__detail">{copy.detail}</span>
              </span>
            </label>
          );
        })}
      </div>

      <Notice kind="info">
        {ticked === 0
          ? 'Nothing ticked yet — that is fine. You can still submit the claim.'
          : `${ticked} of ${required.length} ticked. Missing ones can follow after filing.`}
      </Notice>
    </div>
  );
}
