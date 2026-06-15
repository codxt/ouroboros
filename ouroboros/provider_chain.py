"""Provider-chain configuration shared by runtime and Web UI."""

from __future__ import annotations

import json
import os
import pathlib
import re
import tempfile
import time
import urllib.error
import urllib.request
from typing import Any, Dict, List, Tuple


PROVIDER_CHAIN_SENTINEL = "provider-chain"
DEFAULT_PROVIDER_CHAIN_FILE = "/var/lib/ouroboros/providers.json"
DEFAULT_MODEL_BENCHMARK_FILE = "/var/lib/ouroboros/model-benchmarks.json"
MASKED_SECRET = "********"
VALID_ROLES = {"main", "code", "light"}
MODEL_TESTS = {"exact", "json", "review"}


def provider_chain_path() -> pathlib.Path:
    return pathlib.Path(
        str(os.environ.get("OUROBOROS_PROVIDER_CHAIN_FILE") or DEFAULT_PROVIDER_CHAIN_FILE).strip()
        or DEFAULT_PROVIDER_CHAIN_FILE
    )


def model_benchmark_path() -> pathlib.Path:
    return pathlib.Path(
        str(os.environ.get("OUROBOROS_MODEL_BENCHMARK_FILE") or DEFAULT_MODEL_BENCHMARK_FILE).strip()
        or DEFAULT_MODEL_BENCHMARK_FILE
    )


def env_json_present() -> bool:
    return bool(str(os.environ.get("OUROBOROS_PROVIDER_CHAIN_JSON") or "").strip())


def _env_present(env_name: str) -> bool:
    return bool(str(os.environ.get(env_name, "") or "").strip())


def provider_chain_default_config() -> Dict[str, Any]:
    return {
        "provider_chain": [
            {
                "label": "Xiaomi MiMo",
                "base_url": os.environ.get("XIAOMI_MIMO_BASE_URL", "https://token-plan-ams.xiaomimimo.com/v1"),
                "api_key_env": "XIAOMI_MIMO_API_KEY",
                "models": {
                    "main": os.environ.get("XIAOMI_MIMO_MODEL_MAIN", "MiMo-V2.5-Pro"),
                    "code": os.environ.get("XIAOMI_MIMO_MODEL_CODE", "MiMo-V2.5-Pro"),
                    "light": os.environ.get("XIAOMI_MIMO_MODEL_LIGHT", "MiMo-V2.5"),
                },
                "cost_model": "subscription",
                "enabled": _env_present("XIAOMI_MIMO_API_KEY"),
            },
            {
                "label": "DeepSeek",
                "base_url": os.environ.get("DEEPSEEK_BASE_URL", "https://api.deepseek.com/v1"),
                "api_key_env": "DEEPSEEK_API_KEY",
                "models": {
                    "main": os.environ.get("DEEPSEEK_MODEL_MAIN", "deepseek-chat"),
                    "code": os.environ.get("DEEPSEEK_MODEL_CODE", "deepseek-chat"),
                    "light": os.environ.get("DEEPSEEK_MODEL_LIGHT", "deepseek-chat"),
                },
                "cost_model": "metered",
                "enabled": _env_present("DEEPSEEK_API_KEY"),
            },
            {
                "label": "NVIDIA NIM",
                "base_url": os.environ.get("NVIDIA_BASE_URL", "https://integrate.api.nvidia.com/v1"),
                "api_key_env": "NVIDIA_API_KEY",
                "models": {
                    "main": os.environ.get("NVIDIA_MODEL_MAIN", "nvidia/llama-3.3-nemotron-super-49b-v1"),
                    "code": os.environ.get("NVIDIA_MODEL_CODE", "nvidia/llama-3.3-nemotron-super-49b-v1"),
                    "light": os.environ.get("NVIDIA_MODEL_LIGHT", "meta/llama-3.1-8b-instruct"),
                },
                "cost_model": "metered",
                "enabled": _env_present("NVIDIA_API_KEY"),
            },
            {
                "label": "MiniMax",
                "base_url": os.environ.get("MINIMAX_BASE_URL", "https://api.minimax.io/v1"),
                "api_key_env": "MINIMAX_API_KEY",
                "models": {
                    "main": os.environ.get("MINIMAX_MODEL_MAIN", "MiniMax-Text-01"),
                    "code": os.environ.get("MINIMAX_MODEL_CODE", "MiniMax-Text-01"),
                    "light": os.environ.get("MINIMAX_MODEL_LIGHT", "MiniMax-Text-01"),
                },
                "cost_model": "metered",
                "enabled": _env_present("MINIMAX_API_KEY"),
            },
            {
                "label": "Z.AI",
                "base_url": os.environ.get("ZAI_BASE_URL", "https://api.z.ai/api/paas/v4"),
                "api_key_env": "ZAI_API_KEY",
                "models": {
                    "main": os.environ.get("ZAI_MODEL_MAIN", "glm-4.5"),
                    "code": os.environ.get("ZAI_MODEL_CODE", "glm-4.5"),
                    "light": os.environ.get("ZAI_MODEL_LIGHT", "glm-4.5-air"),
                },
                "cost_model": "metered",
                "enabled": _env_present("ZAI_API_KEY"),
            },
            {
                "label": "OpenCode-compatible",
                "base_url": os.environ.get("OPENCODE_BASE_URL", ""),
                "api_key_env": "OPENCODE_API_KEY",
                "models": {
                    "main": os.environ.get("OPENCODE_MODEL_MAIN", ""),
                    "code": os.environ.get("OPENCODE_MODEL_CODE", ""),
                    "light": os.environ.get("OPENCODE_MODEL_LIGHT", ""),
                },
                "cost_model": "external",
                "enabled": bool(os.environ.get("OPENCODE_BASE_URL", "").strip()),
            },
        ]
    }


def provider_chain_env_fallback_requested() -> bool:
    return any(
        _env_present(key)
        for key in (
            "XIAOMI_MIMO_API_KEY",
            "DEEPSEEK_API_KEY",
            "NVIDIA_API_KEY",
            "MINIMAX_API_KEY",
            "ZAI_API_KEY",
            "OPENCODE_BASE_URL",
        )
    )


def provider_chain_has_enabled_entries(config: Dict[str, Any]) -> bool:
    entries = config.get("provider_chain") if isinstance(config, dict) else []
    if not isinstance(entries, list):
        return False
    return any(isinstance(entry, dict) and entry.get("enabled") is not False for entry in entries)


def load_provider_chain_config() -> Tuple[Dict[str, Any], str, pathlib.Path]:
    raw_json = os.environ.get("OUROBOROS_PROVIDER_CHAIN_JSON", "")
    path = provider_chain_path()
    if raw_json.strip():
        try:
            data = json.loads(raw_json)
        except Exception as exc:
            raise RuntimeError("OUROBOROS_PROVIDER_CHAIN_JSON is not valid JSON") from exc
        return data if isinstance(data, dict) else {}, "env_json", path

    if path.is_file():
        try:
            data = json.loads(path.read_text(encoding="utf-8"))
        except Exception as exc:
            raise RuntimeError(f"Provider chain file is not valid JSON: {path}") from exc
        if (
            isinstance(data, dict)
            and not provider_chain_has_enabled_entries(data)
            and provider_chain_env_fallback_requested()
        ):
            return provider_chain_default_config(), "default_env_fallback", path
        return data if isinstance(data, dict) else {}, "file", path

    if provider_chain_env_fallback_requested():
        return provider_chain_default_config(), "default_env_fallback", path
    return {"provider_chain": []}, "empty", path


def _clean_string(value: Any) -> str:
    return str(value or "").strip()


def looks_masked_secret(value: Any) -> bool:
    text = _clean_string(value)
    return text == MASKED_SECRET or bool(re.fullmatch(r"\*{4,}", text)) or text.endswith("...")


def _existing_keys_by_label(existing: Dict[str, Any]) -> Dict[str, str]:
    out: Dict[str, str] = {}
    entries = existing.get("provider_chain") if isinstance(existing, dict) else []
    if not isinstance(entries, list):
        return out
    for entry in entries:
        if not isinstance(entry, dict):
            continue
        label = _clean_string(entry.get("label"))
        key = _clean_string(entry.get("api_key"))
        if label and key:
            out[label] = key
    return out


def normalize_provider_entry(entry: Dict[str, Any], idx: int) -> Dict[str, Any]:
    if not isinstance(entry, dict):
        raise ValueError(f"provider_chain[{idx}] must be an object")
    models = entry.get("models") if isinstance(entry.get("models"), dict) else {}
    normalized = {
        "label": _clean_string(entry.get("label") or f"provider-{idx + 1}"),
        "base_url": _clean_string(entry.get("base_url")),
        "api_key_env": _clean_string(entry.get("api_key_env")),
        "api_key": _clean_string(entry.get("api_key")),
        "models": {
            "main": _clean_string(models.get("main")),
            "code": _clean_string(models.get("code")),
            "light": _clean_string(models.get("light")),
        },
        "cost_model": _clean_string(entry.get("cost_model")),
        "enabled": bool(entry.get("enabled")) if entry.get("enabled") is not None else False,
    }
    headers = entry.get("default_headers")
    if isinstance(headers, dict):
        normalized["default_headers"] = {str(k): str(v) for k, v in headers.items()}
    return normalized


def validate_provider_chain_config(config: Dict[str, Any]) -> Dict[str, Any]:
    if not isinstance(config, dict):
        raise ValueError("request body must be an object")
    entries = config.get("provider_chain")
    if not isinstance(entries, list):
        raise ValueError("provider_chain must be a list")
    normalized_entries: List[Dict[str, Any]] = []
    seen = set()
    for idx, entry in enumerate(entries):
        normalized = normalize_provider_entry(entry, idx)
        label = normalized["label"]
        if not label:
            raise ValueError(f"provider_chain[{idx}].label is required")
        if label in seen:
            raise ValueError(f"provider label must be unique: {label}")
        seen.add(label)
        if normalized["enabled"]:
            if not normalized["base_url"]:
                raise ValueError(f"{label}: base_url is required when enabled")
            for role in ("main", "code", "light"):
                if not normalized["models"].get(role):
                    raise ValueError(f"{label}: models.{role} is required when enabled")
        normalized_entries.append(normalized)
    return {"provider_chain": normalized_entries}


def rehydrate_masked_api_keys(incoming: Dict[str, Any], existing: Dict[str, Any]) -> Dict[str, Any]:
    existing_keys = _existing_keys_by_label(existing)
    out = {"provider_chain": []}
    for idx, entry in enumerate(incoming.get("provider_chain") or []):
        clone = dict(entry)
        label = _clean_string(clone.get("label") or f"provider-{idx + 1}")
        if looks_masked_secret(clone.get("api_key")):
            clone["api_key"] = existing_keys.get(label, "")
        out["provider_chain"].append(clone)
    return out


def atomic_write_provider_chain(config: Dict[str, Any], path: pathlib.Path | None = None) -> None:
    target = pathlib.Path(path or provider_chain_path())
    target.parent.mkdir(parents=True, exist_ok=True)
    fd, tmp_name = tempfile.mkstemp(prefix=f".{target.name}.", suffix=".tmp", dir=str(target.parent))
    try:
        with os.fdopen(fd, "w", encoding="utf-8") as handle:
            json.dump(config, handle, indent=2, ensure_ascii=False)
            handle.write("\n")
        pathlib.Path(tmp_name).replace(target)
    finally:
        try:
            pathlib.Path(tmp_name).unlink()
        except FileNotFoundError:
            pass


def atomic_write_json(data: Any, path: pathlib.Path) -> None:
    target = pathlib.Path(path)
    target.parent.mkdir(parents=True, exist_ok=True)
    fd, tmp_name = tempfile.mkstemp(prefix=f".{target.name}.", suffix=".tmp", dir=str(target.parent))
    try:
        with os.fdopen(fd, "w", encoding="utf-8") as handle:
            json.dump(data, handle, indent=2, ensure_ascii=False)
            handle.write("\n")
        pathlib.Path(tmp_name).replace(target)
    finally:
        try:
            pathlib.Path(tmp_name).unlink()
        except FileNotFoundError:
            pass


def _mask_stored_key(value: str) -> str:
    return MASKED_SECRET if value else ""


def mask_provider_chain_config(config: Dict[str, Any]) -> Dict[str, Any]:
    entries = config.get("provider_chain") if isinstance(config, dict) else []
    masked: List[Dict[str, Any]] = []
    for idx, entry in enumerate(entries if isinstance(entries, list) else []):
        if not isinstance(entry, dict):
            continue
        clone = normalize_provider_entry(entry, idx)
        stored_key = _clean_string(entry.get("api_key"))
        env_name = _clean_string(entry.get("api_key_env"))
        clone["api_key"] = _mask_stored_key(stored_key)
        clone["api_key_configured"] = bool(stored_key or (env_name and os.environ.get(env_name)))
        masked.append(clone)
    return {"provider_chain": masked}


def enabled_provider_labels(config: Dict[str, Any]) -> List[str]:
    entries = config.get("provider_chain") if isinstance(config, dict) else []
    out: List[str] = []
    for idx, entry in enumerate(entries if isinstance(entries, list) else []):
        if isinstance(entry, dict) and entry.get("enabled") is not False:
            out.append(_clean_string(entry.get("label") or f"provider-{idx + 1}"))
    return out


def provider_chain_targets(config: Dict[str, Any], role: str) -> List[Dict[str, Any]]:
    normalized_role = role if role in VALID_ROLES else "main"
    entries = config.get("provider_chain") if isinstance(config, dict) else []
    targets: List[Dict[str, Any]] = []
    for idx, entry in enumerate(entries if isinstance(entries, list) else []):
        if not isinstance(entry, dict) or entry.get("enabled") is False:
            continue
        label = _clean_string(entry.get("label") or f"provider-{idx + 1}")
        base_url = _clean_string(entry.get("base_url"))
        models = entry.get("models") if isinstance(entry.get("models"), dict) else {}
        model_name = _clean_string(models.get(normalized_role) or models.get("main"))
        if not base_url or not model_name:
            continue
        api_key = _clean_string(entry.get("api_key"))
        api_key_env = _clean_string(entry.get("api_key_env"))
        if api_key_env:
            api_key = _clean_string(os.environ.get(api_key_env)) or api_key
        targets.append({
            "provider": PROVIDER_CHAIN_SENTINEL,
            "chain_label": label,
            "resolved_model": model_name,
            "usage_model": f"{label}/{model_name}",
            "api_key": api_key,
            "base_url": base_url,
            "default_headers": dict(entry.get("default_headers") or {}),
            "supports_openrouter_extensions": False,
            "supports_generation_cost": False,
            "request_timeout": float(os.environ.get("OUROBOROS_PROVIDER_TIMEOUT_SEC", "120") or 120),
        })
    return targets


def build_provider_test_target(config: Dict[str, Any], label: str, role: str) -> Dict[str, Any]:
    normalized_role = role if role in VALID_ROLES else "main"
    wanted = _clean_string(label)
    entries = config.get("provider_chain") if isinstance(config, dict) else []
    for idx, entry in enumerate(entries if isinstance(entries, list) else []):
        if not isinstance(entry, dict):
            continue
        entry_label = _clean_string(entry.get("label") or f"provider-{idx + 1}")
        if entry_label != wanted:
            continue
        temp_config = {"provider_chain": [dict(entry, enabled=True)]}
        targets = provider_chain_targets(temp_config, normalized_role)
        if not targets:
            raise ValueError(f"{entry_label}: base_url and models.{normalized_role} are required")
        return targets[0]
    raise ValueError(f"provider not found: {wanted}")


def find_provider_entry(config: Dict[str, Any], label: str) -> Dict[str, Any]:
    wanted = _clean_string(label)
    entries = config.get("provider_chain") if isinstance(config, dict) else []
    for idx, entry in enumerate(entries if isinstance(entries, list) else []):
        if not isinstance(entry, dict):
            continue
        entry_label = _clean_string(entry.get("label") or f"provider-{idx + 1}")
        if entry_label == wanted:
            return normalize_provider_entry(entry, idx)
    raise ValueError(f"provider not found: {wanted}")


def configured_provider_models(config: Dict[str, Any], label: str) -> List[str]:
    entry = find_provider_entry(config, label)
    models = entry.get("models") if isinstance(entry.get("models"), dict) else {}
    out: List[str] = []
    seen = set()
    for role in ("main", "code", "light"):
        model = _clean_string(models.get(role))
        if model and model not in seen:
            seen.add(model)
            out.append(model)
    return out


def _target_for_model(config: Dict[str, Any], label: str, model: str) -> Dict[str, Any]:
    entry = find_provider_entry(config, label)
    entry["models"] = {"main": _clean_string(model), "code": _clean_string(model), "light": _clean_string(model)}
    target = build_provider_test_target({"provider_chain": [entry]}, label, "main")
    target["resolved_model"] = _clean_string(model)
    target["usage_model"] = f"{label}/{model}"
    return target


def load_candidate_models_for_provider(config: Dict[str, Any], label: str, timeout_sec: float = 20.0) -> Dict[str, Any]:
    target = build_provider_test_target(config, label, "main")
    base_url = _clean_string(target.get("base_url")).rstrip("/")
    if not base_url:
        raise ValueError(f"{label}: base_url is required")
    request = urllib.request.Request(
        f"{base_url}/models",
        headers={
            "Authorization": f"Bearer {_clean_string(target.get('api_key'))}",
            "Accept": "application/json",
            **{str(k): str(v) for k, v in dict(target.get("default_headers") or {}).items()},
        },
        method="GET",
    )
    try:
        with urllib.request.urlopen(request, timeout=max(1.0, min(float(timeout_sec or 20), 60.0))) as response:
            payload = json.loads(response.read().decode("utf-8"))
    except urllib.error.HTTPError as exc:
        raise RuntimeError(f"/models returned HTTP {exc.code}") from exc
    except urllib.error.URLError as exc:
        raise RuntimeError(f"/models request failed: {exc.reason}") from exc

    models: List[str] = []
    if isinstance(payload, dict) and isinstance(payload.get("data"), list):
        for item in payload["data"]:
            if isinstance(item, dict):
                model_id = _clean_string(item.get("id") or item.get("model"))
                if model_id:
                    models.append(model_id)
            elif isinstance(item, str):
                models.append(_clean_string(item))
    elif isinstance(payload, dict) and isinstance(payload.get("models"), list):
        models = [_clean_string(item) for item in payload["models"] if _clean_string(item)]
    elif isinstance(payload, list):
        models = [_clean_string(item.get("id") if isinstance(item, dict) else item) for item in payload]
    return {"models": sorted(set(filter(None, models))), "source": "provider"}


def _test_prompt(test_name: str) -> List[Dict[str, str]]:
    if test_name == "json":
        return [{"role": "user", "content": 'Return only this strict JSON object: {"ok":true,"name":"ouroboros"}'}]
    if test_name == "review":
        return [{"role": "user", "content": 'Return only JSON: {"findings":[{"severity":"info","message":"ok"}]}'}]
    return [{"role": "user", "content": "Reply exactly: ouroboros-provider-ok"}]


def _evaluate_test_output(test_name: str, text: str) -> bool:
    clean = _clean_string(text)
    if test_name == "exact":
        return clean == "ouroboros-provider-ok"
    try:
        payload = json.loads(clean)
    except Exception:
        return False
    if test_name == "json":
        return isinstance(payload, dict) and payload.get("ok") is True and payload.get("name") == "ouroboros"
    if test_name == "review":
        return isinstance(payload, dict) and isinstance(payload.get("findings"), list)
    return False


def test_single_provider_model(
    config: Dict[str, Any],
    label: str,
    model: str,
    tests: List[str] | None = None,
    timeout_sec: float = 60.0,
) -> Dict[str, Any]:
    selected = [str(item).strip().lower() for item in (tests or ["exact", "json", "review"])]
    selected = [item for item in selected if item in MODEL_TESTS] or ["exact"]
    target = _target_for_model(config, label, model)
    results: List[Dict[str, Any]] = []
    started_all = time.monotonic()

    from ouroboros.llm import LLMClient

    for test_name in selected:
        started = time.monotonic()
        row = {"name": test_name, "ok": False, "latency_ms": 0, "error": ""}
        try:
            message, _usage = LLMClient()._chat_remote(
                target,
                _test_prompt(test_name),
                None,
                "none",
                96 if test_name != "exact" else 24,
                "auto",
                0,
                no_proxy=True,
                timeout=max(1.0, min(float(timeout_sec or 60), 120.0)),
            )
            text = str(message.get("content") or "").strip()
            row["ok"] = _evaluate_test_output(test_name, text)
            if not row["ok"]:
                row["error"] = f"Unexpected response: {text[:160]}"
        except Exception as exc:
            row["error"] = redacted_provider_chain_error(exc, [target])
        row["latency_ms"] = int((time.monotonic() - started) * 1000)
        results.append(row)

    return {
        "label": label,
        "model": model,
        "ok": all(row["ok"] for row in results),
        "latency_ms": int((time.monotonic() - started_all) * 1000),
        "tests": results,
        "error": "; ".join(row["error"] for row in results if row.get("error"))[:500],
    }


def load_model_benchmarks(path: pathlib.Path | None = None) -> Dict[str, Any]:
    target = pathlib.Path(path or model_benchmark_path())
    if not target.is_file():
        return {"benchmarks": []}
    try:
        data = json.loads(target.read_text(encoding="utf-8"))
    except Exception:
        return {"benchmarks": []}
    return data if isinstance(data, dict) else {"benchmarks": []}


def append_model_benchmark(result: Dict[str, Any], path: pathlib.Path | None = None) -> None:
    target = pathlib.Path(path or model_benchmark_path())
    data = load_model_benchmarks(target)
    rows = data.get("benchmarks") if isinstance(data.get("benchmarks"), list) else []
    row = dict(result)
    row["created_at"] = int(time.time())
    rows.append(row)
    data["benchmarks"] = rows[-200:]
    atomic_write_json(data, target)


def promote_provider_model(config: Dict[str, Any], label: str, model: str, roles: List[str]) -> Dict[str, Any]:
    wanted = _clean_string(label)
    selected = [str(role).strip().lower() for role in roles or []]
    selected = [role for role in selected if role in VALID_ROLES]
    if not selected:
        raise ValueError("roles must include at least one of: main, code, light")
    normalized = validate_provider_chain_config(config)
    for idx, entry in enumerate(normalized["provider_chain"]):
        entry_label = _clean_string(entry.get("label") or f"provider-{idx + 1}")
        if entry_label != wanted:
            continue
        for role in selected:
            entry["models"][role] = _clean_string(model)
        atomic_write_provider_chain(normalized, provider_chain_path())
        return mask_provider_chain_config(normalized)
    raise ValueError(f"provider not found: {wanted}")


def redacted_provider_chain_error(exc: BaseException, config_or_targets: Any) -> str:
    text = " ".join(repr(exc).split())
    secrets: List[str] = []
    entries: List[Any] = []
    if isinstance(config_or_targets, dict):
        entries = list(config_or_targets.get("provider_chain") or [])
    elif isinstance(config_or_targets, list):
        entries = config_or_targets
    for entry in entries:
        if not isinstance(entry, dict):
            continue
        for value in (entry.get("api_key"), entry.get("api_key_env")):
            clean = _clean_string(value)
            if not clean:
                continue
            if clean in os.environ:
                env_value = _clean_string(os.environ.get(clean))
                if env_value:
                    secrets.append(env_value)
            else:
                secrets.append(clean)
    for key in secrets:
        if key:
            text = text.replace(key, "[redacted]")
    return text[:500]
