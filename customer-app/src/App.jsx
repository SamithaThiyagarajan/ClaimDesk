import { useState } from 'react';
import Landing from './components/Landing.jsx';
import ClaimWizard from './ClaimWizard.jsx';
import TrackClaim from './components/TrackClaim.jsx';

export default function App() {
  // Three top-level views. trackPrefill carries claim ID + policy number from
  // the filing success screen so tracking opens already filled in.
  const [view, setView] = useState('home');
  const [trackPrefill, setTrackPrefill] = useState(null);

  return (
    <div className="app">
      <header className="topbar">
        <div className="topbar__inner">
          <button
            className="brand"
            onClick={() => setView('home')}
            aria-label="ClaimDesk home"
          >
            <span className="brand__mark" aria-hidden="true">✓</span>
            <span className="brand__name">ClaimDesk</span>
          </button>
          <span className="topbar__tag">Car insurance claims</span>
        </div>
      </header>

      <main className="main">
        {view === 'home' && (
          <Landing
            onFile={() => setView('file')}
            onTrack={() => {
              setTrackPrefill(null);
              setView('track');
            }}
          />
        )}
        {view === 'file' && (
          <ClaimWizard
            onLeave={() => setView('home')}
            onTrackClaim={(claimId, policyNo) => {
              setTrackPrefill({ claimId, policyNo });
              setView('track');
            }}
          />
        )}
        {view === 'track' && (
          <TrackClaim
            initialClaimId={trackPrefill?.claimId || ''}
            initialPolicyNo={trackPrefill?.policyNo || ''}
            autoSearch={Boolean(trackPrefill)}
            onBack={() => setView('home')}
          />
        )}
      </main>

      <footer className="footer">
        ClaimDesk — buildathon demo. All policies, garages and claims are synthetic.
      </footer>
    </div>
  );
}
