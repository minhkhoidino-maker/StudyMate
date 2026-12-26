---
tags: [algorithm, guide]
---
# How to read the algorithm notes

Every algorithm has one note in this folder, all built the same way so you can compare them.

| Section | What it tells you |
|---|---|
| **In one sentence** | The main idea, no jargon |
| **Decided by the lead** | Only things the lead wrote in the draft or answered. Each links to where it came from |
| **Data in / Data out** | What it reads, from where, and who uses what it produces |
| **Workflow** | A diagram plus numbered steps in plain words |
| **Parameters** | The numbers you can tune. Starting values are **proposals**: the executing Claude must benchmark them before fixing them |
| **Confidence score** | How the algorithm says how sure it is (your rule: [[AI checking of algorithm results]]) |
| **AI check** | What AI receives, and how the app decides whether AI's result is better ([[A17 AI referee]]) |
| **Connections** | Which algorithms feed it and which it feeds |
| **Existing code** | What StudyMate already has that can be reused (checked 2026-12-10) |
| **Benchmark & tests** | How to prove it works (your rule in [[AI instruction]]) |
| **Limitations** | What it cannot do well |
| **What the research says** | Things I found on the internet, with links |

> [!warning] Proposed vs. decided
> Everything that is **not** under "Decided by the lead" (or marked *decided*) is a **proposal written by Claude**. Nothing in it is approved until the user says so. Remaining questions are in [[Open questions]].

Overview of all algorithms and the data between them: [[Data flow map]]. The list: [[Algorithms]].
