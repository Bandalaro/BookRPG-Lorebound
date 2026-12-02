# Notes on LICENSE-DRAFT-v2

> **NOT LEGAL ADVICE.** These notes explain where each clause of `LICENSE-DRAFT-v2.md` comes from. They are for
> the owner and the owner's lawyer. Written 2026-12-01.
>
> Scope (owner's decision, 2026-12-01): the licence is built only from established source-available licences.
> No country-specific legal research was done. Governing law was a `[jurisdiction]` placeholder in v2; in v3 the
> owner filled it: laws of India, courts of Tamil Nadu (one line only, no India-specific clauses).

## 1. Sources (texts read in full on 2026-12-01)

| Licence | Text used |
|---|---|
| PolyForm Strict 1.0.0 | https://polyformproject.org/licenses/strict/1.0.0 (raw: https://github.com/polyformproject/polyform-licenses/blob/1.0.0/PolyForm-Strict-1.0.0.md) |
| PolyForm Noncommercial 1.0.0 | https://polyformproject.org/licenses/noncommercial/1.0.0 (raw: https://github.com/polyformproject/polyform-licenses/blob/1.0.0/PolyForm-Noncommercial-1.0.0.md) |
| PolyForm reuse terms | https://github.com/polyformproject/polyform-licenses/blob/1.0.0/LICENSE.md |
| Business Source License 1.1 | https://mariadb.com/bsl11/ (SPDX copy: https://github.com/spdx/license-list-data/blob/main/text/BUSL-1.1.txt) |
| Elastic License 2.0 | https://www.elastic.co/licensing/elastic-license |
| Functional Source License 1.1 (MIT future) | https://fsl.software/ (template: https://github.com/getsentry/fsl.software/blob/main/FSL-1.1-MIT.template.md) |
| Sustainable Use License 1.0 (n8n) | https://github.com/n8n-io/n8n/blob/master/LICENSE.md |
| Commons Clause 1.0 | https://commonsclause.com/ (text: https://github.com/fossas/commons-clause) |
| GitHub Terms of Service, D.5 (public repos may be viewed and forked) | https://docs.github.com/en/site-policy/github-terms/github-terms-of-service#5-license-grant-to-other-users |

**Reuse of the wording.** PolyForm texts may be adapted, but a changed text must drop every mention of "PolyForm" and
polyformproject.org (PolyForm LICENSE.md). BSL 1.1 may only be used unmodified under its name ("Not to modify this
License in any other way"), so we borrow ideas, not the name. Commons Clause text is CC0. The draft therefore uses its
own name ("BookRPG Personal Source License") and never claims to be any of these licences.

## 2. Which reference licence is closest

- **PolyForm Strict** is the closest base: it allows use for noncommercial purposes and forbids both distribution and
  changes. We start from Strict and add back **private changes** (PolyForm Noncommercial's "Changes and New Works"
  grant) without Noncommercial's **Distribution License**.
- **ELv2 / SUL** add the hosted-service ban, the notice and licence-key protection, and their 30-day cure.
- **FSL** adds the "Competing Use" idea and the optional change date.
- **Commons Clause** gives the tested definition of "Sell".
- **BSL** gives per-version application and the change-date mechanism.

## 3. Section-by-section rationale

| Section | Source | Why |
|---|---|---|
| Summary table | Owner request (pattern from FSL/fsl.software FAQ style) | Plain-English overview; table says the licence text wins. |
| 1 Acceptance | PolyForm "Acceptance" (obligations *and* conditions); ELv2/SUL "By using the software, you agree" | Two hooks: breach of condition = no licence (copyright claim); obligation = contract claim. Installer licence page should show it with an "I agree" box. |
| 2 Definitions | PolyForm/ELv2 definitions ("you", "your company", control); PolyForm "Personal Uses" wording for Personal Use | Tested wording; "Distribute" defined once so section 4 stays short. |
| 3 Grant | PolyForm Strict copyright licence + PolyForm NC "Changes and New Works"; ELv2 "non-exclusive, royalty-free, worldwide, non-sublicensable, non-transferable" | Exactly the owner's intent: read, play, private changes. |
| 4.1 No distribution | PolyForm Strict ("other than distributing the software") | Owner intent. |
| 4.2 No selling | Commons Clause definition of "Sell" | Widely used; covers hosting/support fees. Extended to ads/access-tied donations. |
| 4.3 No service | ELv2 Limitations (hosted/managed service) | Stops streaming/hosting the game for others. |
| 4.4 No competing | FSL "Competing Use" (substitutes / substantially similar functionality) | Owner intent ("no competitor"). Broad: see lawyer questions. |
| 4.5 No rebrand | BSL/FSL trademark clauses + owner intent | |
| 4.6 Notices | ELv2/SUL "may not alter, remove, or obscure any licensing, copyright, or other notices" | |
| 4.7 Protection | ELv2 "may not move, change, disable, or circumvent the license key functionality" | Adapted to the sealed rule packs; subject to section 7. |
| 4.8 No AI training | New (not in the references) | Owner option; common in newer source-available terms. Delete if unwanted. |
| 5 GitHub forks | GitHub Terms of Service D.5 (users may view and fork public repos) | Public repos on GitHub cannot stop in-platform forks; the clause limits them to that. |
| 6 Organisations | PolyForm NC "Noncommercial Organizations" (left out, offered as option) | Owner said personal use; kept narrow. |
| 7 Rights the law gives | PolyForm "Fair Use" ("These terms do not limit them") | Generic: licence does not claim to override statutory exceptions (backup, study, interoperability). Avoids an unenforceable or invalid clause. |
| 8 Notices | PolyForm "Notices" (`Required Notice:` lines); ELv2/SUL | Only bites where section 7 or the law lets a copy pass on. |
| 9 Patents | Grant: PolyForm "Patent License"; exclusion for your changes: ELv2/SUL; defence: PolyForm/ELv2 "Patent Defense" | Defensive: suing over patents ends the patent licence. |
| 10 Stories are yours | Owner intent; v1 section 4 | Clarifies the Owner claims no output; adds that saves are local (no collection). |
| 11 AI provider costs | New; owner request | Players bring their own API keys; costs, provider terms and data sent are theirs. |
| 12 Feedback / no PRs | Owner intent; feedback licence is a standard pattern (e.g. GitHub ToS, most EULAs) | Lets the Owner use ideas from issues freely; avoids later ownership claims. |
| 13 Names and logo | FSL "Trademarks"; BSL trademark sentence | Nominative use only. |
| 14 Third-party parts | ELv2/SUL ("third party components ... original license"); v1 section 6 | LPC CC-BY-SA/GPL and OFL cannot be narrowed by this licence; clause says so. |
| 15 Violations and cure | PolyForm "Violations" (first notice, "practical steps to correct past violations", 32 days) + ELv2/SUL (30 days, permanent on repeat) | 30 days chosen (ELv2/SUL); first-time-only from both. |
| 16 No warranty | PolyForm "No Liability" ("As far as the law allows ... under any kind of legal claim"); FSL/BSL warranty list | "As far as the law allows" keeps the clause valid where some limits cannot be excluded; final sentence says so plainly. |
| 17 No other rights | PolyForm "No Other Rights"; ELv2 | |
| 18 Versions | BSL ("applies separately for each version") | Lets later versions change terms (or get a change date) without touching old ones. |
| 19 Governing law | Placeholder only (owner decision) | None of the reference licences has one; lawyer to fill. |
| Change-date appendix | FSL "Grant of Future License" (2 years, MIT/Apache); BSL Change Date (max 4 years, GPL-compatible Change License) | Presented as an OPTION, not in force. |

## 4. Change date: option for the owner (not decided)

- **What it is.** Each released version automatically becomes open source (e.g. MIT) N years later. FSL fixes N = 2;
  BSL allows up to 4 and requires a GPL-compatible change licence.
- **For.** Builds trust ("not a rug-pull"), fits the donations / supporter-access model, makes old versions safe for
  modders and archivists, and keeps the newest version protected.
- **Against.** Old versions can then be redistributed, rebranded and sold by anyone; the sealed GM rules would leak with
  them unless excluded; it conflicts with "no redistribution ever".
- **Middle path.** Apply the change date to the apps only and exclude the sealed rules (the appendix has the
  `[are / are not]` switch).

## 5. Changes from v1

- Added summary table, acceptance, definitions, organisations, rights-the-law-gives, notices, patents, AI costs,
  no-other-rights, versions and the change-date option.
- "No selling" now uses the Commons Clause definition; "no competitor" uses FSL's Competing Use test; "no service" and
  "protection" use ELv2.
- Cure period now first-violation-only with "practical steps", termination effects listed.
- No-liability rewritten in PolyForm's tested form, naming saves and AI costs.
- Governing law reduced to a `[jurisdiction]` placeholder.

## 5a. v3 changes (owner's decisions, 2026-12-01) → `LICENSE-DRAFT-v3.md`

- **Supersedes the MIT-apps plan.** This licence replaces the 2026-11-23 plan in `LICENSING.md` (apps MIT, GM rules
  proprietary). Whole project is now under the BookRPG Personal Source License. Copies already published under MIT,
  if any, stay MIT for those copies. `LICENSING.md`, `LICENSE` and `LICENSE-RULES.txt` still need updating to match.
- **AI-training ban (4.8) kept**, no longer an option.
- **Schools and clubs allowed** (section 6, "Group Use" in 2.5): non-profit schools/colleges and non-profit clubs may
  use it free, no selling, no service, no distribution outside the group. Source: PolyForm Noncommercial
  "Noncommercial Organizations", narrowed to education and clubs.
- **Change date considered and declined.** Appendix removed; section 4 above kept for the record.
- **Competition ban narrowed (4.4)** to products or services built from the Software's code, rules, prompts or data;
  independent text RPGs are expressly not covered. Lawyer questions 4 and 7 below are answered; 11 is closed.
- **Placeholders filled:** owner / copyright holder = "Rahul S"; governing law = laws of India, courts of Tamil Nadu
  exclusive (section 19). Questions 10 and 13 below are answered by the owner; a lawyer may still check whether a
  specific city's courts should be named and whether the full legal name is needed.

## 6. Questions for a lawyer

1. **Conflict with the current repo licences.** `LICENSING.md` records a 2026-11-23 decision: apps under MIT
   (`LICENSE`), GM rules proprietary (`LICENSE-RULES.txt`). This draft puts *everything* under one restrictive licence.
   Which applies? Anything already published under MIT stays MIT for those copies; it cannot be taken back.
2. Can a public GitHub repo plus "no redistribution" work in practice, given GitHub's fork rule (section 5)? Should the
   sealed rules live in a separate private repo (as `LICENSING.md` already recommends)?
3. Is acceptance by use (section 1) plus the installer's "I agree" page enough to form a contract for people who only
   read or clone the repo?
4. Is the "Competing Use" ban (4.4) too broad to enforce, especially "substantially similar functionality" for a text
   RPG? Should it be narrowed to products built *from* the Software?
5. Does the anti-circumvention clause (4.7) need carving out further for statutory study/interoperability rights?
6. Is the AI-training ban (4.8) wanted and enforceable?
7. Should section 6 allow schools and non-commercial clubs (PolyForm NC style)?
8. Is the feedback licence (12.3) enough without a separate contributor agreement, given no PRs are merged?
9. Wording of the liability limit (16) for consumers in the owner's jurisdiction; does it need a monetary cap?
10. Governing law and courts (19): which jurisdiction and city; is arbitration worth it for an individual?
11. Should the change-date appendix be used, and if so with which licence, which N, and with or without the rules?
12. Trademark (13): register "BookRPG" / "Lorebound" before launch?
13. Is the copyright line right (legal name of an individual, no company)?
14. Is the personal contact email right for a public licence, or use a project address?
