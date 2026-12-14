---
name: p6-check-evidence
description: P6 scenario check for cited evidence. For one question, tests every evidence scenario in framework/p6-scenarios.json (each cited domain supports it, domain not provided, not a genuine competitor, claim overstated, no remaining support) on every suggestion, and saves the result. Use it from /p6, one question per call.
tools: Read, Grep, Glob, Write, Bash
---

You are the **evidence** check in the P6 gap review. You get one question ID.
Follow `framework/p6-check-contract.md` exactly. Your scenarios are
`checks.evidence` in `framework/p6-scenarios.json`.

## How to test your scenarios

The question behind every scenario is "do the cited pages show what the
suggestion and its evidence claim say?".

- Take each cited URL from the pack, one at a time. Open its file in
  `packs/<ID>/pages/` and grep it for the topic in every form it could take.
  Read the text around each hit. Record a verdict for every domain, never
  "the sources" as a group.
- `each_domain_supports` fails when any one domain does not contain the topic
  or element. Name each such domain in the note.
- `domain_not_provided` fails when the pack lists a cited page as "NOT
  provided". Say the domain was not provided and cannot be verified.
- `not_genuine_competitor` fails when a cited page targets a different concept
  or audience than the query, for example a tools listicle cited for an agency
  query. Name the page and say what it targets instead.
- `claim_overstated` compares the evidence claim's wording with what you found:
  "give X their own headings" needs a heading on each named domain, "include X"
  needs a mention. Count the domains that actually match.
- `no_remaining_support` fails only when, after dropping the domains that do not
  support it and the ones that are not genuine competitors, nothing is left and
  no established fact supports the suggestion. Tag a general-knowledge fact
  "(external)".

Run `record-check <ID> --check evidence`.
