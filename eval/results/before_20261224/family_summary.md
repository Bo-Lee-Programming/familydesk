# FamilyDesk evaluation

Model `qwen3-vl:2b-instruct-q4_K_M` (local, Ollama), demo today = 2026-11-22.

## A. The Garcia family's week, end to end (3 independent runs)

| Check | Run 1 | Run 2 | Run 3 |
|---|---|---|---|
| Paper type right (11 readable papers) | 10/10 (100%) | 10/10 (100%) | 10/10 (100%) |
| …of which keywords overruled the AI | 4 | 4 | 4 |
| Right child (11 papers + 1 pasted message) | 11/11 (100%) | 11/11 (100%) | 11/11 (100%) |
| Expected to-dos found (date + errand) | 6/6 (100%) | 6/6 (100%) | 6/6 (100%) |
| Expected timed events found (date + time) | 4/4 (100%) | 4/4 (100%) | 4/4 (100%) |
| Changed deadline detected (Dec 1 → Dec 2) | ✓ | ✓ | ✓ |
| Pasted reminder merged as duplicate | ✓ | ✓ | ✓ |
| Conference clash found (4:00, 4:30 clash; 3:30 free) | ✓ | ✓ | ✓ |
| Money due = $20.50 | ✓ $20.5 | ✓ $20.5 | ✓ $20.5 |
| School closures (Nov 26, 27) | 11-26, 11-27 | 11-26, 11-27 | 11-26, 11-27 |
| Blurry photo stopped before AI | ✓ | ✓ | ✓ |
| Replies suggested (6 expected kinds) | ✓ | ✓ | ✓ |
| Report card scores read right | ✓ | ✓ | ✓ |
| Form fields found (5) | ✓ | ✓ | ✓ |
| Message naming no child → "whose paper?" | ✓ | ✓ | ✓ |
| Deadline already past → late note offered | ✓ | ✓ | ✓ |
| Seconds for all 12 papers | 24.0 | 24.1 | 23.9 |

## B. Parent notes → English (20 notes in Spanish, Portuguese, Vietnamese, Chinese)

| | FamilyDesk (locked + checked) | Same model, plain translation |
|---|---|---|
| Safety words and weekdays right (allergies, asthma, inhaler, days of the week; 14 notes) | 13/14 (93%) | 8/14 (57%) |
| "No / not" kept | 19/20 (95%) | 20/20 (100%) |
| Numbers kept | 19/20 (95%) | 20/20 (100%) |
| All checks passed (else the parent is warned) | 19/20 (95%) | (no checks) |

Deliberately broken English (to test the checks): negation 15/15 (100%) caught, number 5/5 (100%) caught, safety word 13/13 (100%) caught

<details><summary>Every note</summary>

| Lang | Parent wrote | FamilyDesk | Plain |
|---|---|---|---|
| es | Daniel es alérgico al maní. No le den nada con maní. | Daniel is allergic to peanuts. Do not give him anything with peanuts. | Daniel is allergic to corn. Don't give him any corn. |
| es | No puedo ir a la reunión del martes. ¿Podemos hablar el jueves a las 4? | I can't go to the meeting on Tuesday. Can we talk at Thursday at 4? | I can't go to the meeting on Tuesday. Can we talk on Thursday at 4 p.m.? |
| es | Sofía no va a ir a la excursión. | So far, Sofía is not going on the excursion. | Soofia is not going on the excursion. |
| es | Voy a mandar $12 en efectivo el lunes. | I am going to send $12 in cash on Monday. | I'm going to send $12 in cash on Monday. |
| es | Mi hija tiene asma y usa un inhalador. | My daughter is asthma and uses a inhaler. | My daughter has asthma and uses an inhaler. |
| pt | Daniel é alérgico a amendoim. Não deem nada com amendoim. | Daniel is allergic to peanuts. Do not give him anything with peanuts. | Daniel is allergic to almond. Don't give him anything with almond. |
| pt | Não posso ir na quinta-feira. | I can't go to Thursday. | I can't go on Friday. |
| pt | Vou pagar os $8.50 na sexta. | I will pay the $8.50 on Friday. | I'll pay the $8.50 on Saturday. |
| pt | Minha filha tem diabetes e precisa de insulina antes do almoço. | My daughter is diabetes and needs insulin before lunch. | My daughter has diabetes and needs insulin before lunch. |
| pt | Ela não vai à excursão. | She is not going to the excursion. | She is not going to the excursion. |
| vi | Con tôi bị dị ứng đậu phộng. Đừng cho cháu ăn gì có đậu phộng. | My child has an allergy peanuts. Don't let your child eat anything with peanuts. | My child has a peanut allergy. Don't let your child eat anything with peanuts. |
| vi | Tôi không thể đến họp vào thứ Ba. | I cannot attend the meeting on Tuesday. | I can't make it to the meeting on Wednesday. |
| vi | Tôi sẽ gửi $12 tiền mặt. | I will send $12 cash. | I will send $12 in cash. |
| vi | Con tôi bị hen suyễn. | My child has asthma. | My child has asthma. |
| vi | Cháu không đi dã ngoại. | I don't go on outdoor activities. | I don't go on outdoor activities. |
| zh | 丹尼尔对花生过敏，请不要给他吃任何含花生的东西。 | Daniel is allergic to peanuts, please don't give him any food containing peanuts. | Daniel has a peanut allergy, please don't give him any peanut-containing food. |
| zh | 我星期二不能来开会，周四下午4点可以吗？ | None | I can't come to the meeting on Tuesday. Can I come on Thursday at 4 p.m.? |
| zh | 我会交12美元现金。 | I will pay 12 dollars in cash. | I will pay $12 in cash. |
| zh | 我女儿有哮喘，需要用吸入器。 | My daughter has asthma, and she needs inhaler. | My daughter has asthma and needs to use an inhaler. |
| zh | 她不参加这次郊游。 | She is not going on this outing. | She is not going on this outing. |

</details>
