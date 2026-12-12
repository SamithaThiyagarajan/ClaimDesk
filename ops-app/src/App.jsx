import { useEffect, useState } from 'react';
import { api } from './api.js';
import Notice from './components/Notice.jsx';
import Queue from './Queue.jsx';
import ClaimDetail from './ClaimDetail.jsx';

export default function App() {
  const [meta, setMeta] = useState(null);
  const [metaError, setMetaError] = useState(null);
  const [openClaim, setOpenClaim] = useState(null);

  async function loadMeta() {
    setMetaError(null);
    try {
      setMeta(await api.meta());
    } catch (err) {
      setMetaError(err.message);
    }
  }

  useEffect(() => {
    loadMeta();
  }, []);

  return (
    <div className="app">
      <header className="topbar">
        <div className="topbar__inner">
          <button className="brand" onClick={() => setOpenClaim(null)} aria-label="ClaimDesk Ops home">
            <span className="brand__mark brand__mark--ops" aria-hidden="true">▤</span>
            <span className="brand__name">ClaimDesk</span>
            <span className="brand__suffix">Ops</span>
          </button>
          <span className="topbar__tag">Claims desk</span>
        </div>
      </header>

      <main className="main main--ops">
        {metaError ? (
          <Notice kind="error" title="The backend metadata could not be loaded.">
            <p>{metaError}</p>
            <button className="btn btn--secondary" onClick={loadMeta}>
              Try again
            </button>
          </Notice>
        ) : !meta ? (
          <div className="card queue__loading" role="status">
            <span className="spinner" aria-hidden="true" /> Connecting to the ClaimDesk server…
          </div>
        ) : (
          <>
            {/* The queue stays mounted while a claim is open so filters and
                page survive going back — no re-fetch, no lost state. */}
            <Queue meta={meta} onOpen={setOpenClaim} hidden={Boolean(openClaim)} />
            {openClaim && (
              <ClaimDetail claimId={openClaim} meta={meta} onBack={() => setOpenClaim(null)} />
            )}
          </>
        )}
      </main>

      <footer className="footer">
        ClaimDesk Ops — buildathon demo. All policies, garages and claims are synthetic.
      </footer>
    </div>
  );
}
