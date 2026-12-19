# Deliveries

One file per run, one line per request from Sim Hours, copied from the harness's memory (`harness.db`).

| Field | Meaning |
|---|---|
| `request_id`, `kind` | which request, and what type |
| `received_at`, `answered_at`, `seconds` | when it arrived, when we last wrote an answer for it |
| `served_by_version` | the product version that handled it |
| `status` | `handled`: finished. `deferred`: we said "later". `rejected`: not a valid request |
| `summary` | what the product did, in a few words |

- Larkspur run 1 has no file: no request reached us in that run.
- A repeated request keeps one line, because it gets its first answer again.
- `handled` does not mean right. RESULTS.md has the scores we have files for.
