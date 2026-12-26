---
tags: [plan, Q3]
---
# Star

> [!quote]- Your original draft text (kept as you wrote it)
> I create this system to view student progression on studying.
> What is count as star:
> - When a student create an assets
> - When student finished an exam
> - When student finished small quiz
> - ...
> The star will be the currency to judge the student performance
>
> There will be milestone for daily/weekly display so student can give a look about their performance. For example:
> 0-25 star: count as not focus
> 26-50: normal
> 51-100: good
> higher than 100: excellent
> (this example is not a accurate one, should calculate before decide where the milestones are)

## What stars are
- Stars show a student's **progress** and are **the currency that judges performance**.
- Stars **replace coins**; coins, the shop, skins and the penguin are removed ([[Removed features]]).
- Mind map: stars are used to rate **lesson difficulty** and **user ability**; they go up when the user does well ([[Draft mind map (transcription)]]).

## What earns stars
| Action | Rule | Source |
|---|---|---|
| Create an asset | stars **scale with the asset's measurement** — a near-empty asset earns little | your answer |
| Finish an exam | exam's star value (its difficulty) × score | your answer |
| Finish a small quiz / Quiz game answers | per correct answer, by difficulty | your note |
| Right answers to questions made from flash cards | like any other answer | your answer (clarified: flash cards are data assets) |
| Finish a lecture lesson / unit | stars scaled by its measured size | your answer |
| Planned mission done as planned | a small fixed amount | your answer |
| A topic **leaves the weak list** | `WEAK_CLEARED` = 3 stars — rewards real progress | answer sheet 2026-12-10 |

Exact numbers: [[A15 Star rewards]] (proposal). How "how much/hard" is measured: [[Measurements]].

## Stars are effort (decided 2026-12-10)
Stars are **never taken back** (not when an asset is deleted, trashed or made smaller). So the algorithms must judge **before** giving stars whether an asset is real or a fake made to farm stars, and whether a right answer was effort or luck ([[A21 Effort and luck checks]]).

## Book flag
When a Book is done (button) or its deadline passes, the **flag** totals the Book's stars for the user. **A late Book does not reduce stars** ([[Book]]).

## Milestones (daily and weekly)
- The 0–25 / 26–50 / 51–100 / 100+ example is **not final**: the milestones must be **calculated** from data ([[A04 Star milestones]]).
- Labels (answer sheet): **Chưa tập trung / Bình thường / Tốt / Xuất sắc** (Not focused / Normal / Good / Excellent). To reach "Normal" the day needs at least one real learning action.
- The daily milestone also decides the **streak** ([[Q3 Progress]], [[A18 Progress aggregation]]).

> [!check] Decided (2026-12-10)
> The streak is kept by reaching the **first milestone** ("normal", the lowest above "not focused"). **Rest days don't count**: on a rest day the streak neither grows nor breaks.

## Privacy (decided 2026-12-10)
Stars and progress are **private**: only the student sees them, also in shared Books.

## Algorithms used
[[A15 Star rewards]] · [[A04 Star milestones]] · [[A09 Exam difficulty]] · [[A10 Rating blend]] · [[A18 Progress aggregation]]
