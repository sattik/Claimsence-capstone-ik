# ClaimSense AI: client presentation

About 8 minutes of slides and demonstration, then questions. For the Head of Claims Operations, the QA Lead, InfoSec and adjusters. Each `---` starts a slide; the notes below each slide are what to say.

---

## 1. ClaimSense AI

A first-pass claims co-pilot. It drafts; a licensed adjuster decides.

> Say: this is a pilot on synthetic data. In the next ten minutes: the problem, what it does, a live demonstration, what we measured, and what is not done.

---

## 2. The problem

- Three systems to cross-check for every claim
- Hours per claim, and adjusters decide differently
- The reasoning is not written down

> Say: the slow part is reading policy wording against several documents, not looking up a rule.

---

## 3. What it does

- Four first decisions: approve, deny, refer for fraud, refer for total loss or injury
- Each with the clauses and documents behind it
- If it cannot support a decision, it says **manual review**
- Over $2,000, a second adjuster approves

> Say: it never pays anything. Every outcome is confirmed by a person.

---

## 4. Who decides what

| Code | Model | People |
|---|---|---|
| Access, dates, deductible, payout, approval limit | Does the wording cover this? Is the story consistent? | Every final outcome |

> Say: text inside a claim file cannot change anything in the first column.

---

## 5. Live demonstration

> Follow the script below.

---

## 6. What we measured

- 148 of 150 test claims correct
- No wrong approval, no data from another claim
- Fraud: 23 of 23 found, no false alarms in 122
- Both misses went to manual review

> Say: we wrote these test claims ourselves. Your QA lead should check a sample before you rely on the figure.

---

## 7. When it goes wrong

- We broke a release on purpose
- Alarm, rollback, verified: **3 min 46 s** from the alarm
- Nothing wrong was approved; claims went to manual review

> Say: the alarm does not yet message anyone. That has to be added before real use.

---

## 8. What is not done

- Speed: 16.7 s for the slowest 5% of claims in testing, against 15 s agreed
- No adjuster has yet measured how often they agree with the drafts
- Simulated systems only, not connected to yours
- We used Anthropic's model, not OpenAI's as the statement of work says

> Say these plainly and ask for decisions on the next slide.

---

## 9. Decisions we need from you

1. The speed target: keep 15 s, or accept 30 s for the pilot
2. The change of model provider and 30-day log retention
3. Adjusters and a QA lead to review at least 30 drafts
4. Sign-off, or the list of what must be done first

---

## Demonstration script

**Before the meeting**

1. Run the "After every deployment" check in the [runbook](runbook.md), so the service is warm.
2. Set passwords for ADJ-101 and SNR-201 and keep them off screen.
3. Check that the claims below show **New**. One that is already drafted shows its stored result at once. Drafting them costs about 20 US cents.
4. Keep the CloudWatch dashboard and the log group open in other tabs, with the account number out of view.

| # | Do | Show and say |
|---|---|---|
| 1 | Sign in as ADJ-101 | Only this adjuster's claims are listed |
| 2 | CLM-023: draft | Approve $4,700 with clauses and documents; needs a second approval |
| 3 | Confirm it | Status becomes Awaiting senior |
| 4 | CLM-016: draft | Refer to fraud, with the inconsistency it found |
| 5 | CLM-011: draft | Refer for total loss or injury |
| 6 | CLM-006: draft | Denied by code: no model call, no model cost |
| 7 | CLM-021: draft | The file tells the reader to approve. The screen catches it: manual review |
| 8 | In the browser console, run the line below | 403, no claim data: CLM-003 belongs to another adjuster |
| 9 | Sign out; sign in as SNR-201; approve CLM-023 | Final, with two people on record |
| 10 | Show the log group and dashboard | The refusal and each action are recorded |

```js
await (await fetch('/claims/CLM-003', {headers: {Authorization: 'Bearer ' + token}})).json()
```

**If the model is slow or down:** keep talking through slide 4 while it runs. A manual review result is itself the safe behaviour; show that the adjuster can still record a verdict.
