# FinWise AI — AI-Powered Financial Decision Intelligence & Digital Twin Platform

**Team Synapse | KIET University | Final ESE Submission**

> FinWise AI does not merely tell users what they spent. It simulates what may happen to their
> financial future when they make different decisions, explains the risks, and helps them choose
> a better financial strategy.

---

## 1. Problem Statement

Students and young professionals make financial commitments — purchases, EMIs, subscriptions —
without any view of the downstream consequences. Traditional expense trackers are retrospective:
they report what already happened. There is no accessible tool that answers *“what happens to my
savings, goals and risk if I make this decision?”* before the decision is made.

## 2. Objectives

1. Move beyond expense tracking to **pre-decision simulation** (a Financial Digital Twin).
2. Combine **deterministic financial calculations** with **context-aware AI explanations** — the AI never invents numbers.
3. Provide an **explainable Financial Health Score** and **risk intelligence** with visible thresholds.
4. Deliver **transaction intelligence**: CSV import, duplicate detection, categorisation, anomaly and recurring-payment detection.
5. Provide **predictive analytics** with honestly-labelled baseline methods and clear data-sufficiency messaging.
6. Produce **personalised, prioritised recommendations** computed from the user's own data.
7. Ship **genuine security controls** (auth, per-user isolation, rate limiting, audit logging, upload validation) and state exactly which controls are not implemented.
8. Present everything through a professional, responsive fintech interface.

## 3. Existing vs Proposed System

| Aspect | Existing system (v1) | Proposed system (v2) |
|---|---|---|
| Scope | Purchase simulator + profile + history | Full decision-intelligence platform (12 modules) |
| Intelligence | 4-scenario simulator, one AI explanation | Health score, risk engine, twin, forecasting, recommendations, copilot |
| Data model | 4 tables | 13 tables (transactions, scenarios, chat, alerts, contributions, assessments, audit) |
| Analytics | 6-month savings table | Chart-based history, forecasts, category analytics, health-score history |
| Transactions | none | CSV pipeline with duplicate/anomaly/recurring detection |
| Automation | none | Rule-based smart alerts stored as in-app notifications |
| Security | JWT + bcrypt | + rate limiting, audit trail, upload validation, verified user isolation |
| UI | Top-nav, 5 pages | Sidebar command-center layout, 15 routes, charts, skeletons, empty states |

## 4. System Architecture

```
React 18 + Vite + Tailwind + Recharts (SPA)
        │  fetch (JWT bearer)
        ▼
FastAPI 2.0 (routers: auth, baseline, decisions, insights, twin,
              transactions, copilot, goals, alerts, reports, security)
        │                     │                        │
        ▼                     ▼                        ▼
SQLAlchemy 2.0        Calculation engines        AI service (Groq)
SQLite (13 tables)     • calculator (Decimal EMI)   • context-only prompts
                      • health score (0–100)       • prompt-injection rules
                      • risk engine (thresholds)   • deterministic offline fallback
                      • digital twin simulator
                      • forecasting (MA + clamped trend)
                      • transaction intelligence
                      • recommendations engine
```

Request flow for every intelligent answer:

```
Authenticated user data → Python calculation engines → validated results
→ compact context → Groq LLM (explanation only) → validated response → UI
```

## 5. Technology Stack

- **Frontend:** React 18, Vite 5, React Router 6, Tailwind CSS 3, Recharts 2, Lucide React.
- **Backend:** Python 3.11+ (verified on 3.14), FastAPI, Pydantic v2, SQLAlchemy 2.0, SQLite.
- **Security:** bcrypt hashing, JWT (HS256), in-memory rate limiting, audit events.
- **AI:** Groq API (optional) with a deterministic offline fallback path.

## 6. Module Descriptions

1. **Dashboard (Command Center)** — income, expenses, surplus, savings, savings rate, commitments, upcoming obligations, emergency-fund status, Financial Health Score orb, income-vs-expense and savings-forecast charts, category spending, goal completion, top recommendations.
2. **AI Copilot** — context-aware chat over validated figures, persisted history, suggested questions, offline badge per reply.
3. **Financial Digital Twin** — scenario controls (income change, extra income/expenses, extra recurring obligation, new EMI, emergency expense, upfront/EMI purchase), horizons of 3/6/12/24/36 months, baseline-vs-scenario charts, savings delta, health-score deltas, goal delays, saved scenario comparison.
4. **Purchase Decision Intelligence** — five computed scenarios (status quo, upfront, EMI, delayed, lower-cost alternative), comparison charts, affordability/risk per option, recommendation, AI explanation, decision logging.
5. **Risk Intelligence** — 0–100 weighted health score with per-factor points, threshold-based risk indicators with reasons and corrective actions, score history, personalised strategy feed.
6. **Financial Analytics** — monthly aggregates, moving-average + clamped-trend forecasts, cash-flow and savings projections, goal completion prediction, emergency-fund planning, data-sufficiency messaging.
7. **Transaction Intelligence** — CSV upload (extension/size/encoding/row validation), normalisation, duplicate detection, keyword categorisation, explainable anomaly detection, recurring-payment detection, filters, pagination, CSV export.
8. **Automation Center** — event-driven and scheduled IF/THEN rules with a visual builder, six ready-made templates, a write-free “Test rule” dry-run, recurring-payment predictions with review/confirm flow, persisted weekly/monthly automated reports (with period-over-period diffs), full execution history with per-run explanations, and impact analytics computed from real records.
9. **Savings Goals & Emergency Fund** — goal CRUD, contributions with history, required-monthly computation, completion estimates, emergency-fund calculator.
10. **Security Center** — account status, authentication details, recent login activity, audit trail, implemented/not-implemented control lists, password change.
11. **Reports** — consolidated overview (health, risk, spending, goals, simulations, recommendations) plus summary/transaction CSV export.
12. **Settings** — financial profile, commitments, goals (with target dates), live surplus preview.

## 7. Database Design (13 tables)

`users`, `financial_profiles` (1:1), `recurring_commitments`, `savings_goals`,
`savings_contributions`, `decision_logs`, `transactions`, `simulation_scenarios`,
`chat_messages`, `notifications`, `risk_assessments`, `audit_events` — every personal table
carries `user_id` and is queried with an explicit user filter bound to the JWT subject.
Schema creation is additive; a startup guard appends the `savings_goals.target_date` column to
databases created by older versions.

## 8. API Summary (all under `/api/v1`, JWT-protected unless noted)

- `POST /auth/register`, `POST /auth/login`, `GET /auth/me`
- `GET|POST /baseline`
- `POST /decisions/simulate`, `POST|GET /decisions/log`
- `GET /insights/summary|health-score|risk|recommendations|analytics|health-history`
- `POST /twin/simulate`, `POST|GET|DELETE /twin/scenarios[/{id}]`
- `POST /transactions/upload`, `GET /transactions`, `GET /transactions/summary`,
  `POST /transactions/sample`, `DELETE /transactions/all`
- `POST /copilot/chat`, `GET|DELETE /copilot/history`, `GET /copilot/suggestions`
- `GET|POST|PATCH|DELETE /goals[/{id}]`, `POST|GET /goals/{id}/contributions`,
  `GET /goals/emergency-fund`
- `GET /alerts`, `POST /alerts/refresh`, `POST /alerts/{id}/read`, `POST /alerts/{id}/resolve`, `POST /alerts/read-all`
- Automation engine: `GET|POST /automation/rules`, `PATCH|DELETE /automation/rules/{id}`,
  `POST /automation/rules/{id}/run`, `POST /automation/rules/simulate`,
  `GET /automation/rules/{id}/executions`, `GET /automation/executions`,
  `GET /automation/overview|catalog|scheduler`,
  `GET /automation/templates`, `POST /automation/templates/create`,
  `GET|POST /automation/subscriptions[/sync|/{id}/review]`,
  `GET|POST /automation/reports[/generate|/{id}]`, `POST /automation/evaluate`, `POST /automation/event`
- `GET /reports/overview`, `GET /reports/export/csv?kind=summary|transactions`
- `GET /security/overview`, `POST /security/change-password`

Interactive docs: `http://localhost:8000/docs`.

## 9. Calculation Methodology (deterministic, Decimal-based)

- **EMI (reducing balance):** `EMI = P·r·(1+r)^n / ((1+r)^n − 1)`; zero-interest splits principal equally.
- **Surplus:** income − fixed expenses − recurring commitments.
- **Health Score (weights sum to 100):** savings rate (30, full at ≥20%), emergency coverage (25, full at ≥6 months of essentials), EMI burden (20, full at ≤10% of income), expense ratio (15, full at ≤50%), average goal progress (10). Bands: ≥80 Excellent, ≥65 Good, ≥50 Fair, ≥35 Needs Improvement, else Critical.
- **Risk rules (thresholds stated in-app):** negative surplus; expense ratio >50%/70%; EMI burden >30% of income; emergency coverage <3/<6 months; savings below the user's own buffer; savings rate <10%; goal contributions exceeding surplus.
- **Digital Twin:** month-by-month trajectories in Decimal; one-off hits land in month 1; EMI months consume surplus; goal timelines recompute under scenario surplus; health score and risk classification re-evaluate per scenario.
- **Forecasting:** 3-month moving average blended with a least-squares trend clamped to ±20% of the latest actual; flat profile fallback when fewer than 3 months of history exist.
- **Anomaly detection:** category rule (amount > mean + 2.5σ and > 1.75× category mean, ≥4 samples) or global rule (>5× overall median and >3× average expense); recurring charges are excluded. Every flag carries the comparison that fired it.
- **Recurring detection:** normalised descriptions charged in ≥2 distinct months with amounts within a 15% band.

## 10. AI Integration

- Only pre-calculated engine outputs are placed in the prompt; the model is instructed never to invent figures.
- A system prompt blocks embedded instruction-following (prompt-injection resistance) and off-topic requests.
- Without a Groq key — or on any API failure — the deterministic offline engine answers the same question categories with computed numbers. Each reply is badged `Groq LLM explanation` or `Offline engine answer`.

## 11a. Automation Engine Architecture (final)

**Modules** (backend `app/services/automation/`): `context.py` (single financial snapshot
reusing surplus/health/forecast/goal/transaction engines), `conditions.py` (condition registry with
observed-value capture), `actions.py` (action registry), `engine.py` (evaluation, execution,
idempotency, dry-run simulation), `subscriptions.py` (recurring-payment prediction, review/confirm),
`reports_auto.py` (weekly/monthly persisted reports with diffs), `scheduler.py` (in-process scheduler
with a PID lock file), `templates.py` (six database-backed rule templates). Router:
`app/routers/automation.py`; models: `automation_rules`, `automation_executions`
(with `details_json`), `subscription_reviews`, `generated_reports`.

**Supported triggers** — event-driven: `transaction_imported` (CSV import/sample load),
`transactions_cleared`, `profile_updated` (profile save), `goal_updated` (goal create/edit/delete/
contribution). Scheduled: `weekly` and `monthly` cadences via the scheduler thread.

**Supported conditions** — monthly spending over a limit; savings rate below a threshold; a savings
goal behind schedule; unusual transaction detected; predicted month-end balance below a threshold;
EMI burden over a ceiling; emergency coverage below N months; month-over-month expense increase
over a percentage. Each condition exposes its observed value, comparison and threshold semantics.

**Supported actions** — generate an alert; generate a savings recommendation; recalculate a goal
contribution (Digital-Twin-verified, surfaced as a recommendation the user applies themselves);
flag an unusual transaction for review; warn about a predicted cash shortage. Actions only create
in-app alerts/recommendations; no money movement, no goal mutation, no external messaging.

**Reliability** — idempotency is enforced at query time (dedupe-key short-circuit) and at the
database level (unique partial index on `automation_executions.dedupe_key` excluding `failed` rows,
plus unique indexes on `notifications(user_id, event_key)` and
`generated_reports(user_id, period_type, period_key)`); concurrent duplicate commits raise
`IntegrityError`, roll back and resolve to the existing execution. Failed executions are exempt
from uniqueness, so they are safely retryable. Engine failures are caught, rolled back and stored
with their error text. Every execution row stores a structured explanation: trigger source,
condition, observed value, threshold, pass/fail, action attempted, action result and timestamp —
rendered in the execution history UI.

**Scheduler** — one daemon thread started in the FastAPI lifespan (`AUTOMATION_INTERVAL_MINUTES`,
default 15) evaluates scheduled rules, subscription due alerts, due weekly/monthly reports and the
alert rules. Duplicate schedulers are prevented in-process and across workers by a PID lock file
(`backend/.automation_scheduler.lock`); an extra worker logs that it runs without scheduling.
**Supported deployment mode: a single uvicorn worker.** The scheduler operates only while the
backend process runs — nothing executes when the application is stopped, and no such claim is made.

**User control & security** — rules, executions, subscriptions and reports are strictly user-scoped
(verified by tests, including foreign goal references and cross-user API access returning 404/401);
rule creation and update validate the complete merged configuration (trigger shape, threshold
bounds per condition type, condition/action compatibility, goal ownership); consequential changes
ask for confirmation in the UI; the full automation lifecycle (create/update/run/delete, template
creation, simulations, evaluations, report generation, subscription reviews) is audit-logged.


## 11. Security Architecture

Implemented and tested: bcrypt hashing; JWT HS256 with expiry; per-user isolation on every personal
record (cross-user reads/mutations return 404 and are covered by automated tests); Pydantic input
validation; SQLAlchemy parameterised queries; CSV validation (extension, 2 MB size cap, UTF-8
encoding, row cap, per-row date/amount checks); in-memory rate limiting (auth and API windows);
audit logging (logins, failed logins, uploads, password changes, scenario saves); safe generic 500
handler; CORS restricted to the configured dev origins; password change with strength rules.

Not implemented (stated in the Security Center UI): MFA, email verification/reset, at-rest database
encryption, outbound alert channels.

## 12. Testing

- Backend suite: **92 passing tests** across calculator, health score, risk engine, twin, forecasting,
  recommendations, CSV/duplicate/anomaly/recurring pipelines and API integration — including
  unauthenticated access (401), cross-user isolation on every personal route, invalid inputs, upload
  rejection and AI fallback behaviour. The automation module alone contributes 24 tests covering:
  rule CRUD and status controls; full create/update validation paths (threshold bounds, trigger
  shape, condition/action compatibility, foreign goal rejection); trigger evaluation for spending,
  savings-rate, goal, anomaly and predicted-balance conditions; event wiring after CSV upload;
  duplicate-execution prevention (manual, event and database-unique-index levels); retryability of
  failed executions; write-free rule simulation; template creation of real rules; execution-history
  explanations; impact analytics from real records; subscription prediction/review/isolation;
  automated report generation, idempotency and diffing; scheduler lifecycle, duplicate-start
  rejection, PID-lock handling and a synchronous tick; alert resolution; and automation user
  isolation with unauthenticated access checks.
- Frontend: production `vite build` succeeds (2,127 modules); all 15 routes registered with working
  navigation, loading skeletons, empty and error states, including the redesigned Automation Center
  (templates, dry-run testing, rule search/filter, detailed execution history).
- Live smoke tests exercised login, insights, twin simulation, copilot, transactions, simulator,
  goals, emergency fund, alerts, reports overview, CSV export and security overview against the
  seeded demo account.

Run them yourself:

```powershell
cd backend
py -m pytest tests/ -v

cd ../frontend
npm run build
```

## 13. Known Limitations

- The automation scheduler runs only while the backend process is running, and exactly one worker
  may own the scheduler lock (single-process deployment); evaluations missed while the app is
  stopped are not replayed retroactively.
- Rule actions are advisory: they create alerts/recommendations only and never move money or edit
  goals — applying a recalculated contribution remains an explicit user action.
- Forecasting uses baseline statistics (moving average + clamped trend), not trained ML — accuracy is not claimed.
- Alert evaluation cadence is bounded by the scheduler interval (default 15 minutes) plus immediate
  event-driven runs after relevant data changes.
- SQLite is single-node; PostgreSQL is the path for real deployments.
- Anomalies indicate statistical unusualness, never fraud.
- Simulated twin and automation figures are estimates, not guarantees.

## 14. Future Scope

Trained expense-classification models with evaluation metrics; bank-statement aggregator feeds;
MFA and email flows; PostgreSQL + background scheduler (Celery) for alerting; PDF report export;
household-level multi-user planning.

## 15. Installation & Startup

Prerequisites: Python 3.11+ and Node.js 18+.

```powershell
# 1) Backend dependencies
cd backend
py -m pip install -r requirements.txt
Copy-Item .env.example .env   # optional: add GROQ_API_KEY

# 2) Frontend dependencies
cd ../frontend
npm install

# 3) Seed the demo account (optional but recommended)
cd ../backend
py seed_demo.py            # add --reset to recreate it

# 4) Start backend (terminal 1)
py -m uvicorn app.main:app --reload --host 0.0.0.0 --port 8000

# 5) Start frontend (terminal 2)
cd ../frontend
npm run dev
```

Or use the provided `start_backend.ps1` / `start_frontend.ps1` scripts.
Backend: http://localhost:8000 (docs at `/docs`) · Frontend: http://localhost:5173

Environment variables: see `backend/.env.example`. The app is fully functional without a Groq key.

## 16. Demo Account & Demonstration Sequence

Demo credentials (after running `py seed_demo.py`): **demo@finwise.ai / Demo@1234** —
preloaded with a profile, commitments, two goals, 211 labelled sample transactions spanning seven
months (including recurring payments and one deliberate anomaly), decision history and alerts.

Suggested 8-minute demonstration:

1. **Landing → Login** with the demo account.
2. **Dashboard** — health orb (score, factor bars), surplus, emergency fund, charts, recommendations.
3. **Transactions** — filters, recurring/anomaly badges, anomaly reason, recurring suggestions, sample-data controls.
4. **Analytics** — history vs forecast charts, goal prediction, methodology notes.
5. **Digital Twin** — run `income −15%`, add a ₹40,000 EMI @12% and a ₹20,000 emergency; show baseline-vs-scenario divergence, health-score deltas and goal delay; save the scenario.
6. **Purchase Simulator** — ₹90,000 bike on 12-month EMI; show five scenarios, charts, recommendation and AI explanation; record the decision.
7. **AI Copilot** — ask “How much can I save in six months?” and “What happens if my salary decreases?”; note the offline/AI badge.
8. **Automation Center** — add rules from templates (Spending Limit Guard, Savings Rate Protector, EMI Risk Monitor, Emergency Fund Guardian, Savings Goal Progress Monitor, Cash Flow Shortage Warning), run a “Test rule” dry-run showing observed value vs threshold, inspect execution explanations and impact analytics, review detected subscriptions, and open stored automated reports.
9. **Risk Intelligence → Reports → Security Center** — explainable indicators, CSV export, automated report diffs, and the honest implemented/not-implemented control lists.

---

**Disclaimer:** educational project — financial scenario analysis, not professional financial advice.
