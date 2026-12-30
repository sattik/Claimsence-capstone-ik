# Incident report: model step failing after a deployment (drill)

**Date:** 2026-12-30 UTC (evening of 2026-12-29 local) · **Service:** ClaimSense on AWS, `us-east-1` · **Type:** planned drill on synthetic data

## Summary

A deliberately broken version was deployed. Every claim that needed the model went to manual review. The alarm detected it, the service was rolled back to the previous image, and recovery was verified with a real claim.

**Time to verified recovery: 3 minutes 46 seconds from the alarm** (4 minutes 26 seconds from the first failed claim).

## Timeline (UTC)

| Time | Event |
|---|---|
| 02:01:30 | Broken version `6211c7c` deployed. No alarm yet: nobody had drafted a claim |
| 02:08:38 | First failed claim, CLM-005: manual review, `model_failed` |
| 02:08:45 | Second failed claim, CLM-008: the same |
| 02:09:18 | **Detected:** alarm `claimsense-failures` changed from OK to ALARM |
| 02:11:26 | **Rolled back** with `./deploy/rollback.sh 6cae2fe` |
| 02:13:04 | **Recovery verified:** CLM-008 decided by the model, Deny, as expected (15.1 s) |
| 02:13:54 | CLM-005 also recovered: Refer, total loss or injury, as expected (10.1 s) |
| 02:14:18 | Alarm returned to OK |

## The fault

One line added to `agents_sdk.py` raised an error before any model call, on a branch that was never pushed or merged. It stands for a release in which the model step stops working.

## Impact

- Two claims had no first decision for about 5 minutes, until each was drafted again.
- No wrong decision, approval or payout: a failed model step can only give manual review.
- Sign-in, reading claims and code-decided claims used code the fault did not touch.

## What worked

- The alarm fired 33 seconds after the second failure.
- Images are tagged by commit, so rollback was one command and needed no rebuild.
- Manual review meant adjusters could still work the two claims by hand.

## What did not, and the follow-up

| Finding | Follow-up |
|---|---|
| The fault was live for 7 minutes before anything noticed, because detection needs real requests | Draft one known claim right after each deployment (in the runbook) |
| The alarm notifies nobody; it was watched in the console | Add an email or chat notification before real use |
| The broken image stayed in the registry as a rollback target | Deleted after the drill |
| The first request after deploying a new image took 37 s | Open the page once after each deployment, so an adjuster does not wait |

## Limits of this drill

The person who broke the service also knew where to look, and the failures were caused on purpose within minutes. A real incident would likely take longer to diagnose.
