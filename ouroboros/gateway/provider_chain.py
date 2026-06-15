"""HTTP endpoints for Provider Chain settings."""

from __future__ import annotations

import asyncio
import time
from typing import Any, Dict

from starlette.requests import Request
from starlette.responses import JSONResponse

from ouroboros.gateway._helpers import json_error, request_json_or
from ouroboros.provider_chain import (
    atomic_write_provider_chain,
    append_model_benchmark,
    build_provider_test_target,
    configured_provider_models,
    enabled_provider_labels,
    env_json_present,
    load_candidate_models_for_provider,
    load_model_benchmarks,
    load_provider_chain_config,
    mask_provider_chain_config,
    promote_provider_model,
    provider_chain_path,
    redacted_provider_chain_error,
    rehydrate_masked_api_keys,
    test_single_provider_model,
    validate_provider_chain_config,
)


async def api_provider_chain_get(request: Request) -> JSONResponse:
    try:
        config, source, path = await asyncio.to_thread(load_provider_chain_config)
        masked = mask_provider_chain_config(config)
        return JSONResponse({
            "provider_chain": masked["provider_chain"],
            "source": source,
            "path": str(path),
            "editable": source != "env_json",
            "enabled_labels": enabled_provider_labels(config),
        })
    except Exception as exc:
        return json_error(f"{type(exc).__name__}: {redacted_provider_chain_error(exc, {})}", 500)


async def api_provider_chain_put(request: Request) -> JSONResponse:
    if env_json_present():
        return JSONResponse({
            "error": (
                "Provider chain is controlled by OUROBOROS_PROVIDER_CHAIN_JSON. "
                "Remove that env var to edit in UI."
            )
        }, status_code=409)
    try:
        body: Dict[str, Any] = await request_json_or(request, {})
        if not isinstance(body, dict):
            return json_error("JSON body must be an object.", 400)
        try:
            existing, _source, _path = await asyncio.to_thread(load_provider_chain_config)
        except Exception:
            existing = {"provider_chain": []}
        hydrated = rehydrate_masked_api_keys(body, existing)
        normalized = validate_provider_chain_config(hydrated)
        path = provider_chain_path()
        await asyncio.to_thread(atomic_write_provider_chain, normalized, path)
        masked = mask_provider_chain_config(normalized)
        return JSONResponse({
            "ok": True,
            "provider_chain": masked["provider_chain"],
            "source": "file",
            "path": str(path),
            "editable": True,
            "enabled_labels": enabled_provider_labels(normalized),
        })
    except ValueError as exc:
        return json_error(str(exc), 400)
    except Exception as exc:
        return json_error(f"{type(exc).__name__}: {redacted_provider_chain_error(exc, {})}", 500)


async def api_provider_chain_test(request: Request) -> JSONResponse:
    started = time.monotonic()
    config: Dict[str, Any] = {}
    try:
        body: Dict[str, Any] = await request_json_or(request, {})
        label = str(body.get("label") or "").strip()
        role = str(body.get("role") or "main").strip().lower() or "main"
        if not label:
            return json_error("label is required", 400)
        config, _source, _path = await asyncio.to_thread(load_provider_chain_config)
        target = build_provider_test_target(config, label, role)

        def _run_probe() -> tuple[Dict[str, Any], Dict[str, Any]]:
            from ouroboros.llm import LLMClient

            return LLMClient()._chat_remote(
                target,
                [{"role": "user", "content": "Reply exactly: ouroboros-provider-ok"}],
                None,
                "none",
                16,
                "auto",
                0,
                no_proxy=True,
                timeout=min(float(target.get("request_timeout") or 20), 20.0),
            )

        message, _usage = await asyncio.to_thread(_run_probe)
        text = str(message.get("content") or "").strip()
        ok = text == "ouroboros-provider-ok"
        return JSONResponse({
            "ok": ok,
            "label": label,
            "role": role,
            "model": str(target.get("resolved_model") or ""),
            "latency_ms": int((time.monotonic() - started) * 1000),
            "error": "" if ok else f"Unexpected response: {text[:120]}",
        })
    except Exception as exc:
        return JSONResponse({
            "ok": False,
            "label": str((locals().get("body") or {}).get("label") or ""),
            "role": str((locals().get("body") or {}).get("role") or "main"),
            "model": "",
            "latency_ms": int((time.monotonic() - started) * 1000),
            "error": redacted_provider_chain_error(exc, config),
        }, status_code=200)


async def api_provider_chain_models(request: Request) -> JSONResponse:
    config: Dict[str, Any] = {}
    try:
        body: Dict[str, Any] = await request_json_or(request, {})
        label = str(body.get("label") or "").strip()
        if not label:
            return json_error("label is required", 400)
        timeout_sec = float(body.get("timeout_sec") or 20)
        config, _source, _path = await asyncio.to_thread(load_provider_chain_config)
        try:
            result = await asyncio.to_thread(load_candidate_models_for_provider, config, label, timeout_sec)
            return JSONResponse({
                "ok": True,
                "label": label,
                "models": result.get("models") or [],
                "source": result.get("source") or "provider",
                "error": "",
            })
        except Exception as exc:
            return JSONResponse({
                "ok": False,
                "label": label,
                "models": configured_provider_models(config, label),
                "source": "configured",
                "error": redacted_provider_chain_error(exc, config),
            }, status_code=200)
    except ValueError as exc:
        return json_error(str(exc), 400)
    except Exception as exc:
        return json_error(f"{type(exc).__name__}: {redacted_provider_chain_error(exc, config)}", 500)


async def api_provider_chain_test_model(request: Request) -> JSONResponse:
    config: Dict[str, Any] = {}
    started = time.monotonic()
    try:
        body: Dict[str, Any] = await request_json_or(request, {})
        label = str(body.get("label") or "").strip()
        model = str(body.get("model") or "").strip()
        if not label:
            return json_error("label is required", 400)
        if not model:
            return json_error("model is required", 400)
        tests = body.get("tests") if isinstance(body.get("tests"), list) else ["exact", "json", "review"]
        timeout_sec = float(body.get("timeout_sec") or 60)
        config, _source, _path = await asyncio.to_thread(load_provider_chain_config)
        result = await asyncio.to_thread(test_single_provider_model, config, label, model, tests, timeout_sec)
        await asyncio.to_thread(append_model_benchmark, result)
        return JSONResponse(result)
    except ValueError as exc:
        return json_error(str(exc), 400)
    except Exception as exc:
        return JSONResponse({
            "ok": False,
            "label": str((locals().get("body") or {}).get("label") or ""),
            "model": str((locals().get("body") or {}).get("model") or ""),
            "latency_ms": int((time.monotonic() - started) * 1000),
            "tests": [],
            "error": redacted_provider_chain_error(exc, config),
        }, status_code=200)


async def api_provider_chain_promote_model(request: Request) -> JSONResponse:
    if env_json_present():
        return JSONResponse({
            "error": (
                "Provider chain is controlled by OUROBOROS_PROVIDER_CHAIN_JSON. "
                "Remove that env var to edit in UI."
            )
        }, status_code=409)
    config: Dict[str, Any] = {}
    try:
        body: Dict[str, Any] = await request_json_or(request, {})
        label = str(body.get("label") or "").strip()
        model = str(body.get("model") or "").strip()
        roles = body.get("roles") if isinstance(body.get("roles"), list) else []
        if not label:
            return json_error("label is required", 400)
        if not model:
            return json_error("model is required", 400)
        config, _source, _path = await asyncio.to_thread(load_provider_chain_config)
        masked = await asyncio.to_thread(promote_provider_model, config, label, model, roles)
        return JSONResponse({
            "ok": True,
            "provider_chain": masked["provider_chain"],
            "source": "file",
            "path": str(provider_chain_path()),
            "editable": True,
            "enabled_labels": enabled_provider_labels(config),
        })
    except ValueError as exc:
        return json_error(str(exc), 400)
    except Exception as exc:
        return json_error(f"{type(exc).__name__}: {redacted_provider_chain_error(exc, config)}", 500)


async def api_provider_chain_benchmarks(request: Request) -> JSONResponse:
    return JSONResponse(await asyncio.to_thread(load_model_benchmarks))
