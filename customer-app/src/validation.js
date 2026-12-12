// Per-step validation. Messages tell the customer exactly what is still
// needed; nothing here judges eligibility (policy dates are Level 2's job).
import { isFutureIncidentDate, lineHasContent } from './payload.js';

export function validateStep(state, step) {
  switch (step) {
    case 0:
      return state.claimType ? null : 'Please choose what happened to your vehicle.';
    case 1:
      return state.policy
        ? null
        : 'Please verify your policy number and vehicle registration to continue.';
    case 2: {
      if (!state.incidentDate) return 'Please enter the date of the incident.';
      if (isFutureIncidentDate(state.incidentDate))
        return 'The incident date cannot be in the future. Please check the date.';
      if (!state.description.trim()) return 'Please describe briefly what happened.';
      if (state.licence === null || state.alcohol === null || state.commercial === null)
        return 'Please answer all three questions at the bottom of the page.';
      if (!state.cause) return 'Please choose the option that best describes the cause.';
      return null;
    }
    case 3: {
      if (!state.garageId) return 'Please select a garage to continue.';
      if (!state.skipEstimate) {
        for (const line of state.estimate) {
          if (!lineHasContent(line)) continue;
          if (!line.item.trim()) return 'Every estimate line needs a part or service name.';
          if (!line.partType)
            return `Choose a part type for “${line.item.trim()}”.`;
          const amount = Number(line.amount);
          if (String(line.amount).trim() === '' || !Number.isFinite(amount) || amount < 0)
            return `The amount for “${line.item.trim()}” must be ₹0 or more.`;
        }
      }
      return null;
    }
    default:
      return null;
  }
}
