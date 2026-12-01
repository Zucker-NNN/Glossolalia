"""Prompt loading and rendering.

Prompts live in ``glossolalia/ai/prompts/*.md`` so they can be reviewed and
versioned independently of code.  Rendering is a plain ``${TOKEN}``
substitution (no ``str.format``) to keep JSON braces in prompts untouched.
"""

from __future__ import annotations

from pathlib import Path

PROMPT_DIR = Path(__file__).resolve().parent / "prompts"
PROMPT_VERSION = "2"


def render(name: str, **variables: object) -> str:
    path = PROMPT_DIR / f"{name}.md"
    template = path.read_text(encoding="utf-8")
    for key, value in variables.items():
        template = template.replace("${" + key + "}", str(value))
    return template


def words_block(words: list[dict[str, str]]) -> str:
    """Format target words with optional meaning/pos for the prompt."""
    lines: list[str] = []
    for word in words:
        parts = [word.get("word", "")]
        if word.get("part_of_speech"):
            parts.append(f"({word['part_of_speech']})")
        if word.get("meaning"):
            parts.append(f"- {word['meaning']}")
        lines.append(" ".join(parts))
    return "\n".join(f"- {line}" for line in lines)


JSON_INSTRUCTION = (
    "只输出一个合法 JSON 对象；不要输出 Markdown 代码块、前后缀说明或注释。"
)
