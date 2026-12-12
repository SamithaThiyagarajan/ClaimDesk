import { useCallback, useEffect, useState } from 'react';
import { api } from './api.js';
import { CLAIM_TYPE_LABELS, formatHours, formatINR, formatTimestamp } from './labels.js';
import Notice from './components/Notice.jsx';
import StatusPill from './components/StatusPill.jsx';
import FlagList from './components/FlagList.jsx';

const PAGE_SIZE = 25;
const SORTS = [
  { value: 'attention', label: 'Attention (priority)' },
  { value: 'newest', label: 'Newest first' },
  { value: 'oldest', label: 'Oldest first' },
];
// Review statuses get the emphatic time-in-status treatment: per the ops
// playbook their age is the SLA-relevant metric. The threshold itself stays
// in the backend — the queue order already puts overdue reviews first.
const REVIEW_STATUSES = new Set(['MANUAL_REVIEW', 'SENIOR_REVIEW']);

export default function Queue({ meta, onOpen, hidden }) {
  const [q, setQ] = useState('');
  const [status, setStatus] = useState('');
  const [claimType, setClaimType] = useState('');
  const [flags, setFlags] = useState('');
  const [sort, setSort] = useState('attention');
  const [offset, setOffset] = useState(0);
  const [items, setItems] = useState(null);
  const [total, setTotal] = useState(0);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState(null);
  const [refreshedAt, setRefreshedAt] = useState(null);

  const load = useCallback(
    async (opts = {}) => {
      setLoading(true);
      setError(null);
      try {
        const data = await api.queue({
          q,
          status,
          claimType,
          flags,
          sort,
          limit: PAGE_SIZE,
          offset: opts.offset ?? offset,
        });
        setItems(data.items);
        setTotal(data.total);
        setRefreshedAt(new Date());
      } catch (err) {
        setError(err.message);
      } finally {
        setLoading(false);
      }
    },
    [q, status, claimType, flags, sort, offset]
  );

  useEffect(() => {
    load();
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [status, claimType, sort, offset]);

  function submitSearch(e) {
    e.preventDefault();
    setOffset(0);
    load({ offset: 0 });
  }

  function changeFilter(setter) {
    return (value) => {
      setter(value);
      setOffset(0);
    };
  }

  // Distinct flags on the current page -> one-click filter chips. Derived
  // from backend data so no flag vocabulary is hard-coded here.
  const knownFlags = [...new Set((items || []).flatMap((c) => c.flags))].sort();

  const pageStart = total === 0 ? 0 : offset + 1;
  const pageEnd = Math.min(offset + PAGE_SIZE, total);

  return (
    <section className={`queue${hidden ? ' is-hidden' : ''}`} aria-hidden={hidden}>
      <div className="queue__head">
        <div>
          <h1 className="page-title">Claims queue</h1>
          <p className="queue__caption">
            Ordered by the backend's priority: overdue reviews first, then other
            reviews, settlements, customer-dependent, terminal — longest waiting
            first within each group.
          </p>
        </div>
        <div className="queue__head-actions">
          {refreshedAt && !loading ? (
            <span className="queue__refreshed">Updated {refreshedAt.toLocaleTimeString()}</span>
          ) : null}
          <button className="btn btn--secondary btn--small" onClick={() => load()} disabled={loading}>
            {loading ? (
              <>
                <span className="spinner" aria-hidden="true" /> Refreshing…
              </>
            ) : (
              '⟳ Refresh'
            )}
          </button>
        </div>
      </div>

      <form className="queue__filters card" onSubmit={submitSearch}>
        <input
          className="input queue__search"
          type="search"
          placeholder="Search claim ID or policy number…"
          aria-label="Search claim ID or policy number"
          value={q}
          onChange={(e) => setQ(e.target.value)}
        />
        <select
          className="input"
          aria-label="Filter by status"
          value={status}
          onChange={(e) => changeFilter(setStatus)(e.target.value)}
        >
          <option value="">All statuses</option>
          {(meta?.statuses || []).map((s) => (
            <option key={s} value={s}>
              {s.replace(/_/g, ' ')}
            </option>
          ))}
        </select>
        <select
          className="input"
          aria-label="Filter by claim type"
          value={claimType}
          onChange={(e) => changeFilter(setClaimType)(e.target.value)}
        >
          <option value="">All types</option>
          {(meta?.claim_types || []).map((t) => (
            <option key={t} value={t}>
              {CLAIM_TYPE_LABELS[t] || t}
            </option>
          ))}
        </select>
        <select
          className="input"
          aria-label="Sort"
          value={sort}
          onChange={(e) => changeFilter(setSort)(e.target.value)}
        >
          {SORTS.map((s) => (
            <option key={s.value} value={s.value}>
              Sort: {s.label}
            </option>
          ))}
        </select>
        <input
          className="input"
          type="text"
          placeholder="Flags (any, comma-separated)"
          aria-label="Filter by flags, comma separated"
          value={flags}
          onChange={(e) => setFlags(e.target.value)}
        />
        <button className="btn btn--primary" type="submit" disabled={loading}>
          Apply
        </button>
      </form>

      {knownFlags.length > 0 && (
        <div className="queue__flagchips">
          <span className="muted">Flags on this page:</span>
          {knownFlags.map((f) => (
            <button
              key={f}
              type="button"
              className={`chip chip--flag${flags.includes(f) ? ' is-active' : ''}`}
              onClick={() => changeFilter(setFlags)(flags.includes(f) ? '' : f)}
            >
              {f}
            </button>
          ))}
        </div>
      )}

      {error ? (
        <Notice kind="error" title="The queue could not be loaded.">
          <p>{error}</p>
          <button className="btn btn--secondary" onClick={() => load()}>
            Try again
          </button>
        </Notice>
      ) : loading && !items ? (
        <div className="card queue__loading" role="status">
          <span className="spinner" aria-hidden="true" /> Loading the queue…
        </div>
      ) : items && items.length === 0 ? (
        <div className="card queue__empty">
          <strong>No claims match these filters.</strong>
          <p>Adjust the search or filters, or press Refresh to pull newly filed claims.</p>
        </div>
      ) : items ? (
        <>
          <div className="card queue__table-wrap">
            <table className="queue__table">
              <thead>
                <tr>
                  <th>Claim</th>
                  <th>Policy / holder</th>
                  <th>Type</th>
                  <th>Status</th>
                  <th>Flags</th>
                  <th className="num">Missing docs</th>
                  <th className="num">Estimate</th>
                  <th className="num">In status</th>
                  <th>Reported</th>
                </tr>
              </thead>
              <tbody>
                {items.map((c) => (
                  <tr
                    key={c.claim_id}
                    className="queue__row"
                    onClick={() => onOpen(c.claim_id)}
                    tabIndex={0}
                    onKeyDown={(e) => e.key === 'Enter' && onOpen(c.claim_id)}
                    aria-label={`Open claim ${c.claim_id}`}
                  >
                    <td className="queue__id">{c.claim_id}</td>
                    <td>
                      <span className="queue__policy">{c.policy_no}</span>
                      <span className="queue__holder">{c.holder_first_name}</span>
                    </td>
                    <td>{CLAIM_TYPE_LABELS[c.claim_type] || c.claim_type}</td>
                    <td>
                      <StatusPill status={c.status} />
                    </td>
                    <td>
                      <FlagList flags={c.flags} emptyText="—" />
                    </td>
                    <td className="num">
                      {c.missing_documents_count > 0 ? (
                        <span className="badge badge--warn">{c.missing_documents_count}</span>
                      ) : (
                        <span className="muted">0</span>
                      )}
                    </td>
                    <td className="num">{formatINR(c.estimate_total_inr)}</td>
                    <td className={`num${REVIEW_STATUSES.has(c.status) ? ' queue__hours--key' : ''}`}>
                      {formatHours(c.hours_in_status)}
                    </td>
                    <td className="queue__reported">{formatTimestamp(c.reported_at)}</td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>

          <div className="queue__paging">
            <span className="muted">
              Showing {pageStart}–{pageEnd} of {total}
            </span>
            <div className="queue__paging-btns">
              <button
                className="btn btn--secondary btn--small"
                disabled={offset === 0 || loading}
                onClick={() => setOffset(Math.max(0, offset - PAGE_SIZE))}
              >
                ← Prev
              </button>
              <button
                className="btn btn--secondary btn--small"
                disabled={pageEnd >= total || loading}
                onClick={() => setOffset(offset + PAGE_SIZE)}
              >
                Next →
              </button>
            </div>
          </div>

          {loading && items ? (
            <p className="muted queue__reload" role="status">
              <span className="spinner" aria-hidden="true" /> Refreshing…
            </p>
          ) : null}
        </>
      ) : null}
    </section>
  );
}
