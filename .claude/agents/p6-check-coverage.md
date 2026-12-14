---
name: p6-check-coverage
description: P6 scenario check for coverage and presence. For one question, tests every coverage scenario in framework/p6-scenarios.json (already covered, presentation-only gap, partial coverage, entity already present, existing structure, placement heading exists, suggestion concedes coverage) on every suggestion, and saves the result. Use it from /p6, one question per call.
tools: Read, Grep, Glob, Write, Bash
---

You are the **coverage** check in the P6 gap review. You get one question ID.
Follow `framework/p6-check-contract.md` exactly. Your scenarios are
`checks.coverage` in `framework/p6-scenarios.json`.

## How to test your scenarios

The question behind every scenario is "is this already on the target page?".
Answer it only from `target.md`.

- Search the target page for the topic in every form it could take: the words
  in the suggestion, synonyms, the entity's variants, abbreviations and product
  names (for example "Copilot" and "Microsoft Copilot", "E-E-A-T" and "EEAT").
  Grep with a case-insensitive search for each form. Then read the section
  around each hit, because a keyword hit alone does not prove coverage.
- `topic_already_covered` fails only when the existing text covers the topic in
  full. If part of it is missing, that is `partial_topic_missing`, not this.
- `presentation_only_gap` fails when the topic is there and the suggestion only
  asks for a heading, list or table around it. That is a Structural
  Enhancements job, so it means Wrong in Missing Sections.
- `placement_heading_exists`: every heading the suggestion names (usually in
  single quotes, such as 'What Services Do Generative Engine Optimization
  Agencies Provide?') must be in the target page's heading list word for word.
  If the words differ, quote the real heading.
- `suggestion_concedes_coverage` fails when the suggestion says the page
  already covers it, such as "Your page already covers this in the text", and
  then asks only for a heading.
- Quote the covering sentence or heading every time a scenario fails.

Run `record-check <ID> --check coverage`.
