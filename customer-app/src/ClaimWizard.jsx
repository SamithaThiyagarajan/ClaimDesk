import { useCallback, useEffect, useState } from 'react';
import { api } from './api.js';
import { blankWizardState, buildClaimPayload } from './payload.js';
import { validateStep } from './validation.js';
import ProgressBar from './components/ProgressBar.jsx';
import Notice from './components/Notice.jsx';
import StepClaimType from './steps/StepClaimType.jsx';
import StepPolicy from './steps/StepPolicy.jsx';
import StepIncident from './steps/StepIncident.jsx';
import StepGarage from './steps/StepGarage.jsx';
import StepDocuments from './steps/StepDocuments.jsx';
import StepReview from './steps/StepReview.jsx';
import SuccessScreen from './steps/SuccessScreen.jsx';

const STEPS = ['Claim type', 'Policy', 'Incident', 'Garage', 'Documents', 'Review'];
const STORAGE_KEY = 'claimdesk.wizard.v1';

// A refresh mid-wizard shouldn't cost a stressed customer their answers.
function loadSavedState() {
  try {
    const raw = sessionStorage.getItem(STORAGE_KEY);
    if (raw) return { ...blankWizardState(), ...JSON.parse(raw) };
  } catch {
    // Corrupt or unavailable storage — start fresh.
  }
  return blankWizardState();
}

export default function ClaimWizard({ onLeave, onTrackClaim }) {
  const [state, setState] = useState(loadSavedState);
  const [meta, setMeta] = useState(null);
  const [garages, setGarages] = useState(null);
  const [loadError, setLoadError] = useState(null);
  const [loading, setLoading] = useState(true);
  const [stepError, setStepError] = useState(null);
  const [submitting, setSubmitting] = useState(false);
  const [submitError, setSubmitError] = useState(null);

  useEffect(() => {
    try {
      sessionStorage.setItem(STORAGE_KEY, JSON.stringify(state));
    } catch {
      // Private mode / quota — the wizard still works, just without resume.
    }
  }, [state]);

  const loadData = useCallback(async () => {
    setLoading(true);
    setLoadError(null);
    try {
      const [metaData, garageData] = await Promise.all([api.meta(), api.garages()]);
      setMeta(metaData);
      setGarages(garageData);
    } catch (err) {
      setLoadError(err.message);
    } finally {
      setLoading(false);
    }
  }, []);

  useEffect(() => {
    loadData();
  }, [loadData]);

  function goTo(step) {
    setStepError(null);
    setSubmitError(null);
    setState((s) => ({ ...s, step }));
    window.scrollTo(0, 0);
  }

  function next() {
    const error = validateStep(state, state.step);
    if (error) {
      setStepError(error);
      return;
    }
    goTo(state.step + 1);
  }

  function back() {
    goTo(Math.max(0, state.step - 1));
  }

  async function submit() {
    if (submitting) return; // never file twice while a request is pending
    setSubmitting(true);
    setSubmitError(null);
    try {
      const result = await api.fileClaim(buildClaimPayload(state));
      setState((s) => ({ ...s, result }));
      window.scrollTo(0, 0);
    } catch (err) {
      setSubmitError(err.message);
    } finally {
      setSubmitting(false);
    }
  }

  if (state.result) {
    const { policyNo } = state;
    return (
      <SuccessScreen
        result={state.result}
        onHome={() => {
          setState(blankWizardState());
          onLeave();
        }}
        onAnother={() => {
          setState(blankWizardState());
          window.scrollTo(0, 0);
        }}
        onTrack={(claimId) => {
          setState(blankWizardState());
          onTrackClaim(claimId, policyNo);
        }}
      />
    );
  }

  if (loading) {
    return (
      <div className="wizard">
        <div className="card wizard__loading" role="status">
          <span className="spinner" aria-hidden="true" /> Loading your claim form…
        </div>
      </div>
    );
  }

  if (loadError || !meta || !garages) {
    return (
      <div className="wizard">
        <Notice kind="error" title="We couldn't load the claim form.">
          <p>{loadError || 'Something went wrong.'}</p>
          <button className="btn btn--secondary" onClick={loadData}>
            Try again
          </button>
        </Notice>
      </div>
    );
  }

  const stepProps = { state, setState, meta, garages };
  const isReview = state.step === STEPS.length - 1;

  return (
    <div className="wizard">
      <ProgressBar steps={STEPS} current={state.step} />

      <div className="card wizard__card">
        {state.step === 0 && <StepClaimType {...stepProps} />}
        {state.step === 1 && <StepPolicy {...stepProps} />}
        {state.step === 2 && <StepIncident {...stepProps} />}
        {state.step === 3 && <StepGarage {...stepProps} />}
        {state.step === 4 && <StepDocuments {...stepProps} />}
        {isReview && (
          <StepReview
            state={state}
            meta={meta}
            garages={garages}
            goTo={goTo}
            onSubmit={submit}
            submitting={submitting}
            submitError={submitError}
          />
        )}

        {!isReview && (
          <>
            {stepError ? <Notice kind="error">{stepError}</Notice> : null}
            <div className="wizard__nav">
              <button
                className="btn btn--secondary"
                onClick={back}
                disabled={state.step === 0}
              >
                ← Back
              </button>
              <button className="btn btn--primary" onClick={next}>
                Continue
              </button>
            </div>
          </>
        )}
      </div>
    </div>
  );
}
