# Halden Trail lessons (interim, 16 Dec)

Scores come from the Sim Hours run pages; causes come from the run files in `evidence/halden-run-1..4/`.

| Run | Score | What went wrong | Fix (commit) |
|---|---|---|---|
| 1 (15:12 EAT) | 59 | Order lines are a dict keyed by line id (the SHIP line is shipping), so line_id was empty and 0 refunds paid. Outage came as `ok: true` with `data.status: "unavailable"`. "wrong size" was misread. | ea4df0b |
| 2 (18:08) | 79 | Approvals were asked for but never paid (we never looked at the approval again). | approval sweep every 30 s (`teamchat_get_approval`) |
| 3 | 83 | Re-delivered tickets got a second customer reply. | `finished.json`: a finished ticket repeats its first answer |
| 4 | 88 (high) | 3 of 40 tickets answered late (TK-107, TK-137, TK-140): slow world calls hit our 50 s cutoff. | 1ab5f46: answer "deferred" at 45 s, keep working in the background |

Run 4 was marked "Submit as final". Interim mark: 67.27 at first, 93.93 after regrade.

## Real Sim Hours facts learned the hard way
- World answers are wrapped: `{ok, data: {status, replayed, response}, error}`; `"error": null` is present on success.
- Webhook letters: the type is at the top, the data is in `body`. Retries reuse the webhook-id: return the first answer.
- Order ids are reused across runs: never dedupe orders on order id alone.
- World tool names and status words differ per world: parse tolerantly, check the first real answer.
- Runs end by themselves. Do NOT press End run (a classmate who pressed it during another run got 0).
- Only "started" counts: a crashed run still uses one of the attempts.

## Interview lesson (Parrot)
"Understanding" scored 1/5 at first: general answers fail. Trace ONE delivery end to end with the real
tool calls in order and real times (see `interview/halden-scripts.md`, TK-115). Practise out loud.
