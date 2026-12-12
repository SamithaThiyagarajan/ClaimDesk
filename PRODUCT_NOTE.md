# Product Note: ClaimDesk

**Name:** Samitha T

*Note: this product note was compiled retrospectively from the product decisions made during development — the full decision history is in `DECISION_LOG.md`.*

### 1. Who I'm building for

**Customer:** A vehicle owner who has just met with an accident and wants to file an insurance claim. They are already stressed, may not have all the required documents and want to understand what to do next without navigating a complicated form.

**Ops person:** A claims executive handling multiple claims throughout the day. They need to quickly identify which claims require immediate attention, understand the reason behind each recommendation and make informed decisions without manually checking every insurance rule.

### 2. My bet

My bet is that filing a claim should require minimum effort from the customer, even when they do not have all the information ready.

Instead of starting with a lengthy policy form, ClaimDesk starts by asking what happened. Based on the claim type, it retrieves policy and vehicle details, displays relevant document requirements and allows customers to submit incomplete claims and provide missing documents later.

This is reflected in the guided claim-filing flow and the tracking screen, which clearly communicates the customer's next action.

### 3. My two screens

**Customer — Guided claim filing**

```
+--------------------------------+
| ClaimDesk     File | Track     |
|--------------------------------|
| What happened to your vehicle? |
|                                |
| [ Accident ]    [ Theft ]      |
| [ Flood    ]    [ Glass ]      |
|                                |
|           [ Continue ]         |
+--------------------------------+
```

**Most important:** A clear next action without overwhelming the customer with unnecessary information.

**Ops — Claims dashboard**

```
+--------------------------------------+
| ClaimDesk | Operations               |
|--------------------------------------|
| Search claims     Filter | Sort      |
|--------------------------------------|
| Claim ID   Status         Time       |
| CL-0115    Manual Review  57h        |
| CL-0116    Senior Review  30h        |
| CL-0111    Docs Pending   ...        |
|--------------------------------------|
| View Claim > Details, Flags, Payout  |
|              Reason, History         |
+--------------------------------------+
```

**Most important:** Claims requiring immediate attention appear first, with explainable recommendations to support the executive's decision.

### 4. My assumptions

- **Document submission:** Document submission is represented by checklist identifiers (e.g. RC, FIR, DRIVING_LICENCE) on the claim rather than physical file uploads.
- **Queue prioritization:** Since the default queue ordering is not fully prescribed, I prioritize overdue reviews and actionable claims over recently filed or completed claims.
- **Human decisions:** Automated re-evaluation should not override an executive's decision. Financial calculations can be refreshed where appropriate, but human-controlled decisions and finalized claims are preserved.
