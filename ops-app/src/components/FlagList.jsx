import { FLAG_LABELS } from '../labels.js';

export default function FlagList({ flags, emptyText }) {
  if (!flags || flags.length === 0) {
    return emptyText ? <span className="muted">{emptyText}</span> : null;
  }
  return (
    <div className="flag-list">
      {flags.map((flag) => (
        <span key={flag} className="chip chip--flag" title={flag}>
          {FLAG_LABELS[flag] || flag}
        </span>
      ))}
    </div>
  );
}
