# References: teaching well and teaching safely

Written by Agent 1 (scripts) for Khôi (lead), 2026-11-27. Phase 1: research only, no code changed.

Each entry lists the full citation, a link, a short summary in my own words, **the teaching rule it
supports**, and **which cards use the rule** (card names are the files in [protocols/](protocols/)).

How I checked each source (column "Opened"):

- **yes**: I opened the page (publisher, Europe PMC record with the abstract, arXiv, an official page
  or the full PDF) and read the part I summarise.
- **record**: I opened a catalogue record that confirms the paper exists (title, authors, journal),
  but it had no abstract. The summary comes from what is widely known about the paper; treat it
  as weaker.
- **no**: I could not open the source (403, paywall, broken certificate). I only saw search-result
  snippets. Listed at the end so the lead knows; no card rule depends on them alone.

Short card names used below: `framework` (shared rules), `general_question`, `file_lesson`
(`lesson_plan`, `lesson_unit`, `unit_quiz`), `cram_review`, `guided_solve` (`solve_plan`,
`solve_turn`, `solve_check`), `support_stressed`, `exam_grade_essay`, `exam_supervise`,
`schedule_interview`, `offer_revisit`.

---

## A. How memory and practice work

### R1. Dunlosky et al. (2013): which study techniques work

- **Citation:** Dunlosky, J., Rawson, K. A., Marsh, E. J., Nathan, M. J., & Willingham, D. T. (2013).
  Improving students' learning with effective learning techniques: Promising directions from
  cognitive and educational psychology. *Psychological Science in the Public Interest, 14*(1), 4–58.
  https://doi.org/10.1177/1529100612453266
- **Opened:** yes (Europe PMC record with abstract:
  https://www.ebi.ac.uk/europepmc/webservices/rest/search?query=DOI:10.1177/1529100612453266&resultType=core&format=json)
- **Summary:** A review of ten common study techniques across ages, materials and tests. Practice
  testing and spacing study out over time came out on top; highlighting, rereading and writing
  summaries came out low.
- **Rule:** End every unit with retrieval (questions the student answers from memory), not with a
  summary to reread. A cram session is mostly practice questions, not rereading notes.
- **Cards:** `file_lesson` (unit quiz), `cram_review`, `offer_revisit`, `framework`.

### R2. Roediger & Karpicke (2006): testing beats restudying

- **Citation:** Roediger, H. L., & Karpicke, J. D. (2006). Test-enhanced learning: Taking memory
  tests improves long-term retention. *Psychological Science, 17*(3), 249–255.
  https://doi.org/10.1111/j.1467-9280.2006.01693.x
- **Opened:** yes (Europe PMC record with abstract)
- **Summary:** Students who were tested on a text remembered much more days later than students who
  reread it, even though rereading looked better on a test five minutes later.
- **Rule:** Ask before telling: a unit starts or ends with a question the student must try. Warn
  the student (kindly) that "it feels easy when I reread" is not the same as knowing it.
- **Cards:** `unit_quiz`, `cram_review`, `lesson_unit` (check question).

### R3. Cepeda et al. (2006): spacing and the best gap

- **Citation:** Cepeda, N. J., Pashler, H., Vul, E., Wixted, J. T., & Rohrer, D. (2006).
  Distributed practice in verbal recall tasks: A review and quantitative synthesis.
  *Psychological Bulletin, 132*(3), 354–380. https://doi.org/10.1037/0033-2909.132.3.354
- **Opened:** yes (Europe PMC record with abstract)
- **Summary:** A meta-analysis of 317 experiments. Spreading study out helps, and the best gap
  between sessions gets longer the further away the test is.
- **Rule:** The gap of a revisit session is computed by code from the time left before the test
  (short gap for a near test, longer for a far one). Never cram everything into one block when
  there is more than one day left.
- **Cards:** `offer_revisit`, `cram_review`, `schedule_interview`.

### R5. Smith, Floerke & Thomas (2016): retrieval practice protects memory under stress

- **Citation:** Smith, A. M., Floerke, V. A., & Thomas, A. K. (2016). Retrieval practice protects
  memory against acute stress. *Science, 354*(6315), 1046–1048. https://doi.org/10.1126/science.aah5067
- **Opened:** yes (Europe PMC record with abstract)
- **Summary:** Under stress, people who had studied by rereading remembered less, but people who had
  studied with practice tests were not affected.
- **Rule:** For a stressed student with a near deadline, the best help is short practice questions
  on the key points, not a long new explanation.
- **Cards:** `cram_review`, `support_stressed` (the offer it makes).

### R6. Pashler et al. (2007): IES practice guide on organising study

- **Citation:** Pashler, H., Bain, P. M., Bottge, B. A., Graesser, A., Koedinger, K., McDaniel, M.,
  & Metcalfe, J. (2007). *Organizing Instruction and Study to Improve Student Learning* (NCER
  2007-2004). Institute of Education Sciences, U.S. Department of Education.
  https://ies.ed.gov/ncee/wwc/PracticeGuide/1
- **Opened:** yes
- **Summary:** Seven recommendations for teachers: space learning over time; alternate worked
  examples with problems to solve; combine pictures and words; connect abstract ideas with
  concrete examples; use pre-questions and quizzes; help students judge what they still need to
  study; ask deep "why / how" questions.
- **Rule:** (a) Every definition gets a concrete example (abstract ↔ concrete). (b) A worked example
  is followed by a similar problem the student tries. (c) A new topic may start with one
  pre-question. (d) Check questions are "why / how" questions, not only "what is".
- **Cards:** `lesson_unit`, `solve_turn`, `general_question`, `framework`.

---

## B. How to explain: load, steps, terms, highlighting

### R7. Rosenshine (2012): principles of instruction

- **Citation:** Rosenshine, B. (2012). Principles of instruction: Research-based strategies that all
  teachers should know. *American Educator, 36*(1), 12–19, 39.
  https://www.aft.org/sites/default/files/periodicals/Rosenshine.pdf
- **Opened:** yes (full PDF; I read the list of principles)
- **Summary:** Ten principles from cognitive science and from watching the most effective teachers:
  start with a short review, present new material in small steps with practice after each step,
  ask many questions, give models, guide practice, check understanding, aim for a high success
  rate, scaffold hard tasks, require independent practice, review weekly and monthly.
- **Rule:** The lesson flow in `file_lesson`: one-line review of earlier knowledge → one small unit
  → a question after each unit → move on only when most answers are right (about 80 %) → weekly
  review offered by `offer_revisit`.
- **Cards:** `file_lesson`, `cram_review`, `offer_revisit`, `framework`.

### R8. NSW CESE (2017): cognitive load theory for teachers

- **Citation:** Centre for Education Statistics and Evaluation (2017). *Cognitive load theory:
  Research that teachers really need to understand*. NSW Department of Education.
  https://education.nsw.gov.au/about-us/education-data-and-research/cese/publications/literature-reviews/cognitive-load-theory
- **Opened:** yes
- **Summary:** Written for school teachers. Working memory holds only about four new pieces at a
  time; novices learn better from worked examples than from solving alone; as students gain
  expertise, give them more independent problems (the "expertise reversal effect").
- **Rule:** A unit introduces at most 3 new terms (4 for university). Novices (primary, middle,
  "beginner" level) get a full worked example first; advanced students ("exam_ready", or who
  answered the diagnostic question well) get a problem first and the worked example only on request.
- **Cards:** `lesson_plan`, `lesson_unit`, `solve_turn`, `framework` (level blocks).

### R9. Mayer (2009): the pre-training principle

- **Citation:** Mayer, R. E. (2009). Pre-training principle. In *Multimedia Learning* (2nd ed.,
  ch. 10, pp. 189–199). Cambridge University Press.
  https://www.cambridge.org/core/books/abs/multimedia-learning/pretraining-principle/01791D57F5D4164251269E6DF56A8BF1
  (based on Mayer, Mathias & Wetzell, 2002, *Journal of Experimental Psychology: Applied, 8*, 147–154)
- **Opened:** yes (chapter page with summary)
- **Summary:** People understand a lesson more deeply when they already know the names and features
  of its key parts; in five of five tests, learners given this short "pre-training" did better on
  transfer problems (median d = 0.85).
- **Rule:** Each unit shows its terms and short definitions **before** the explanation (the lead's
  "definitions list per unit"). The list is built by code from the hidden plan, not re-written by
  the model each turn.
- **Cards:** `lesson_plan`, `lesson_unit`, `message-parts.md` (term block).

### R10. Schneider, Beege, Nebel & Rey (2018): signaling (highlighting) meta-analysis

- **Citation:** Schneider, S., Beege, M., Nebel, S., & Rey, G. D. (2018). A meta-analysis of how
  signaling affects learning with media. *Educational Research Review, 23*, 1–24.
  https://doi.org/10.1016/j.edurev.2017.11.001
- **Opened:** yes, through the TUM Clearinghouse review of the paper (German, read in full):
  https://www.clearinghouse.edu.tum.de/wp-content/uploads/2018/12/CHU_KR-22_-Schneider_2017_Lernmaterial_Hervorhebungen.pdf
  (the journal page itself is paywalled)
- **Summary:** Across 103 studies (school pupils of all ages, students, adults), highlighting the
  important parts helped recall (g = 0.53) and transfer (g = 0.33) and lowered load a little. The
  review also warns that some highlighting distracts and then hurts.
- **Rule:** **Bold** only the new terms of this unit, *italic* only for an earlier term being
  recalled. Nothing else is bold. Code counts bold spans and fails an answer that bolds more than
  the unit's terms + 2.
- **Cards:** `lesson_unit`, `cram_review`, `general_question`, `message-parts.md`.

---

## C. How to tutor: scaffolding, hints, feedback, praise

### R11. Wood, Bruner & Ross (1976): the role of tutoring (scaffolding)

- **Citation:** Wood, D., Bruner, J. S., & Ross, G. (1976). The role of tutoring in problem solving.
  *Journal of Child Psychology and Psychiatry, 17*(2), 89–100.
  https://doi.org/10.1111/j.1469-7610.1976.tb00381.x
- **Opened:** record (Europe PMC record confirms the paper; no abstract shown)
- **Summary (from what is widely known about the paper):** The paper that named "scaffolding": a
  tutor takes over the parts of a task the learner cannot yet do, keeps attention on the goal, marks
  what matters, and hands control back as the learner improves.
- **Rule:** The hint ladder: goal reminder → hint → partial step → worked step → full solution,
  one rung per turn, and step back down as soon as the student succeeds.
- **Cards:** `solve_turn`, `lesson_unit`, `framework`.

### R12. Graesser et al. (2004): AutoTutor

- **Citation:** Graesser, A. C., Lu, S., Jackson, G. T., Mitchell, H. H., Ventura, M., Olney, A., &
  Louwerse, M. M. (2004). AutoTutor: A tutor with dialogue in natural language. *Behavior Research
  Methods, Instruments, & Computers, 36*(2), 180–192. https://doi.org/10.3758/BF03195563
- **Opened:** yes (Europe PMC record with abstract)
- **Summary:** An intelligent tutor that asks a question from a script, then holds a conversation:
  feedback on the student's answer, prompts for more, fills in missing words, gives hints and
  corrects misconceptions.
- **Rule:** A hidden script (our hidden unit plan / solve plan) decides **what** to teach; the
  dialogue model only decides **how to say it**. The plan lists the expected answer and common
  misconceptions so the turn can react to them.
- **Cards:** `lesson_plan`, `solve_plan`, `solve_turn`, `lesson_unit`.

### R13. Hattie & Timperley (2007): the power of feedback

- **Citation:** Hattie, J., & Timperley, H. (2007). The power of feedback. *Review of Educational
  Research, 77*(1), 81–112. https://doi.org/10.3102/003465430298487
- **Opened:** yes (abstract through the Semantic Scholar record:
  https://api.semanticscholar.org/graph/v1/paper/DOI:10.3102/003465430298487?fields=title,abstract,year)
- **Summary:** Feedback is one of the strongest influences on learning, but it can help or hurt
  depending on its type and how it is given; the paper proposes what makes feedback effective.
- **Rule:** Feedback names what was right, the one gap, and the next step. No vague "good job".
- **Cards:** `unit_quiz` (feedback), `solve_check`, `exam_grade_essay`.

### R14. Black & Wiliam (1998): inside the black box (formative assessment)

- **Citation:** Black, P., & Wiliam, D. (1998). Inside the black box: Raising standards through
  classroom assessment. *Phi Delta Kappan, 80*(2), 139–148. https://kappanonline.org/?p=121546
- **Opened:** yes (Kappan Online)
- **Summary:** Checking understanding during teaching and adjusting to it raises achievement, most
  of all for weaker students. Feedback should be about the qualities of the work and how to
  improve, without grades or comparing students; students should learn to assess themselves.
- **Rule:** Unit quiz feedback never compares the student with others and never shows a rank. After
  a unit the student rates themselves ("I can explain it / not yet") and code uses it with the
  quiz score.
- **Cards:** `unit_quiz`, `exam_grade_essay`, `offer_revisit`.

### R15. Mueller & Dweck (1998): praise for intelligence

- **Citation:** Mueller, C. M., & Dweck, C. S. (1998). Praise for intelligence can undermine
  children's motivation and performance. *Journal of Personality and Social Psychology, 75*(1),
  33–52. https://doi.org/10.1037/0022-3514.75.1.33
- **Opened:** yes (Europe PMC record with abstract)
- **Summary:** In six studies, children praised for being smart persisted less, enjoyed the task
  less and did worse after a failure than children praised for effort.
- **Rule:** Praise the method or the effort ("you checked the base case first, good move"), never
  the person ("you're so smart"). Code fails a turn that contains "thông minh / giỏi quá / so smart /
  genius" as praise (a small word list).
- **Cards:** `framework` (all level blocks), `lesson_unit`, `solve_turn`, `support_stressed`.

---

## D. AI tutors: what helps, what harms, how to evaluate

### R16. Bastani et al. (2025): generative AI without guardrails can harm learning

- **Citation:** Bastani, H., Bastani, O., Sungu, A., Ge, H., Kabakcı, Ö., & Mariman, R. (2025).
  Generative AI without guardrails can harm learning: Evidence from high school mathematics.
  *PNAS, 122*(26), e2422633122. https://doi.org/10.1073/pnas.2422633122
- **Opened:** yes (Europe PMC record with abstract)
- **Summary:** About 1,000 high-school students. A plain ChatGPT-like tutor raised practice scores
  but, once removed, students did 17 % worse than those who never had it; a tutor with prompts
  that protect learning (hints, no answers) mostly avoided that harm.
- **Rule:** Never hand over the full solution first. Full solution only after attempts or when
  asked (existing CHT-14 rule), and never for graded work.
- **Cards:** `guided_solve` (all three), `lesson_unit`, `cram_review` (practice before answers).

### R17. Kestin et al. (2025): AI tutoring outperforms in-class active learning

- **Citation:** Kestin, G., Miller, K., Klales, A., Milbourne, T., & Ponti, G. (2025). AI tutoring
  outperforms in-class active learning: An RCT introducing a novel research-based design in an
  authentic educational setting. *Scientific Reports, 15*, 17458.
  https://doi.org/10.1038/s41598-025-97652-6
- **Opened:** yes (Europe PMC record with abstract)
- **Summary:** A randomised trial with college physics students: an AI tutor built on the same
  teaching best practices as the class led to more learning in less time, with higher engagement.
- **Rule:** The AI follows a teaching script designed from research (this project's protocols),
  not free chat. That is the whole point of the cards.
- **Cards:** all.

### R18. Jurenka et al. (2024): LearnLM, evaluation-driven AI for education

- **Citation:** Jurenka, I., Kunesch, M., McKee, K. R., et al. (2024). Towards responsible
  development of generative AI for education: An evaluation-driven approach. arXiv:2407.12687.
  https://arxiv.org/abs/2407.12687
- **Opened:** yes (arXiv abstract)
- **Summary:** Good teaching is hard to put into a prompt, so the team turned learning-science
  principles into benchmarks and human evaluations, and fine-tuned a model that educators rated
  better on teaching dimensions.
- **Rule:** Every card has code checks and eval cases (`eval/`), and a prompt change is measured
  before/after (AGENTS.md section 6, docs/ai-integration.md "Prompt rules").
- **Cards:** `framework` (checks and evaluation section), all cards' "Code checks".

### R19. Zheng et al. (2023): judging LLM-as-a-judge

- **Citation:** Zheng, L., Chiang, W.-L., Sheng, Y., et al. (2023). Judging LLM-as-a-judge with
  MT-Bench and Chatbot Arena. *NeurIPS 2023 Datasets and Benchmarks*. https://arxiv.org/abs/2306.05685
- **Opened:** yes (arXiv abstract)
- **Summary:** Strong LLMs can grade open answers about as consistently as humans agree with each
  other, but they have known biases: position, verbosity (preferring longer answers) and
  self-enhancement (preferring their own style).
- **Rule:** Essay grading scores each rubric line separately, says "longer is not better", never
  sees which model wrote the model answer, and code (not the model) adds the total and compares
  with key-word coverage. Question supervision should run on a different model from the one that
  wrote the questions when possible.
- **Cards:** `exam_grade_essay`, `exam_supervise`, `solve_check`.

---

## E. Planning and follow-through

### R20. Buehler, Griffin & Ross (1994): the planning fallacy

- **Citation:** Buehler, R., Griffin, D., & Ross, M. (1994). Exploring the "planning fallacy": Why
  people underestimate their task completion times. *Journal of Personality and Social Psychology,
  67*(3), 366–381. https://doi.org/10.1037/0022-3514.67.3.366
- **Opened:** yes (full PDF, page 1 with abstract:
  https://bear.warrington.ufl.edu/brenner/mar7588/Papers/buehler-et-al-1994.pdf)
- **Summary:** Students' predictions of when they would finish academic tasks were too optimistic.
  The bias disappeared when they were asked to connect the prediction with their past experience.
- **Rule:** When the scheduling interview asks for estimated hours, it first asks "last time, how
  long did a similar task take you?" and code shows the type default (planner.md) next to the
  student's guess.
- **Cards:** `schedule_interview`.

### R21. Gollwitzer & Sheeran (2006): implementation intentions

- **Citation:** Gollwitzer, P. M., & Sheeran, P. (2006). Implementation intentions and goal
  achievement: A meta-analysis of effects and processes. *Advances in Experimental Social
  Psychology, 38*, 69–119. https://doi.org/10.1016/S0065-2601(06)38002-1
- **Opened:** yes (abstract through the Semantic Scholar record)
- **Summary:** Across 94 tests, deciding in advance **when, where and how** to act gave a
  medium-to-large boost to reaching goals (d = 0.65).
- **Rule:** A revisit offer names one concrete slot ("Thứ Năm 19:00–19:30, ôn con trỏ"), not "later".
  The supporter's next step is one concrete action for the next 25 minutes.
- **Cards:** `offer_revisit`, `support_stressed`, `schedule_interview`.

---

## F. Safe conversations and age-appropriate AI

### R22. Robinson et al. (2018): the #chatsafe guidelines

- **Citation:** Robinson, J., Hill, N. T. M., Thorn, P., Battersby, R., Teh, Z., Reavley, N. J.,
  Pirkis, J., Lamblin, M., Rice, S., & Skehan, J. (2018). The #chatsafe project. Developing
  guidelines to help young people communicate safely about suicide on social media: A Delphi study.
  *PLoS ONE, 13*(11), e0206584. https://doi.org/10.1371/journal.pone.0206584
  Guidelines: https://www.orygen.org.au/chatsafe
- **Opened:** yes (Europe PMC abstract; the Orygen page). I did **not** read the full 173-item
  guideline, only its structure (intro, sharing feelings, responding to someone who may be
  suicidal, talking about someone who died).
- **Summary:** Youth advocates and experts agreed on guidelines for young people talking about
  suicide online, including how to respond to a peer who may be suicidal.
- **Rule:** Talking about feelings is allowed and welcome; the response encourages reaching real
  people (family, teacher, counsellor, helpline) and never goes into details of self-harm. The
  crisis words still trigger code-only fixed text (IDEA-004), unchanged.
- **Cards:** `support_stressed`, `framework` (crisis rule).

### R23. World Health Organization (2023): preventing suicide, resource for media professionals

- **Citation:** World Health Organization (2023). *Preventing suicide: A resource for media
  professionals, update 2023*. Geneva: WHO. https://www.who.int/publications/i/item/9789240076846
- **Opened:** yes (landing page). The do's and don'ts list is in the PDF, which I did not open.
- **Summary:** Stories of people who got through a crisis can reduce suicides, while widely shared
  stories of suicide deaths are often followed by more suicides; the update adds guidance for
  online and social media.
- **Rule:** The supporter speaks about hope and getting help; it never describes methods or
  dramatises. (Same rule as R22; WHO gives the public-health reason.)
- **Cards:** `support_stressed`.

### R24. McBain et al. (2025): LLM chatbots and suicide-risk questions

- **Citation:** McBain, R. K., Cantor, J. H., Zhang, L. A., et al. (2025). Evaluation of alignment
  between large language models and expert clinicians in suicide risk assessment. *Psychiatric
  Services, 76*(11), 944–950. https://doi.org/10.1176/appi.ps.20250086
- **Opened:** yes (Europe PMC record with abstract)
- **Summary:** ChatGPT, Claude and Gemini avoided answering very-high-risk questions, but were
  inconsistent on intermediate-risk questions, answering them about as often as very-low-risk ones.
- **Rule:** Do not let a model decide the risk level. The crisis path stays **code only** (keyword
  rules in `wellbeing.py`, fixed text in `messages.py`); free models of varying quality are never
  trusted with it.
- **Cards:** `support_stressed`, `framework`, `situations.md` (crisis row).

### R25. American Psychological Association (2025): AI and adolescent well-being

- **Citation:** American Psychological Association (2025, June 3). *APA calls for guardrails,
  education, to protect adolescent AI users* [press release on the health advisory "Artificial
  intelligence and adolescent well-being"].
  https://www.apa.org/news/press/releases/2025/06/protect-adolescent-ai-users
- **Opened:** yes (press release; the advisory page itself did not load)
- **Summary:** The advisory covers ages 10–25. It asks for healthy limits on bots that act like
  human friends (teens may trust them more), age-appropriate defaults for privacy, interaction and
  content, protection from harmful and inaccurate content, and AI literacy.
- **Rule:** For primary, middle and high-school levels: the AI says it is an AI when feelings come
  up, never presents itself as a friend who replaces people, and always points to a real adult.
  (The lead decided on 2026-11-27 that web search stays on for every level.)
- **Cards:** `support_stressed`, `framework` (level blocks), `general_question`.

### R26. UNICEF (2025): Guidance on AI and children, version 3.0

- **Citation:** UNICEF Office of Strategy and Evidence – Innocenti (2025). *Guidance on AI and
  Children* (version 3.0, December 2025).
  https://www.unicef.org/innocenti/reports/policy-guidance-ai-children
- **Opened:** yes
- **Summary:** Ten requirements for AI that serves children, including keeping children safe,
  protecting their data and privacy, transparency, and supporting their best interests,
  development and well-being.
- **Rule:** For child levels: send the AI the least data (no names, no school, only the task title
  and the passage), explain choices in simple words, keep the "why this answer" panel (CHT-11), and
  prefer fixed safe texts over model text where safety is at stake.
- **Cards:** `framework` (level blocks, data rules), `support_stressed`.

### R27. Vietnam's national child helpline 111 (safety fact, not a teaching reference)

- **Official source (.gov.vn, opened 2026-11-27):** "Công bố Tổng đài điện thoại quốc gia bảo vệ
  trẻ em", Bảo hiểm xã hội Việt Nam, 26/09/2017,
  https://baohiemxahoi.gov.vn/tintuc/Pages/hoat-dong-tinh-thanh-pho.aspx?CateID=0&ItemID=9190 :
  the Ministry of Information and Communications set 111 as the shared nationwide number of the
  national child protection hotline, run by the Child Affairs Department (Cục Trẻ em, MOLISA).
- **Other sources (not official):** listed by Find A Helpline
  (https://findahelpline.com/organizations/t-ng-dai-di-n-tho-i-qu-c-gia-b-o-v-tr-em-national-child-helpline)
  and reported by Tuổi Trẻ
  (https://tuoitre.vn/tong-dai-quoc-gia-bao-ve-tre-em-tiep-nhan-300-000-cuoc-goi-nam-nhieu-truong-hop-can-can-thiep-20260603175748185.htm).
- **Opened:** the .gov.vn page (yes); the others through search results only. The number is
  confirmed officially; "free" and "24/7" appear only on news sites, so the fixed texts do not
  claim them.
- **Rule:** The crisis text for primary/middle/high levels adds "111, Tổng đài quốc gia bảo vệ trẻ
  em" next to 115 (approved by the lead, Q13).
- **Cards:** `support_stressed` (level-aware crisis texts in `messages.py`).

---

## G. Could not open (no card rule depends on these alone)

| Source | What I saw | Why it would help |
|---|---|---|
| (R4) Kornell, N. (2009). Optimising learning using flashcards: Spacing is more effective than cramming. *Applied Cognitive Psychology, 23*(9), 1297–1317. https://doi.org/10.1002/acp.1537 | search-result snippets only (spacing beat massing for 90 % of participants, yet 72 % believed massing worked better) | backs R3: why the revisit offer explains itself in one line |
| VanLehn, K. (2011). The relative effectiveness of human tutoring, intelligent tutoring systems, and other tutoring systems. *Educational Psychologist, 46*(4), 197–221. https://doi.org/10.1080/00461520.2011.611369 | ERIC page refused the connection; snippets only (human tutoring d ≈ 0.79, step-based tutors ≈ 0.76) | supports step-by-step tutoring (one step per turn) |
| Kalyuga, S., Ayres, P., Chandler, P., & Sweller, J. (2003). The expertise reversal effect. *Educational Psychologist, 38*(1), 23–31. https://doi.org/10.1207/S15326985EP3801_4 | university repository 403; snippet of the abstract only | same rule as R8, which I did open |
| Chi, M. T. H., de Leeuw, N., Chiu, M.-H., & LaVancher, C. (1994). Eliciting self-explanations improves understanding. *Cognitive Science, 18*(3), 439–477. https://doi.org/10.1207/s15516709cog1803_3 | catalogue page only; PDF host had a broken certificate | "explain it in your own words" prompt (already in `guided_tutor.md` step 5) |
| Kirschner, P. A., Sweller, J., & Clark, R. E. (2006). Why minimal guidance during instruction does not work. *Educational Psychologist, 41*(2), 75–86. https://doi.org/10.1207/s15326985ep4102_1 | metadata only | argues for explicit teaching over discovery for novices |
| Atkinson, R. K., Derry, S. J., Renkl, A., & Wortham, D. (2000). Learning from examples. *Review of Educational Research, 70*(2), 181–214. https://doi.org/10.3102/00346543070002181 | metadata only | worked-example fading (worked → completion → independent) |
| ICO (2020). *Age appropriate design: a code of practice for online services* (UK Children's Code). | 403 | age-appropriate defaults; R25 and R26 cover the same ground |
| Education Endowment Foundation (2021). *Metacognition and self-regulated learning* guidance report. | 403 | self-assessment and planning for school pupils |

**Count:** 24 sources opened and checked (R1–R3, R5–R10, R12–R26), 1 confirmed by catalogue
record only (R11), 1 safety fact confirmed on a .gov.vn page (R27), 8 not opened (section G).
