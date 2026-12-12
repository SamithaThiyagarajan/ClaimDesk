export default function Landing({ onFile, onTrack }) {
  return (
    <div className="landing">
      <section className="hero">
        <h1>Happened already? Let's get your claim sorted.</h1>
        <p className="hero__sub">
          A few guided steps, your policy details fetched automatically, and no
          guesswork about documents. It takes about three minutes.
        </p>
      </section>

      <section className="landing__actions">
        <button className="action-card action-card--primary" onClick={onFile}>
          <span className="action-card__icon" aria-hidden="true">📝</span>
          <span className="action-card__body">
            <span className="action-card__title">File a claim</span>
            <span className="action-card__desc">
              Start your claim now — you don't need every document to hand.
            </span>
          </span>
          <span className="action-card__arrow" aria-hidden="true">→</span>
        </button>

        <button className="action-card" onClick={onTrack}>
          <span className="action-card__icon" aria-hidden="true">🔍</span>
          <span className="action-card__body">
            <span className="action-card__title">Track a claim</span>
            <span className="action-card__desc">
              Check where your claim stands and what happens next.
            </span>
          </span>
          <span className="action-card__arrow" aria-hidden="true">→</span>
        </button>
      </section>

      <section className="landing__reassure">
        <div className="reassure-item">
          <span className="reassure-item__title">Verified automatically</span>
          <span className="reassure-item__desc">
            Your policy and vehicle details are pulled from our records.
          </span>
        </div>
        <div className="reassure-item">
          <span className="reassure-item__title">File without every document</span>
          <span className="reassure-item__desc">
            Submit now — we'll list exactly what's still needed.
          </span>
        </div>
        <div className="reassure-item">
          <span className="reassure-item__title">Clear next steps</span>
          <span className="reassure-item__desc">
            You'll see your claim ID and what happens next right away.
          </span>
        </div>
      </section>
    </div>
  );
}
