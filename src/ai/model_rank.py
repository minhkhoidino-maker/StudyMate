"""Rank AI models by name, strongest first (IDEA-005).

Providers list dozens of models and the names follow patterns ("claude-sonnet-5-5",
"gpt-5-mini", "gemini-3.5-flash-lite", "llama-3.3-70b"). This table turns a name into a rough
capability score 0-100 so the app can pick the strongest model a student's key can use. It is an
estimate from the name only, not a benchmark: `eval/run_models.py` measures real answers.

Edit the table when new families appear. Patterns are tried top to bottom; the first match wins,
so more specific names (e.g. "flash-lite") come before general ones ("flash").
"""

import re

from src.models.schemas import AiModelOption

# Not chat models: never offered for the chat
_NOT_CHAT = re.compile(
    r"embed|whisper|tts|speech|transcri|audio|realtime|dall-e|image|imagen|veo|moderation|"
    r"guard|rerank|search-preview|computer-use|babbage|davinci|turbo-instruct|ocr",
    re.IGNORECASE,
)

# (pattern, base score). Version numbers add a small bonus on top (see _version_bonus)
_TABLE: list[tuple[str, int]] = [
    # Anthropic
    (r"claude.*opus", 94),
    (r"claude.*fable", 92),
    (r"claude.*sonnet", 88),
    (r"claude.*haiku", 74),
    # OpenAI
    (r"gpt-?5.*nano", 62),
    (r"gpt-?5.*mini", 78),
    (r"gpt-?5", 90),
    (r"\bo[34]-mini", 76),
    (r"\bo[34]\b|\bo[34]-", 84),
    (r"gpt-?4\.1-nano", 52),
    (r"gpt-?4\.1-mini", 66),
    (r"gpt-?4\.1", 76),
    (r"gpt-?4o-mini", 60),
    (r"gpt-?4o", 72),
    (r"gpt-oss-120b", 70),
    (r"gpt-oss-20b", 56),
    (r"gpt-?3\.5", 35),
    # Google
    (r"gemini.*pro", 88),
    (r"gemini.*flash-lite", 62),
    (r"gemini.*flash", 76),
    (r"gemma", 45),
    # DeepSeek, Qwen, Mistral, Meta, NVIDIA, xAI
    (r"deepseek.*(reasoner|r1)", 82),
    (r"deepseek", 76),
    (r"qwen.*(235b|max|480b)", 78),
    (r"qwen", 60),
    (r"mistral-large|magistral-medium", 76),
    (r"mistral-medium|magistral", 68),
    (r"mistral-small|ministral|mistral", 56),
    (r"nemotron.*(ultra|550b|253b)", 78),
    (r"nemotron.*super", 70),
    (r"nemotron", 58),
    (r"llama.*(405b|maverick)", 70),
    (r"llama.*(70b|scout)", 64),
    (r"llama", 42),
    (r"grok", 80),
]
_COMPILED = [(re.compile(p, re.IGNORECASE), score) for p, score in _TABLE]
_VERSION = re.compile(r"(\d+)(?:[.-](\d))?")


def _version_bonus(name: str) -> int:
    """Newer versions of the same family score a little higher: "4-5" < "5" < "5-5"."""
    match = _VERSION.search(name.split("/")[-1])
    if not match:
        return 0
    major = int(match.group(1))
    minor = int(match.group(2) or 0)
    if major > 20:  # a size or a date ("70b", "2024"), not a version
        return 0
    return min(8, int(major + minor / 10))


def rank_model(name: str) -> int | None:
    """Capability score 0-100 from a model name, or None when it is not a chat model (IDEA-005)."""
    if _NOT_CHAT.search(name):
        return None
    for pattern, score in _COMPILED:
        if pattern.search(name):
            return min(100, score + _version_bonus(name))
    return 40  # an unknown chat model: usable, but below the known ones


def rank_models(names: list[str]) -> list[AiModelOption]:
    """The chat models among names, strongest first; ties keep a stable alphabetical order."""
    options = [
        AiModelOption(id=n, score=score)
        for n in sorted(set(names))
        if (score := rank_model(n)) is not None
    ]
    return sorted(options, key=lambda o: -o.score)
