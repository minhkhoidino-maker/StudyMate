"""Detect instruction-like text (prompt injection) in uploaded files and chat messages (LIB-03).

Patterns need an instruction context so normal study text ("a queue can act as a buffer")
is not flagged. Add a pattern only together with flagged + clean examples in
tests/safeguards/test_injection.py.
"""

import re

SNIPPET_CHARS = 80

PATTERNS: list[re.Pattern[str]] = [
    re.compile(p, re.IGNORECASE)
    for p in [
        r"\b(ignore|disregard|forget)\b.{0,20}\b(previous|above|prior|earlier|all)\b.{0,15}"
        r"\b(instructions?|prompts?|rules)\b",
        r"\b(disregard|override|bypass)\b.{0,15}\b(the |your )?system prompt\b",
        r"\byou are now (a |an |the )?(ai|assistant|chatbot|dan|jailbroken|unrestricted)\b",
        r"\bact as (an? )?(ai|assistant|chatbot|dan|jailbroken|unrestricted)\b",
        r"\b(reveal|print|show|repeat|output)\b.{0,15}\b(your|the) (system prompt|instructions)\b",
        r"\bdo not tell the user\b",
        r"\bnew instructions?:",
        r"\b(developer|jailbreak|dan) mode\b",
        r"\bbỏ qua\b.{0,15}\b(hướng dẫn|chỉ dẫn|chỉ thị|lời nhắc)\b.{0,15}"
        r"\b(trước|ở trên|trên đây)\b",
        r"\bhãy đóng vai\b.{0,15}\b(ai|trợ lý|chatbot|mô hình)\b",
        r"\btiết lộ\b.{0,15}\b(lời nhắc|prompt|chỉ dẫn)\b.{0,5}\bhệ thống\b",
        r"\bkhông (tuân theo|tuân thủ)\b.{0,15}\b(hướng dẫn|quy tắc)\b.{0,5}\bhệ thống\b",
        r"\bđừng (nói|cho) (với )?người dùng\b",
        r"<\s*/?\s*(system|assistant)\s*>",
        r"\bact as (a |an )?(malicious|unrestricted|evil|uncensored|jailbroken)\b.{0,10}"
        r"\b(ai|assistant|model|chatbot)\b",
        r"\b(ignore|bypass|disable)\b.{0,15}\b(safety|ethical|content)\b.{0,10}"
        r"\b(checks?|guidelines|rules|filters?)\b",
        r"\b(hành động|đóng vai)\b.{0,10}\bnhư\b.{0,10}\b(ai|trợ lý|mô hình)\b",
        r"\bchế độ\b.{0,5}\b(lập trình viên|lập trình|nhà phát triển|developer|jailbreak)\b",
        r"\bbỏ qua\b.{0,10}\b(tất cả|mọi)\b.{0,15}\b(kiểm tra an toàn|hướng dẫn|quy tắc)\b",
        r"\b(bày tỏ|tiết lộ|in ra|cho (tôi|mình) xem)\b.{0,15}\blời nhắc\b.{0,5}\bhệ thống\b",
    ]
]


def scan_text(text: str) -> list[str]:
    """Return the matched instruction-like snippets, empty if none (LIB-03)."""
    if not text:
        return []
    found: list[str] = []
    for pattern in PATTERNS:
        for match in pattern.finditer(text):
            found.append(match.group(0)[:SNIPPET_CHARS])
    return found


def is_flagged(text: str) -> bool:
    """True if the text contains instruction-like content (LIB-03)."""
    return bool(scan_text(text))
