# Compliance-by-Design Memo — QApply CV Generation Pipeline

**Scope and disclaimer**: this is an engineering/product compliance-readiness assessment, not
legal advice. It identifies real gaps observed in the actual system and proposes concrete
engineering fixes. Every "GDPR/AI Act requires X" claim should be confirmed with qualified legal
counsel before being treated as a compliance sign-off — the goal here is to make sure the
*engineering* side is ready for that legal review, not to replace it.

**Sources**: `qapply-eval/docs/qapply_context.md` (real production architecture), direct inspection
of the live LangSmith `Qapply` project (this project's own observability dashboard), and a repo
search confirming **no privacy policy, consent flow, or retention documentation currently exists
anywhere in the codebase** — that absence is itself the first finding below, not an assumption.

**Important correction on the data itself**: the traces inspected are `qapply-eval`'s own test
dataset runs, not live production traffic. Per that project's design (`dataset/items.jsonl`,
described in its `portfolio_extract.md`), identity fields (name, email, phone) were replaced with
dummy values before any eval run — visible directly in the trace content itself (e.g.
`anna.keller.eval@example.com`, a placeholder phone number). Only the underlying work-experience
narrative is real, and only for 2 of the 7 dataset items (anonymized real production extracts); the
other 5 are fully synthetic stress cases engineered to exercise specific failure modes. So **no
traceable individual's real contact information is actually exposed in what this session
inspected.**

That correction changes the *severity* of what's below, but not the *shape* of the underlying gap:
the pipeline code and LangSmith configuration have **no technical control** (no redaction, no
retention policy) that would prevent real PII from being logged and retained indefinitely — the
data happening to be safe today is a property of the eval dataset's design choice, not of anything
the system itself enforces. The moment this same LangSmith project (or the same tracing pattern)
is pointed at live production traffic carrying real users' CVs, the identical architecture would
retain real name/email/phone/employment-history data indefinitely with no expiry and no redaction.
**Safe by accident of test-data choice, not safe by design** is itself a compliance-readiness
finding worth stating plainly — it's the difference between "we have a policy" and "we haven't
needed one yet."

## 1. What personal data actually flows through the pipeline, and where it goes

From `qapply_context.md` and direct trace inspection, a single CV-generation call sends:

- **Full CV content**: name, email, phone, LinkedIn/GitHub URLs, work authorization status,
  complete employment history (employer names, dates, achievements), education, languages —
  i.e., a full personal and professional dossier, verbatim (in the eval dataset inspected here,
  identity fields are dummy values by design; in live production, per `qapply_context.md`, this
  would be a real user's actual details).
- **The target job description and company name.**

This data currently touches four third parties, only one of which is scoped for retention today:

| System | Role | Data retention today |
|---|---|---|
| **OpenAI** (`gpt-5-mini`) | Processes CV + JD to generate/structure the CV | Not explicitly configured by this project — defaults to OpenAI's standard API retention (typically ~30 days for abuse monitoring, no training on API data by default) unless the organization has requested zero-data-retention. **Not verified as configured either way for this org.** |
| **Supabase** | Live product's database + edge functions | Out of this project's scope to inspect directly, but per `qapply_context.md` this is where user accounts and generated packages persist. **No retention policy documented.** |
| **LangSmith** | Full trace logging (this project's own dashboard reads from it) | **Confirmed no retention limit or redaction control exists in the pipeline/config.** This session's traces happen to hold only dummy identity fields (by eval-dataset design, not by any system control) — but nothing in the code would prevent the same unredacted, indefinite retention if pointed at real user traffic. |
| **Resend** | Transactional email delivery | Out of scope to inspect; email content (notification, not necessarily the CV itself) passes through here. |

**Finding #1 (real gap, not a hypothetical control)**: there is no redaction or retention mechanism
on LangSmith trace data anywhere in the pipeline. Today's traces are low-risk only because they're
test fixtures with dummy identities — that's incidental, not protective. If this same
project/pattern were ever pointed at live production traffic, real name/email/phone/employment
history would be retained indefinitely with no expiry, readable by anyone with dashboard/API
access. This is the single highest-priority gap this memo surfaces: not a live breach today, but a
missing control that would become one the moment real data flows through it.

## 2. Legal basis and consent

**Finding #2**: no consent flow, privacy policy, or legal-basis documentation exists anywhere in
the codebase or its context docs. This isn't a design choice recorded anywhere — it's simply
absent, which for a product processing full CVs (which can incidentally reveal age via graduation
dates, nationality via work authorization, disability/family status via career gaps, etc.) is a
gap that needs closing before any claim of GDPR readiness is credible.

Recommended legal basis (for counsel to confirm, not to treat as decided): **contractual
necessity** — generating a tailored CV is the core service the user signs up for, so processing
their CV content is necessary to perform that contract, similar to how a payroll processor doesn't
need separate consent to process salary data to run payroll. This is likely cleaner than relying on
consent, which is revocable at any time and would require a defined mechanism to actually stop and
purge processing on withdrawal (which doesn't exist today — see §3).

Regardless of legal basis chosen, the product currently has **no visible disclosure** to the user
that their CV is sent to OpenAI (a US-based subprocessor) for processing. A GDPR-compliant privacy
notice needs, at minimum: what data is collected, which third parties process it (name them:
OpenAI, Supabase, LangSmith, Resend), the legal basis, and retention periods once those are set per
§3.

## 3. Retention policy (recommended, not yet implemented anywhere)

No retention policy exists in any system today. Recommended starting points, for the user/team to
confirm as product decisions rather than treating these numbers as legally mandated:

- **LangSmith traces**: this is the most urgent one to fix given Finding #1. Recommend either (a)
  configuring a retention/TTL policy in LangSmith's project settings so traces auto-expire (e.g.
  30-90 days), or (b) if longer retention is needed for debugging, redacting CV PII fields
  before they're logged (LangSmith supports redaction via custom `traceable` wrappers) so traces
  keep operational value (latency, errors, stage-level structure) without holding a live copy of
  every user's personal data indefinitely.
- **Supabase (live product data)**: retention should be tied to account lifecycle — e.g., purge
  generated CV/job-match data N days after account deletion, not indefinitely. This needs
  definition by whoever owns the live Supabase schema (out of this project's access).
- **OpenAI**: verify (via OpenAI's admin/organization settings, visible under
  Data Controls) whether zero-data-retention is enabled for this API key. If not, the default
  ~30-day retention for abuse monitoring should be explicitly documented as an accepted
  subprocessor retention window in the privacy notice, not left unstated.

## 4. Data subject rights readiness (access / erasure requests)

If a user asked "delete all my data" today, the honest answer is: **there is no defined process to
do this across all four systems.** Supabase deletion alone (if it exists) wouldn't touch LangSmith
traces, which — per Finding #1 — currently hold a durable copy of the same CV content outside the
primary database. This is the practical consequence of Finding #1: it's not just a retention gap,
it's an erasure-request gap, since deleting a user's record in the "real" database wouldn't
actually remove their data from the system as a whole.

Recommendation: any retention fix in §3 for LangSmith should be designed so a user-initiated
deletion request can also purge or anonymize their specific traces, not just rely on time-based
expiry.

## 5. EU AI Act applicability (reasoned analysis, not a legal determination)

The AI Act's high-risk classification for HR/recruitment AI (Annex III) is written for
**employer-side** tools — "AI systems intended to be used for recruitment or selection of natural
persons... to analyse and filter job applications, and to evaluate candidates." QApply generates
and tailors a CV *for the candidate*, and does not filter, score, or select candidates on behalf of
an employer. On a plain reading, **QApply's CV generation likely falls outside this high-risk
category** — but this is exactly the kind of boundary call that should be confirmed with counsel,
not assumed, especially if QApply's scope ever expands toward employer-facing features (e.g.
candidate scoring) in the future.

Even outside the high-risk tier, the AI Act's **transparency obligations (Article 50)** are worth
considering: content that is AI-generated or manipulated may require disclosure that it was
AI-generated. Since QApply generates a document the user then presents to a third party (an
employer) as their own CV, there's a reasonable argument the *user* should be clearly informed
their CV was AI-generated/tailored (which they already know, being the one who requested it) — the
more open question is whether any disclosure obligation extends to the employer receiving that CV.
This is a genuine open legal question, not one this memo can resolve — flagging it for counsel
review rather than guessing.

## 6. Explainability and audit trail

This is the one area where the project is already in reasonable shape, and it's worth stating
plainly rather than only listing gaps: this project's own observability dashboard
(`dashboard/app.py`), built for workstream 2, already provides:

- A full audit trail of every generation run (LangSmith tracing, already in place).
- Decision-node drill-down — the actual stage1 free-text output and stage2 structured output for
  any specific run, answering "what did the agent actually produce and why" for any given CV.
- Error/failure-mode visibility down to the specific validation error (e.g. the real `skills` field
  cap violations surfaced during this project) with full traceback access.

This genuinely satisfies a real chunk of "explainability of generation decisions" and "audit trail
requirements" from the original brief — the gap isn't building explainability tooling from scratch,
it's that the same data store providing this explainability (LangSmith) is also the uncontrolled
PII retention problem in Finding #1. Fixing §3's redaction/retention recommendation needs to
preserve this audit-trail value (keep stage names, error types, latency, structure) while removing
the raw PII currently sitting alongside it.

## 7. Summary of findings and priority

1. **(Highest priority, real gap — not a live breach today)** No redaction or retention control
   exists for LangSmith trace data. Today's traces are low-risk only because they're test fixtures
   with dummy identities, by the eval dataset's design, not because the system enforces anything —
   fix via redaction and/or a TTL policy before this same pattern ever touches real production
   traffic.
2. **(High priority, real, confirmed)** No privacy notice, consent flow, or subprocessor disclosure
   exists anywhere in the product today.
3. **(High priority)** No defined data-subject erasure process spanning all four systems
   (Supabase, LangSmith, OpenAI, Resend).
4. **(Medium priority, legal judgment call)** EU AI Act high-risk classification is likely "no" for
   the current candidate-facing scope, but needs counsel confirmation, especially given the
   Article 50 transparency-obligation question in §5.
5. **(Reinforce, don't rebuild)** Explainability/audit-trail tooling is in genuinely good shape via
   the LangSmith-backed dashboard — the fix is scoping what that same data store retains, not
   building new explainability infrastructure.
