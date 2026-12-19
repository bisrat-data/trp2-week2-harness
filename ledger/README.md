# Ledger

One file per run, written by the harness while it worked. One line per step: time, stage, seconds, model, tokens, cost.
These are unchanged copies of the files on the laptop.

| Folder or file | What is in it |
|---|---|
| `<run id>.jsonl` | every step of that run |
| `gates/` | what the checks said for each version |
| `products/` | each product's repository, releases, commits and switches |
| `practice/` | practice builds: not scored, not released |

- Paths inside the rows (`runs/...`) are places on the laptop. The same files are in `gates/`, `conversations/` and `evidence/`.
- Check that everything fits: `python scripts/make_records.py --check`
- `usd` is the real bill. `api_equivalent_usd` is what the call would have cost without the subscription.
- The 1.0.0 gate files of Larkspur run 2 are missing: see CLAIMS.md, gap 9.
