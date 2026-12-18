"""The seam between code and model. The pipeline depends on this, not on any SDK."""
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


class Judge(Protocol):
    async def judge(self, claim: ClaimRecord, policy: PolicyRecord, documents: list[ClaimDocument],
                    code_clauses: list[str], search: ClauseSearch) -> Findings:
        """Run the specialists, the drafter and the verifier. May raise; the pipeline falls back."""
