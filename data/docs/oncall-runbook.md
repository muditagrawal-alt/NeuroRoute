# Acme Cloud On-Call Runbook

## Severity levels
- **P1**: full outage or data loss risk. Page the on-call engineer immediately; incident commander assigned within 15 minutes; status page updated every 30 minutes.
- **P2**: major feature degraded for many customers. Respond within 1 hour.
- **P3**: minor issue or single customer affected. Respond next business day.

## Database failover
If the primary Postgres node is unhealthy for more than 2 minutes, promote the replica with `acmectl db promote --region <region>`. Then rotate application connection strings with `acmectl secrets rotate db-url` and confirm replication lag is below 5 seconds on the new replica.

## Postmortems
Every P1 and P2 incident requires a blameless postmortem within 5 business days, including timeline, root cause, impact and action items with owners.
