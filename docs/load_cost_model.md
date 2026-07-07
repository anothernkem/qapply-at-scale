# Load & Cost Model — QApply CV Generation Pipeline at ~10,000 CVs/day

Every number below is pulled from real data: the live LangSmith project `Qapply` (via the
observability dashboard's queries) for cost/latency/tokens, and the user's actual OpenAI
organization limits (checked 2026-07-08) for rate limits. Sample size is small (9 `prompts.v2`
pipeline runs, 18 total) — this is a directionally sound model, not a statistically tight one, and
should be re-run once real production volume exists.

## 1. Real per-call baseline (prompts.v2, current shipped version)

| Metric | Mean | p95 |
|---|---|---|
| Cost per pipeline call | $0.01098 | $0.01465 |
| Tokens per pipeline call | 8,411 | 11,508 |
| Latency per pipeline call | 60.5s | 76.4s |

Cost splits almost evenly across the two LLM stages — stage1 (free-text generation) averages
~$0.00526/call, stage2 (structuring into schema) averages ~$0.00470/call. That near-even split
matters later (see §4).

## 2. Cost at 10,000 CVs/day

- **Mean case**: 10,000 × $0.01098 ≈ **$109.80/day ≈ $3,294/month** (30-day month).
- **p95-weighted worst case** (if a disproportionate share of jobs hit the complexity that drives
  p95 cost): 10,000 × $0.01465 ≈ **$146.50/day ≈ $4,395/month**.
- Realistic range to budget against: **$3.3k–$4.4k/month** in raw OpenAI spend at this volume,
  before any infra/hosting cost for the pipeline itself.

## 3. Where it actually breaks first

The user's OpenAI organization limits for `gpt-5-mini`: **500,000 TPM, 500 RPM**.

Two ceilings exist; only one binds:

- **RPM ceiling**: each pipeline call makes exactly 2 LLM requests (stage1 generate, stage2
  structure). At 500 RPM, that's a ceiling of **250 pipeline calls/minute**.
- **TPM ceiling**: at a mean 8,411 tokens/call, 500,000 TPM ÷ 8,411 ≈ **59.4 pipeline calls/minute**.

**TPM is the binding constraint, not RPM** — the pipeline runs out of token budget more than 4x
before it runs out of request budget. This is the first concrete answer to "where does it break":
not request volume, but token volume per call, driven mostly by how verbose the two LLM stages are
per CV.

- Theoretical sustained ceiling: 59.4 calls/min × 1,440 min/day ≈ **85,600 CVs/day** if load were
  perfectly smoothed across 24 hours — well above the 10,000/day target.
- **But real traffic isn't smooth.** 10,000/day averaged evenly is only ~6.9 calls/minute — far
  under the ceiling — so the risk isn't daily volume, it's **burst concentration**. If usage
  concentrates into business hours (a common pattern for a job-search tool) or spikes around
  specific windows (e.g. Monday mornings, post-layoff-news traffic), a burst of roughly **60+
  concurrent calls/minute** starts hitting 429 rate-limit errors on tokens, regardless of total
  daily volume being well under budget.
- **Concurrency needed to safely saturate that ceiling** (using p95 latency, since a request in
  flight occupies a "slot" for its full duration): 59.4 calls/min × (76.4s ÷ 60) ≈ **~76 pipeline
  calls in flight simultaneously**. Above that concurrency, more parallel workers don't buy more
  throughput — they just queue behind the same TPM budget or get throttled.

**Practical implication**: the pipeline needs a request queue with backpressure (not
unbounded worker concurrency) once concurrent in-flight calls approach ~75, and cost/latency
monitoring should track *per-minute burst rate*, not just daily totals — daily totals look
completely safe at 10k/day (11.7% of theoretical ceiling) while still being able to 429 during a
short burst.

## 4. Frontier-model-vs-cheaper-model tradeoff

Stage1 (free-text generation) and stage2 (structuring into the Pydantic `CV` schema) cost almost
the same today (~$0.0053 vs ~$0.0047/call) — but they are not the same *kind* of task:

- **Stage1 must stay on a frontier-quality model.** It's genuinely generative — rewriting a
  person's CV into tailored prose that reads as professional and truthful is exactly the task
  frontier models are worth paying for. Degrading this stage risks the trust/quality regressions
  the eval engine project was built to catch.
- **Stage2 is a much better candidate to move off the frontier model.** It isn't creative — it's
  extracting/restructuring content stage1 already produced into a fixed schema
  (`agent/schema.py`'s `CV` model), which is closer to a classification/extraction task than a
  generation task. It currently costs nearly as much as stage1 despite being the narrower job.
  Moving stage2 to a smaller/cheaper model (e.g. a `-nano`/`-mini`-tier model one step down, or a
  cheaper provider) is a strong, low-risk candidate: the same schema-validation safety net
  (`agent/chain.py`'s `with_structured_output`) that catches malformed output today would catch a
  cheaper model's mistakes too, so downgrading is testable via the exact same go/no-go gate
  (`docs/go_no_go.md`'s format-integrity hard gate) already proven out in `qapply-eval`.
- **Side benefit**: since stage2 is responsible for roughly half the tokens/call, a cheaper/smaller
  model there would likely also reduce tokens-per-call (different models tokenize and respond at
  different verbosity), directly raising the TPM-bound throughput ceiling from §3 — cost reduction
  and scale headroom improve together, not as a tradeoff against each other.

## 5. Assumptions to revisit before treating this as final

- Sample size is 9 (`v2`) / 18 (all) pipeline runs — real production data at any meaningful volume
  should replace these means/percentiles.
- Traffic burst pattern (business-hours concentration, launch-day spikes, etc.) is asserted as
  plausible, not measured — QApply doesn't have real production usage data yet to confirm actual
  burst shape.
- OpenAI limits are a point-in-time read of the account's current tier (2026-07-08) — these change
  with usage tier upgrades and should be re-checked before this doc is used to size infrastructure.
- Cost figures are OpenAI API spend only — they exclude hosting, queueing infrastructure, and
  engineering time to build the backpressure/queueing system §3 recommends.
