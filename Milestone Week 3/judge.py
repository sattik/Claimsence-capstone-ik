"""The seam between code and model. The pipeline depends on this, not on any SDK."""
import time
from contextlib import contextmanager
from dataclasses import dataclass
from typing import Protocol

import _paths  # noqa: F401
from contracts import (ClaimDocument, ClaimRecord, CoverageFinding, FraudFinding,
                       InjuryDamageFinding, ModelJudgmentBlock, PolicyRecord, VerificationResult)
from retrieval import ClauseSearch


@dataclass
class Findings:
    coverage: CoverageFinding
    fraud: FraudFinding
    injury: InjuryDamageFinding
    draft: ModelJudgmentBlock
    verification: VerificationResult


@contextmanager
def stage(search: ClauseSearch, agent: str):
    """Time one agent run. The entry is kept when the run fails or the pipeline times out."""
    entry = {"agent": agent, "completed": False}
    start = time.monotonic()
    try:
        yield entry  # the caller adds what it knows, such as token counts
        entry["completed"] = True
    finally:
        entry["seconds"] = round(time.monotonic() - start, 2)
        search.stages.append(entry)


class Judge(Protocol):
    async def judge(self, claim: ClaimRecord, policy: PolicyRecord, documents: list[ClaimDocument],
                    code_clauses: list[str], search: ClauseSearch) -> Findings:
        """Run the specialists, the drafter and the verifier. May raise; the pipeline falls back."""
