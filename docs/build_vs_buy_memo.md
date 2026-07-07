# Build vs. Buy Memo — QApply CV Generation Pipeline

**Framing the actual decision**: this isn't "should QApply have a resume tool at all" — it's whether
QApply's core CV-tailoring engine should stay a custom-built LangChain/OpenAI pipeline (current
state) or be replaced/supplemented by a third-party service. Pricing below comes from a live web
search of third-party review/aggregator sites (not official vendor pricing pages), so treat figures
as directionally accurate and verify directly with any vendor before a final commercial decision.

## 1. There is no direct "buy" substitute for the core capability

The market splits into two categories, and neither one actually replaces what QApply's pipeline
does:

**Consumer ATS-optimization subscriptions** (Jobscan $49.95/mo, Teal $29/mo, Rezi $29/mo) are
direct-to-consumer web apps, not embeddable infrastructure — there's no API to integrate them into
another product. "Buying" here would mean directing QApply users to a separate third-party product
they'd need their own subscription for, which breaks QApply's core value proposition (an integrated
"matched jobs + tailored CV" package delivered automatically) and adds a second monthly cost the
user pays out of pocket, on top of QApply.

**B2B resume-parsing APIs** (Affinda, RChilli, Sovren/Textkernel) are embeddable and priced
per-call ($0.05-$0.50/parse depending on provider and volume tier) — but they solve **parsing**
(extracting structured fields from an existing document), not **tailoring/generation** (rewriting a
CV's content to match a specific job description). This is the same distinction as this project's
own pipeline's stage1 vs. stage2 (see `docs/load_cost_model.md` §4): these vendors are a possible
substitute for stage2 (structuring), not stage1 (generation) — nobody sells "rewrite this person's
CV to better match this job" as an API product.

**Conclusion**: there is no off-the-shelf way to buy QApply's actual core differentiator (tailored
generation). Any buy option is at most a partial substitute for one internal stage, not the product.

## 2. Cost comparison on the one piece that is comparable (stage2 structuring)

This is where real numbers make the case sharper than a generic build-vs-buy argument:

| Option | Cost per call |
|---|---|
| Current custom stage2 (LLM structuring, real data from `Qapply` LangSmith project) | **~$0.0047** |
| Off-the-shelf parsing API (Affinda/RChilli/Sovren, 2026 public pricing) | **$0.05 - $0.50** |

**Buying the closest available substitute for stage2 would cost roughly 10x-100x more per call**
than the current custom implementation already costs. This isn't a close call, and it directly
undercuts the intuitive "just buy the boring parsing part" argument — the boring part is also the
cheap part, because it's already running on a cheap-relative-to-frontier model doing a narrow task.
(Note: this doesn't mean stage2 is already optimally priced — `load_cost_model.md` §4 separately
recommends moving stage2 to an even cheaper LLM tier, which would widen this gap further in
build's favor, not narrow it.)

## 3. Control and iteration speed (demonstrated, not theoretical)

This project's own history is the evidence here, not a hypothetical: the eval engine
(`qapply-eval`) found a systemic format-integrity bug (71% pass rate), shipped a single targeted
prompt fix, and proved it with before/after metrics (100% pass rate) — entirely because the team
owns the prompt, the schema, and the pipeline code. Buying a third-party service removes every one
of those levers: no access to the prompt driving quality, no ability to gate a change against a
custom eval suite before shipping it, and any fix depends on the vendor's roadmap and priorities,
not QApply's. The go/no-go framework (`qapply-eval/docs/go_no_go.md`) and the observability
dashboard (this project's workstream 2) are only possible because the pipeline is owned code — both
would be unbuildable against a third-party black-box API.

## 4. Data sovereignty and compliance (buying adds risk here, doesn't remove it)

This project's compliance memo (`docs/compliance_memo.md`) already found real gaps in the current
custom pipeline (unredacted CV PII sitting in LangSmith traces with no retention limit). It's
tempting to assume buying offloads that risk to a vendor with presumably more mature compliance
infrastructure — but that assumption doesn't hold up on inspection:

- Every "buy" option, consumer or B2B, is **another subprocessor** receiving full CV content (name,
  contact details, employment history) — it adds to the data-flow map in the compliance memo, it
  doesn't shrink it.
- The B2B parsing vendors most likely to have enterprise-grade data-processing agreements
  (Textkernel/Sovren) are also the ones with **no public pricing, sales-gated** — meaning any real
  evaluation of their compliance posture requires a sales conversation and contract review, not a
  quick integration decision.
- Buying does not remove the need to fix Finding #1 from the compliance memo (LangSmith retention)
  regardless of what happens with stage2 — that's an existing-system fix either way.

**Net**: buying doesn't reduce compliance work, it adds a vendor data-processing-agreement review
on top of the fixes already needed.

## 5. Recommendation

**Build (continue the custom pipeline).** The case holds on every axis examined, not just one:

1. No vendor sells the actual core capability (tailored generation) — buy isn't a full substitute
   at any price.
2. On the one piece that is comparable (structuring), buying costs an order of magnitude more per
   call than the current custom cost, with room to widen further via the cheaper-model move
   already recommended in the load/cost memo.
3. Control and iteration speed aren't hypothetical benefits — they're what produced the eval
   engine's documented 71%→100% fix, which wouldn't have been possible against a third-party API.
4. Buying adds a subprocessor to an already-open compliance gap rather than closing it.

The one condition that would flip this recommendation: if QApply's volume grew large enough that
stage2 structuring alone justified a dedicated, SLA-backed parsing vendor for reliability reasons
unrelated to cost (e.g. offloading infrastructure operations) — but at today's real per-call
economics, that trade isn't there yet.

Sources:
- [Is Jobscan Worth It? A 2026 Pricing Teardown](https://www.atsresumeai.com/compare/is-jobscan-worth-it)
- [AI Resume Builders Tested 2026: Jobscan, Teal, Rezi Review](https://atsverification.com/blog/ai-resume-builders-tested-2026/)
- [Best AI Resume Builders 2026: Pricing & ATS Compared](https://resufit.com/blog/best-ai-resume-builders-2026-pricing-features-ats-comparison/)
- [Jobscan Pricing in 2026: Plans and Value](https://pitchmeai.com/blog/jobscan-pricing-plans)
- [Resume Data API: Best Parsing & Matching Providers (2026)](https://resumeoptimizerpro.com/blog/best-resume-api-providers-compared)
- [Best Resume Parser APIs in 2026: Features, Pricing](https://resumesparser.com/blog/best-resume-parser-api-2026)
- [Affinda Resume Parser Pricing & Accuracy (2026)](https://cvparserpro.com/compare/affinda-alternative)
