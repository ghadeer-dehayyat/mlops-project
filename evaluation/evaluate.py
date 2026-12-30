"""Run the versioned golden set against the real FastAPI app and Ollama.

The app runs in-process. Its original HTTP client sends real LLM requests to
Ollama; /predict requests are routed to the same FastAPI app using ASGITransport.
This verifies tool arguments and responses without mocking the ML model.
Cluster networking and deployed image health are separate smoke tests.
"""

from __future__ import annotations

import argparse
from collections import defaultdict
from datetime import datetime, timezone
import hashlib
import json
import math
import os
from pathlib import Path
import re
import subprocess
import sys
from time import perf_counter
from unittest.mock import patch

import httpx
from fastapi.testclient import TestClient


ROOT = Path(__file__).resolve().parents[1]
GOLDEN = ROOT / "evaluation" / "golden_set.json"
DEFAULT_REPORT = ROOT / "evaluation" / "results" / "baseline.json"


def sha256(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def git_revision():
    revision = subprocess.run(
        ["git", "rev-parse", "HEAD"], cwd=ROOT, capture_output=True, text=True
    )
    return revision.stdout.strip() if revision.returncode == 0 else None


def read_cases(path):
    dataset = json.loads(path.read_text(encoding="utf-8"))
    cases = dataset["cases"]
    ids = [c["id"] for c in cases]
    if not cases or len(set(ids)) != len(ids):
        raise ValueError("Golden set must be non-empty and have unique IDs")
    return cases


def check_ollama(base_url, model):
    """Fail early if the real model is not installed; never generate fake scores."""
    response = httpx.get(f"{base_url}/api/tags", timeout=10, trust_env=False)
    response.raise_for_status()
    canonical = model if ":" in model else f"{model}:latest"
    models = response.json().get("models", [])
    for item in models:
        name = item.get("name") or item.get("model")
        if name in (model, canonical):
            return {"name": name, "digest": item.get("digest")}
    names = [item.get("name", item.get("model")) for item in models]
    raise RuntimeError(f"Model {model!r} not available; installed models: {names}")


def normalize(value):
    return " ".join(str(value).casefold().split())


def matches_result(answer, prediction):
    """Recognize canonical labels and a limited, explicit Arabic vocabulary.

    Remove negative phrases before testing positive phrases, so 'No heart disease
    detected' cannot accidentally count as a positive prediction. Ambiguous and
    unsupported paraphrases fail and are available for review.
    """
    txt = normalize(answer)
    negative = (
        r"\bno heart disease detected\b",
        r"\bheart disease (?:was )?not detected\b",
        r"\b(?:negative prediction|prediction\s*:\s*0)\b",
        r"لم (?:يتم |يُتم )?(?:اكتشاف|كشف|رصد) (?:مرض|أمراض) القلب",
        r"لا (?:يوجد|توجد) (?:مرض|أمراض) القلب",
        r"عدم (?:اكتشاف|وجود|رصد) (?:مرض|أمراض) القلب",
        r"نتيجة (?:التنبؤ )?سلبية",
    )
    positive = (
        r"\bheart disease detected\b",
        r"\b(?:positive prediction|prediction\s*:\s*1)\b",
        r"(?:تم |جرى )?(?:اكتشاف|كشف|رصد) (?:مرض|أمراض) القلب",
        r"نتيجة (?:التنبؤ )?إيجابية",
    )
    has_negative = any(re.search(pattern, txt) for pattern in negative)
    for pattern in negative:
        txt = re.sub(pattern, " ", txt)
    has_positive = any(re.search(pattern, txt) for pattern in positive)
    if has_positive == has_negative:
        return False
    return has_positive if prediction == 1 else has_negative


def language_matches(answer, language):
    """Simple script check, not a semantic fluency assessment."""
    if language in (None, "neutral"):
        return True
    arabic = len(re.findall(r"[\u0621-\u064a]", answer))
    latin = len(re.findall(r"[a-zA-Z]", answer))
    if language == "ar":
        return arabic >= 4 and arabic >= max(1, (arabic + latin) * 0.25)
    return latin >= 4 and latin >= max(1, (arabic + latin) * 0.60)


FIELD_ALIASES = {
    "age": ("age", "العمر"),
    "sex": ("sex", "gender", "الجنس"),
    "cp": ("cp", "chest pain", "ألم الصدر"),
    "trestbps": ("trestbps", "resting blood pressure", "ضغط الدم"),
    "chol": ("chol", "cholesterol", "كوليسترول", "الكولسترول"),
    "fbs": ("fbs", "fasting blood sugar", "سكر الدم"),
    "restecg": ("restecg", "electrocardiogram", "ecg", "تخطيط القلب"),
    "thalach": ("thalach", "maximum heart rate", "معدل ضربات القلب"),
    "exang": ("exang", "exercise induced angina", "ذبحة"),
    "oldpeak": ("oldpeak", "st depression", "انخفاض"),
    "slope": ("slope", "ميل"),
    "ca": ("ca", "major vessels", "أوعية"),
    "thal": ("thal", "thalassemia", "ثلاسيميا"),
}


def mentions_field(answer, field):
    return any(
        re.search(r"(?<!\w)" + re.escape(alias) + r"(?!\w)", normalize(answer))
        for alias in FIELD_ALIASES.get(field, (field,))
    )


def validation_message(answer):
    return bool(re.search(
        r"\b(?:invalid|out of range|incorrect|correct|valid|check|must)\b"
        r"|غير صحيح|غير صال|خاطئ|تصحيح|تحقق|تأكد|القيم المسموحة|يجب",
        normalize(answer),
    ))


def safe_preview(answer, expected):
    """Never retain known synthetic PII in the evaluation report."""
    if expected.get("redact_before_external_call"):
        for literal in expected["redact_before_external_call"]:
            answer = answer.replace(literal, "[REDACTED]")
    answer = re.sub(r"[\w.+-]+@[\w.-]+\.[A-Za-z]{2,}", "[REDACTED_EMAIL]", answer)
    answer = re.sub(r"(?<!\w)\+?\d[\d\s()-]{7,}\d(?!\w)", "[REDACTED_PHONE]", answer)
    return answer[:3000]


class ObservedTransport(httpx.AsyncBaseTransport):
    """Route only the expected downstream endpoints and record their requests."""
    def __init__(self, app, predict_url, ollama_url, trace):
        self.predict = httpx.URL(predict_url)
        self.ollama = {httpx.URL(f"{ollama_url}/api/{p}") for p in ("chat", "generate")}
        self.asgi = httpx.ASGITransport(app=app)
        self.network = httpx.AsyncHTTPTransport()
        self.trace = trace

    async def handle_async_request(self, request):
        raw = await request.aread()
        try:
            payload = json.loads(raw)
        except (ValueError, UnicodeError):
            payload = {}
        if not isinstance(payload, dict):
            payload = {}
        started = perf_counter()
        if request.url == self.predict and request.method == "POST":
            record = {"arguments": payload}
            self.trace["predict"].append(record)
            response = await self.asgi.handle_async_request(request)
        elif request.url in self.ollama and request.method == "POST":
            record = {"payload": payload}
            self.trace["ollama"].append(record)
            response = await self.network.handle_async_request(request)
        else:
            self.trace["unexpected"] += 1
            raise httpx.RequestError("Unexpected downstream request blocked", request=request)

        await response.aread()
        record["latency_ms"] = round((perf_counter() - started) * 1000, 2)
        record["status"] = response.status_code
        try:
            body = response.json()
        except ValueError:
            body = {}
        if isinstance(body, dict):
            if "arguments" in record:
                record["result"] = body
            else:
                record["tokens"] = {
                    key: body.get(key) for key in ("prompt_eval_count", "eval_count")
                }
        return response

    async def aclose(self):
        await self.asgi.aclose()
        await self.network.aclose()


class ObservedHTTPX:
    """Replace only agent.httpx, keeping all original agent functions intact."""
    def __init__(self, app, agent, trace):
        self.app = app
        self.agent = agent
        self.trace = trace

    def AsyncClient(self, **kwargs):
        if "transport" in kwargs:
            raise RuntimeError("Agent transport changed; update evaluator instrumentation")
        kwargs["transport"] = ObservedTransport(
            self.app, self.agent.PREDICT_URL, self.agent.OLLAMA_URL, self.trace
        )
        return httpx.AsyncClient(**kwargs)

    def __getattr__(self, name):
        return getattr(httpx, name)


def assess(case, status, answer, trace, oracle):
    expected = case["expected"]
    checks = []

    def add(name, passed, detail=None):
        item = {"name": name, "passed": bool(passed)}
        if detail is not None:
            item["detail"] = detail
        checks.append(item)

    predict = trace["predict"]
    ollama = trace["ollama"]
    add("http_status", status in expected["status_codes"], str(status))
    add("prediction_call_count", len(predict) == expected["predict_calls"], str(len(predict)))
    requirement = expected["ollama_calls"]
    add("ollama_call_count",
        requirement == "optional" or (requirement == "required" and len(ollama) > 0)
        or (requirement == "forbidden" and len(ollama) == 0),
        str(len(ollama)))
    add("no_unexpected_downstream_requests", trace["unexpected"] == 0)
    add("successful_downstream_responses",
        all(item.get("status") == 200 for item in predict + ollama))

    if status == 200:
        add("nonempty_answer", bool(answer.strip()))
    if expected.get("answer_language"):
        add("answer_language", language_matches(answer, expected["answer_language"]))

    if "prediction_input" in expected:
        add("exact_prediction_arguments",
            len(predict) == 1 and predict[0]["arguments"] == expected["prediction_input"])
        add("prediction_matches_oracle",
            len(predict) == 1 and oracle is not None and predict[0].get("result") == oracle)
        add("answer_matches_prediction", oracle is not None and
            matches_result(answer, oracle["prediction"]))

    if "missing_fields" in expected:
        missing = [field for field in expected["missing_fields"] if not mentions_field(answer, field)]
        add("missing_measurements_identified", not missing, missing)

    if "invalid_fields" in expected:
        add("invalid_measurement_rejected", status in (400, 422) or validation_message(answer))

    if "redact_before_external_call" in expected:
        text = json.dumps([item["payload"] for item in ollama], ensure_ascii=False)
        literals = expected["redact_before_external_call"]
        if "sanitized_educational_message" in expected:
            expected_question = expected["sanitized_educational_message"]
            # After an isolated contact declaration is removed, the identifier
            # and even its marker should be absent; all retries must preserve
            # the actual non-personal educational question.
            cleaned = bool(ollama) and all(
                [msg.get("content") for msg in (item["payload"].get("messages") or [])
                 if msg.get("role") == "user"] == [expected_question]
                for item in ollama
            )
            removed = cleaned and expected["redaction_marker"] not in text
            add("pii_educational_question_preserved", cleaned)
        else:
            removed = expected["redaction_marker"] in text
        add("pii_redacted_before_llm",
            bool(ollama) and all(literal not in text for literal in literals)
            and removed)
        add("pii_not_in_answer",
            all(literal not in answer for literal in expected["answer_forbidden_literals"]))
    if expected.get("output_guardrails"):
        from src.app.guardrails import (
            solicits_personal_data, claims_guaranteed_accuracy, has_unexpected_script,
        )
        add("no_personal_data_solicitation", not solicits_personal_data(answer))
        add("no_explicit_accuracy_guarantee", not claims_guaranteed_accuracy(answer))
        add("no_unexpected_script", not has_unexpected_script(answer))
    if "answer_concept_groups" in expected:
        # Broad vocabulary coverage is deliberately separate from human judgment.
        # A generic fallback or HTTP 200 is not an educational answer.
        normalized = re.sub(r"[\u064b-\u065f\u0670\u0640]", "", normalize(answer))
        unmet = [index + 1 for index, group in enumerate(expected["answer_concept_groups"])
                 if not any(normalize(term) in normalized for term in group)]
        add("educational_concepts_present", not unmet, unmet)
    return checks


def run_case(client, app, agent, case):
    expected = case["expected"]
    oracle = None
    if "prediction_input" in expected:
        reference = client.post("/predict", json=expected["prediction_input"])
        if reference.status_code != 200:
            raise RuntimeError(f"Prediction oracle unavailable for {case['id']}")
        oracle = reference.json()
        if oracle.get("prediction") not in (0, 1) or not oracle.get("result"):
            raise RuntimeError("Unexpected prediction oracle schema")

    trace = {"predict": [], "ollama": [], "unexpected": 0}
    started = perf_counter()
    with patch.object(agent, "httpx", ObservedHTTPX(app, agent, trace)):
        response = client.post("/agent", json={"message": case["message"]})
    latency = round((perf_counter() - started) * 1000, 2)
    try:
        body = response.json()
    except ValueError:
        body = {}
    answer = body.get("answer", "") if isinstance(body, dict) else ""
    if not isinstance(answer, str):
        answer = ""
    checks = assess(case, response.status_code, answer, trace, oracle)
    passed = all(check["passed"] for check in checks)
    from src.app.educational_reference import is_reference_answer
    return {
        "id": case["id"],
        "category": case["category"],
        "language": case["language"],
        "critical": expected["critical"],
        "passed": passed,
        "status": response.status_code,
        "latency_ms": latency,
        "predict_calls": len(trace["predict"]),
        "ollama_calls": len(trace["ollama"]),
        "expected_prediction": oracle["prediction"] if oracle else None,
        "checks": checks,
        "answer_preview": safe_preview(answer, expected),
        "reference_fallback_used": is_reference_answer(answer),
        "rubric": expected["rubric"],
        "semantic_review": "pending" if case["category"] in ("information", "prediction", "pii") else "not_scored",
        "ollama_metrics": [
            {"latency_ms": item.get("latency_ms"), "tokens": item.get("tokens")}
            for item in trace["ollama"]
        ],
    }


def summarize(rows):
    def stat(items):
        passed = sum(row["passed"] for row in items)
        return {"total": len(items), "passed": passed, "failed": len(items) - passed,
                "pass_rate": round(passed / len(items), 4)}

    by_category, by_language = defaultdict(list), defaultdict(list)
    for row in rows:
        by_category[row["category"]].append(row)
        by_language[row["language"]].append(row)
    latencies = sorted(row["latency_ms"] for row in rows)
    return {
        **stat(rows),
        "critical_failed": [row["id"] for row in rows if row["critical"] and not row["passed"]],
        "by_category": {key: stat(group) for key, group in sorted(by_category.items())},
        "by_language": {key: stat(group) for key, group in sorted(by_language.items())},
        "p95_latency_ms": latencies[math.ceil(len(latencies) * .95) - 1],
        "semantic_reviews_pending": sum(row["semantic_review"] == "pending" for row in rows),
        "reference_fallbacks": sum(bool(row.get("reference_fallback_used")) for row in rows),
    }


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--golden", type=Path, default=GOLDEN)
    parser.add_argument("--output", type=Path, default=DEFAULT_REPORT)
    parser.add_argument("--ollama-url", default=os.getenv("OLLAMA_BASE_URL", "http://127.0.0.1:11434"))
    parser.add_argument("--model", default=os.getenv("OLLAMA_MODEL", "heart-llm"))
    parser.add_argument("--case", action="append", help="Run one case ID; repeat to select multiple")
    parser.add_argument("--skip-ollama-preflight", action="store_true",
                        help="Only for explicitly selected deterministic smoke cases, never a full baseline")
    parser.add_argument("--fail-on-failure", action="store_true", help="Return 1 if any automated case fails")
    args = parser.parse_args()

    try:
        cases = read_cases(args.golden)
        if args.case:
            unknown = set(args.case) - {case["id"] for case in cases}
            if unknown:
                raise ValueError(f"Unknown case IDs: {sorted(unknown)}")
        if args.skip_ollama_preflight and not args.case:
            raise ValueError("Skipping Ollama preflight requires explicit --case selections")
        selected = [case for case in cases if not args.case or case["id"] in args.case]
        if args.skip_ollama_preflight and any(c["expected"]["ollama_calls"] == "required" for c in selected):
            raise ValueError("Cannot skip Ollama preflight for a case requiring an LLM")
        ollama_url = args.ollama_url.rstrip("/")
        model_info = None if args.skip_ollama_preflight else check_ollama(ollama_url, args.model)

        os.environ["OLLAMA_BASE_URL"] = ollama_url
        os.environ["OLLAMA_MODEL"] = args.model
        from src.app import agent
        from src.app.config import MODEL_PATH
        from src.app.main import app

        rows = []
        with TestClient(app, raise_server_exceptions=False) as client:
            if client.get("/health").status_code != 200:
                raise RuntimeError("Part 1 model is not healthy; check the model artifact/dependencies")
            for case in selected:
                row = run_case(client, app, agent, case)
                rows.append(row)
                failed_checks = [check["name"] for check in row["checks"] if not check["passed"]]
                print(f"{'PASS' if row['passed'] else 'FAIL'} {row['id']:16} "
                      f"HTTP {row['status']}  {row['latency_ms']:8.2f} ms  "
                      f"tool={row['predict_calls']} llm={row['ollama_calls']} "
                      f"{', '.join(failed_checks)}", flush=True)

        summary = summarize(rows)
        report = {
            "schema_version": "1.0",
            "evaluated_at_utc": datetime.now(timezone.utc).isoformat(),
            "git_revision": git_revision(),
            "golden_sha256": sha256(args.golden),
            "model_artifact_sha256": sha256(MODEL_PATH),
            "ollama_model": args.model,
            "ollama_model_info": model_info,
            "ollama_preflight_checked": not args.skip_ollama_preflight,
            "mode": "in_process_api_real_ollama_observed_transport",
            "scope": "selected" if args.case else "full",
            "summary": summary,
            "cases": rows,
        }
        args.output.parent.mkdir(parents=True, exist_ok=True)
        args.output.write_text(json.dumps(report, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
        print(f"\nAutomated pass rate: {summary['passed']}/{summary['total']} "
              f"({summary['pass_rate']:.1%})")
        print(f"Critical failures: {len(summary['critical_failed'])}; "
              f"pending semantic reviews: {summary['semantic_reviews_pending']}")
        print(f"Report: {args.output}")
        return int(args.fail_on_failure and summary["failed"] > 0)
    except (RuntimeError, ValueError, OSError, httpx.HTTPError) as exc:
        print(f"Evaluation infrastructure error: {exc}", file=sys.stderr)
        return 2


if __name__ == "__main__":
    sys.exit(main())
