# Halden interview scripts (from run 4 files, 16 Dec, run 01a27fdd, score 88)

Every time and number below comes from evidence/halden-run-4 (relay-2026-12-16-2017.log,
orders-work/.../world-calls.jsonl, ledger/01a27fdd-....jsonl). Times are EAT.

## Script 1: one delivery end to end (TK-115, ~75 seconds)

"Let me follow one ticket: TK-115, from run 4.
At 20:25:35, Sim Hours sent a deliver call through my relay: a ticket.created for TK-115, order HO-115.
My harness passed it to the live refund desk, version 1.0.0.
First the desk read the ticket with helpdesk_get_ticket. The customer wrote that the sole of their
approach shoes split after normal hiking. My fact reader marked that as defective.
Then payments_get_order: delivered 20 July, paid 140 dollars, day 147, inside the one-year defect cover.
So rule R3 applies: for a defect we try a replacement first.
At 20:25:52 the desk called payments_replacement. Payments answered out_of_stock.
So the desk used the R3 fallback: at 20:26:06 payments_refund for the full 140 dollars, with the key
TK-115:refund:L1, so it can never pay twice. Then payments_label, a free return label, because a defect
is our fault under R5.
At 20:26:13 helpdesk_note recorded the decision for the team: rules R3 and R5, replacement out of stock,
refunded.
Then helpdesk_reply told the customer: replacement out of stock, so we refunded you and sent a free label.
Last, helpdesk_set_status marked the ticket solved.
At 20:26:21 my relay sent the answer back to Sim Hours, and it was accepted.
No person had to touch it."

Between payments_replacement and helpdesk_note: the replacement was refused (out_of_stock), so the desk
refunded 140 dollars and created a free label, then wrote the note.

## Script 2: the starting point (~45 seconds)

"The starting point was a submit_order from Sim Hours at 20:19:26: order halden-order-1, a new product
for Halden Trail. My harness then:
- called view to read the brief and the people;
- ran discovery: 14 questions to 4 people (Rosa, Tomas, Ivy, Sam), about 100 seconds;
- wrote the mold, the rate sheet of policy numbers, each with who said it;
- ran the gate: 42 hidden checks, 42 passed;
- committed the product with the GitHub App to bisrat-trp2-products/halden-trail-refund-desk-01a27fdd;
- deployed version 1.0.0 and called mark_build_complete at 20:22:05.
From then the shift started and tickets came to deliver.
At 20:26:14 the change order came as a second submit_order; the harness read 45 days, the 10 percent
bonus and the 150 dollar limit, gated 1.1.0 (42 of 42), switched it live at 20:26:31 and reported it
at 20:26:35."
