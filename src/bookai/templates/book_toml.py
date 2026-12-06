"""Template du book.toml généré par `bookai init`."""

from __future__ import annotations

BOOK_TOML_TEMPLATE = """\
[project]
name = "{name}"
type = "single-book"
language = "fr"
author = ""

[structure]
mode = "mono-volume"

[formats]
primary = "latex"
exports = ["pdf"]

[latex]
main = "sources/main.tex"
compiler = "latexmk"
command = "latexmk -pdf -interaction=nonstopmode"

[git]
require_clean_before_ai_changes = true
main_branch = "main"

[ai.llm]
default = "local"
local_backend = "ollama"
local_model = "qwen2.5:7b"
remote_enabled = false

[correction]
default_providers = ["languagetool"]
mode = "orthographe"
interactive = true
"""


def render_book_toml(name: str) -> str:
    return BOOK_TOML_TEMPLATE.format(name=name)
