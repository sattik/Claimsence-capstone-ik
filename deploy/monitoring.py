"""Print the dashboard or the alarm as JSON for the AWS CLI. Used by deploy.sh.

    python3 deploy/monitoring.py dashboard|alarm
"""
import json
import sys

REGION, APP, FUNCTION = "us-east-1", "ClaimSense", "claimsense"
ALARM = "claimsense-failures"


def lambda_metric(name):
    return ["AWS/Lambda", name, "FunctionName", FUNCTION]


def graph(x, y, title, metrics, **extra):
    return {"type": "metric", "x": x, "y": y, "width": 12, "height": 6, "properties": {
        "title": title, "region": REGION, "view": "timeSeries", "period": 300, "metrics": metrics, **extra}}


def rate(part, whole, label):
    """Metric `part` as a percentage of metric `whole`; blank when there was no traffic."""
    return [[{"expression": "100*FILL(part,0)/whole", "label": label, "id": "rate"}],
            [APP, part, {"id": "part", "stat": "Sum", "visible": False}],
            [APP, whole, {"id": "whole", "stat": "Sum", "visible": False}]]


def dashboard():
    percent = {"yAxis": {"left": {"min": 0, "max": 100}}}
    return {"widgets": [
        graph(0, 0, "Error rate (% of requests)", rate("Errors", "Requests", "server errors %"), **percent),
        graph(12, 0, "Call volume", [[APP, "Requests", {"stat": "Sum"}], [APP, "Adjudications", {"stat": "Sum"}]]),
        graph(0, 6, "p95 time for a model-judged claim (ms)", [[APP, "ModelLatency", {"stat": "p95"}]],
              annotations={"horizontal": [{"label": "target 30 s", "value": 30000}]}),
        graph(12, 6, "Fallback rate (% of adjudications)", rate("Fallbacks", "Adjudications", "sent to manual review %"), **percent),
        graph(0, 12, "Failures: model step, server error or function crash",
              [[APP, "ModelFailures", {"stat": "Sum"}], [APP, "Errors", {"stat": "Sum"}],
               lambda_metric("Errors") + [{"stat": "Sum", "label": "function errors"}],
               lambda_metric("Throttles") + [{"stat": "Sum"}]]),
        {"type": "alarm", "x": 12, "y": 12, "width": 12, "height": 6, "properties": {
            "title": "Alarm", "alarms": ["arn:aws:cloudwatch:%s:ACCOUNT:alarm:%s" % (REGION, ALARM)]}},
    ]}


def alarm():
    def metric(ident, namespace, name, dimensions=()):
        return {"Id": ident, "ReturnData": False, "MetricStat": {"Period": 300, "Stat": "Sum", "Metric": {
            "Namespace": namespace, "MetricName": name, "Dimensions": list(dimensions)}}}

    return {"AlarmName": ALARM,
            "AlarmDescription": "Two or more failures in 5 minutes. See the runbook: check the dashboard, then roll back.",
            "ComparisonOperator": "GreaterThanOrEqualToThreshold", "Threshold": 2, "EvaluationPeriods": 1,
            "TreatMissingData": "notBreaching",
            "Metrics": [{"Id": "total", "Expression": "FILL(app,0)+FILL(fn,0)", "Label": "failures", "ReturnData": True},
                        metric("app", APP, "Failures"),
                        metric("fn", "AWS/Lambda", "Errors", [{"Name": "FunctionName", "Value": FUNCTION}])]}


if __name__ == "__main__":
    what = sys.argv[1:]
    if what not in (["dashboard"], ["alarm"]):
        raise SystemExit(__doc__)
    print(json.dumps(dashboard() if what == ["dashboard"] else alarm()))
