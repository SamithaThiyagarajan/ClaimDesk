import { STATUS_PILLS } from '../labels.js';

export default function StatusPill({ status }) {
  const info = STATUS_PILLS[status];
  return (
    <span className={`pill ${info ? `pill--${info.tone}` : 'pill--neutral'}`}>
      {info ? info.label : status.replace(/_/g, ' ').toLowerCase()}
    </span>
  );
}
