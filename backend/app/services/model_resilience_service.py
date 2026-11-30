from __future__ import annotations

import os
from dataclasses import dataclass
from email.utils import parsedate_to_datetime
from datetime import datetime, timezone


@dataclass(frozen=True)
class ProviderFailure:
    category: str
    status_code: int | None
    retryable: bool
    fallback_allowed: bool
    retry_after: float | None
    public_message: str


def _retry_after(value: str | None) -> float | None:
    if not value:
        return None
    try:
        return max(0.0, min(float(value), 15.0))
    except (TypeError, ValueError):
        try:
            parsed = parsedate_to_datetime(value)
            if parsed.tzinfo is None:
                parsed = parsed.replace(tzinfo=timezone.utc)
            return max(0.0, min((parsed - datetime.now(timezone.utc)).total_seconds(), 15.0))
        except (TypeError, ValueError, OverflowError):
            return None


def classify_provider_error(status_code: int | None, body: str = "", retry_after: str | None = None) -> ProviderFailure:
    text = (body or "").lower()
    if status_code == 429:
        quota_markers = ("insufficient_quota", "billing", "quota exceeded", "exceeded your current quota", "余额不足", "额度不足")
        if any(marker in text for marker in quota_markers):
            return ProviderFailure("quota_exhausted", status_code, False, True, None,
                                   "模型服务额度不足，请联系管理员检查模型账户额度。")
        return ProviderFailure("rate_limited", status_code, True, True, _retry_after(retry_after),
                               "模型请求过于频繁，系统正在尝试恢复。")
    if status_code in (500, 502, 503, 504):
        return ProviderFailure("provider_unavailable", status_code, True, True, None,
                               "模型服务暂时不可用，系统正在尝试恢复。")
    if status_code in (401, 403):
        return ProviderFailure("authentication_error", status_code, False, False, None,
                               "模型服务认证或权限配置异常，请联系管理员。")
    if status_code == 404:
        return ProviderFailure("model_not_found", status_code, False, False, None,
                               "配置的模型不存在或当前服务地址不正确，请联系管理员。")
    if status_code == 400:
        category = "context_length" if any(x in text for x in ("context_length", "maximum context", "token limit", "上下文长度")) else "invalid_request"
        return ProviderFailure(category, status_code, False, False, None,
                               "模型无法处理本次请求，请缩短问题或检查模型配置。")
    return ProviderFailure("provider_error", status_code, False, False, None,
                           "模型请求失败，请稍后重试或联系管理员。")


def fallback_model_config() -> tuple[str, str, str] | None:
    values = (
        os.getenv("FALLBACK_LLM_API_KEY", "").strip(),
        os.getenv("FALLBACK_LLM_BASE_URL", "").strip(),
        os.getenv("FALLBACK_LLM_MODEL", "").strip(),
    )
    if not any(values):
        return None
    if not all(values):
        raise RuntimeError("Fallback model configuration is incomplete.")
    return values
