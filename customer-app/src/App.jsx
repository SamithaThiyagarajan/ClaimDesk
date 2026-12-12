import { useState } from 'react';
import Landing from './components/Landing.jsx';
import ClaimWizard from './ClaimWizard.jsx';
import TrackPlaceholder from './components/TrackPlaceholder.jsx';

export default function App() {
  // Three top-level views. Tracking is intentionally a placeholder for now.
  const [view, setView] = useState('home');

  return (
    <div className="app">
      <header className="topbar">
        <div className="topbar__inner">
          <button className="brand" onClick={() => setView('home')} aria-label="ClaimDesk home">
            <span className="brand__mark" aria-hidden="true">✓</span>
            <span className="brand__name">ClaimDesk</span>
          </button>
          <span className="topbar__tag">Car insurance claims</span>
        </div>
      </header>

      <main className="main">
        {view === 'home' && (
          <Landing onFile={() => setView('file')} onTrack={() => setView('track')} />
        )}
        {view === 'file' && <ClaimWizard onLeave={() => setView('home')} />}
        {view === 'track' && <TrackPlaceholder onBack={() => setView('home')} />}
      </main>

      <footer className="footer">
        ClaimDesk — buildathon demo. All policies, garages and claims are synthetic.
      </footer>
    </div>
  );
}
