import { useState } from 'react';
import { api } from '../api.js';
import { normalizeRegistration } from '../payload.js';
import { formatINR } from '../labels.js';
import Field from '../components/Field.jsx';
import Notice from '../components/Notice.jsx';

export default function StepPolicy({ state, setState }) {
  const [verifying, setVerifying] = useState(false);
  const [error, setError] = useState(null);

  function update(field, value) {
    // Any edit invalidates a previous verification — details must match what
    // will actually be filed.
    setState((s) => ({ ...s, [field]: value, policy: null }));
  }

  async function verify(e) {
    e.preventDefault();
    if (verifying) return;
    setVerifying(true);
    setError(null);
    try {
      const policy = await api.lookupPolicy(
        state.policyNo.trim(),
        normalizeRegistration(state.regInput)
      );
      setState((s) => ({ ...s, policy }));
    } catch (err) {
      setState((s) => ({ ...s, policy: null }));
      setError(err.message);
    } finally {
      setVerifying(false);
    }
  }

  const policy = state.policy;

  return (
    <div>
      <h1 className="step-title">Find your policy</h1>
      <p className="step-sub">
        Enter the policy number and your vehicle's registration number — we'll pull
        the rest from our records.
      </p>

      <form onSubmit={verify} className="policy-form">
        <div className="policy-form__row">
          <Field label="Policy number" htmlFor="policy-no" required>
            <input
              id="policy-no"
              className="input"
              type="text"
              autoComplete="off"
              placeholder="e.g. MP-1001"
              value={state.policyNo}
              onChange={(e) => update('policyNo', e.target.value)}
            />
          </Field>
          <Field
            label="Vehicle registration number"
            htmlFor="reg-no"
            hint="Spaces and capitalisation don't matter."
            required
          >
            <input
              id="reg-no"
              className="input"
              type="text"
              autoComplete="off"
              placeholder="e.g. KA-01-AB-1234"
              value={state.regInput}
              onChange={(e) => update('regInput', e.target.value)}
            />
          </Field>
        </div>

        {error ? <Notice kind="error">{error}</Notice> : null}

        <button className="btn btn--primary" type="submit" disabled={verifying || !state.policyNo.trim() || !state.regInput.trim()}>
          {verifying ? (
            <>
              <span className="spinner spinner--on-dark" aria-hidden="true" /> Verifying…
            </>
          ) : (
            'Verify policy'
          )}
        </button>
      </form>

      {policy ? (
        <div className="policy-card" aria-live="polite">
          <div className="policy-card__head">
            <span className="policy-card__check" aria-hidden="true">✓</span>
            <div>
              <strong>Policy verified</strong>
              <div className="policy-card__meta">
                {policy.holder_first_name} · {policy.city} · {policy.policy_no}
              </div>
            </div>
          </div>
          <dl className="policy-card__details">
            <div>
              <dt>Vehicle</dt>
              <dd>
                {policy.vehicle.make_model} ({policy.vehicle.reg_no})
              </dd>
            </div>
            <div>
              <dt>Insured value (IDV)</dt>
              <dd>{formatINR(policy.idv_inr)}</dd>
            </div>
            <div>
              <dt>Cover period</dt>
              <dd>
                {policy.start_date} to {policy.end_date}
              </dd>
            </div>
            <div>
              <dt>Zero depreciation</dt>
              <dd>{policy.zero_dep_addon ? 'Included' : 'Not included'}</dd>
            </div>
            <div>
              <dt>No-claim bonus</dt>
              <dd>{policy.ncb_percent}%</dd>
            </div>
          </dl>
        </div>
      ) : (
        !error && (
          <Notice kind="info">
            Both numbers are on your policy document or the RC. Expired policies can
            still be viewed here.
          </Notice>
        )
      )}
    </div>
  );
}
