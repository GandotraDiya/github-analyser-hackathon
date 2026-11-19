"""Turn finished metric payloads into per-category checks. Does not re-parse source."""

from __future__ import annotations

from typing import Any

from app.evaluation.categories import CATEGORIES
from app.evaluation.signals import collect_signals

_CONFIDENCE = {"low": 0.4, "medium": 0.7, "high": 0.9}


def build_category_results(
    metrics: dict[str, Any],
    profile: dict[str, Any],
) -> dict[str, dict[str, Any]]:
    signals = collect_signals(metrics)
    selected = list(profile.get("categories") or [])
    configured = {
        str(row.get("id")): row
        for row in ((profile.get("scoring") or {}).get("categories") or [])
        if isinstance(row, dict) and row.get("id")
    }
    out: dict[str, dict[str, Any]] = {}
    for category_id in selected:
        spec = CATEGORIES[category_id]
        checks = _checks_for(category_id, metrics, signals)
        mandatory = set(spec["default_mandatory"])
        for row in configured.get(category_id, {}).get("checks") or []:
            if row.get("mandatory"):
                mandatory.add(str(row["id"]))
        status = _rollup(checks, mandatory)
        payload: dict[str, Any] = {
            "status": status,
            "checks": {item["id"]: item for item in checks},
        }
        if category_id == "ai_agents":
            payload["agents"] = (metrics.get("agent_analysis") or {}).get("agent_counts") or {}
        out[category_id] = payload
    return out


def _checks_for(category_id: str, metrics: dict[str, Any], signals: dict[str, Any]) -> list[dict[str, Any]]:
    builder = _BUILDERS.get(category_id, _unsupported)
    return builder(metrics, signals)


def _check(
    check_id: str,
    status: str,
    evidence: str,
    *,
    file: str | None = None,
    line: int | None = None,
    confidence: str = "medium",
) -> dict[str, Any]:
    return {
        "id": check_id,
        "status": status,
        "confidence": _CONFIDENCE.get(confidence, 0.5),
        "confidence_label": confidence,
        "evidence": evidence,
        "file": file,
        "line": line,
        "method": "static",
        "reason": None if status == "pass" else evidence,
    }


def _rollup(checks: list[dict[str, Any]], mandatory: set[str]) -> str:
    by_id = {item["id"]: item["status"] for item in checks}
    if not by_id:
        return "not_verifiable"
    mandatory_status = [by_id[name] for name in mandatory if name in by_id]
    if any(status == "fail" for status in mandatory_status):
        return "fail"
    if any(status == "not_verifiable" for status in mandatory_status):
        return "not_verifiable"
    values = list(by_id.values())
    if all(status in {"pass", "not_applicable"} for status in values):
        return "pass"
    if any(status == "pass" for status in values) or any(status == "partial" for status in values):
        return "partial"
    if all(status == "not_verifiable" for status in values):
        return "not_verifiable"
    return "fail"


def _ai(metrics: dict[str, Any], _signals: dict[str, Any]) -> list[dict[str, Any]]:
    data = metrics.get("ai_usage") or {}
    if not data:
        return [_check("invocation", "not_verifiable", "AI metric did not run.", confidence="low")]
    level = int(data.get("integration_level") or 0)
    invoked = bool(data.get("model_invocation_detected"))
    output_used = bool(data.get("model_output_used"))
    providers = ", ".join(data.get("providers") or []) or "none"
    files = data.get("evidence_files") or []
    file = files[0] if files else None
    sdk = "pass" if level >= 3 else ("partial" if level == 2 else "fail")
    config = "pass" if level >= 2 else ("partial" if level == 1 else "fail")
    invocation = "pass" if invoked or level >= 4 else "fail"
    output = "pass" if output_used else ("fail" if invoked else "not_verifiable")
    meaningful = "pass" if invoked and output_used else ("partial" if invoked else "fail")
    env_names = data.get("env_var_names") or []
    config_evidence = "Dependency or SDK configuration evidence."
    if env_names:
        config_evidence = "Environment variable names: " + ", ".join(env_names) + "."
    error = "pass" if data.get("retry_or_fallback") else "not_verifiable"
    error_evidence = (
        "Retry or fallback wording is present."
        if error == "pass"
        else "Static scan does not prove retry or fallback behavior."
    )
    return [
        _check("sdk", sdk, f"Integration level {level}; providers: {providers}.", file=file, confidence="high"),
        _check("configuration", config, config_evidence, file=file),
        _check("invocation", invocation, "Model invocation evidence." if invocation == "pass" else "No model invocation found.", file=file, confidence="high"),
        _check("output_used", output, "Model output reaches application logic." if output == "pass" else "Model output use was not shown.", file=file),
        _check("meaningful_usage", meaningful, "Invocation and output use are both present." if meaningful == "pass" else "AI is not shown contributing to application logic.", file=file),
        _check("error_handling", error, error_evidence, confidence="low"),
    ]


def _agents(metrics: dict[str, Any], _signals: dict[str, Any]) -> list[dict[str, Any]]:
    data = metrics.get("agent_analysis") or {}
    counts = data.get("agent_counts") or {}
    detected = int(counts.get("detected") or 0)
    implemented = int(counts.get("implemented") or 0)
    invoked = int(counts.get("actively_invoked") or 0)
    orchestrated = int(counts.get("orchestrated") or 0)
    rows = counts.get("agents") or []
    file = rows[0].get("file") if rows else None
    line = rows[0].get("line") if rows else None
    evidence = data.get("agent_evidence") or {}
    imported = (evidence.get("framework_dependencies") or {}).get("imported") or []
    framework = "pass" if imported else ("fail" if evidence.get("naming_or_manifest_only") else "not_verifiable")
    return [
        _check("framework", framework, f"Imported frameworks: {', '.join(imported) or 'none'}.", confidence="high"),
        _check("detected", "pass" if detected else "fail", f"Detected {detected} agent symbols.", file=file, line=line, confidence="high"),
        _check("implemented", "pass" if implemented else ("fail" if detected else "not_verifiable"), f"Implemented {implemented}."),
        _check("invoked", "pass" if invoked else ("fail" if implemented else "not_verifiable"), f"Actively invoked {invoked}; not invoked {counts.get('not_invoked', 0)}.", confidence="high"),
        _check("orchestrated", "pass" if orchestrated else "not_verifiable", f"Orchestrated {orchestrated}.", confidence="medium"),
    ]


def _side(metrics: dict[str, Any], side: str) -> dict[str, Any]:
    block = (metrics.get("fullstack") or {}).get(side) or {}
    return block if isinstance(block, dict) else {}


def _frontend(metrics: dict[str, Any], _signals: dict[str, Any]) -> list[dict[str, Any]]:
    front = _side(metrics, "frontend")
    detected = bool(front.get("detected"))
    framework = front.get("framework") or "none"
    calls = (metrics.get("frontend_backend") or {}).get("frontend_requests") or []
    return [
        _check("framework", "pass" if detected else "fail", f"Frontend framework: {framework}.", confidence="high"),
        _check("api_calls", "pass" if calls else "not_verifiable", f"{len(calls)} frontend HTTP calls.", confidence="medium"),
        _check("responsive", "not_verifiable", "Responsive layout is not proven by static file names.", confidence="low"),
    ]


def _backend(metrics: dict[str, Any], _signals: dict[str, Any]) -> list[dict[str, Any]]:
    back = _side(metrics, "backend")
    detected = bool(back.get("detected"))
    framework = back.get("framework") or "none"
    routes = (metrics.get("frontend_backend") or {}).get("backend_routes") or []
    return [
        _check("framework", "pass" if detected else "fail", f"Backend framework: {framework}.", confidence="high"),
        _check("endpoints", "pass" if routes else ("partial" if detected else "fail"), f"{len(routes)} backend routes."),
        _check("validation", "not_verifiable", "Request validation depth is not fully proven statically.", confidence="low"),
    ]


def _fullstack(metrics: dict[str, Any], _signals: dict[str, Any]) -> list[dict[str, Any]]:
    front = bool(_side(metrics, "frontend").get("detected"))
    back = bool(_side(metrics, "backend").get("detected"))
    link = metrics.get("frontend_backend") or {}
    connected = link.get("connected") is True
    return [
        _check("frontend_present", "pass" if front else "fail", "Frontend implementation evidence." if front else "No frontend implementation evidence.", confidence="high"),
        _check("backend_present", "pass" if back else "fail", "Backend implementation evidence." if back else "No backend implementation evidence.", confidence="high"),
        _check(
            "connected",
            "pass" if connected else "fail",
            "At least one frontend call matches a backend route." if connected else "No matched frontend-to-backend route.",
            confidence="high",
        ),
    ]


def _architecture(metrics: dict[str, Any], _signals: dict[str, Any]) -> list[dict[str, Any]]:
    data = metrics.get("fullstack") or {}
    kind = data.get("application_type") or "unknown"
    signals = data.get("signals") or []
    known = kind not in {"unknown", None, ""}
    return [
        _check("application_type", "pass" if known else "not_verifiable", f"Classified as {kind}.", confidence="medium"),
        _check("modularity", "partial" if signals else "not_verifiable", f"{len(signals)} architecture signals."),
    ]


def _database(metrics: dict[str, Any], _signals: dict[str, Any]) -> list[dict[str, Any]]:
    data = metrics.get("database_integration") or {}
    tech = data.get("technologies") or []
    used = bool(data.get("used"))
    return [
        _check("technology", "pass" if tech else "fail", f"Technologies: {', '.join(tech) or 'none'}."),
        _check("usage", "pass" if used else ("fail" if tech else "not_verifiable"), data.get("evidence") or "No query or client use site."),
    ]


def _api(metrics: dict[str, Any], _signals: dict[str, Any]) -> list[dict[str, Any]]:
    link = metrics.get("frontend_backend") or {}
    routes = link.get("backend_routes") or []
    external = link.get("unmatched_frontend") or []
    return [
        _check("internal_routes", "pass" if routes else "not_verifiable", f"{len(routes)} backend routes."),
        _check("external_clients", "partial" if external else "not_verifiable", f"{len(external)} unmatched frontend calls may be external APIs."),
    ]


def _devops(metrics: dict[str, Any], _signals: dict[str, Any]) -> list[dict[str, Any]]:
    data = metrics.get("devops") or {}
    return [
        _check("container", "pass" if data.get("container_files") else "fail", _join(data.get("container_files"), "No Dockerfile or compose file.")),
        _check("ci", "pass" if data.get("ci_files") else "not_verifiable", _join(data.get("ci_files"), "No CI workflow file.")),
        _check("deployed", "not_verifiable", "Configuration does not prove the application is deployed.", confidence="low"),
    ]


def _security(metrics: dict[str, Any], _signals: dict[str, Any]) -> list[dict[str, Any]]:
    data = metrics.get("security_review") or {}
    env_files = data.get("committed_env_files") or []
    secrets = data.get("redacted_findings") or []
    auth = data.get("auth_files") or []
    env_status = "fail" if env_files else "pass"
    secret_status = "fail" if secrets else "not_verifiable"
    return [
        _check("committed_env", env_status, _join(env_files, "No committed .env file in the tree."), file=env_files[0] if env_files else None, confidence="high"),
        _check("hardcoded_secrets", secret_status, "Redacted credential pattern found." if secrets else "No secret pattern in fetched text. Older git history was not scanned.", confidence="medium"),
        _check("auth_reference", "partial" if auth else "not_verifiable", _join(auth, "No auth middleware filename match.")),
    ]


def _testing(metrics: dict[str, Any], _signals: dict[str, Any]) -> list[dict[str, Any]]:
    data = metrics.get("testing_reliability") or {}
    tests = data.get("test_files") or []
    assertions = int(data.get("assertion_files") or 0)
    ci = bool(data.get("ci_mentions_tests"))
    return [
        _check("test_files", "pass" if tests else "fail", f"{len(tests)} test files."),
        _check("assertions", "pass" if assertions else ("partial" if tests else "fail"), f"Assertion-like content in {assertions} fetched test files."),
        _check("ci_runs_tests", "partial" if ci else "not_verifiable", "CI config mentions tests." if ci else "CI execution was not observed.", confidence="low"),
    ]


def _quality(metrics: dict[str, Any], _signals: dict[str, Any]) -> list[dict[str, Any]]:
    data = metrics.get("code_quality") or {}
    linters = data.get("linter_files") or []
    return [
        _check("linters", "pass" if linters else "not_verifiable", _join(linters, "No linter or formatter config.")),
        _check("layout", "partial" if data.get("source_files") else "not_verifiable", f"{data.get('source_files', 0)} source files."),
    ]


def _alignment(metrics: dict[str, Any], _signals: dict[str, Any]) -> list[dict[str, Any]]:
    data = metrics.get("solution_fit") or {}
    if not data or data.get("status") == "skipped":
        reason = data.get("reasoning") or data.get("skip_reason") or "Solution fit did not run."
        return [
            _check("alignment", "not_verifiable", reason, confidence="low"),
            _check("claimed_features", "not_verifiable", reason, confidence="low"),
        ]
    try:
        score = float(data.get("alignment_score") or 0)
    except (TypeError, ValueError):
        score = 0.0
    if score >= 6:
        status = "pass"
    elif score >= 3:
        status = "partial"
    else:
        status = "fail"
    claimed = "pass" if data.get("implements_claimed_solution") else status
    return [
        _check("alignment", status, data.get("reasoning") or f"Alignment score {score}.", confidence=str(data.get("confidence") or "medium")),
        _check("claimed_features", claimed, "Claimed features matched implementation evidence." if claimed == "pass" else "Claimed features were not verified in code."),
    ]


def _functional(metrics: dict[str, Any], signals: dict[str, Any]) -> list[dict[str, Any]]:
    connected = (metrics.get("frontend_backend") or {}).get("connected") is True
    placeholders = signals.get("placeholder_findings") or []
    return [
        _check("connected_workflow", "pass" if connected else "partial", "Frontend and backend calls match." if connected else "No matched end-to-end HTTP workflow."),
        _check("placeholders", "fail" if placeholders else "pass", f"{len(placeholders)} placeholder or fake-AI findings." if placeholders else "No placeholder findings in the AI scan."),
    ]


def _authenticity(metrics: dict[str, Any], signals: dict[str, Any]) -> list[dict[str, Any]]:
    manifest_only = signals.get("manifest_only_dependencies") or []
    placeholders = signals.get("placeholder_findings") or []
    readme_only = bool(signals.get("readme_only_agent"))
    depth = "fail" if readme_only and not (metrics.get("ai_usage") or {}).get("model_invocation_detected") else "pass"
    if manifest_only and depth == "pass":
        depth = "partial"
    return [
        _check("manifest_only", "partial" if manifest_only else "pass", f"Manifest-only dependencies: {', '.join(manifest_only) or 'none'}."),
        _check("placeholders", "fail" if placeholders else depth, "Placeholder findings present." if placeholders else "No placeholder rule failed."),
    ]


def _performance(metrics: dict[str, Any], _signals: dict[str, Any]) -> list[dict[str, Any]]:
    data = metrics.get("performance_signals") or {}
    return [
        _check("caching", "partial" if data.get("cache_files") else "not_verifiable", _join(data.get("cache_files"), "No cache-related file. Runtime cost was not measured."), confidence="low"),
        _check("async_work", "partial" if data.get("async_files") else "not_verifiable", _join(data.get("async_files"), "No async worker filename. Scalability was not measured."), confidence="low"),
    ]


def _docs(metrics: dict[str, Any], _signals: dict[str, Any]) -> list[dict[str, Any]]:
    data = metrics.get("documentation") or {}
    found = bool(data.get("readme_found"))
    setup = bool(data.get("readme_has_local_setup"))
    return [
        _check("readme", "pass" if found else "fail", data.get("reasoning") or "README presence.", file=data.get("readme_path"), confidence="high"),
        _check("setup", "pass" if setup else ("partial" if found else "fail"), "Setup instructions." if setup else "Setup instructions are incomplete or missing."),
    ]


def _github(metrics: dict[str, Any], _signals: dict[str, Any]) -> list[dict[str, Any]]:
    data = metrics.get("repo_health") or {}
    count = int(data.get("commit_count") or 0)
    messages = bool(data.get("commit_messages_present"))
    return [
        _check("history", "pass" if count else "not_verifiable", f"{count} commits in the fetched window. Count is not a quality score.", confidence="medium"),
        _check("messages", "pass" if messages else "not_verifiable", "Fetched commits include messages." if messages else "Commit messages were not available."),
    ]


def _innovation(metrics: dict[str, Any], _signals: dict[str, Any]) -> list[dict[str, Any]]:
    ai = metrics.get("ai_usage") or {}
    kind = (metrics.get("fullstack") or {}).get("application_type")
    used = bool(ai.get("model_output_used"))
    if used and kind not in {None, "unknown"}:
        status = "partial"
        evidence = "Implemented AI output use inside a classified application. This is not an originality score."
    else:
        status = "not_verifiable"
        evidence = "Not enough implemented capability to comment on differentiation."
    return [_check("implemented_capabilities", status, evidence, confidence="low")]


def _unsupported(metrics: dict[str, Any], _signals: dict[str, Any]) -> list[dict[str, Any]]:
    del metrics
    return [_check("unsupported", "not_verifiable", "No adapter for this category.", confidence="low")]


def _join(values: list[str] | None, empty: str) -> str:
    if not values:
        return empty
    return ", ".join(values[:8])


_BUILDERS = {
    "ai_integration": _ai,
    "ai_agents": _agents,
    "frontend": _frontend,
    "backend": _backend,
    "fullstack": _fullstack,
    "architecture": _architecture,
    "database": _database,
    "api_integration": _api,
    "devops": _devops,
    "security": _security,
    "testing": _testing,
    "code_quality": _quality,
    "problem_alignment": _alignment,
    "functional_completeness": _functional,
    "authenticity": _authenticity,
    "performance": _performance,
    "documentation": _docs,
    "github_practices": _github,
    "innovation": _innovation,
}
