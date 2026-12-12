export default function TrackPlaceholder({ onBack }) {
  return (
    <div className="placeholder">
      <div className="card placeholder__card">
        <span className="placeholder__icon" aria-hidden="true">🔍</span>
        <h1>Claim tracking is coming soon</h1>
        <p>
          We're building a page where you can follow your claim step by step —
          its status, your document checklist and what happens next.
        </p>
        <p>
          In the meantime, keep your claim ID handy and our team will keep you
          updated by phone and email.
        </p>
        <button className="btn btn--secondary" onClick={onBack}>
          Back to home
        </button>
      </div>
    </div>
  );
}
