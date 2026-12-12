export default function ProgressBar({ steps, current }) {
  const pct = Math.round((current / (steps.length - 1)) * 100);
  return (
    <div
      className="progress"
      role="group"
      aria-label={`Step ${current + 1} of ${steps.length}: ${steps[current]}`}
    >
      <div className="progress__meta">
        <span className="progress__count">
          Step {current + 1} of {steps.length}
        </span>
        <span className="progress__name">{steps[current]}</span>
      </div>
      <div className="progress__bar" aria-hidden="true">
        <div className="progress__fill" style={{ width: `${pct}%` }} />
      </div>
      <ol className="progress__steps" aria-hidden="true">
        {steps.map((label, i) => (
          <li
            key={label}
            className={i < current ? 'is-done' : i === current ? 'is-current' : ''}
          >
            {label}
          </li>
        ))}
      </ol>
    </div>
  );
}
