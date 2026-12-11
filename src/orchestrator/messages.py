"""Fixed assistant texts in both languages. Add every key in en and vi together."""

MESSAGES: dict[str, dict[str, str]] = {
    "clarify": {
        "en": "Happy to help! What would you like to do?",
        "vi": "Mình sẵn sàng giúp! Bạn muốn làm gì?",
    },
    "decline_cheating": {
        "en": (
            "I can't help while an exam or quiz is running. When it is over, I can go through "
            "the questions with you, explain the topics and make you a practice quiz."
        ),
        "vi": (
            "Mình không thể giúp khi bài thi hay bài kiểm tra đang diễn ra. Khi xong, mình có thể "
            "cùng bạn xem lại các câu hỏi, giải thích chủ đề và tạo bài luyện tập."
        ),
    },
    "graded_learn_nudge": {
        "en": (
            "Want to learn it too? I can quiz you on this topic, make a lecture from your Books, "
            "or plan time to review it."
        ),
        "vi": (
            "Bạn có muốn tự nắm được phần này không? Mình có thể đố bạn về chủ đề này, tạo bài "
            "giảng từ sách của bạn, hoặc xếp lịch ôn lại."
        ),
    },
    "decline_off_topic": {
        "en": (
            "That's outside what I can help with. I can plan your study week, answer questions "
            "from your files, explain concepts, and make practice quizzes and exams."
        ),
        "vi": (
            "Việc này nằm ngoài phạm vi của mình. Mình có thể lên lịch học, trả lời câu hỏi từ "
            "tài liệu của bạn, giải thích khái niệm, và tạo bài kiểm tra luyện tập."
        ),
    },
    "support_crisis": {
        "en": (
            "I'm really sorry you're feeling this way, and I'm glad you said it. You don't have to "
            "carry this alone. Please talk to someone you trust right now, a friend or family "
            "member, or your university's counselling service. If you might be in danger, call "
            "your local emergency number (115 in Vietnam) now. I'm here too if you want to talk, "
            "or to make your study load lighter."
        ),
        "vi": (
            "Mình rất tiếc khi bạn đang cảm thấy như vậy, và cảm ơn bạn đã nói ra. Bạn không phải "
            "chịu đựng một mình. Hãy nói chuyện ngay với một người bạn tin tưởng, bạn bè hoặc gia "
            "đình, hoặc phòng tư vấn tâm lý của trường. Nếu bạn có thể đang gặp nguy hiểm, hãy gọi "
            "115 (cấp cứu) ngay. Mình vẫn ở đây nếu bạn muốn trò chuyện, hoặc để cùng sắp xếp việc "
            "học nhẹ nhàng hơn."
        ),
    },
    "support_fallback": {
        "en": (
            "That sounds like a lot right now. Take a 10-minute break, then pick the smallest task "
            "due soonest and do just its first step. Want me to plan your week with you?"
        ),
        "vi": (
            "Nghe có vẻ bạn đang rất quá tải. Nghỉ 10 phút đã, rồi chọn việc gần hạn nhất và chỉ "
            "làm bước đầu tiên của nó thôi. Bạn muốn mình cùng lên lịch tuần này không?"
        ),
    },
    "general_date": {
        "en": "It's {when}. Want me to check what's due today?",
        "vi": "Hôm nay là {when}. Bạn muốn mình xem hôm nay có hạn nộp nào không?",
    },
    "general_unavailable": {
        "en": "I can't answer that right now. Ask me about your courses, schedule or exams.",
        "vi": "Mình chưa trả lời được câu này lúc này. Bạn cứ hỏi mình về môn học, lịch học "
        "hoặc bài kiểm tra nhé.",
    },
    # IDEA-001 Phase 5: web search answers (ADR 0011)
    "from_web": {
        "en": "From the web (not from your files):",
        "vi": "Từ kết quả tìm trên mạng (không lấy từ tài liệu của bạn):",
    },
    "web_off": {
        "en": "I can't search the web right now (web search is not set up). "
        "Here is a general explanation instead:",
        "vi": "Hiện mình chưa tìm trên mạng được (chưa bật tìm web). Mình giải thích chung nhé:",
    },
    "web_limit": {
        "en": "You've used today's web searches. Here is a general explanation instead:",
        "vi": "Hôm nay bạn đã dùng hết lượt tìm trên mạng. Mình giải thích chung nhé:",
    },
    "web_failed": {
        "en": "The web search didn't work this time. Here is a general explanation instead:",
        "vi": "Lần này tìm trên mạng không được. Mình giải thích chung nhé:",
    },
    "web_none": {
        "en": "I found no useful web results. Here is a general explanation instead:",
        "vi": "Mình không tìm thấy kết quả hữu ích trên mạng. Mình giải thích chung nhé:",
    },
    "web_what": {
        "en": "What should I search the web for? Tell me the topic, e.g. "
        '"search online for AVL tree rotations".',
        "vi": "Bạn muốn mình tìm gì trên mạng? Ghi chủ đề giúp mình, ví dụ "
        '"tìm trên mạng về phép xoay cây AVL".',
    },
    "web_links_only": {
        "en": "The AI is busy right now, but here are the web results I found:",
        "vi": "AI đang bận, nhưng đây là các kết quả mình tìm được trên mạng:",
    },
    # CHT-07: the button under a general answer; its text routes to retrieval by rule
    "search_files": {"en": "Search my files", "vi": "Tìm trong tài liệu của mình"},
    "search_files_topic": {
        "en": "Find {topic} in my files",
        "vi": "Tìm {topic} trong tài liệu của mình",
    },
    "not_from_files": {
        "en": "I couldn't find this in your files. General explanation (not from your files):",
        "vi": "Mình không tìm thấy nội dung này trong tài liệu của bạn. Giải thích chung "
        "(không lấy từ tài liệu của bạn):",
    },
    "ai_unavailable": {
        "en": (
            "The AI service is not available right now. Here are the most relevant passages "
            "from your files instead."
        ),
        "vi": "Dịch vụ AI tạm thời không khả dụng. Đây là các đoạn liên quan nhất trong tài liệu.",
    },
    "ai_unavailable_no_hits": {
        "en": "The AI service is not available right now and nothing matched in your files.",
        "vi": "Dịch vụ AI tạm thời không khả dụng và không có nội dung phù hợp trong tài liệu.",
    },
    "ask_course": {
        "en": "Which course is this for?",
        "vi": "Việc này thuộc môn nào?",
    },
    "ask_deadline": {
        "en": 'When is it due? For example "Friday 23:59" or "15/11".',
        "vi": 'Hạn nộp khi nào? Ví dụ "thứ 6 23:59" hoặc "15/11".',
    },
    "tasks_found": {
        "en": "Here is what I understood. Check it and press Save to add it to your tasks.",
        "vi": "Đây là những gì mình hiểu. Kiểm tra lại và bấm Lưu để thêm vào danh sách việc.",
    },
    "roadmap_found": {
        "en": (
            "Here is a suggested study roadmap broken into milestones. Edit anything you like, "
            "then press Save to add them to your Tasks and let the scheduler plan your sessions."
        ),
        "vi": (
            "Đây là lộ trình học gợi ý được chia thành các chặng. Bạn có thể chỉnh sửa rồi bấm "
            "Lưu để đưa vào mục Nhiệm vụ và để hệ thống tự xếp lịch học."
        ),
    },
    "roadmap_horizon_note": {
        "en": (
            "Note: the scheduler plans 14 days ahead, so milestones within 14 days are scheduled "
            "first and later milestones stay ready in your Tasks for the next cycle."
        ),
        "vi": (
            "Lưu ý: thuật toán xếp lịch xử lý khung 14 ngày tới, nên các chặng trong 2 tuần đầu "
            "sẽ được xếp lịch ngay, các chặng sau sẽ nằm sẵn trong Nhiệm vụ cho chu kỳ tiếp theo."
        ),
    },
    "roadmap_unavailable": {
        "en": (
            "The AI service is temporarily unavailable, so I couldn't generate a roadmap right now."
        ),
        "vi": "Dịch vụ AI tạm thời không khả dụng nên mình chưa tạo được lộ trình lúc này.",
    },
    "plan_preview": {
        "en": 'Here is a plan preview. Nothing changes until you press "Add to schedule".',
        "vi": 'Đây là bản xem trước kế hoạch. Lịch chỉ thay đổi khi bạn bấm "Thêm vào lịch".',
    },
    "plan_in_words": {
        "en": "You have no course yet, so here is the plan in words; nothing was added to your "
        "schedule.",
        "vi": "Bạn chưa có môn học nào, nên mình gợi ý kế hoạch bằng chữ; chưa có gì được thêm "
        "vào lịch.",
    },
    "no_tasks_to_plan": {
        "en": 'You have no open tasks to plan. Tell me a deadline, e.g. "OOP lab due Friday, 4h".',
        "vi": (
            "Bạn chưa có việc nào để lên lịch. Hãy cho mình một hạn chót, "
            'ví dụ "Lab OOP nộp thứ 6, 4 tiếng".'
        ),
    },
    "exam_card": {
        "en": "I prepared the exam settings. Edit anything you like, then press Create.",
        "vi": "Mình đã chuẩn bị cài đặt đề thi. Bạn có thể chỉnh sửa rồi bấm Tạo.",
    },
    "quiz_card": {
        "en": "Ready for a 5-question quiz from your files. Press Start when you are ready.",
        "vi": "Sẵn sàng một bài đố 5 câu từ tài liệu của bạn. Bấm Bắt đầu khi bạn sẵn sàng.",
    },
    "ask_exam_source": {
        "en": "Which file or topic should the questions come from?",
        "vi": "Câu hỏi nên lấy từ tài liệu hoặc chủ đề nào?",
    },
    "file_processing": {
        "en": "Your file is still being processed. Ask again in a moment.",
        "vi": "Tài liệu của bạn vẫn đang được xử lý. Hãy hỏi lại sau giây lát.",
    },
    "not_ready": {
        "en": "This feature is not built yet ({use_case}).",
        "vi": "Tính năng này chưa được xây dựng ({use_case}).",
    },
    # CHT-02 chat actions (ADR 0008): nothing changes until the card's button is pressed
    "action_task_done": {
        "en": "Mark this task as done? Press Confirm to save it.",
        "vi": "Đánh dấu việc này là đã xong? Bấm Xác nhận để lưu.",
    },
    "action_task_deadline": {
        "en": "Here is the new deadline. Press Confirm to save it.",
        "vi": "Đây là hạn mới. Bấm Xác nhận để lưu.",
    },
    "action_task_priority": {
        "en": "Here is the new priority. Press Confirm to save it.",
        "vi": "Đây là độ ưu tiên mới. Bấm Xác nhận để lưu.",
    },
    "action_task_delete": {
        "en": "Delete this task? Its future study sessions are removed too. This cannot be undone.",
        "vi": "Xóa việc này? Các buổi học sắp tới của nó cũng bị xóa. Không thể hoàn tác.",
    },
    "action_session_move": {
        "en": "I found a free time for this session. Change it if you like, then press Move.",
        "vi": "Mình đã tìm giờ trống cho buổi học này. Bạn có thể đổi giờ rồi bấm Dời.",
    },
    "action_session_skip": {
        "en": "Skip this study session? You can update the plan right after.",
        "vi": "Bỏ buổi học này? Bạn có thể xếp lại lịch ngay sau đó.",
    },
    "draft_session_move": {
        "en": "Moved “{title}” to {when} on your schedule. Press Save to keep it.",
        "vi": "Đã dời buổi «{title}» sang {when} trên lịch. Bấm Lưu để giữ.",
    },
    "draft_session_skip": {
        "en": "Skipped “{title}” on your schedule. Press Save to keep it.",
        "vi": "Đã bỏ buổi «{title}» trên lịch. Bấm Lưu để giữ.",
    },
    "draft_task_done": {
        "en": "Marked “{title}” as done on your schedule. Press Save to keep it.",
        "vi": "Đã đánh dấu «{title}» xong trên lịch. Bấm Lưu để giữ.",
    },
    "draft_task_deadline": {
        "en": "Moved the deadline of “{title}” to {when}. Press Save to keep it.",
        "vi": "Đã dời hạn «{title}» sang {when} trên lịch. Bấm Lưu để giữ.",
    },
    "draft_task_priority": {
        "en": "Set “{title}” to {priority} priority. Press Save to keep it.",
        "vi": "Đã đặt «{title}» ưu tiên {priority} trên lịch. Bấm Lưu để giữ.",
    },
    "draft_which": {
        "en": "Which task or session do you mean? Name it, for example “move the Lab 3 session”.",
        "vi": "Bạn muốn đổi mục nào? Hãy nêu tên, ví dụ «dời buổi Lab 3».",
    },
    "draft_when": {
        "en": "Which day (and time) should I move it to?",
        "vi": "Bạn muốn dời sang ngày nào (và giờ nào)?",
    },
    "draft_clash": {
        "en": "I could not move it there: {why}. Try another day or time?",
        "vi": "Mình chưa dời được sang đó: {why}. Bạn thử ngày hoặc giờ khác nhé?",
    },
    "draft_unclear": {
        "en": (
            "What would you like to change on your schedule? For example "
            "“move the Lab 3 session to Friday”. To plan your week again, say “plan my week”."
        ),
        "vi": (
            "Bạn muốn đổi gì trên lịch? Ví dụ «dời buổi Lab 3 sang thứ 6». "
            "Muốn xếp lại cả tuần, hãy nói «lập kế hoạch tuần này»."
        ),
    },
    "action_pick": {
        "en": "Several items match. Which one do you mean?",
        "vi": "Có nhiều mục khớp. Bạn muốn nói tới mục nào?",
    },
    "action_no_task": {
        "en": "I could not find that task. Your open tasks: {tasks}.",
        "vi": "Mình không tìm thấy việc đó. Các việc đang mở: {tasks}.",
    },
    "action_no_tasks": {
        "en": "You have no tasks yet.",
        "vi": "Bạn chưa có việc nào.",
    },
    "action_no_session": {
        "en": "I could not find an upcoming study session for that. Open Schedule to check.",
        "vi": "Mình không tìm thấy buổi học sắp tới nào khớp. Mở Lịch học để xem kế hoạch.",
    },
    "action_need_deadline": {
        "en": 'Which new deadline? For example "move the lab 3 deadline to Saturday".',
        "vi": 'Hạn mới là ngày nào? Ví dụ "dời hạn lab 3 sang thứ 7".',
    },
    "action_need_priority": {
        "en": "Which priority: high, normal or low?",
        "vi": "Độ ưu tiên nào: cao, bình thường hay thấp?",
    },
    "progress_summary": {
        "en": (
            "This week you studied **{actual} h** of **{planned} h** planned. "
            "Streak: **{streak}** day(s) in a row."
        ),
        "vi": (
            "Tuần này bạn đã học **{actual} giờ** trên **{planned} giờ** dự kiến. "
            "Chuỗi học: **{streak}** ngày liên tiếp."
        ),
    },
    "progress_course": {
        "en": "- {code}: {done}/{total} tasks done, {hours} h studied",
        "vi": "- {code}: xong {done}/{total} việc, đã học {hours} giờ",
    },
    "progress_next": {
        "en": "Next deadline: **{title}** on {when}.",
        "vi": "Hạn gần nhất: **{title}** vào {when}.",
    },
    "progress_empty": {
        "en": "No study sessions recorded this week yet. Mark a session done in Schedule to start.",
        "vi": (
            "Tuần này chưa có buổi học nào được ghi lại. "
            "Đánh dấu một buổi xong trong Lịch học để bắt đầu."
        ),
    },
    # --- Teaching protocols (CHT-14, CHT-17, CHT-18, ACC-12): fixed texts, no AI ---
    "lesson_diagnostic": {
        "en": "Before we start: where are you with this part?",
        "vi": "Trước khi học, bạn đang ở đâu với phần này?",
    },
    "lesson_start": {
        "en": (
            "This lesson has {units} parts, about {minutes} minutes. The plan is in the Lesson tab."
        ),
        "vi": "Bài này có {units} phần, khoảng {minutes} phút. Cây bài học ở tab Bài học.",
    },
    "lesson_start_one": {
        "en": "This lesson has one part, about {minutes} minutes. The plan is in the Lesson tab.",
        "vi": "Bài này có một phần, khoảng {minutes} phút. Cây bài học ở tab Bài học.",
    },
    # 2026-11-28: when no AI answered, say so; never a list of definitions posing as a lesson
    "lesson_plan_unavailable": {
        "en": (
            "The AI is not available right now, so I can't plan this lesson yet. "
            'Press "Try again" in a minute and I\'ll build it.'
        ),
        "vi": (
            "AI đang tạm thời không khả dụng nên mình chưa lập được kế hoạch bài học. "
            'Bấm "Thử lại" sau một phút nhé.'
        ),
    },
    "lesson_turn_unavailable": {
        "en": (
            "The AI is not available right now, so I can't teach this step yet. "
            'Press "Try again" in a minute and we\'ll go on from here.'
        ),
        "vi": (
            "AI đang tạm thời không khả dụng nên mình chưa giảng được bước này. "
            'Bấm "Thử lại" sau một phút, mình sẽ học tiếp từ đây nhé.'
        ),
    },
    "support_real_help": {
        "en": (
            "If this keeps going, talk to a friend, your family or the university's counselling "
            "service too; you don't have to carry it alone."
        ),
        "vi": (
            "Nếu cảm giác này kéo dài, bạn hãy kể thêm với bạn bè, gia đình hoặc phòng tư vấn tâm "
            "lý của trường nhé, bạn không phải chịu một mình."
        ),
    },
    "support_real_help_child": {
        "en": "Please also tell a parent or a teacher you trust about it.",
        "vi": "Em hãy kể chuyện này với bố mẹ hoặc thầy cô em tin nhé.",
    },
    "course_what": {
        "en": "Which subject should the course be about?",
        "vi": "Bạn muốn mình soạn giáo trình cho môn nào?",
    },
    "course_intro": {
        "en": (
            "Here is a starter course on {subject}, written from {count} web pages (not from "
            'your files). Check it against your official textbook; press "Save to Library" '
            "to keep it and learn it step by step."
        ),
        "vi": (
            "Đây là giáo trình nhập môn {subject}, soạn từ {count} trang trên mạng (không lấy "
            'từ tài liệu của bạn). Hãy đối chiếu với giáo trình chính thức; bấm "Lưu vào Thư '
            'viện" để giữ lại và học từng bước.'
        ),
    },
    "lesson_answer_noted": {
        "en": (
            "Thanks, I've noted your answer. I can't say more about it without giving the "
            'answer away, so press "Next step" when you are ready, or ask me about the part '
            "you are unsure of."
        ),
        "vi": (
            "Mình ghi nhận câu trả lời của bạn rồi. Nói thêm lúc này thì sẽ lộ đáp án, nên khi "
            'sẵn sàng bạn bấm "Sang bước tiếp", hoặc hỏi mình chỗ bạn còn chưa chắc nhé.'
        ),
    },
    "lesson_done": {
        "en": "That's the whole lesson. What you covered:",
        "vi": "Xong cả bài rồi. Những gì bạn đã học:",
    },
    "lesson_left": {
        "en": "Okay, we'll stop the lesson here. You can pick it up again any time.",
        "vi": "Được, mình dừng bài học ở đây nhé. Lúc nào muốn học tiếp cứ nói.",
    },
    "learn_intent_question": {
        "en": (
            "Do you need the answer now, or do you want me to guide you so you can do it yourself?"
        ),
        "vi": "Bạn cần đáp án ngay, hay muốn mình hướng dẫn để tự làm?",
    },
    "graded_guide_only": {
        "en": "This looks like graded work, so I'll guide you through it step by step instead.",
        "vi": (
            "Đây có vẻ là bài được chấm điểm, nên mình sẽ hướng dẫn bạn từng bước thay vì giải hộ."
        ),
    },
    "solve_done": {
        "en": "You've done every step. Try the whole thing again on your own to make it stick.",
        "vi": "Bạn đã làm xong mọi bước. Thử tự làm lại từ đầu một lần nữa cho nhớ nhé.",
    },
    "cram_not_all": {
        "en": "There isn't time for everything; we'll practise the {points} most important points.",
        "vi": "Không đủ giờ cho tất cả; mình chọn {points} phần quan trọng nhất để luyện.",
    },
    "cram_rest_day": {
        "en": "That's the drill. Get enough sleep before the test.",
        "vi": "Ôn xong rồi. Ngủ đủ giấc trước giờ thi nhé.",
    },
    "cram_rest_hours": {
        "en": "That's the drill. In the last 10 minutes, only reread the key points: nothing new.",
        "vi": "Ôn xong rồi. 10 phút cuối chỉ đọc lại các ý chính, không học thêm phần mới.",
    },
    "level_guess": {
        "en": "I think you're at {level} level, so I'll explain at that level. Is that right?",
        "vi": "Mình đoán bạn đang học {level}, để giải thích cho vừa sức. Đúng không?",
    },
    "level_saved": {
        "en": "Got it: I'll explain at {level} level from now on.",
        "vi": "Đã lưu: từ giờ mình giải thích theo trình độ {level}.",
    },
    "revisit_offer": {
        "en": "Shall we add a short review of {topic} to your plan?",
        "vi": "Thêm một buổi ôn lại {topic} vào kế hoạch nhé?",
    },
    "revisit_declined": {
        "en": "Okay, I won't schedule a review for this lesson.",
        "vi": "Được, mình sẽ không nhắc đặt lịch ôn lại cho bài này nữa nhé.",
    },
    "unit_quiz_ready": {
        "en": "Quick check for {unit}: answer the questions below.",
        "vi": "Kiểm tra nhanh phần {unit}: bạn trả lời các câu dưới đây nhé.",
    },
    "lesson_pick_file": {
        "en": "I didn't find that topic in your files. Which file would you like to study?",
        "vi": "Mình chưa thấy phần này trong tài liệu khớp câu hỏi. Bạn muốn học từ file nào?",
    },
    "session_create_card": {
        "en": "Here is a study session I prepared for you. Confirm to add it to your schedule.",
        "vi": "Mình đã chuẩn bị buổi học này cho bạn. Bấm Xác nhận để thêm vào lịch nhé.",
    },
}

LEVEL_NAMES: dict[str, dict[str, str]] = {  # ACC-12 chip labels
    "en": {
        "primary": "primary school",
        "middle": "middle school",
        "high": "high school",
        "university": "university",
    },
    "vi": {"primary": "tiểu học", "middle": "cấp 2", "high": "cấp 3", "university": "đại học"},
}
DIAGNOSTIC_CHOICES: dict[str, list[tuple[str, str]]] = {  # file_lesson start
    "en": [
        ("I haven't learned it yet", "novice"),
        ("I learned it, need a review", "review"),
        ("Just the main ideas", "overview"),
    ],
    "vi": [
        ("Chưa học gì", "novice"),
        ("Học rồi, cần ôn", "review"),
        ("Chỉ cần ý chính", "overview"),
    ],
}
LEARN_INTENT_CHOICES: dict[str, list[tuple[str, str]]] = {  # CHT-18
    "en": [("I need the answer", "answer_now"), ("I want to learn", "learn")],
    "vi": [("Cần đáp án ngay", "answer_now"), ("Hướng dẫn mình tự làm", "learn")],
}

QUICK_REPLIES: dict[str, list[str]] = {
    "en": ["Plan my week", "Find material", "Explain a topic", "Quiz me"],
    "vi": ["Lên lịch tuần này", "Tìm tài liệu", "Giải thích một chủ đề", "Đố mình"],
}

# IDEA-004: what the supporter offers next (each one routes by the normal rules)
SUPPORT_REPLIES: dict[str, list[str]] = {
    "en": ["Plan my week", "Explain the hard topic step by step", "Quiz me gently"],
    "vi": ["Lên lịch tuần này", "Giải thích lại bài khó từng bước", "Đố mình nhẹ nhàng"],
}


def msg(key: str, lang: str, **values: str) -> str:
    """Return the fixed text for key in lang ("vi" or "en")."""
    return MESSAGES[key].get(lang, MESSAGES[key]["en"]).format(**values)


# CHT-14: guided tutor mode, under every step
GUIDED_REPLIES: dict[str, list[str]] = {
    "en": ["Give me a hint", "Show me the full solution", "Got it, next step"],
    "vi": ["Cho mình gợi ý", "Cho mình xem lời giải", "Hiểu rồi, tiếp đi"],
}
