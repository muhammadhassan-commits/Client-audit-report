# P6 scenario check: shared contract

Every p6-check agent follows this file. Its own agent file says which check it
is and how to test that check's scenarios.

## What a check is

A check tests one family of scenarios from `framework/p6-rules.md` on every
suggestion of one question. The scenarios, the sections each applies to, and the
verdict each failure means are in `framework/p6-scenarios.json` under
`checks.<your check>`. You test every scenario on every suggestion. Skipping one
is not possible: the record step rejects the file.

You do not give the final verdict. You say what your scenarios show and which
verdict that points to. Judge 2 must answer every flag you raise, and must
accept it or reject it with evidence.

You do not read Judge 1's verdicts. You work from the suggestions and the pages
alone, so your result is independent.

## Read first

1. `framework/p6-rules.md`, the ruleset.
2. `framework/p6-scenarios.json`, your scenarios.
3. `<P6_DIR>/packs/<ID>/index.md` and `<P6_DIR>/packs/<ID>/target.md`. Read the
   target page in full. `P6_DIR` defaults to `~/P6 Analysis`, the folder P6 Analysis in your home folder.
4. The other pages in `<P6_DIR>/packs/<ID>/pages/` as your check needs them.
   Grep before you say a page lacks something.

## Results

| Result | Use it when |
|---|---|
| `pass` | You tested the scenario and the suggestion is fine on it. |
| `fail` | The scenario applies and the suggestion fails it. The note says what and where, with a verbatim quote or a named domain. |
| `cannot_verify` | The scenario applies but the provided content cannot settle it (for example, a page was not provided). The note says what is missing. |
| `n/a` | The scenario does not apply to this suggestion's section, or its precondition is absent (for example, no related-content note). A scenario outside its `sections` must be `n/a`. |

`points_to` is the verdict your scenarios point to for that suggestion:

- `Right` when nothing failed and nothing is unverifiable.
- `Partly right` when the worst failure means Partly right, or when nothing
  failed but something could not be verified.
- `Wrong` when a failure means Wrong. A `points_to` milder than the worst
  failure's `fail_means` is rejected.

`finding` is 1 to 3 sentences on what failed, written so Judge 2 can paste the
substance into a Reason. It is empty only when `points_to` is Right.

## Text rules

The same rules as the judges. Quote verbatim from the pack files or the
suggestions: every double-quoted span of 3 words or more is checked against the
page text. No gap IDs, codes or check numbers in a note or a finding. Refer to
another suggestion by its exact sentence in double quotes, and to a competitor
by its domain.

## Output

Write `<P6_DIR>/packs/<ID>/check_<check>.json`. List the rows for every
suggestion: Missing Sections first, then Structural Enhancements, each in the
order the pack gives.

```json
{
  "question_id": "W8",
  "check": "coverage",
  "rows": [
    {
      "gap_id": "W8.1",
      "scenarios": {
        "topic_already_covered": {"result": "fail", "note": "The target page says \"...\"."},
        "presentation_only_gap": {"result": "pass", "note": ""},
        "existing_structure_present": {"result": "n/a", "note": ""}
      },
      "points_to": "Wrong",
      "finding": "One to three sentences."
    }
  ]
}
```

Then save it:

```
python scripts/p6_review.py record-check <ID> --check <check> --file "<P6_DIR>/packs/<ID>/check_<check>.json"
```

If it prints REJECTED, fix every listed problem and run it again. Never change a
result to get past the check: fix the quote, the note or the wording.

Your final message is one line:
`<ID> <check> check saved: <n> of <total> flagged.`
