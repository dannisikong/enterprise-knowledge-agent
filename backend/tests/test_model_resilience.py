from app.services.model_resilience_service import classify_provider_error, fallback_model_config


def test_quota_error_is_not_retried_but_allows_fallback():
    failure = classify_provider_error(429, '{"error":{"code":"insufficient_quota"}}')
    assert failure.category == "quota_exhausted"
    assert failure.retryable is False
    assert failure.fallback_allowed is True


def test_rate_limit_is_retryable_and_honors_retry_after():
    failure = classify_provider_error(429, '{"error":{"code":"rate_limit_exceeded"}}', "2")
    assert failure.category == "rate_limited"
    assert failure.retryable is True
    assert failure.retry_after == 2
    assert failure.fallback_allowed is True


def test_auth_and_permission_errors_do_not_fallback():
    for status in (401, 403):
        failure = classify_provider_error(status)
        assert failure.retryable is False
        assert failure.fallback_allowed is False


def test_transient_server_errors_allow_retry_and_fallback():
    failure = classify_provider_error(503)
    assert failure.category == "provider_unavailable"
    assert failure.retryable is True
    assert failure.fallback_allowed is True


def test_unknown_and_invalid_request_errors_are_not_retried():
    assert classify_provider_error(400, "invalid_request").retryable is False
    assert classify_provider_error(418).fallback_allowed is False


def test_fallback_config_is_optional_and_requires_all_values(monkeypatch):
    for key in ("FALLBACK_LLM_API_KEY", "FALLBACK_LLM_BASE_URL", "FALLBACK_LLM_MODEL"):
        monkeypatch.delenv(key, raising=False)
    assert fallback_model_config() is None
    monkeypatch.setenv("FALLBACK_LLM_API_KEY", "secret-key")
    try:
        fallback_model_config()
        assert False, "incomplete config should fail"
    except RuntimeError as error:
        assert "incomplete" in str(error)
