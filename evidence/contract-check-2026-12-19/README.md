# Factory contract check, 19 Dec 2026

Run `01a28e4a-6772-74dd-801b-b65da81cf92c`, started 15:32 EAT. **Score 89 (high)**, read by Bisrat from the
Sim Hours run page (the score is not in our own files). Harness code: commit `e1741ef`.

Times below are from `relay-2026-12-19.log` (EAT). "Answered after" is the age of the letter when our reply
had been accepted, counted from the moment Sim Hours sent it.

| Letter | Picked up | Answered after | What happened |
|---|---|---|---|
| health | 15:32:29 | 1.8 s | describe |
| submit_order check-order-1 | 15:33:28 | 7.8 s | accepted; the build ran in the background |
| deliver CK-1 | 15:34:49.093 | 4.0 s | served by 1.0.0 |
| deliver CK-1 (the same request again) | 15:34:49.279 | 4.0 s | first answer returned, nothing done twice |
| submit_order check-change-1 | 15:34:52 | 2.1 s | change order accepted |
| deliver CK-2 | 15:35:00 | 6.8 s | arrived 0.9 s before the switch to 1.1.0 (15:35:00.872) and was finished by 1.0.0 |
| deliver schedule-1 | 15:35:06 | 4.0 s | answered "rejected": the Halden-type refund desk has no daily summary job |

Build: order picked up 15:33:28, gate 43 of 43 passed, 1.0.0 live 15:34:27. Change: 1.1.0 live 15:35:00,
about 8 s after the change order was picked up. Product commits: `861e1aa` (1.0.0), `7b24e0b` (1.1.0).

Weak point seen here: submit_order took 7.8 s of the 10 s allowed. We first blamed the reply call to
Sim Hours for 6.1 s of it. That was wrong: most likely our own program was busy loading the build code. Since commit 2640cde
the answer goes out before any work starts.

Files: `ledger/` (every stage), `gates/` (check results), `orders-work/` (every call to the client's world),
`relay-2026-12-19.log` (every letter). Tokens and secrets are hidden by the harness when it writes these files.
