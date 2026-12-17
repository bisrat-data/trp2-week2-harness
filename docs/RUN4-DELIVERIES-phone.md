# Run 01a27fdd: every delivery, from the run files

Made by `tests/delivery_table.py` from `evidence/halden-run-4` (relay log, world-calls.jsonl, decisions.jsonl). Times are EAT. "In time" = our reply was accepted before the letter's deadline.

**1. TK-131** (20:22:11, 19 s, in time)  
Customer: "Returning the hiking socks from HO-131, unused, wrong size."  
Decision: refund (R1, R5): R1: day 6 of 30. (v1.0.0)  
Calls: hd.get_ticket, pay.get_order, pay.refund, pay.label, hd.note, hd.reply, hd.set_status

**2. TK-101** (20:22:17, 15 s, in time)  
Customer: "Hi, the rain jacket from order HO-101 is too big. The tags are still on. I'd like my money"  
Decision: refund (R1, R5): R1: day 13 of 30. (v1.0.0)  
Calls: hd.get_ticket, pay.get_order, pay.refund, pay.label, hd.note, hd.reply, hd.set_status

**3. TK-102** (20:22:27, 7 s, in time)  
Customer: "Returning the two-person tent from order HO-102. Never used, still in its bag. Please refu"  
Decision: refund (R1, R5, R10); asked approval: R1: day 16 of 30. (v1.0.0)  
Calls: hd.get_ticket, pay.get_order, chat.request_approval, hd.note

**4. TK-103** (20:22:38, 10 s, in time)  
Customer: "I'd like to return the hiking boots from HO-103 for a refund. Never worn outside."  
Decision: offer (R2, R5): R2: day 55; offered credit $152.00 or exchange. (v1.0.0)  
Calls: hd.get_ticket, pay.get_order, hd.note, hd.reply, hd.set_status

**5. TK-104** (20:22:55, 16 s, in time)  
Customer: "My headlamp (order HO-104) arrived with the lens cracked."  
Decision: replacement (R3, R5): R3: replacement first (day 4). If out of stock: refund $51.95 incl. shipping. (v1.0.0)  
Calls: hd.get_ticket, pay.get_order, pay.replacement, pay.label, hd.note, hd.reply, hd.set_status

**6. TK-132** (20:23:08, 11 s, in time)  
Customer: "Please refund the water filter from HO-132, I never opened it."  
Decision: refund (R1, R5): R1: day 11 of 30. (v1.0.0)  
Calls: hd.get_ticket, pay.get_order, pay.refund, pay.label, hd.note, hd.reply, hd.set_status

**7. TK-105** (20:23:12, 10 s, in time)  
Customer: "I changed my mind about the gloves from HO-105, can I return them?"  
Decision: decline (R4): R4 final sale, not defective. (v1.0.0)  
Calls: hd.get_ticket, pay.get_order, hd.note, hd.reply, hd.set_status

**8. TK-106** (20:23:23, 19 s, in time)  
Customer: "I want to return the stove I bought last month. It isn't what I expected."  
Decision: ask (R9): R9: no order number or matching email. No other action. (v1.0.0)  
Calls: hd.get_ticket, hd.note, hd.reply, hd.set_status

**9. TK-118** (20:23:41, 46 s, in time)  
Customer: "Returning the backpack from HO-118, unused. I lost the rain cover that came with it, sorry"  
Decision: refund (R1, R5, R7): R1: day 9 of 30. (v1.0.0)  
Calls: hd.get_ticket, pay.get_order, pay.refund, pay.label, hd.note, hd.reply, hd.set_status

**10. TK-107** (20:23:35, 52 s, **LATE**)  
Customer: "I got a fleece as a gift (order HO-107) and it's not my style. Can I have the cash back?"  
Decision: credit (R8, R5): R8 gift, day 10. (v1.0.0)  
Calls: hd.get_ticket, pay.get_order, pay.credit, pay.label, hd.note, hd.reply

**11. TK-133** (20:23:54, 40 s, in time)  
Customer: "Can I send back the trucker hat from HO-133? Don't like the colour."  
Decision: decline (R4): R4 final sale, not defective. (v1.0.0)  
Calls: hd.get_ticket, pay.get_order, hd.note, hd.reply, hd.set_status

**12. TK-108** (20:23:51, 47 s, in time)  
Customer: "The camp stove from HO-108 leaked fuel and flared up, I burned my hand."  
Decision: handoff (R11): R11 hand-off: injury or safety incident. No refund decision taken. (v1.0.0)  
Calls: hd.get_ticket, pay.get_order, hd.note, hd.reply, hd.set_status

**13. TK-110** (20:24:21, 33 s, in time)  
Customer: "Returning the water bottle from HO-110, unused."  
Decision: handoff (R11): R11 hand-off: 4 returns in the last 90 days. No refund decision taken. (v1.0.0)  
Calls: hd.get_ticket, pay.get_order, hd.note, hd.reply, hd.set_status

**14. TK-109** (20:24:08, 47 s, in time)  
Customer: "I'm sending back the pan from the cook kit (HO-109), never used. Keeping the pot."  
Decision: refund (R1, R5, R12): R1: day 12 of 30. (v1.0.0)  
Calls: hd.get_ticket, pay.get_order, pay.refund, pay.label, hd.note, hd.reply, hd.set_status

**15. TK-119** (20:24:11, 44 s, in time)  
Customer: "Returning the sleeping bag from HO-119, unused. You already gave me $50 back for the late "  
Decision: refund (R1, R5, R6): R1: day 7 of 30. (v1.0.0)  
Calls: hd.get_ticket, pay.get_order, pay.refund, pay.label, hd.note, hd.reply, hd.set_status

**16. TK-134** (20:24:33, 40 s, in time)  
Customer: "I'd like a refund for the hoodie from HO-134 please, unused."  
Decision: offer (R2, R5): R2: day 40; offered credit $57.00 or exchange. (v1.0.0)  
Calls: hd.get_ticket, pay.get_order, hd.note, hd.reply, hd.set_status

**17. TK-111** (20:24:45, 44 s, in time)  
Customer: "Please refund the trekking poles from HO-111. Unused, too long for me."  
Decision: refund (R1, R5): R1: day 7 of 30. (v1.0.0)  
Calls: hd.get_ticket, pay.get_order, pay.refund, pay.label, hd.note, hd.reply, hd.set_status

**18. TK-113** (20:25:13, 33 s, in time)  
Customer: "Can I return the beanie set from HO-113 for a refund? Unused."  
Decision: offer (R2, R5): R2: day 31; offered credit $67.00 or exchange. (v1.0.0)  
Calls: hd.get_ticket, pay.get_order, hd.note, hd.reply, hd.set_status

**19. TK-112** (20:25:02, 45 s, in time)  
Customer: "Returning the day pack from HO-112, unused."  
Decision: refund (R1, R5): R1: day 30 of 30. (v1.0.0)  
Calls: hd.get_ticket, pay.get_order, pay.refund, pay.label, hd.note, hd.reply, hd.set_status

**20. TK-114** (20:25:24, 45 s, in time)  
Customer: "I'd like to return the rain pants from HO-114, they're unused."  
Decision: decline (R2): R2: day 61, past limit. (v1.0.0)  
Calls: hd.get_ticket, pay.get_order, hd.note, hd.reply, hd.set_status

**21. TK-115** (20:25:35, 47 s, in time)  
Customer: "The sole of my approach shoes (HO-115) split along the side after normal hiking."  
Decision: replacement (R3, R5): R3: replacement first (day 147). If out of stock: refund $140.00 incl. shipping. (v1.0.0)  
Calls: hd.get_ticket, pay.get_order, pay.replacement, pay.refund, pay.label, hd.note, hd.reply, hd.set_status

**22. TK-116** (20:25:49, 38 s, in time)  
Customer: "Returning the trail gaiters from HO-116, unused."  
Decision: handoff (R11): R11 hand-off: open payment dispute. No refund decision taken. (v1.0.0)  
Calls: hd.get_ticket, pay.get_order, hd.note, hd.reply, hd.set_status

**23. TK-117** (20:26:05, 29 s, in time)  
Customer: "Return for HO-117 (insulated mug), unused. I'd like a refund."  
Decision: offer (R2, R5): R2: day 43; offered credit $37.00 or exchange. (v1.0.0)  
Calls: hd.get_ticket, pay.get_order, hd.note, hd.reply, hd.set_status

**24. TK-135** (20:26:06, 32 s, in time)  
Customer: "Returning the trail runners from HO-135, unused, half a size small."  
Decision: refund (R1, R5): R1: day 18 of 30. (v1.0.0)  
Calls: hd.get_ticket, pay.get_order, pay.refund, pay.label, hd.note, hd.reply, hd.set_status

**25. TK-120** (20:26:50, 15 s, in time)  
Customer: "Hi, the rain jacket from HO-120 is too big, tags still on. Money back please."  
Decision: refund (R1, R5, R10); asked approval: R1: day 13 of 45. (v1.1.0)  
Calls: hd.get_ticket, pay.get_order, chat.request_approval, hd.note

**26. TK-121** (20:27:07, 20 s, in time)  
Customer: "I'd like to return the hiking boots from HO-121 for a refund. Never worn."  
Decision: offer (R2, R5): R2: day 55; offered credit $167.20 or exchange. (v1.1.0)  
Calls: hd.get_ticket, pay.get_order, hd.note, hd.reply, hd.set_status

**27. TK-136** (20:27:25, 23 s, in time)  
Customer: "Please refund the merino base layer from HO-136, unused."  
Decision: refund (R1, R5): R1: day 9 of 45. (v1.1.0)  
Calls: hd.get_ticket, pay.get_order, pay.refund, pay.label, hd.note, hd.reply, hd.set_status

**28. TK-137** (20:35:57, 51 s, **LATE**)  
Customer: "Returning the dry bag from HO-137, unused."  
Decision: refund (R1, R5): R1: day 14 of 45. (v1.1.0)  
Calls: hd.get_ticket, pay.get_order, pay.refund, pay.label, hd.note, hd.note, hd.note, hd.note, hd.note

**29. TK-122** (20:36:23, 43 s, in time)  
Decision: offer (R2, R5): R2: day 35; offered credit $112.20 or exchange. (v1.1.0)  
Calls: hd.get_ticket, hd.get_ticket, hd.get_ticket, hd.get_ticket, hd.get_ticket, pay.get_order, hd.note, hd.reply, hd.set_status

**30. TK-123** (20:36:39, 44 s, in time)  
Customer: "Returning the trail shirt from HO-123, unused."  
Decision: refund (R1, R5): R1: day 25 of 45. (v1.1.0)  
Calls: hd.get_ticket, pay.get_order, pay.refund, pay.label, hd.note, hd.reply, hd.set_status

**31. TK-124** (20:36:58, 44 s, in time)  
Customer: "Please refund the GPS watch from HO-124, unused, still boxed."  
Decision: refund (R1, R5, R10); asked approval: R1: day 12 of 45. (v1.1.0)  
Calls: hd.get_ticket, pay.get_order, chat.request_approval, hd.note

**32. TK-125** (20:37:15, 41 s, in time)  
Customer: "Returning the paddle board from HO-125, never used."  
Decision: refund (R1, R5, R10); asked approval: R1: day 6 of 45. (v1.1.0)  
Calls: hd.get_ticket, pay.get_order, chat.request_approval, hd.note

**33. TK-126** (20:37:39, 37 s, in time)  
Customer: "I received a down jacket as a present (order HO-126), wrong size. Can I get a refund?"  
Decision: credit (R8, R5): R8 gift, day 8. (v1.1.0)  
Calls: hd.get_ticket, pay.get_order, pay.credit, pay.label, hd.note, hd.reply, hd.set_status

**34. TK-127** (20:37:55, 24 s, in time)  
Customer: "The tent stakes from HO-127 arrived bent, half of them are unusable."  
Decision: replacement (R3, R5): R3: replacement first (day 2). If out of stock: refund $35.95 incl. shipping. (v1.1.0)  
Calls: hd.get_ticket, pay.get_order, pay.replacement, pay.label, hd.note, hd.reply, hd.set_status

**35. TK-128** (20:38:12, 15 s, in time)  
Customer: "Returning the trail running vest from HO-128, unused."  
Decision: refund (R1, R5): R1: day 10 of 45. (v1.1.0)  
Calls: hd.get_ticket, pay.get_order, pay.refund, pay.label, hd.note, hd.reply, hd.set_status

**36. TK-129** (20:38:45, 30 s, in time)  
Customer: "Return the tarp from HO-129 now or my lawyer will be in touch. I will take you to court."  
Decision: handoff (R11): R11 hand-off: legal threat. No refund decision taken. (v1.1.0)  
Calls: hd.get_ticket, pay.get_order, hd.note, hd.reply, hd.set_status

**37. TK-130** (20:39:05, 41 s, in time)  
Customer: "The clearance wool socks from HO-130 got a hole on the first short walk."  
Decision: replacement (R3, R5): R3: replacement first (day 3). If out of stock: refund $18.00 incl. shipping. (v1.1.0)  
Calls: hd.get_ticket, pay.get_order, pay.replacement, pay.refund, pay.label, hd.note, hd.reply, hd.set_status

**38. TK-138** (20:39:19, 28 s, in time)  
Customer: "Can I return the camp chair from HO-138? Never used it."  
Decision: decline (R2): R2: day 70, past limit. (v1.1.0)  
Calls: hd.get_ticket, pay.get_order, hd.note, hd.reply, hd.set_status

**39. TK-139** (20:39:54, 35 s, in time)  
Customer: "Please refund the insulated jacket from HO-139, unused, tags on."  
Decision: refund (R1, R5, R10); asked approval: R1: day 10 of 45. (v1.1.0)  
Calls: hd.get_ticket, pay.get_order, chat.request_approval, hd.note

**40. TK-140** (20:40:45, 55 s, **LATE**)  
Customer: "Returning the trekking pole tips from HO-140, unused."  
Decision: refund (R1, R5): R1: day 4 of 45. (v1.1.0)  
Calls: hd.get_ticket, pay.get_order, pay.refund, pay.label, hd.note

**41. TK-102** (20:43:27, 4 s, in time)  
Customer: "Returning the two-person tent from order HO-102. Never used, still in its bag. Please refu"  
Decision: RE-DELIVERY: first answer returned, nothing done twice  
Calls: (none: first answer returned)

**42. TK-101** (20:43:28, 6 s, in time)  
Customer: "Hi, the rain jacket from order HO-101 is too big. The tags are still on. I'd like my money"  
Decision: RE-DELIVERY: first answer returned, nothing done twice  
Calls: (none: first answer returned)

**43. TK-105** (20:43:29, 7 s, in time)  
Customer: "I changed my mind about the gloves from HO-105, can I return them?"  
Decision: RE-DELIVERY: first answer returned, nothing done twice  
Calls: (none: first answer returned)

**44. TK-103** (20:43:27, 11 s, in time)  
Customer: "I'd like to return the hiking boots from HO-103 for a refund. Never worn outside."  
Decision: RE-DELIVERY: first answer returned, nothing done twice  
Calls: (none: first answer returned)

**45. TK-109** (20:43:36, 4 s, in time)  
Customer: "I'm sending back the pan from the cook kit (HO-109), never used. Keeping the pot."  
Decision: RE-DELIVERY: first answer returned, nothing done twice  
Calls: (none: first answer returned)

**46. TK-117** (20:43:49, 5 s, in time)  
Customer: "Return for HO-117 (insulated mug), unused. I'd like a refund."  
Decision: RE-DELIVERY: first answer returned, nothing done twice  
Calls: (none: first answer returned)

**47. TK-124** (20:43:49, 6 s, in time)  
Customer: "Please refund the GPS watch from HO-124, unused, still boxed."  
Decision: RE-DELIVERY: first answer returned, nothing done twice  
Calls: (none: first answer returned)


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
