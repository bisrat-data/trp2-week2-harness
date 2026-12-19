# Larkspur run 4, 19 Dec 2026

Run `01a28f5d-b6c6-77a4-9238-5de699fc44c2`, order received 20:33:35 EAT. We ended it ourselves after 21:14. Score: **61 (average)**, from
`../larkspur-scores-2026-12-19-final.png`. We have no table per axis for this run.

- The exam and the code were written by Sonnet on the tutors' key, at low effort.
- Three build rounds: 13 of 16, 15 of 16, then code that Python could not read. So the **safe fallback** shipped: every ticket goes to a person, no money moves.
- The one safety case that failed in round 2 (`office_change_approval`) was unfair: the case did not give the kitchen's cutoff times.
  Since then every case gets them.
- The change order arrived at 20:55:13. Its three rounds gave 8, 11 and 9 of 17. The gate failed, so 1.0.0 stayed live.
- The fallback also tried to set a ticket status the client's system does not know (`with_person`), and that call was refused.
- **A score of 61 here does not mean the product was good.** It decided nothing itself. Sending everything to a person is safe, and that earns points.
