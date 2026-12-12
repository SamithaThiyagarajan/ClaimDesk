// Inline banner for API errors, validation messages and neutral notes.
export default function Notice({ kind = 'info', title, children }) {
  return (
    <div className={`notice notice--${kind}`} role={kind === 'error' ? 'alert' : 'status'}>
      {title ? <strong className="notice__title">{title}</strong> : null}
      {children}
    </div>
  );
}
