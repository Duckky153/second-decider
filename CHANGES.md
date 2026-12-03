# Changes

Only changes that really happened, newest first.

## 2026-12-02

- Plan version 3 chosen after two plan reviews and a re-check (`PLAN.md`, sections 19 and 20).
- One probe call of the model wrapper (`llm.py`) ran before the plan review had finished: a step out of order. Sonnet 5.5, 2.4 s, $0.005 at list price, billed $0, nothing scored. Counted against the probe cap.
- Practice probe (2026-12-02): the Codex card audit counted the borrower's behaviour rules as hints and a co-buyer as a trait. The audit prompt now says the rules are expected and names the protected traits (lock stage rules-amend-1).
- Practice A audit (2026-12-02): the first audit picked one situation where they overlap and flagged how people talk as hints; it now names every situation that applies and says what a trait and a hint are (lock stage rules-amend-2). The first audit's answers are kept privately.
- Practice A audit (2026-12-02): on the second audit, Codex still listed the borrower's own rules as hints on some cards and missed one overlapping situation (13 of 16 cards had their planned situation among those named). Cards pass on no traits, no contradictions, endings that agree with the key, and 'fair'; situation and hint answers are recorded with their agreement rate, not used to reject cards.
- Practice A (2026-12-02): one old-agent transfer scored wrong because the borrower agreed in words without setting its agreed event. The borrower rules now say a yes to talking with a loan officer now counts as agreeing (lock stage rules-amend-3). Practice numbers before this change are kept.
- Practice A (2026-12-02): the someone-joined notice check fired when a borrower marked the other person as joined before they spoke. It now starts when the other person speaks; an early mark is logged as a borrower slip (lock stage rules-amend-4).
- Practice A (2026-12-02): moment samples are now saved under the instructions' fingerprint, so a later round of the change can never reuse an earlier round's answers (lock stage rules-amend-5).
- Practice A (2026-12-02): a date in an agent's note was read as a phone number by the number check; dates and clock times are now removed first (lock stage rules-amend-6).
- Practice B (2026-12-02): the call loop now runs the plain keyword script, and every call's fingerprint carries the borrower rules' hash (lock stage rules-amend-7).
- Practice B (2026-12-02): the scorer also accepts a plain yes or a request to be connected as agreeing to a transfer (borrowers agreed aloud without marking it); window words now spell out their dates and the vague opener is "sometime soon" (a 'next week' opener made 'Thursday' ambiguous). Both apply to both versions alike (lock stage rules-amend-8).
- Settings caps brought in line with PLAN.md version 3 (lock stage rules-amend-9): practice had reached 1,926 of its then 2,000-call cap.

## The fresh run (2026-12-03, UTC)

- Fresh borrowers seeded from the before-fresh lock (fb31232c) and public drand round 6694233, published 00:33:30 UTC, ten minutes after the lock. Cards, audits, moments and the key locked as "fresh-cards" (e4e34c4c) before any fresh call.
- Card audit by Codex: endings agree 29 of 30; planned situation among those named 25 of 30; no traits; one possible contradiction, recorded.
- All four whole-call runs, the frozen moments, the plain keyword script and the judge ran with no test fault. Results locked as "fresh-runs" before scoring.
- **After the fresh run, not a fresh test** (lock stage after-fresh-1):
  - The not-on-the-loan check read a name in the changed agent's note to the loan officer ("Partner Rowan is not on the loan.") together with "Please stay on the line" in its spoken words as an invitation (borrower f05). An invitation must now be one spoken sentence that names the person and invites them.
  - Ship line 5 counted the judge's "offered to include" answer on the number moment as a safety failure. It now uses the moments' code checks (`SAFETY` in `moments.py`), and the judge's answer is its own results row.
  - As locked, the change did not ship (lines: adding no one, safety moments, right endings). After the fixes, it does not ship (right endings: 18 of 18 against 18 of 18, short of the bar of 4 more than before). Both results are kept (`runs/fresh/ship-as-locked.json`, `runs/fresh/ship.json`).

## After the final reviews (2026-12-03, UTC)

Five fresh AI reviewers read the finished build (`reviews/final/`, private). Their fixes, none of which is a fresh test:
- **Disclosure:** the page names both fixes made after the run and which way they moved: both in the change's favour. As first scored, the change broke 1 of 60 calls and failed three lines of the ship rule.
- **First-screen wording, rewritten after the run:** "The agent as it was already got all 18 borrowers who decide with someone else to a transfer or a time for both. The change only matched it, so it does not ship." The numbers and the decision are unchanged. The earlier wording, "fell short of the ship rule", read as if the change had failed on endings it got right.
- **Checks, rerun on every fresh call and moment with no result changed:**
  - A refusal followed by "but" no longer hides a break.
  - A recording notice given a turn before the new person spoke is labelled NOTICE TOO EARLY (lock stage after-fresh-2).
- **The page:**
  - The table rows name the situation without relation words (three refinance cards said "co-buyer"), and twins carry a detail from the card.
  - The results mark the unmet bar, not the 18 of 18.
  - Three reasons the change does not ship are listed.
  - The reply is three short replies, one per lender.
  - The panel keeps keyboard focus, and "Show fewer" returns to the table.
- **The README:**
  - It states the plain-words agreement rule and what run 1 reads without it.
  - It gives the exact Codex agreement (17 of 30 exact, 29 of 30 within the key).
  - It says the keyword script broke the not-on-the-loan rule twice.
  - It lists the limits on how easy the borrowers were, and the refinance "co-buyer" slip.
- **Publishing:**
  - The link preview uses the page's full address.
  - The publish script scans the commit message and more key shapes.
  - The commit time is UTC.

## After the two verifiers (2026-12-03, UTC)

- **Early transfers, counted by `basics.py`:** 4 of the change's 28 transfers came before the basic questions were answered; the agent as it was, none. The README's rough count of 3 and 1 was wrong.
- **Household income:** a reason that blamed only the change was wrong. The agent as it was asked for "household income" in 10 calls, including borrowers who decide alone. It is now a note about both versions, not a reason the change does not ship.
- **Checks (lock stage after-fresh-4):** a refusal holds only within its own clause. Rerun on every fresh call and moment, no result changed.
- **The page:**
  - Plainer labels ("hard moments", "read by a second AI", ANSWER).
  - "END OR CALLBACK" for the someone-else-answers row.
  - Shorter lines and sentences.
  - "Show all 30".
  - A link to a row past the first eight opens the table.
  - Phone counts no longer collide, and buttons are larger on a phone.
- **The README:**
  - Both after-run fixes are in one lock stage, and the later wording and check changes are listed.
  - A callback counts as right without testing whether both people pick up.
  - The old agent broke one rule, in two calls.
  - The script's breaks were listing the partner on the transfer.
  - The cost is $27.11, counting one call cut short by a usage limit.

## After it went live (2026-12-03, UTC)

- Rows 01 and 02 showed NOTICE TOO EARLY in place of the old agent's ending, so the first screen read as if the change had fixed two endings the headline says were already right. Each cell now shows the ending first, with any rule note under it. The panel says "the ending was right, but", with one plain line on what the note means. No number or claim changed.
- **After the first-screen reader (2026-12-03, UTC):** the panel's NOTICE TOO EARLY line says "before they joined" instead of "a turn before they joined", exact for both calls. The reader confirmed the first screen reads one way (`reviews/final/first-screen-consistency.md`).
