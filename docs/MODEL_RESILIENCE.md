# Model resilience and fallback

The primary model remains the request-scoped model selected by the user (or the server default). An optional server-managed fallback model can be configured with all three environment variables:

- `FALLBACK_LLM_API_KEY`
- `FALLBACK_LLM_BASE_URL`
- `FALLBACK_LLM_MODEL`

Do not commit credentials or send them through chat. Keep fallback credentials only in the backend deployment environment. The fallback is optional; when omitted, the API returns a safe, actionable error.

## Initial policy

| Failure | Retry primary | Try fallback |
| --- | --- | --- |
| 429 quota/billing exhausted | No | Yes |
| 429 rate limit | Up to 2 retries with bounded backoff / Retry-After | Yes after retries |
| 500/502/503/504 | Up to 2 retries with bounded backoff | Yes after retries |
| Connect/read timeout or network error | Up to 2 retries | Yes after retries |
| 401/403 | No | No |
| 404 model not found | No | No |
| 400 invalid request/context | No | No |

Retry delays are bounded; the total request is not allowed to wait indefinitely. Credentials and raw provider response bodies must never be written to logs or traces.

For streaming, retry/fallback is permitted only before the first content token is emitted. Once output has started, the stream terminates with an explicit error event; partial output must not be treated as a completed answer.

## Deployment notes

No deployment configuration is changed by this PR. If a fallback is desired later, add the three variables to the backend environment in the deployment platform. A partial configuration is treated as a configuration error. Validate the fallback Base URL using the same public-HTTPS validation rules as the primary model.

## Scope

This is the first model-call resilience layer. Retrieval/document fallback, circuit breakers, distributed concurrency control, database recovery, and full observability UI integration remain separate follow-up work.
