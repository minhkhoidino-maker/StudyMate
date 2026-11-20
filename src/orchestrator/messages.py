"""Fixed assistant texts in both languages. Add every key in en and vi together."""

MESSAGES: dict[str, dict[str, str]] = {
    "clarify": {
        "en": "Happy to help! What would you like to do?",
        "vi": "Mình sẵn sàng giúp! Bạn muốn làm gì?",
    },
    "decline_cheating": {
        "en": (
            "I can't write graded work for you, but I can explain the topic, find the right "
            "pages in your files, or schedule time for you to work on it."
        ),
        "vi": (
            "Mình không thể làm bài được chấm điểm thay bạn, nhưng mình có thể giải thích chủ đề, "
            "tìm đúng trang trong tài liệu của bạn, hoặc xếp lịch để bạn tự làm."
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
    "homework_notice": {
        "en": (
            "This looks like a graded exercise, so I won't write the solution. "
            "Here is the idea behind it and a first step to try."
        ),
        "vi": (
            "Đây có vẻ là bài tập được chấm điểm, nên mình sẽ không làm lời giải thay bạn. "
            "Dưới đây là ý chính và bước đầu tiên để bạn thử."
        ),
    },
    "homework_offline": {
        "en": (
            "The AI is not available right now. Read the passages below, try the first part "
            "yourself, then send me your attempt and I will check it with you. I can also "
            "schedule time for this exercise."
        ),
        "vi": (
            "AI tạm thời không khả dụng. Hãy đọc các đoạn tài liệu bên dưới, tự làm thử phần "
            "đầu, rồi gửi bài làm để mình cùng kiểm tra. Mình cũng có thể xếp lịch cho bài này."
        ),
    },
    "homework_offline_no_hits": {
        "en": (
            "The AI is not available right now and nothing in your files matched. Upload the "
            "lecture notes for this topic, try the first part yourself, then send me your "
            "attempt and I will check it with you."
        ),
        "vi": (
            "AI tạm thời không khả dụng và không có nội dung phù hợp trong tài liệu của bạn. "
            "Hãy tải bài giảng của chủ đề này lên, tự làm thử phần đầu, rồi gửi bài làm để "
            "mình cùng kiểm tra."
        ),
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
    "plan_preview": {
        "en": 'Here is a plan preview. Nothing changes until you press "Add to schedule".',
        "vi": 'Đây là bản xem trước kế hoạch. Lịch chỉ thay đổi khi bạn bấm "Thêm vào lịch".',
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
}

QUICK_REPLIES: dict[str, list[str]] = {
    "en": ["Plan my week", "Find material", "Explain a topic", "Quiz me"],
    "vi": ["Lên lịch tuần này", "Tìm tài liệu", "Giải thích một chủ đề", "Đố mình"],
}


def msg(key: str, lang: str, **values: str) -> str:
    """Return the fixed text for key in lang ("vi" or "en")."""
    return MESSAGES[key].get(lang, MESSAGES[key]["en"]).format(**values)
