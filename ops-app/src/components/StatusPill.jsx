import { STATUS_TONES } from '../labels.js';

// Ops pills show the exact status code — the team works with these names.
export default function StatusPill({ status, long }) {
  return (
    <span className={`pill pill--${STATUS_TONES[status] || 'neutral'}`} title={status}>
      {long ? status.replace(/_/g, ' ') : status.replace(/_/g, ' ')}
    </span>
  );
}
