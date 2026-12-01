# Cloudflare R2 object storage adapter

## Scope

The D4 code adds an S3-compatible Cloudflare R2 adapter behind the existing \`ObjectStorage\` interface. Local filesystem storage remains the default. Selecting R2 is explicit and fails closed when required settings are missing.

This change does not create a bucket, issue an API token, migrate existing uploads, change Render settings, or deploy the application.

## Configuration

Set the following backend environment variables only after a private R2 bucket and an API token have been provisioned:

| Variable | Purpose |
|---|---|
| \`STORAGE_BACKEND\` | \`local\` (default) or \`r2\` |
| \`R2_ACCOUNT_ID\` | Cloudflare account ID; used to derive the endpoint if no explicit endpoint is set |
| \`R2_ENDPOINT_URL\` | Optional explicit S3 endpoint, normally \`https://<account-id>.r2.cloudflarestorage.com\` |
| \`R2_BUCKET_NAME\` | Existing private bucket name |
| \`R2_ACCESS_KEY_ID\` | R2 S3 API access key ID |
| \`R2_SECRET_ACCESS_KEY\` | R2 S3 API secret access key |
| \`R2_PREFIX\` | Optional logical namespace within the bucket |

Do not commit credentials or send them in chat. Configure secrets through the deployment platform's protected environment-variable settings.

## Security and behavior

- The adapter uses the S3 Signature Version 4 protocol, path-style addressing, bounded connect/read timeouts, and standard SDK retries.
- The adapter does not set public ACLs, create buckets, or generate public/presigned URLs. Keep the bucket private; application routes remain responsible for session authorization.
- Uploaded objects use the existing random UUID document ID plus validated file extension as the object key. The user-supplied filename is retained only as document metadata.
- Keys reject absolute paths, traversal segments, backslashes, NUL bytes, and values exceeding the S3 key length limit.
- Provider errors are converted to safe provider-neutral exceptions; raw SDK error details and credentials are not returned to API callers.
- A missing object maps to \`FileNotFoundError\`; deleting a missing object is idempotent under S3 semantics.
- Listing follows continuation tokens and returns keys relative to the optional configured prefix.
- Failed upload compensation is best-effort. If the provider is unavailable while removing an orphan, the original upload error is preserved and the orphan is left for D5 reconciliation.
- Logical document deletion and expired-session cleanup continue if object deletion/listing is temporarily unavailable. Such orphan cleanup is explicitly part of the later migration/reconciliation work.

## Local development

Keep \`STORAGE_BACKEND=local\` (or omit the variable). No cloud credentials or SDK calls are needed. Unit tests use a fake S3-compatible client and do not contact Cloudflare.
