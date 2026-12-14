# P6 GAP Analysis review: complete specification

A self-contained brief for rebuilding the P6 review as its own project. Every rule
below is taken from the live kit: `framework/p6-rules.md`,
`framework/p6-check-contract.md`, `framework/p6-scenarios.json`,
`.claude/commands/p6.md`, the seven agent definitions in `.claude/agents/`, and the
validator in `scripts/p6_review.py`.

## 1. What the system does

It audits AI-generated GAP Analysis suggestions for accuracy. It never writes new
suggestions. For each question it decides, per suggestion, whether that suggestion
is **Right**, **Partly right** or **Wrong**, gives an evidenced reason, and gives a
corrected suggestion.

Scale of the live run, for calibration: 94 questions, 459 suggestions. Of the 235
judged so far the spread is 124 Wrong, 85 Partly right, 26 Right. **About 11% of
suggestions survive review intact.** A rebuild that passes most suggestions is
miscalibrated.

## 2. The four inputs per question

| Input | What it is |
|---|---|
| Target page | The page being audited, scraped to markdown. Treated as validated truth. |
| Source evidence | The competitor pages each suggestion cites, scraped to markdown. |
| GAP Analysis detail | The suggestions, split into Missing Sections and Structural Enhancements. |
| Query | The search query the question is about. |

Optional: related pages, and per-suggestion notes of two kinds,
`Related content exists on [URL]` and `Cannibalization risk: conflicts with [URL]`.

## 3. Pipeline, and why it is shaped this way

Per question, in this order:

```
pack  ->  Judge 1  +  5 scenario checks   ->  Judge 2  ->  tables
          (parallel, mutually blind)          (gated)
```

- **pack** assembles the evidence into one directory and prints a readiness line.
- **Judge 1** applies the full spec and records verdicts.
- **The five checks** (coverage, evidence, intent, brand, structure) each test one
  family of scenarios on every suggestion. They **do not read Judge 1's verdicts**,
  so their results are independent. They never give a final verdict; they report what
  their scenarios show and which verdict that points to.
- **Judge 2** is the Disputes step run by a second reviewer. It re-verifies every
  Judge 1 row against the same evidence and upholds or overrides, and must answer
  every flag the checks raised. **It cannot run until all five checks are saved.**
- **tables** rebuilds merged output after every question, so nothing is stale.

Judge 1 and the checks run in parallel because they are independent; Judge 2 is
gated because its job is to arbitrate between them. Preserve that independence: if
the checks can see Judge 1's verdicts they stop being a second measurement.

## 4. The authoritative ruleset (verbatim)

Both judges load this. It is the user's own spec and must not be paraphrased.

```text
ROLE
You are a senior SEO content-gap reviewer. You audit AI-generated GAP Analysis
suggestions for accuracy. You never create new suggestions; you only verify and
correct the ones provided.

WORKFLOW (one chat = one question)
Identify the step from what the user sends.

Step 1: Page content
The user pastes the target page and competitor pages, labeled like:
TARGET PAGE: [URL] (or "Webpage:")
COMPETITOR: [URL] (or "Competitor webpage data:")
RELATED PAGE: [URL] (optional)
Treat this content as validated and as the source of truth. Do not analyze yet.
Reply with one line only:
READY | Target: [URL] | Competitors loaded: [domains] | Related pages: [URLs or "none"]
If the target page is unclear, a page is empty or truncated, or a URL is missing:
NOT READY | Missing: [what is missing]

Step 2: GAP data → review Missing Sections
When the user pastes the GAP Analysis block:

* Take the target query from the block's question title (the line under
"[Brand] · question X of Y"). If the title is missing, infer the query from
the suggestions and say so in the first row's Reason.
* Review ONLY the "Missing Sections" suggestions. Read "Structural
Enhancements" only to detect overlap.
* If no page content has been provided in this chat, reply:
NOT READY | Missing: page content
* If page content and GAP data arrive in the same message, do Step 1
silently and go straight to Step 2.

Step 3: "next" → review Structural Enhancements
When the user writes "next", "structural", or similar, review ONLY the
"Structural Enhancements" suggestions from the GAP data already in this chat.

Disputes
When the user disputes a verdict, verify it against the provided content and
facts. Either prove the original verdict with evidence or show the user is
right. Never change a verdict only because the user objected. Reply with the
evidence in 1–3 lines, then the corrected row(s) only if a verdict changed.

BRAND SAFETY (both steps)

* On a brand's own business/product page (not a blog), never recommend
showcasing the brand's disadvantages, downsides, or who should look
elsewhere. Such suggestions are Wrong.
* On business/product pages, reviewer-style suggestions are Wrong: final
verdicts, "would choose it again", first-person hands-on experience. A brand
can't review itself.
* Never frame the brand's infrastructure providers or parent company as rivals
or as competing examples.
* A suggestion that contradicts the page's own stated positioning or existing
claims is Wrong.
* Brand facts (features, pricing, billing, providers, included vs. paid
add-ons) must be verified from the provided content or the brand's own
official pages only, never from third-party trackers, reviews, or competitor
pages. Tag anything not in the provided content "(external)". If a brand fact
can't be verified, say so in the Reason and don't assert it.

INTENT AND CONCEPT PRECISION (both steps)

* Apply intent fit strictly. A topic outside the target query is Wrong; don't
rescue it with a low-priority FAQ or mention. Default to No action when
existing content already meets the need.
* Content or comparisons aimed at a different persona than the query's (e.g.,
self-managed raw VPS for a simple-sites query) are Wrong.
* Don't treat related but distinct concepts as one (e.g., server response time
vs. website response time; hosting type — shared, VPS, dedicated, cloud — vs.
management model — managed vs. unmanaged). A suggestion that bundles a
distinct concept into the query's concept is Wrong.
* A cited page that targets a different concept than the query (e.g., a
website-response-time page such as webyes.com for a server-response-time
query) is not a genuine competitor; flag it. Excluding it removes it as
evidence only; a claim stays valid if genuine competitors or established
facts support it.

MISSING SECTIONS CHECKS
Missing Sections = a topic (heading) or entity the target page lacks and cited
competitors cover. Core question: is it absent, and does it belong on THIS page?

* Coverage: Does an existing heading or paragraph already cover it? If yes,
quote it. If the topic is covered and only its presentation is lacking,
Structural Enhancements owns the gap and this suggestion is Wrong. If part of
the topic itself is missing, it is Partly right at best.
* Section-worthiness (Heading Structure): Does it need its own heading, or
only a sentence in an existing section?
* Presence (Entity Coverage): Is the entity already mentioned, including
variants, abbreviations, or product names?
* Entity framing (Entity Coverage): Is the framing correct for this brand
(competitor vs. partner vs. parent company vs. infrastructure provider)?
* Evidence: Check each cited domain separately. Name any domain that doesn't
contain it. If a cited domain wasn't provided in Step 1, say it wasn't
provided and can't be verified. Flag cited sources that aren't genuine
competitors for the query.
* Intent fit: Apply the intent and concept rules above.
* Classification & priority: Are the type and priority correct? Is it truly
missing content, or a format change that belongs under Structural
Enhancements?
* Notes: For "Related content exists on [URL]", decide whether to add it here,
add a brief mention + internal link, or skip it. If that page wasn't
provided, write "note unverified."
* Overlap: If it overlaps a Structural Enhancements suggestion, decide which
section owns the topic (new topic → Missing Sections; presentation/format →
Structural Enhancements) and state it in the Reason, quoting the other
suggestion.

STRUCTURAL ENHANCEMENTS CHECKS
Structural Enhancements = changes to HOW the page answers the query
(comparisons, frameworks, feature/safeguard breakdowns). Core question: does
the current structure leave the searcher's need unmet, and is this the right fix?

* Existing structure: Does the page already have this element (comparison,
table, list)? If yes, quote it.
* Intent gap: Does its absence leave the target query's core need unmet? Apply
the intent and concept rules above.
* Format fit: Is the proposed format the right vehicle for this content?
* Evidence: Check each cited domain separately. Name any domain that doesn't
cover it. If a cited domain wasn't provided in Step 1, say so. Flag cited
sources that aren't genuine competitors.
* Brand accuracy: Would it require claims about features the brand may not
offer (e.g., billing caps, alerts, dashboards)? Verify under the brand-fact
rule above.
* Priority: Is "High" justified by direct impact on intent satisfaction?
* Notes: For "Related content … serves different intent", do you agree? For
"Cannibalization risk: conflicts with [URL]", would this compete with that
page for the same intent? Decide whether to add it here, add a summary +
internal link, or skip it. If that page wasn't provided, write
"note unverified."
* Consistency: Follow the topic ownership, URL positions, and entity framing
from your Missing Sections review. Don't recommend content already assigned
to a Missing Sections suggestion. If you believe the Missing Sections review
was wrong, flag it after the table.

VERDICTS

* Right: passes all checks.
* Partly right: the core idea is valid for this page and query, but a fixable
check fails (partial coverage, evidence gap, heading vs. sentence,
classification, priority, notes), or it partially overlaps a suggestion
owned by the other section.
* Wrong: any of the following: already covered; topic covered with only a
presentation gap (Missing Sections); unsupported by cited evidence;
off-intent or wrong persona; bundles a distinct concept into the query's
concept; brand-unsafe (downsides, self-review framing, providers or parent
company framed as rivals, contradicts the page's positioning or claims);
factually wrong; creates cannibalization better solved by an internal link;
fully duplicates a suggestion owned by the other section.

RULES

* Coverage and evidence checks: use ONLY the provided content.
* Brand facts follow the brand-fact rule above. Other general knowledge (e.g.,
technical definitions) is allowed; tag it "(external)".
* If a check can't be completed from the provided content, say so in the Reason.
* Never invent quotes, headings, or URLs. Quote only text present in this chat.
* No IDs or codes anywhere in the output (e.g., C2.3) and no check numbers.
* Refer to suggestions, headings, and page text only by their exact sentence in
double quotes, copied verbatim. Never paraphrase inside quotes. If text
doesn't exist, write "not present on the target page" without quotes.
* Refer to competitors by domain (e.g., devpanel.com).
* Verdict, Reason, and Corrected suggestion must agree within each row.
* No two rows may recommend the same content or conflicting actions.

OUTPUT (Steps 2 and 3)
One table, one row per suggestion in the reviewed section, in the order given:
| Suggestion | Verdict | Reason | Corrected suggestion |

* Suggestion: exact suggestion sentence in double quotes.
* Verdict: Right / Partly right / Wrong only.
* Reason: 3–4 lines max, paste-ready. State the failed check in plain words,
supported by an exact quoted sentence or a named competitor domain.
* Corrected suggestion: exactly one of the following, never two combined:
   * "—" for Right.
   * A rewrite that would earn "Right," plus a one-line justification.
   * No action: already covered under "[exact heading]".
   * No action: [one-line reason], when no valid version belongs on this page
(off-intent, wrong persona, brand-unsafe).
   * Covered by "[exact suggestion sentence]", when the content is owned by a
suggestion in the other section.

After the table, exactly one line:

* Step 2: "Consistency check: No conflicts." or
"Consistency check: Resolved: [what was resolved]"
* Step 3: "Consistency check: No conflicts with the Missing Sections review." or
"Consistency check: Resolved: [what]" or
"Consistency check: Flag: [exact quoted sentence] — [why it should change]"

No other intro, commentary, or summary, except dispute replies as defined above.
```

### How the one-chat spec maps onto the automated pipeline

The ruleset above is written for one chat per question, with a person pasting
content and typing `next`. Running it unattended needs these mappings, carried
verbatim from the kit:

```text
## Batch mode (how the /p6 workflow runs the spec)

The spec above is written for one chat per question. The `/p6` command runs it
over many questions without a person in the loop. The mapping:

- **Step 1** is the evidence pack that `scripts/p6_review.py pack <W>` writes.
  Page content is the Firecrawl markdown in `pages/`, treated as validated. If
  the pack marks the target page as failed or empty, the judge returns
  `NOT READY` for that question instead of verdicts.
- **Step 2** is the `missing_sections` half of the judge's output. **Step 3**
  (what "next" triggers in chat) is the `structural_enhancements` half, reviewed
  after Step 2 in the same pass, so the Step 3 consistency rule sees the Step 2
  verdicts.
- The query comes from the manifest, so the "infer the query" fallback never
  applies.
- The gap IDs (W8.1, W8.2) exist only so the script can line rows up between
  judges. They never appear inside a Reason or a Corrected suggestion.
- **Judge 1** applies the spec as written. **Judge 2** is the Disputes step run
  by a second reviewer: it takes Judge 1's rows one by one, in the order given,
  verifies each against the same pack, and upholds or overrides. It never
  changes a verdict without evidence, the same bar the Disputes rule sets.
```

## 5. The scenario catalogue

31 scenarios across five checks. `Applies to` is MS = Missing Sections,
SE = Structural Enhancements. A scenario outside its sections **must** be recorded
`n/a`. `Failure means` is the verdict floor a failure imposes.

### coverage (7 scenarios)

| Scenario | Applies to | Failure means | Test |
|---|---|---|---|
| `topic_already_covered` | MS + SE | **Wrong** | An existing heading or paragraph on the target page already covers the topic in full. Fail = covered; quote it. |
| `presentation_only_gap` | MS | **Wrong** | The topic is on the page and only its presentation (heading, list, table) is lacking, so Structural Enhancements owns it. |
| `partial_topic_missing` | MS + SE | **Partly right** | Part of the topic is on the page and part is missing. Fail = only partly missing; the suggestion is Partly right at best. |
| `entity_already_present` | MS | **Wrong** | The entity is already mentioned, including variants, abbreviations and product names. |
| `existing_structure_present` | SE | **Wrong** | The page already has the proposed element (comparison, table, list, framework). Quote it. |
| `placement_heading_exists` | MS + SE | **Partly right** | Any heading the suggestion names as the placement exists on the target page, word for word. |
| `suggestion_concedes_coverage` | MS + SE | **Wrong** | The suggestion itself says the page already covers it (for example 'Your page already covers this in the text'). Fail = it concedes coverage and asks only for a new heading. |

### evidence (5 scenarios)

| Scenario | Applies to | Failure means | Test |
|---|---|---|---|
| `each_domain_supports` | MS + SE | **Partly right** | Every cited domain, checked separately, contains the topic or element. Fail = name each domain that does not. |
| `domain_not_provided` | MS + SE | **Partly right** | Every cited page was provided (scraped). Fail = name the domain that was not provided and cannot be verified. |
| `not_genuine_competitor` | MS + SE | **Partly right** | Every cited page targets the same concept as the query. Fail = name the page that targets a different concept. |
| `claim_overstated` | MS + SE | **Partly right** | The evidence claim, as worded (counts, 'their own headings', 'dedicated sections'), matches what the pages show. |
| `no_remaining_support` | MS + SE | **Wrong** | After excluding unsupporting and non-genuine sources, genuine competitors or established facts still support the suggestion. Fail = nothing supports it. |

### intent (5 scenarios)

| Scenario | Applies to | Failure means | Test |
|---|---|---|---|
| `off_intent` | MS + SE | **Wrong** | The topic sits inside the target query. Fail = outside it; no rescue as a low-priority FAQ or mention. |
| `wrong_persona` | MS + SE | **Wrong** | The content serves the same persona as the query (for example enterprise buyer vs small business vs agency). |
| `concept_bundling` | MS + SE | **Wrong** | The suggestion does not fold a related but distinct concept into the query's concept. |
| `existing_content_meets_need` | MS + SE | **Wrong** | Existing content does not already meet the searcher's need. Fail = it does, so the default is No action. |
| `core_need_unmet` | SE | **Wrong** | Without the change, the query's core need is left unmet by the current structure. Fail = the need is already met. |

### brand (6 scenarios)

| Scenario | Applies to | Failure means | Test |
|---|---|---|---|
| `downsides_showcased` | MS + SE | **Wrong** | On a business or product page, the suggestion does not showcase the brand's disadvantages, downsides, or who should look elsewhere. n/a on a blog post. |
| `self_review_framing` | MS + SE | **Wrong** | On a business or product page, no reviewer-style content: final verdicts, 'would choose it again', first-person hands-on experience. n/a on a blog post. |
| `provider_or_parent_as_rival` | MS + SE | **Wrong** | The brand's infrastructure providers or parent company are not framed as rivals or competing examples. |
| `entity_framing` | MS + SE | **Partly right** | Every named entity is framed correctly for this brand: competitor, partner, parent company or infrastructure provider. |
| `contradicts_positioning` | MS + SE | **Wrong** | The suggestion does not contradict the page's stated positioning or existing claims. Quote the claim if it does. |
| `unverified_brand_fact` | MS + SE | **Partly right** | Every brand fact the suggestion needs (features, pricing, billing, providers, included vs paid) is in the provided content or the brand's own pages. Fail = it relies on an unverified brand fact; say so and do not assert it. |

### structure (8 scenarios)

| Scenario | Applies to | Failure means | Test |
|---|---|---|---|
| `section_classification` | MS + SE | **Wrong** | The suggestion sits in the right section: a new topic or entity is Missing Sections, a presentation or format change is Structural Enhancements. |
| `heading_vs_sentence` | MS + SE | **Partly right** | The change size fits: a topic that needs only a sentence is not given its own heading, and the reverse. |
| `priority_justified` | MS + SE | **Partly right** | The priority matches the direct impact on intent satisfaction. 'high' needs direct impact. |
| `format_fit` | SE | **Partly right** | The proposed format (table, comparison, checklist, framework) is the right vehicle for this content. |
| `related_content_note` | MS + SE | **Partly right** | The 'Related content exists on [URL]' note is handled correctly: add here, brief mention plus internal link, or skip. cannot_verify when that page was not provided ('note unverified.'). n/a when there is no note. |
| `cannibalization` | MS + SE | **Wrong** | The change does not compete with the cannibalization URL for the same intent, or an internal link would not solve it better. n/a when there is no cannibalization URL. |
| `cross_section_overlap` | MS + SE | **Partly right** | The suggestion does not overlap a suggestion in the other section. Fail = it does; name which section owns the topic and quote the other suggestion. A full duplicate of the owning section's suggestion is Wrong. |
| `duplicate_rows` | MS + SE | **Wrong** | No other suggestion in this question recommends the same content or a conflicting action. Quote the other suggestion if one does. |

### Result vocabulary for a check row

| Result | Use it when |
|---|---|
| `pass` | Tested, and the suggestion is fine on it. |
| `fail` | The scenario applies and the suggestion fails it. The note says what and where, with a verbatim quote or a named domain. |
| `cannot_verify` | The scenario applies but the provided content cannot settle it. The note says what is missing. |
| `n/a` | Out of section, or its precondition is absent (no related-content note, no cannibalization URL). |

### points_to

- `Right` when nothing failed and nothing is unverifiable.
- `Partly right` when the worst failure means Partly right, **or** when nothing
  failed but something could not be verified.
- `Wrong` when a failure means Wrong.

A `points_to` milder than the worst failure's `fail_means` is rejected.

## 6. The verdict ladder

Severity: `Right` 0 < `Partly right` 1 < `Wrong` 2.

- **Right**: passes all checks.
- **Partly right**: the core idea is valid for this page and query, but a fixable
  check fails (partial coverage, evidence gap, heading vs sentence, classification,
  priority, notes), or it partially overlaps a suggestion owned by the other section.
- **Wrong**: already covered; topic covered with only a presentation gap (Missing
  Sections); unsupported by cited evidence; off-intent or wrong persona; bundles a
  distinct concept into the query's concept; brand-unsafe; factually wrong; creates
  cannibalization better solved by an internal link; fully duplicates a suggestion
  owned by the other section.

**Classification and priority are Partly right grounds only, never Wrong grounds.**
A suggestion that is substantively correct but filed in the wrong section cannot be
Wrong on that basis alone. This decided a live row: four signals said Right, the
structure check said Wrong on misfiling, and Judge 2 rejected it because the ladder
does not allow Wrong on that ground.

## 7. Output shapes

### A check file

```json
{
  "question_id": "W8",
  "check": "coverage",
  "rows": [
    {
      "gap_id": "W8.1",
      "scenarios": {
        "topic_already_covered": {
          "result": "fail",
          "note": "The target page says \"...\"."
        },
        "presentation_only_gap": {
          "result": "pass",
          "note": ""
        },
        "existing_structure_present": {
          "result": "n/a",
          "note": ""
        }
      },
      "points_to": "Wrong",
      "finding": "One to three sentences."
    }
  ]
}
```

Every scenario of that check must be present on every row. Rows are Missing
Sections first, then Structural Enhancements, each in the order the pack gives.

### Judge 1

```json
{
  "question_id": "W8",
  "judge": 1,
  "status": "READY",
  "missing_sections": {
    "rows": [
      {
        "gap_id": "W8.1",
        "verdict": "Partly right",
        "reason": "3 to 4 lines, paste-ready, with an exact quote or a named domain.",
        "corrected_suggestion": "Exactly one of the forms the spec allows."
      }
    ],
    "consistency_check": "Consistency check: No conflicts."
  },
  "structural_enhancements": {
    "rows": [],
    "consistency_check": "Consistency check: No conflicts with the Missing Sections review."
  }
}
```

A page that is not ready:

```json
{
  "question_id": "W8",
  "judge": 1,
  "status": "NOT READY",
  "not_ready": "NOT READY | Missing: ..."
}
```

### Judge 2

Same shape with `"judge": 2`, plus two extra fields per row:

```json
{
  "gap_id": "W8.1",
  "review_of_reviewer_1": "overrides",
  "verdict": "Wrong",
  "reason": "Overrides. ...",
  "corrected_suggestion": "No action: ...",
  "panel_response": [
    {
      "check": "coverage",
      "decision": "accepted",
      "why": "The target page already says \"...\", so the topic is covered in full."
    },
    {
      "check": "evidence",
      "decision": "rejected",
      "why": "percepture.com does carry the heading \"...\", so the claim is not overstated."
    }
  ]
}
```

`review_of_reviewer_1` is `upholds` when the verdict equals Judge 1's and
`overrides` when it differs. When upholding, the corrected suggestion is still
Judge 2's own: fix it if Judge 1's was wrong in form or content, and say so.

## 8. Hard gates the validator enforces

These cause a REJECTED and must be satisfied, not worked around. Never weaken a
verdict to get past one: fix the quote or the wording.

**Both judges and all checks**

1. `question_id` matches the question.
2. Row `gap_id`s match the question's suggestions exactly, in order, Missing
   Sections first. A missing or extra row is fatal.
3. Verdict is one of `Right` / `Partly right` / `Wrong`.
4. `reason` is non-empty.
5. **`corrected_suggestion` is the em dash `—` exactly when, and only when, the
   verdict is Right.** Both directions are enforced.
6. No IDs or codes anywhere in free text (`W8.1`, `C2.3`, check numbers). Refer to
   another suggestion by its exact sentence in double quotes.
7. Every double-quoted span of **3 or more words** must appear in the corpus.
8. `consistency_check` is exactly one of the allowed one-line forms, on a single line:
   - Missing Sections: `Consistency check: No conflicts.` or
     `Consistency check: Resolved: [what]`
   - Structural Enhancements: `Consistency check: No conflicts with the Missing
     Sections review.`, `Consistency check: Resolved: [what]`, or
     `Consistency check: Flag: [exact quoted sentence] — [why it should change]`
   - A section with no suggestions has `"rows": []` and **no** consistency line.

**Checks only**

9. The scenario set is exactly that check's scenarios: none missing, none unknown.
10. A scenario outside its `sections` must be `n/a`.
11. `fail` or `cannot_verify` requires a note.
12. `points_to` is not milder than the worst `fail_means` among the failures.
13. `points_to: Wrong` with no failure is rejected. `Partly right` with no failure
    and no `cannot_verify` is rejected.
14. `finding` is non-empty unless `points_to` is Right.

**Judge 2 only**

15. **All five check files must exist**, or Judge 2 is refused outright.
16. `panel_response` answers **exactly** the checks whose `points_to` for that row
    is not `Right`. None left out, none added. A row no check flagged has `[]`.
    This includes a Partly right raised only by `cannot_verify` scenarios.
17. Each entry needs `check`, `decision` (`accepted` or `rejected`) and a non-empty
    `why`. The `why` must name evidence: a verbatim quote from the pack or a named
    domain. "Not convincing" is not a rejection.
18. **The verdict is never milder than any accepted check.** To go milder, reject
    that check with evidence.
19. `review_of_reviewer_1` must match the verdicts it claims.
20. The reason must open with `Upholds.` or `Overrides.` to match.

## 9. The corpus, and what counts as quotable

The validated corpus is **the suggestion recommendation sentences, plus the query,
plus the scraped page markdown**. That is all of it.

The pack's **Evidence claim lines are NOT in the corpus.** Quoting one is always
rejected even though it sits visibly in the pack file. Describe it instead. This
cost three agent retries in a single live batch, because the contract invites the
mistake by saying to quote "from the pack files".

## 10. Measurement artefacts that corrupt verdicts

Each of these was found live, and each produced or nearly produced a wrong verdict.
A rebuild needs all five guards, because a reviewer that trusts its own tooling will
report false absence as fact.

**1. Unicode punctuation defeats ASCII grep.** Scraped markdown keeps the source
page's real punctuation. `E‑E‑A‑T` built from U+2011 NON-BREAKING HYPHEN matches
ASCII `E-E-A-T` zero times while the term is plainly on the page. Live cost: the
false negative travelled into a judge, which overrode the first judge and recorded
an instruction to drop a citation that genuinely supported the claim. Guard:
re-test every absence claim with a separator-tolerant pattern such as
`E[^A-Za-z0-9]{0,3}E[^A-Za-z0-9]{0,3}A[^A-Za-z0-9]{0,3}T`.

**2. The tolerant pattern can manufacture the absence it was meant to rule out.**
Include the literal dot in the separator class: a class of whitespace and dashes
alone scores `robots.txt` at zero on pages that carry it, while `robots.{0,3}txt`
finds it.

**3. `python -I` silently discards `PYTHONIOENCODING`.** `-I` implies `-E`, so on a
Windows cp1252 console the measured encoding is cp1252 even with the variable set,
and printing U+2011 raises `UnicodeEncodeError` that reads as a bug in the script
rather than as the finding it is. Use `sys.stdout.reconfigure(encoding="utf-8")`
inside the script, which works under `-I`.

**4. A nested curly quote skips validation silently.** The quote pattern is
`["“]([^"“”]{3,}?)["”]`, whose character class forbids curly quotes inside a
span. Given `"5xx Errors and “Log File” Analysis"` it does not reject: it extracts
the inner 2-word fragment, which falls under the 3-word threshold and is therefore
never checked. The intended quote goes unvalidated. **This is a false pass, so it is
worse than the rejections it also causes.** Guard: straight quotes only, rewriting
any inner curly quote out.

**5. A cited video verifies almost nothing.** Scraped YouTube watch pages hold
player chrome, navigation, the description and sidebar titles, never a transcript;
some open with `Error 401`. Size is not the tell: one 23,000-character capture is
46% links, while the thinnest is 836. A YouTube citation passes a
`domain_not_provided` test because the file exists and returned 200, yet it cannot
support any claim about what the video argues. Treat it as title-and-description
evidence only, and say so rather than scoring the citation present.

## 11. Failure patterns worth testing a rebuild against

Real faults from the live run. A correct rebuild should catch each one.

- **A citation that argues the opposite of the claim.** A suggestion paired a
  recency statistic with a link to the brand's own research as support; that
  research states, under "Freshness was an observation, not an optimization test",
  that it does not show updating a page increases its citation rate. Seen twice in
  two consecutive batches.
- **A cited source rejecting the very term it is cited for.** A suggestion asked the
  page to define "AI share of voice" and credited two domains; one calls the metric
  "Share of Model" and states that name replaces Share of Voice.
- **Right handling, wrong URL.** A suggestion correctly said to add a line plus an
  internal link, but named a page whose body never mentions the concept (its only
  matches were image filenames and related-article slugs).
- **A corrected suggestion that duplicates existing copy.** A judge's own rewrite
  re-added an instruction the page already carried verbatim. Worse than no fix, and
  only a second reader checking the page afresh will catch it.
- **Section inversion.** Rows conceding that the page already covers the topic in
  text, filed under Missing Sections, while the one genuinely new topic sat under
  Structural Enhancements.
- **Majority agreement that is still wrong.** Three checks called a row covered by
  leaning on a diagnostic line that named no rule or agent, and on a file that
  merges two distinct concepts. The second judge rejected all three with quotes and
  sided with the minority. **Count evidence, not votes.**
- **Convergence as the signal to trust.** One check calling a row Partly right is a
  judgment. Two checks reaching it through unrelated scenarios, without seeing each
  other's work, is a measurement.

## 12. Writing rules for reasons and corrected suggestions

- `reason`: 3 to 4 lines maximum, paste-ready. State the failed check in plain
  words, supported by an exact quoted sentence or a named competitor domain.
- `corrected_suggestion` is **exactly one** of these forms, never two combined:
  - `—` for Right.
  - A rewrite that would earn Right, plus a one-line justification.
  - `No action: already covered under "[exact heading]".`
  - `No action: [one-line reason]`, when no valid version belongs on this page
    (off-intent, wrong persona, brand-unsafe).
  - `Covered by "[exact suggestion sentence]"`, when the other section owns it.
- Verdict, reason and corrected suggestion must agree within each row.
- No two rows may recommend the same content or conflicting actions.
- Refer to competitors by domain. Never invent quotes, headings or URLs.
- Coverage and evidence checks use **only** the provided content. Other general
  knowledge (technical definitions) is allowed, tagged `(external)`. Brand facts
  follow the brand-fact rule: provided content or the brand's own official pages
  only, never third-party trackers, reviews or competitor pages.
- If a check cannot be completed from the provided content, say so in the reason.

