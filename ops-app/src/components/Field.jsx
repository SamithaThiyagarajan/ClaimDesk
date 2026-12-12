// Labelled form field: label, optional hint and optional error message.
export default function Field({ label, hint, error, htmlFor, children, required }) {
  return (
    <div className={`field${error ? ' field--error' : ''}`}>
      {label ? (
        <label className="field__label" htmlFor={htmlFor}>
          {label}
          {required ? <span className="field__req" aria-hidden="true"> *</span> : null}
        </label>
      ) : null}
      {hint ? <p className="field__hint">{hint}</p> : null}
      {children}
      {error ? <p className="field__error">{error}</p> : null}
    </div>
  );
}
