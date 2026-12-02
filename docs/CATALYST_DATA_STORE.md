# Catalyst Data Store setup

The AppSail image uses SQLite for local development. Catalyst AppSail's image filesystem is not
durable across instance replacement, so set `NR_STORAGE_BACKEND=catalyst` when building its image
to store accounts, sessions, settings, request traces, and learned experience in CloudScale Data Store.

Catalyst currently requires table schemas to be created in the Catalyst console. Create the four
tables below in the same project and environment used by the AppSail service. Catalyst adds
`ROWID`, `CREATORID`, `CREATEDTIME`, and `MODIFIEDTIME` automatically; do not add those columns.

## Tables

### `NRRecords`

This table holds users, API keys, sessions, settings, and knowledge-document metadata. Records are
JSON compressed with zlib and base64 encoded into `Payload`. User lookup keys are SHA-256 hashes
of normalized email addresses. Knowledge-document content is stored in chunks in `NRTraceParts`.

| Column | Data type | Length | Constraints |
| --- | --- | ---: | --- |
| `RecordType` | Var Char | 32 | Required |
| `RecordKey` | Var Char | 100 | Required, unique |
| `Payload` | Text | — | Required; enable the PII/ePHI validator |

`RecordType` values include `User`, `ApiKey`, `Session`, `Setting`, and `KnowledgeDoc`. Record keys
are prefixed with their lower-case type, so values remain unique across these record types.

### `NRTraces`

Trace filter and sort fields stay queryable as columns. The remaining trace data, including step
details, confidence, cost, token counts, and feedback, is stored in the compressed `Payload`.

| Column | Data type | Length | Constraints |
| --- | --- | ---: | --- |
| `TraceID` | Var Char | 32 | Required, unique |
| `CreatedAt` | DateTime | — | Required |
| `ApiKeyID` | BigInt | — | Optional |
| `PromptPreview` | Text | — | Required |
| `FinalTier` | Var Char | 8 | Required |
| `Terminated` | Var Char | 32 | Required |
| `RiskLevel` | Var Char | 16 | Required |
| `Payload` | Text | — | Required; enable the PII/ePHI validator |

### `NRTraceParts`

Large compressed trace payloads and saved knowledge documents are split into 8,000-character pieces
so each value stays within Catalyst's 10,000-character Text limit. For large traces, `NRTraces.Payload`
stores a versioned `@parts:<blob id>` pointer; the new chunks are written before the pointer changes,
so an interrupted feedback update leaves the prior trace readable. The adapter can also read the
legacy layout that used the trace ID directly. Ordinary traces use only `NRTraces`.

| Column | Data type | Length | Constraints |
| --- | --- | ---: | --- |
| `TraceID` | Var Char | 32 | Required |
| `Seq` | Int | — | Required |
| `Payload` | Text | — | Required |

### `NRExperience`

This table stores the learned routing examples used by the online experience memory.

| Column | Data type | Length | Constraints |
| --- | --- | ---: | --- |
| `RecordKey` | Var Char | 190 | Required, unique |
| `Profile` | Var Char | 32 | Required |
| `Embedder` | Var Char | 80 | Required |
| `ExperienceKey` | Var Char | 64 | Required |
| `Vector` | Text | — | Required |
| `Labels` | Text | — | Required |
| `Source` | Var Char | 16 | Required |
| `UpdatedAt` | DateTime | — | Required |

`Vector` contains compressed float32 bytes encoded as base64. `Labels` is compressed JSON.

## Configure and deploy

Build the image for Catalyst with the lightweight CPU profile and the durable storage backend:

```sh
docker build \
  --build-arg NR_INSTALL_ML=0 \
  --build-arg NR_EMBEDDER=hashing \
  --build-arg NR_STORAGE_BACKEND=catalyst \
  -t neuroroute:catalyst .
```

Deploy that image to the existing AppSail service. Its Catalyst SDK identity needs permission to
read and write Data Store rows. Keep `NR_ADMIN_EMAIL` and `NR_ADMIN_PASSWORD` configured in the
AppSail environment so the first request can create or reconcile the owner account. The app checks
all required columns before serving API requests and returns HTTP 503 with a schema setup message
if a table or column is missing.

The default Docker build still uses SQLAlchemy/SQLite for local and ordinary container deployments.
No local SQLite data is copied into CloudScale; this setup initializes the remote tables and the
configured owner account.

## Capacity notes

Catalyst documents development-environment limits of 5,000 rows per table and 25,000 rows across a
project. Production environments do not have those record-count caps. Each Catalyst Text column is
limited to 10,000 characters, so the adapter compresses and chunks trace payloads. Monitor Data Store
usage before moving high-volume traffic to the development environment.
