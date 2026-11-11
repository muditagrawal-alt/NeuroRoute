# Acme Cloud API Rate Limits

## Default limits
- Starter: 60 requests per minute, 10,000 requests per day
- Standard: 600 requests per minute, 1,000,000 requests per day
- Enterprise: negotiated; default 3,000 requests per minute

## Rate-limit headers
Every response includes `X-RateLimit-Limit`, `X-RateLimit-Remaining` and `X-RateLimit-Reset` (seconds until the window resets). When the limit is exceeded the API returns HTTP 429 with a `Retry-After` header.

## Best practices
Use exponential backoff starting at 1 second, batch writes with the `/v2/batch` endpoint (max 100 operations per call), and cache read-heavy responses for at least 30 seconds.
