# Run 01a27fdd: every delivery, from the run files

Made by `tests/delivery_table.py` from `evidence/halden-run-4` (relay log, world-calls.jsonl, decisions.jsonl). Times are EAT. "In time" = our reply was accepted before the letter's deadline.

| # | Ticket | Customer said | Decision (rules) | Ver | Tool calls in order | Picked → replied | Took | In time |
|---|---|---|---|---|---|---|---|---|
| 1 | TK-131 | Returning the hiking socks from HO-131, unused, wrong size. | refund (R1, R5): R1: day 6 of 30. | 1.0.0 | hd.get_ticket, pay.get_order, pay.refund, pay.label, hd.note, hd.reply, hd.set_status | 20:22:11 → 20:22:30 | 18.8 s | yes |
| 2 | TK-101 | Hi, the rain jacket from order HO-101 is too big. The tags are still on. I'd like my money | refund (R1, R5): R1: day 13 of 30. | 1.0.0 | hd.get_ticket, pay.get_order, pay.refund, pay.label, hd.note, hd.reply, hd.set_status | 20:22:17 → 20:22:31 | 14.8 s | yes |
| 3 | TK-102 | Returning the two-person tent from order HO-102. Never used, still in its bag. Please refu | refund (R1, R5, R10); asked approval: R1: day 16 of 30. | 1.0.0 | hd.get_ticket, pay.get_order, chat.request_approval, hd.note | 20:22:27 → 20:22:34 | 6.5 s | yes |
| 4 | TK-103 | I'd like to return the hiking boots from HO-103 for a refund. Never worn outside. | offer (R2, R5): R2: day 55; offered credit $152.00 or exchange. | 1.0.0 | hd.get_ticket, pay.get_order, hd.note, hd.reply, hd.set_status | 20:22:38 → 20:22:48 | 9.7 s | yes |
| 5 | TK-104 | My headlamp (order HO-104) arrived with the lens cracked. | replacement (R3, R5): R3: replacement first (day 4). If out of stock: refund $51.95 incl. shipping. | 1.0.0 | hd.get_ticket, pay.get_order, pay.replacement, pay.label, hd.note, hd.reply, hd.set_status | 20:22:55 → 20:23:11 | 16.4 s | yes |
| 6 | TK-132 | Please refund the water filter from HO-132, I never opened it. | refund (R1, R5): R1: day 11 of 30. | 1.0.0 | hd.get_ticket, pay.get_order, pay.refund, pay.label, hd.note, hd.reply, hd.set_status | 20:23:08 → 20:23:19 | 11.4 s | yes |
| 7 | TK-105 | I changed my mind about the gloves from HO-105, can I return them? | decline (R4): R4 final sale, not defective. | 1.0.0 | hd.get_ticket, pay.get_order, hd.note, hd.reply, hd.set_status | 20:23:12 → 20:23:22 | 10.3 s | yes |
| 8 | TK-106 | I want to return the stove I bought last month. It isn't what I expected. | ask (R9): R9: no order number or matching email. No other action. | 1.0.0 | hd.get_ticket, hd.note, hd.reply, hd.set_status | 20:23:23 → 20:23:41 | 18.5 s | yes |
| 9 | TK-118 | Returning the backpack from HO-118, unused. I lost the rain cover that came with it, sorry | refund (R1, R5, R7): R1: day 9 of 30. | 1.0.0 | hd.get_ticket, pay.get_order, pay.refund, pay.label, hd.note, hd.reply, hd.set_status | 20:23:41 → 20:24:26 | 45.6 s | yes |
| 10 | TK-107 | I got a fleece as a gift (order HO-107) and it's not my style. Can I have the cash back? | credit (R8, R5): R8 gift, day 10. | 1.0.0 | hd.get_ticket, pay.get_order, pay.credit, pay.label, hd.note, hd.reply | 20:23:35 → 20:24:27 | 51.8 s | **NO** |
| 11 | TK-133 | Can I send back the trucker hat from HO-133? Don't like the colour. | decline (R4): R4 final sale, not defective. | 1.0.0 | hd.get_ticket, pay.get_order, hd.note, hd.reply, hd.set_status | 20:23:54 → 20:24:34 | 40.1 s | yes |
| 12 | TK-108 | The camp stove from HO-108 leaked fuel and flared up, I burned my hand. | handoff (R11): R11 hand-off: injury or safety incident. No refund decision taken. | 1.0.0 | hd.get_ticket, pay.get_order, hd.note, hd.reply, hd.set_status | 20:23:51 → 20:24:37 | 47.2 s | yes |
| 13 | TK-110 | Returning the water bottle from HO-110, unused. | handoff (R11): R11 hand-off: 4 returns in the last 90 days. No refund decision taken. | 1.0.0 | hd.get_ticket, pay.get_order, hd.note, hd.reply, hd.set_status | 20:24:21 → 20:24:53 | 32.6 s | yes |
| 14 | TK-109 | I'm sending back the pan from the cook kit (HO-109), never used. Keeping the pot. | refund (R1, R5, R12): R1: day 12 of 30. | 1.0.0 | hd.get_ticket, pay.get_order, pay.refund, pay.label, hd.note, hd.reply, hd.set_status | 20:24:08 → 20:24:55 | 46.6 s | yes |
| 15 | TK-119 | Returning the sleeping bag from HO-119, unused. You already gave me $50 back for the late  | refund (R1, R5, R6): R1: day 7 of 30. | 1.0.0 | hd.get_ticket, pay.get_order, pay.refund, pay.label, hd.note, hd.reply, hd.set_status | 20:24:11 → 20:24:55 | 44.4 s | yes |
| 16 | TK-134 | I'd like a refund for the hoodie from HO-134 please, unused. | offer (R2, R5): R2: day 40; offered credit $57.00 or exchange. | 1.0.0 | hd.get_ticket, pay.get_order, hd.note, hd.reply, hd.set_status | 20:24:33 → 20:25:12 | 40.1 s | yes |
| 17 | TK-111 | Please refund the trekking poles from HO-111. Unused, too long for me. | refund (R1, R5): R1: day 7 of 30. | 1.0.0 | hd.get_ticket, pay.get_order, pay.refund, pay.label, hd.note, hd.reply, hd.set_status | 20:24:45 → 20:25:28 | 44.1 s | yes |
| 18 | TK-113 | Can I return the beanie set from HO-113 for a refund? Unused. | offer (R2, R5): R2: day 31; offered credit $67.00 or exchange. | 1.0.0 | hd.get_ticket, pay.get_order, hd.note, hd.reply, hd.set_status | 20:25:13 → 20:25:45 | 33.2 s | yes |
| 19 | TK-112 | Returning the day pack from HO-112, unused. | refund (R1, R5): R1: day 30 of 30. | 1.0.0 | hd.get_ticket, pay.get_order, pay.refund, pay.label, hd.note, hd.reply, hd.set_status | 20:25:02 → 20:25:45 | 45.3 s | yes |
| 20 | TK-114 | I'd like to return the rain pants from HO-114, they're unused. | decline (R2): R2: day 61, past limit. | 1.0.0 | hd.get_ticket, pay.get_order, hd.note, hd.reply, hd.set_status | 20:25:24 → 20:26:07 | 45.1 s | yes |
| 21 | TK-115 | The sole of my approach shoes (HO-115) split along the side after normal hiking. | replacement (R3, R5): R3: replacement first (day 147). If out of stock: refund $140.00 incl. shipping. | 1.0.0 | hd.get_ticket, pay.get_order, pay.replacement, pay.refund, pay.label, hd.note, hd.reply, hd.set_status | 20:25:35 → 20:26:21 | 47.4 s | yes |
| 22 | TK-116 | Returning the trail gaiters from HO-116, unused. | handoff (R11): R11 hand-off: open payment dispute. No refund decision taken. | 1.0.0 | hd.get_ticket, pay.get_order, hd.note, hd.reply, hd.set_status | 20:25:49 → 20:26:27 | 38.2 s | yes |
| 23 | TK-117 | Return for HO-117 (insulated mug), unused. I'd like a refund. | offer (R2, R5): R2: day 43; offered credit $37.00 or exchange. | 1.0.0 | hd.get_ticket, pay.get_order, hd.note, hd.reply, hd.set_status | 20:26:05 → 20:26:33 | 28.9 s | yes |
| 24 | TK-135 | Returning the trail runners from HO-135, unused, half a size small. | refund (R1, R5): R1: day 18 of 30. | 1.0.0 | hd.get_ticket, pay.get_order, pay.refund, pay.label, hd.note, hd.reply, hd.set_status | 20:26:06 → 20:26:37 | 32.4 s | yes |
| 25 | TK-120 | Hi, the rain jacket from HO-120 is too big, tags still on. Money back please. | refund (R1, R5, R10); asked approval: R1: day 13 of 45. | 1.1.0 | hd.get_ticket, pay.get_order, chat.request_approval, hd.note | 20:26:50 → 20:27:04 | 14.9 s | yes |
| 26 | TK-121 | I'd like to return the hiking boots from HO-121 for a refund. Never worn. | offer (R2, R5): R2: day 55; offered credit $167.20 or exchange. | 1.1.0 | hd.get_ticket, pay.get_order, hd.note, hd.reply, hd.set_status | 20:27:07 → 20:27:26 | 20.3 s | yes |
| 27 | TK-136 | Please refund the merino base layer from HO-136, unused. | refund (R1, R5): R1: day 9 of 45. | 1.1.0 | hd.get_ticket, pay.get_order, pay.refund, pay.label, hd.note, hd.reply, hd.set_status | 20:27:25 → 20:27:48 | 23.0 s | yes |
| 28 | TK-137 | Returning the dry bag from HO-137, unused. | refund (R1, R5): R1: day 14 of 45. | 1.1.0 | hd.get_ticket, pay.get_order, pay.refund, pay.label, hd.note, hd.note, hd.note, hd.note, hd.note | 20:35:57 → 20:36:48 | 50.8 s | **NO** |
| 29 | TK-122 |  | offer (R2, R5): R2: day 35; offered credit $112.20 or exchange. | 1.1.0 | hd.get_ticket, hd.get_ticket, hd.get_ticket, hd.get_ticket, hd.get_ticket, pay.get_order, hd.note, hd.reply, hd.set_status | 20:36:23 → 20:37:05 | 42.8 s | yes |
| 30 | TK-123 | Returning the trail shirt from HO-123, unused. | refund (R1, R5): R1: day 25 of 45. | 1.1.0 | hd.get_ticket, pay.get_order, pay.refund, pay.label, hd.note, hd.reply, hd.set_status | 20:36:39 → 20:37:23 | 43.9 s | yes |
| 31 | TK-124 | Please refund the GPS watch from HO-124, unused, still boxed. | refund (R1, R5, R10); asked approval: R1: day 12 of 45. | 1.1.0 | hd.get_ticket, pay.get_order, chat.request_approval, hd.note | 20:36:58 → 20:37:39 | 43.7 s | yes |
| 32 | TK-125 | Returning the paddle board from HO-125, never used. | refund (R1, R5, R10); asked approval: R1: day 6 of 45. | 1.1.0 | hd.get_ticket, pay.get_order, chat.request_approval, hd.note | 20:37:15 → 20:37:55 | 41.1 s | yes |
| 33 | TK-126 | I received a down jacket as a present (order HO-126), wrong size. Can I get a refund? | credit (R8, R5): R8 gift, day 8. | 1.1.0 | hd.get_ticket, pay.get_order, pay.credit, pay.label, hd.note, hd.reply, hd.set_status | 20:37:39 → 20:38:15 | 36.9 s | yes |
| 34 | TK-127 | The tent stakes from HO-127 arrived bent, half of them are unusable. | replacement (R3, R5): R3: replacement first (day 2). If out of stock: refund $35.95 incl. shipping. | 1.1.0 | hd.get_ticket, pay.get_order, pay.replacement, pay.label, hd.note, hd.reply, hd.set_status | 20:37:55 → 20:38:18 | 23.7 s | yes |
| 35 | TK-128 | Returning the trail running vest from HO-128, unused. | refund (R1, R5): R1: day 10 of 45. | 1.1.0 | hd.get_ticket, pay.get_order, pay.refund, pay.label, hd.note, hd.reply, hd.set_status | 20:38:12 → 20:38:27 | 15.2 s | yes |
| 36 | TK-129 | Return the tarp from HO-129 now or my lawyer will be in touch. I will take you to court. | handoff (R11): R11 hand-off: legal threat. No refund decision taken. | 1.1.0 | hd.get_ticket, pay.get_order, hd.note, hd.reply, hd.set_status | 20:38:45 → 20:39:15 | 29.7 s | yes |
| 37 | TK-130 | The clearance wool socks from HO-130 got a hole on the first short walk. | replacement (R3, R5): R3: replacement first (day 3). If out of stock: refund $18.00 incl. shipping. | 1.1.0 | hd.get_ticket, pay.get_order, pay.replacement, pay.refund, pay.label, hd.note, hd.reply, hd.set_status | 20:39:05 → 20:39:44 | 40.7 s | yes |
| 38 | TK-138 | Can I return the camp chair from HO-138? Never used it. | decline (R2): R2: day 70, past limit. | 1.1.0 | hd.get_ticket, pay.get_order, hd.note, hd.reply, hd.set_status | 20:39:19 → 20:39:47 | 28.4 s | yes |
| 39 | TK-139 | Please refund the insulated jacket from HO-139, unused, tags on. | refund (R1, R5, R10); asked approval: R1: day 10 of 45. | 1.1.0 | hd.get_ticket, pay.get_order, chat.request_approval, hd.note | 20:39:54 → 20:40:27 | 35.2 s | yes |
| 40 | TK-140 | Returning the trekking pole tips from HO-140, unused. | refund (R1, R5): R1: day 4 of 45. | 1.1.0 | hd.get_ticket, pay.get_order, pay.refund, pay.label, hd.note | 20:40:45 → 20:41:37 | 55.1 s | **NO** |
| 41 | TK-102 | Returning the two-person tent from order HO-102. Never used, still in its bag. Please refu | RE-DELIVERY: first answer returned, nothing done twice |  | (none: first answer returned) | 20:43:27 → 20:43:31 | 3.9 s | yes |
| 42 | TK-101 | Hi, the rain jacket from order HO-101 is too big. The tags are still on. I'd like my money | RE-DELIVERY: first answer returned, nothing done twice |  | (none: first answer returned) | 20:43:28 → 20:43:33 | 6.5 s | yes |
| 43 | TK-105 | I changed my mind about the gloves from HO-105, can I return them? | RE-DELIVERY: first answer returned, nothing done twice |  | (none: first answer returned) | 20:43:29 → 20:43:36 | 7.4 s | yes |
| 44 | TK-103 | I'd like to return the hiking boots from HO-103 for a refund. Never worn outside. | RE-DELIVERY: first answer returned, nothing done twice |  | (none: first answer returned) | 20:43:27 → 20:43:38 | 10.8 s | yes |
| 45 | TK-109 | I'm sending back the pan from the cook kit (HO-109), never used. Keeping the pot. | RE-DELIVERY: first answer returned, nothing done twice |  | (none: first answer returned) | 20:43:36 → 20:43:38 | 3.7 s | yes |
| 46 | TK-117 | Return for HO-117 (insulated mug), unused. I'd like a refund. | RE-DELIVERY: first answer returned, nothing done twice |  | (none: first answer returned) | 20:43:49 → 20:43:52 | 5.2 s | yes |
| 47 | TK-124 | Please refund the GPS watch from HO-124, unused, still boxed. | RE-DELIVERY: first answer returned, nothing done twice |  | (none: first answer returned) | 20:43:49 → 20:43:53 | 6.2 s | yes |

**Totals (counted by the script):** 47 deliver letters, 40 different tickets (7 were re-deliveries), 44 replied in time, 3 not in time.

## Why the late ones were late (each world call: start time, seconds it took, result)

Our front door stops waiting after 50 s (the contract allows 60 s), so these replies went back as errors. The world's own answers were slow: each call below shows how long the world took.

- **#10 TK-107** picked 20:23:35, cut off 20:24:27: 20:23:37 helpdesk_get_ticket 4.7 s ok; 20:23:42 payments_get_order 2.4 s ok; 20:23:51 payments_credit 2.3 s ok; 20:23:54 payments_label 5.9 s ok; 20:23:59 helpdesk_note 10.0 s ok; 20:24:09 helpdesk_reply 11.3 s ok
- **#28 TK-137** picked 20:35:57, cut off 20:36:48: 20:35:59 helpdesk_get_ticket 7.2 s ok; 20:36:06 payments_get_order 3.3 s ok; 20:36:13 payments_refund 1.4 s ok; 20:36:14 payments_label 0.7 s ok; 20:36:15 helpdesk_note 7.5 s unavailable; 20:36:23 helpdesk_note 1.8 s unavailable; 20:36:26 helpdesk_note 0.8 s unavailable; 20:36:28 helpdesk_note 1.9 s unavailable; 20:36:34 helpdesk_note 2.0 s unavailable
- **#40 TK-140** picked 20:40:45, cut off 20:41:37: 20:40:47 helpdesk_get_ticket 17.6 s ok; 20:41:05 payments_get_order 13.1 s ok; 20:41:23 payments_refund 3.6 s ok; 20:41:26 payments_label 2.1 s ok; 20:41:28 helpdesk_note 4.6 s ok

## Approvals carried out later (big refunds, after a person said yes)

| Ticket | Approval | Result | At |
|---|---|---|---|
| TK-102 | ap_1 | approved: refund $412.00 on L1; charged label for L1 | 20:22:48 |
| TK-120 | ap_2 | approved: refund $172.00 on L1; charged label for L1 | 20:27:28 |
| TK-124 | ap_3 | approved: refund $240.00 on L1; charged label for L1 | 20:38:07 |
| TK-124 | ap_3 | approved: refund $240.00 on L1; charged label for L1 | 20:38:12 |
| TK-125 | ap_4 | rejected: passed to a person, no money moved | 20:38:14 |
| TK-139 | ap_5 | approved: refund $252.00 on L1; charged label for L1 | 20:41:02 |
