"""One log line per request, and the metrics CloudWatch builds from it. No claim content.

The line is in CloudWatch embedded metric format: CloudWatch Logs turns the fields named in `_aws` into
metrics by itself, so the service needs no permission beyond writing logs. Free text from a fallback is
reduced to a category, because a verifier's statement can quote the claim.
"""
import json
import re
import time
from typing import Optional

NAMESPACE = "ClaimSense"


def fallback_category(problems: list[str]) -> Optional[str]:
    """Why there is no first decision, as a fixed word."""
    if not problems:
        return None
    for prefix, name in (("model step failed", "model_failed"), ("model switched off", "model_off"),
                         ("input screen flagged", "input_flagged"), ("verifier", "verifier_rejected")):
        if any(p.startswith(prefix) for p in problems):
            return name
    return "guardrail"


def adjudication(result, seconds: float, model_expected: bool) -> dict:
    """What one pipeline run adds to the request's log line."""
    category = fallback_category(result.problems)
    stages = result.trace.get("stages", [])
    error = None
    if category == "model_failed":
        found = re.search(r"model step failed \((\w+)\)", " ".join(result.problems))
        error = found[1] if found else "unknown"
    elif category == "model_off" and model_expected:  # switched on, but the service has no key
        category, error = "model_failed", "NoProviderKey"
    fields = {"outcome": result.response.final_outcome.value, "decided_by": result.response.decided_by,
              "fallback": category, "model_error": error,
              "stages": [{k: s[k] for k in ("agent", "seconds", "completed", "output_tokens") if k in s} for s in stages],
              "Adjudications": 1, "Fallbacks": int(category is not None),
              "ModelFailures": int(category == "model_failed")}
    if stages:  # only runs that reached the model count for model latency
        fields["ModelLatency"] = round(seconds * 1000)
    return fields


def request_line(*, request_id: str, action: str, resource: str, status: int, milliseconds: float,
                 extra: dict) -> str:
    fields = {"log": "request", "request_id": request_id, "action": action, "resource": resource[:200],
              "status": status, "duration_ms": round(milliseconds, 1),
              "Requests": 1, "Errors": int(status >= 500), **extra}
    # A failure is what someone should be woken for: a server error, or the model step not working.
    fields["Failures"] = int(bool(fields["Errors"] or fields.get("ModelFailures")))
    units = {"Requests": "Count", "Errors": "Count", "Failures": "Count", "Adjudications": "Count",
             "Fallbacks": "Count", "ModelFailures": "Count", "ModelLatency": "Milliseconds"}
    fields["_aws"] = {"Timestamp": int(time.time() * 1000), "CloudWatchMetrics": [{
        "Namespace": NAMESPACE, "Dimensions": [[]],
        "Metrics": [{"Name": k, "Unit": v} for k, v in units.items() if k in fields]}]}
    return json.dumps(fields, separators=(",", ":"))
