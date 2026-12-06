"""HTML préparé → LaTeX : un seul appel à pandoc pour tout le livre, puis post-traitement.

Les chapitres et les notes sont séparés par des paragraphes marqueurs
(``BKCHAP0001X``, ``BKNOTE0001X``) que pandoc recopie tels quels ; le
post-traitement remet les notes à leur appel (``\\footnote``), les renvois
(``Figure~\\ref{…}``), les encadrés, et range le code dans ``codeblock``.
"""

from __future__ import annotations

import re
import shutil
import subprocess
from xml.etree import ElementTree as ET

from bookai.epub_import.errors import EpubImportError
from bookai.epub_import.transform import Chapter, Converted

PANDOC_TIMEOUT = 900
SECTIONING = re.compile(r"^\\(part|chapter|section|subsection|subsubsection|paragraph|subparagraph)\*?\{")
_CHAPTER_LINE = re.compile(r"^\\chapter\{(?P<title>.*)\}(?P<label>\\label\{[^{}]*\})?\s*$")
_FN = re.compile(r"BKFN(\d{4})X")
_REF = re.compile(r"BKREF(\d{4})X")
_BOX = re.compile(r"^BKBOX(BEGIN|END)(\d{4})X$", re.MULTILINE)
_LABEL = re.compile(r"\\label\{([^{}]*)\}")
_HYPERREF = re.compile(r"\\hyperref\[([^\]]*)\]\{")
_SPLIT = re.compile(r"^BK(CHAP|NOTES|NOTE)(\d{4})X$", re.MULTILINE)
_IMAGE_LINE = re.compile(r"\\pandocbounded\{\\includegraphics(?:\[[^\]]*\])?\{[^{}]*\}\}")


def latex_escape(text: str) -> str:
    out = []
    for ch in text:
        out.append(
            {
                "\\": r"\textbackslash{}",
                "{": r"\{",
                "}": r"\}",
                "#": r"\#",
                "$": r"\$",
                "%": r"\%",
                "&": r"\&",
                "_": r"\_",
                "~": r"\textasciitilde{}",
                "^": r"\textasciicircum{}",
            }.get(ch, ch)
        )
    return "".join(out)


def pandoc_path() -> str:
    path = shutil.which("pandoc")
    if path is None:
        raise EpubImportError(
            "pandoc est introuvable : installez-le (https://pandoc.org/installing.html, "
            "« brew install pandoc » ou « dnf install pandoc ») puis relancez l'import"
        )
    return path


def _html(el: ET.Element) -> str:
    return ET.tostring(el, encoding="unicode", method="html")


def _paragraph(text: str) -> str:
    return f"<p>{text}</p>\n"


def build_html(conv: Converted) -> str:
    parts = ['<html><head><meta charset="utf-8"/></head><body>\n']
    for i, ch in enumerate(conv.chapters, 1):
        parts.append(_paragraph(f"BKCHAP{i:04d}X"))
        if ch.heading is not None:
            parts.append(_html(ch.heading))
        parts.extend(_html(b) + "\n" for b in ch.blocks)
    parts.append(_paragraph("BKNOTES0000X"))
    for n, note in conv.notes.items():
        parts.append(_paragraph(f"BKNOTE{n:04d}X"))
        parts.append(_html(note))
    parts.append("</body></html>\n")
    return "".join(parts)


def run_pandoc(html: str) -> str:
    base = [pandoc_path(), "-f", "html-auto_identifiers", "-t", "latex", "--wrap=none", "--top-level-division=chapter"]
    for flags in (["--syntax-highlighting=none"], ["--no-highlight"]):
        try:
            result = subprocess.run(  # noqa: S603
                base + flags,
                input=html.encode("utf-8"),
                capture_output=True,
                timeout=PANDOC_TIMEOUT,
                check=False,
            )
        except subprocess.TimeoutExpired as exc:
            raise EpubImportError(f"pandoc n'a pas fini en {PANDOC_TIMEOUT} s") from exc
        if result.returncode == 0:
            return result.stdout.decode("utf-8", "replace")
        err = result.stderr.decode("utf-8", "replace")
        if "highlight" not in err:
            raise EpubImportError(f"pandoc a échoué : {err.strip()[:500]}")
    raise EpubImportError("pandoc a échoué (options de coloration non reconnues : pandoc trop ancien ?)")


def split_output(latex: str) -> tuple[dict[int, str], dict[int, str]]:
    chapters: dict[int, str] = {}
    notes: dict[int, str] = {}
    marks = list(_SPLIT.finditer(latex))
    for k, m in enumerate(marks):
        end = marks[k + 1].start() if k + 1 < len(marks) else len(latex)
        chunk = latex[m.end() : end].strip("\n")
        if m.group(1) == "CHAP":
            chapters[int(m.group(2))] = chunk
        elif m.group(1) == "NOTE":
            notes[int(m.group(2))] = chunk.strip()
    return chapters, notes


def _footnote_text(text: str) -> str:
    # Pas de verbatim dans une note : le code y devient du \texttt ligne à ligne.
    def code(m: re.Match[str]) -> str:
        lines = [latex_escape(line) for line in m.group(1).strip("\n").splitlines()]
        return "\\texttt{" + "\\\\\n".join(lines) + "}"

    text = re.sub(r"\\begin\{verbatim\}\n?(.*?)\\end\{verbatim\}", code, text, flags=re.DOTALL)
    return text.strip()


def postprocess(body: str, ch: Chapter, conv: Converted, notes: dict[int, str], labels: set[str]) -> str:
    out_lines: list[str] = []
    for line in body.split("\n"):
        pending: list[str] = []
        if _FN.search(line):
            heading_like = bool(SECTIONING.match(line)) or "\\caption{" in line

            def fn(m: re.Match[str], heading_like: bool = heading_like, pending: list[str] = pending) -> str:
                note = _footnote_text(notes.get(int(m.group(1)), ""))
                if not note:
                    return ""
                if heading_like:
                    pending.append(f"\\footnote{{{note}}}")
                    return ""
                return f"\\footnote{{{note}}}"

            line = _FN.sub(fn, line)
        out_lines.append(line)
        if pending:
            out_lines.append("".join(pending))
    text = "\n".join(out_lines)

    def ref(m: re.Match[str]) -> str:
        info = conv.refs.get(int(m.group(1)))
        if info is None:
            return ""
        label = info.target[0]
        kind = conv.label_kinds.get(label, "")
        numbered = kind in {"figure", "table"} or (
            kind.startswith("heading-") and kind[8:].isdigit() and int(kind[8:]) <= 3
        )
        if label in labels and numbered:
            return "~\\ref{" + label + "}"
        rest = latex_escape(info.text[len(info.word) :])
        if label in labels:
            # le mot est déjà écrit avant le marqueur : le lien couvre le numéro d'origine
            return "\\hyperref[" + label + "]{" + rest + "}"
        return rest

    text = _REF.sub(ref, text)

    def box(m: re.Match[str]) -> str:
        if m.group(1) == "END":
            return "\\end{encadre}"
        title = conv.boxes.get(int(m.group(2)), "")
        return "\\begin{encadre}" + (f"[title={{{latex_escape(title)}}}]" if title else "")

    text = _BOX.sub(box, text)
    text = text.replace("\\begin{verbatim}", "\\begin{codeblock}").replace("\\end{verbatim}", "\\end{codeblock}")
    text = _size_images(text, conv.image_widths)
    text = _center_images(text)
    text = _HYPERREF.sub(lambda m: m.group(0) if m.group(1) in labels else "{", text)
    if ch.heading is not None:
        lines = text.split("\n")
        for i, line in enumerate(lines):
            m = _CHAPTER_LINE.match(line)
            if not m:
                continue
            title, label = m.group("title"), m.group("label") or ""
            if ch.kind == "part":
                lines[i] = f"\\part{{{title}}}{label}"
            elif ch.matter in {"main", "appendix"} and ch.kind == "plain" and _has_numbered_siblings(conv):
                lines[i] = (
                    f"\\chapter*{{{title}}}{label}\n\\addcontentsline{{toc}}{{chapter}}{{{title}}}\n"
                    f"\\markboth{{{title}}}{{{title}}}"
                )
            break
        text = "\n".join(lines)
    return text.strip() + "\n"


# Une image EPUB s'affiche à sa taille CSS (96 px par pouce) : 640 px ≈ la largeur du texte A4.
REFERENCE_PX = 640


def _size_images(text: str, widths: dict[str, int]) -> str:
    """Image seule sur sa ligne (figure ou paragraphe) : largeur proportionnelle à sa taille en pixels."""

    def sized(m: re.Match[str]) -> str:
        line = m.group(0)
        path = re.search(r"\{([^{}]*)\}\}$", line)
        px = widths.get(path.group(1), 0) if path else 0
        if not px or "width=" in line:
            return line
        fraction = min(1.0, px / REFERENCE_PX)
        # hauteur plafonnée : deux grandes figures doivent tenir sur une page de flottants
        size = f"width={fraction:.2f}\\linewidth,height=0.6\\textheight,"
        return line.replace("\\includegraphics[", "\\includegraphics[" + size, 1)

    return re.sub(r"(?m)^" + _IMAGE_LINE.pattern + "$", sized, text)


def _center_images(text: str) -> str:
    """Une image seule dans son paragraphe (hors figure) est centrée."""
    lines = text.split("\n")
    for i, line in enumerate(lines):
        if (
            _IMAGE_LINE.fullmatch(line)
            and (i == 0 or not lines[i - 1].strip())
            and (i + 1 == len(lines) or not lines[i + 1].strip())
        ):
            lines[i] = "\\begin{center}\n" + line + "\n\\end{center}"
    return "\n".join(lines)


def _has_numbered_siblings(conv: Converted) -> bool:
    return any(c.kind in {"numbered", "appendix"} for c in conv.chapters)


def convert(conv: Converted) -> dict[str, str]:
    """{fichier du chapitre: LaTeX}."""
    latex = run_pandoc(build_html(conv))
    chapters, notes = split_output(latex)
    labels = set(_LABEL.findall(latex))
    files: dict[str, str] = {}
    for i, ch in enumerate(conv.chapters, 1):
        files[ch.file] = postprocess(chapters.get(i, ""), ch, conv, notes, labels)
    return files
