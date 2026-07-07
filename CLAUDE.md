# QApply at Scale — Enterprise-Readiness Layer

Dossier structure: BRIEF (top) written at start. EXTRACT (bottom) filled at handoff via Ritual 2.

---

## BRIEF

### Why this exists

Multiple target JDs (Block Labs most explicitly) name the same credibility gap: "production-scale
agentic AI... vs. personal project scale." Radar shows this as a real, recurring ask —
production-scale agentic AI deployment (count 5, ~), enterprise reliability/security/compliance
(count 3, ~), build vs. buy evaluation (✗), GDPR + AI Act compliance (~), LLM inference cost
monitoring (~), LLM vs. traditional ML tradeoff decision-making (~). The portfolio currently has
no evidence of enterprise-grade thinking — every shipped project is scoped and demoed at personal
scale.

QApply (the AI Reverse Recruiter) and its Eval Engine are already live, so this project adds the
enterprise-readiness layer on top of existing, real work rather than starting a new build. That
reuse is itself the point: "I scaled this" is a stronger interview story than "I built this to
prove I could scale things."

Portfolio outcome: a natural Part 2 to the Eval Engine case study — "Part 1: I found and fixed a
reliability bug. Part 2: I made it enterprise-ready" — answering the interview question "how would
this hold up at real enterprise volume, and how do you know?"

### What it must demonstrate

1. Realistic load and cost modeling at projected enterprise volume, not just current personal use.
2. A reasoned LLM-vs-cheaper-model tradeoff for pipeline stages that don't need a frontier model.
3. Production-grade observability (failure-mode dashboards, alerting thresholds), not just eval-time tracing.
4. A GDPR + EU AI Act compliance readiness artifact for the pipeline (retention, explainability, consent, audit trail).
5. A formal, written build-vs-buy decision memo (custom pipeline vs. an off-the-shelf ATS-optimization SaaS).

### MVP scope

Four independently shippable workstreams, each producing one demoable artifact. Not strictly
sequential — pick whichever is most interesting to start.

1. **Load & cost modeling** — project the pipeline to ~10,000 CV generations/day. Model cost per
   call, p50/p95 latency under concurrent load, and identify where the pipeline breaks first.
   Document which stages could move off a frontier model (e.g. parsing/classification) vs. which
   must stay on it (generation), with reasoning.
2. **Production observability dashboard** — extend the existing LangSmith tracing from the Eval
   Engine into an ops-grade view: failure-mode breakdown, alerting thresholds, decision-node
   logging for "why did the agent choose X."
3. **Compliance-by-design memo** — GDPR + AI Act readiness doc for the pipeline: PII/CV data
   retention policy, explainability of generation decisions, consent flow, audit trail
   requirements.
4. **Build-vs-buy decision memo** — formal written justification for custom n8n/LangChain pipeline
   vs. buying an ATS-optimization SaaS: cost, control, data sovereignty, iteration speed.

### What it is NOT doing in v1

- Not building real enterprise infrastructure (no Kubernetes, no multi-region, no actual paying
  enterprise customers) — the gap being closed is credibility of thinking, not literal infra.
- Not adding new product features to QApply — this is purely the scale-readiness layer.
- Not requiring all four workstreams before anything ships — each is independently demoable.
- Not replacing or duplicating the Eval Engine's existing tracing — workstream 2 extends it.

### Architecture intent

- Builds on the existing `qapply-eval` repo/artifacts (LangChain + LangSmith) rather than a new
  repo, unless the observability workstream outgrows it enough to warrant a split.
- Workstreams 1, 3, 4 are primarily written artifacts (modeling doc, compliance memo, decision
  memo) — no new infra required.
- Workstream 2 (observability dashboard) is the only one needing new tooling on top of existing
  LangSmith traces.

### Radar gaps this closes (on completion)

Flip these in radar/ai-pm-skills.md at handoff:
- LLM inference cost monitoring ~ → ✓
- LLM vs. traditional ML tradeoff decision-making ~ → ✓
- Production quality monitoring for AI (reinforce, already ✓)
- Full-trace observability for agent decisions (reinforce, already ✓)
- GDPR + AI Act compliance integration ~ → ✓
- Enterprise reliability, security, privacy, compliance ~ → ✓
- Build vs. buy evaluation for AI/automation solutions ✗ → ✓

---

## EXTRACT

For handoff to the personal-os session. Every number below is pulled directly from committed
project artifacts (linked inline) or from a live pull against the real LangSmith `Qapply` project
during this build session — nothing here is invented or estimated without being labeled as such.

### One-line summary

Built the enterprise-readiness layer on top of the live QApply Eval Engine: a Streamlit
observability dashboard reading real LangSmith traces (found and fixed 3 real bugs in the process),
a load/cost model grounded in real per-call cost/latency data projecting to 10,000 CVs/day, a
compliance-readiness memo anchored on a real architectural gap (no redaction/retention control on
trace data — discovered safe today only because eval-dataset traces use dummy identities by design,
not because any system control prevents real PII from being retained the same way), and a
build-vs-buy memo backed by real 2026 vendor pricing — all four workstreams from the brief, shipped.

### Actual stack

- **Language/runtime**: Python 3.12, separate `.venv` from `qapply-eval`
- **Dashboard**: Streamlit + Plotly + pandas, reading live traces via the `langsmith` SDK — no
  mock data, no duplication of `qapply-eval`'s code (deliberate: pointed at the same LangSmith
  `Qapply` project instead of touching that repo, to keep both projects' portfolio handoffs clean
  and independent — see decision below)
- **No new database, no n8n, no Supabase** — the dashboard is read-only against existing traces

### What was built

- `dashboard/app.py` — observability dashboard: total/pipeline run counts, error rate, failure-mode
  breakdown by pipeline stage, latency distribution (p50/p95 computed from real data, segmented by
  `prompt_version`, alert-threshold line), decision-node drill-down (actual stage1/stage2 output for
  any flagged run), and error drill-down at any stage (not just the top-level pipeline) with
  message/traceback split for readability. Time-range filtering (1h/24h/7d/30d/all-time) replaced
  an earlier row-count-based approach once it became clear a fixed pull count doesn't scale.
- `docs/load_cost_model.md` — real per-call cost (~$0.011/call for `prompts.v2`, real token counts),
  10k/day cost projection ($3.3k-$4.4k/month), and a concrete "where it breaks first" finding: the
  account's real TPM limit (500,000, confirmed from the user's own OpenAI dashboard) binds before
  the RPM limit (500) does — sustainable ceiling ~59 calls/minute, ~76 concurrent in-flight calls
  before 429s, regardless of daily volume looking safe. Includes the frontier-vs-cheaper-model
  reasoning the brief asked for (stage2/structuring is the downgrade candidate, not stage1).
- `docs/compliance_memo.md` — GDPR + AI Act readiness memo. Headline finding: LangSmith trace data
  has no redaction or retention control anywhere in the pipeline. Today's traces (the same ones the
  dashboard reads) happen to hold only dummy identity fields, because `qapply-eval`'s test dataset
  replaces name/email/phone with placeholders by design (confirmed directly in trace content, e.g.
  `.eval@example.com` addresses) — but nothing in the code would stop the same unredacted, indefinite
  retention if pointed at real production traffic. "Safe by accident of test-data choice, not safe
  by design" is the actual finding. Also confirmed via repo search that no privacy policy/consent
  flow exists anywhere in the codebase. Reasoned (not asserted) that QApply's candidate-facing CV
  generation likely falls outside the AI Act's high-risk recruitment category (Annex III targets
  employer-side screening tools), flagged for counsel confirmation.
- `docs/build_vs_buy_memo.md` — recommends build, backed by real 2026 pricing pulled via web search:
  consumer ATS tools (Jobscan $49.95/mo, Teal $29/mo, Rezi $29/mo) aren't embeddable; B2B parsing
  APIs (Affinda/RChilli/Sovren, $0.05-$0.50/parse) are embeddable but cost 10-100x more per call
  than the current custom stage2 ($0.0047/call) for the one piece of work that's actually
  comparable — nobody sells the tailoring/generation capability itself as a product.

### Real bugs found and fixed during this build (not part of the demo, found while building it)

1. `langsmith.Client.list_runs(limit=200)` forwards `limit` straight into the API's per-page query,
   which rejects anything over 100 — would have crashed the dashboard on its own default sidebar
   value. Fixed via client-side pagination (`itertools.islice`).
2. Pulling "N raw runs" for the failure-mode table only nets ~N/15 actual pipeline calls (each
   pipeline call fans out into ~15 sub-runs) — too few to reliably surface older runs. Fixed by
   querying the top-level `cv_generation_pipeline` run name server-side instead.
3. `pandas.groupby` silently drops rows with a missing group key by default — 4 of 13 pipeline runs
   had no `prompt_version` recorded (calls made without explicitly passing it) and were vanishing
   from the per-version latency table with no warning. Fixed with an explicit `"unknown"` fallback
   label instead of a silent drop. That "unknown" group's p50/p95 (43.0s/62.5s) turned out to
   exactly match `qapply-eval`'s documented v1 baseline — the real system's earliest instrumentation
   simply didn't tag prompt version, a genuine historical audit-trail gap worth noting in its own
   right.

### Decision artifacts (this session)

- `docs/load_cost_model.md` — load & cost model
- `docs/compliance_memo.md` — compliance-by-design memo
- `docs/build_vs_buy_memo.md` — build-vs-buy decision memo
- `dashboard/app.py` — observability dashboard (run via `streamlit run dashboard/app.py`)

### Repo

**https://github.com/anothernkem/qapply-at-scale** (public). `.env` (LangSmith API key) is
gitignored and was never committed; nothing in the pushed code, docs, or dashboard contains real
user PII or credentials.

### Known open follow-ups (not resolved, explicitly carried forward)

- The compliance memo's highest-priority finding (LangSmith retention/redaction) is documented but
  not implemented — no code change was made to actually redact or expire trace PII.
- Load/cost model is built on a small real sample (9 `v2` / 18 total pipeline runs) — should be
  re-run once real production volume exists, per its own §5 caveats.
- Build-vs-buy pricing was sourced from third-party review/aggregator sites via web search, not
  official vendor pricing pages — flagged in the memo itself as needing direct verification before
  a commercial decision.
- Dashboard has no real alerting (e.g. Slack/email on threshold breach) — the alert threshold is a
  visual line on a chart, not a wired notification, consistent with the brief's "not building real
  enterprise infrastructure" scope boundary.

### Radar gaps this closes (per BRIEF, ready to flip in radar/ai-pm-skills.md)

- LLM inference cost monitoring ~ → ✓ (`load_cost_model.md`)
- LLM vs. traditional ML tradeoff decision-making ~ → ✓ (`load_cost_model.md` §4)
- Production quality monitoring for AI (reinforce, already ✓) — `dashboard/app.py`
- Full-trace observability for agent decisions (reinforce, already ✓) — `dashboard/app.py`
- GDPR + AI Act compliance integration ~ → ✓ (`compliance_memo.md`)
- Enterprise reliability, security, privacy, compliance ~ → ✓ (`compliance_memo.md`,
  `load_cost_model.md` §3)
- Build vs. buy evaluation for AI/automation solutions ✗ → ✓ (`build_vs_buy_memo.md`)
