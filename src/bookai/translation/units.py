"""Unités de traduction d'un fichier LaTeX et protection de leur balisage par codes en ligne (à la XLIFF).

Une unité est un paragraphe (bloc entre deux lignes vides) hors des
environnements de code et de maths. Son texte part au modèle avec le LaTeX
remplacé par des codes :

* ``<x3/>`` : fragment opaque (``\\ref{…}``, ``$…$``, ``\\texttt{…}``, ``\\\\``, ``&``, ``~``, commentaire) ;
* ``<g1>…</g1>`` : commande dont l'argument est du texte à traduire (``\\emph{``, ``\\footnote{``,
  ``\\section{``, texte de ``\\href{url}{``) ou groupe ``{…}``.

La protection par jetons de latex-correct (``__LATEX_TOKEN_N__``) masque
``\\emph{texte}`` en entier : le texte ne serait pas traduit. Les codes
appariés laissent le texte visible ; au retour, chaque code doit être présent
une fois, les paires bien imbriquées.
"""

from __future__ import annotations

import hashlib
import html
import re
from dataclasses import dataclass, field

VERBATIM_ENVS = {
    "codeblock",
    "verbatim",
    "Verbatim",
    "lstlisting",
    "minted",
    "comment",
    "alltt",
    "filecontents",
    "tikzpicture",
    "circuitikz",
    "pgfpicture",
    "axis",
    "equation",
    "equation*",
    "align",
    "align*",
    "gather",
    "gather*",
    "multline",
    "multline*",
    "displaymath",
    "math",
    "eqnarray",
    "pythoncode",
    "bashcode",
    "cppcode",
    "latexcode",
    "vhdlcode",
    "xmlcode",
}
TEXT_COMMANDS = {
    "emph",
    "textit",
    "textbf",
    "textsl",
    "textsc",
    "textup",
    "textmd",
    "textrm",
    "textsf",
    "underline",
    "uline",
    "sout",
    "st",
    "ul",
    "footnote",
    "caption",
    "part",
    "chapter",
    "section",
    "subsection",
    "subsubsection",
    "paragraph",
    "subparagraph",
    "title",
    "subtitle",
    "enquote",
    "mbox",
    "marginpar",
    "textsuperscript",
    "textsubscript",
    "addcontentsline",
    "markboth",
    "motcle",
    "concept",
    "attention",
    "anglais",
}
# Commandes dont le DERNIER argument est du texte, les précédents étant opaques.
LAST_ARG_TEXT = {"href": 1, "hyperref": 0, "addcontentsline": 2, "foreignlanguage": 1}
_BEGIN = re.compile(r"\\begin\{([^{}]+)\}")
_END = re.compile(r"\\end\{([^{}]+)\}")
_CODE = re.compile(r"<(/?)([gx])(\d+)(/?)>")
LETTERS = re.compile(r"[^\W\d_]{2,}")


@dataclass
class Unit:
    key: str
    source: str  # LaTeX d'origine
    masked: str  # texte envoyé au modèle
    codes: dict[str, str] = field(default_factory=dict)  # "x3" / "g1" / "/g1" → LaTeX
    # Préambule (\title{…}) : aucun texte n'est permis hors des paires <gN>, il casserait le document.
    strict: bool = False

    @property
    def words(self) -> int:
        return len(LETTERS.findall(_CODE.sub(" ", self.masked)))


@dataclass
class Segment:
    text: str
    unit: Unit | None = None


def _skip_group(text: str, i: int, open_c: str, close_c: str) -> int:
    """Index juste après le groupe équilibré qui commence en ``i`` (``text[i] == open_c``)."""
    depth = 0
    n = len(text)
    while i < n:
        c = text[i]
        if c == "\\":
            i += 2
            continue
        if c == open_c:
            depth += 1
        elif c == close_c:
            depth -= 1
            if depth == 0:
                return i + 1
        i += 1
    return n


def _args_end(text: str, i: int, count: int | None = None) -> int:
    """Après une commande : avale ``*``, ``[…]`` et ``{…}`` (au plus ``count`` groupes ``{}``)."""
    n = len(text)
    if i < n and text[i] == "*":
        i += 1
    seen = 0
    while i < n:
        j = i
        while j < n and text[j] in " \t" and count is None:
            j += 1
        if j < n and text[j] == "[":
            i = _skip_group(text, j, "[", "]")
        elif j < n and text[j] == "{" and (count is None or seen < count):
            i = _skip_group(text, j, "{", "}")
            seen += 1
        else:
            break
    return i


def protect(text: str) -> tuple[str, dict[str, str]]:
    """Texte LaTeX → (texte à codes, table des codes)."""
    out: list[str] = []
    codes: dict[str, str] = {}
    stack: list[str] = []  # numéros de paires ouvertes, "" pour une accolade non appariée
    counter = 0
    i, n = 0, len(text)

    def atom(fragment: str) -> None:
        nonlocal counter
        counter += 1
        codes[f"x{counter}"] = fragment
        out.append(f"<x{counter}/>")

    def open_pair(fragment: str) -> None:
        nonlocal counter
        counter += 1
        codes[f"g{counter}"] = fragment
        codes[f"/g{counter}"] = "}"
        stack.append(str(counter))
        out.append(f"<g{counter}>")

    while i < n:
        c = text[i]
        if c == "\\":
            m = re.match(r"\\([A-Za-z@]+)", text[i:])
            if not m:  # \%, \&, \\, \{, maths \( … \) et \[ … \]
                j = i + 2
                if text[i : i + 2] in ("\\(", "\\["):
                    close = text.find("\\)" if text[i + 1] == "(" else "\\]", i + 2)
                    j = n if close == -1 else close + 2
                if text[i : i + 2] == "\\\\":
                    j = _args_end(text, j, 0)
                atom(text[i:j])
                i = j
                continue
            name = m.group(1)
            j = i + len(m.group(0))
            if name in {"begin", "end"}:
                end = _args_end(text, j)
                atom(text[i:end])
                i = end
                continue
            if name in LAST_ARG_TEXT:
                k = _args_end(text, j, LAST_ARG_TEXT[name])
                if k < n and text[k] == "{":
                    open_pair(text[i : k + 1])
                    i = k + 1
                    continue
            if name in TEXT_COMMANDS:
                k = j + (1 if j < n and text[j] == "*" else 0)
                while k < n and text[k] == "[":
                    k = _skip_group(text, k, "[", "]")
                if k < n and text[k] == "{":
                    open_pair(text[i : k + 1])
                    i = k + 1
                    continue
            end = _args_end(text, j)
            atom(text[i:end])
            i = end
            continue
        if c == "{":
            open_pair("{")
            i += 1
            continue
        if c == "}":
            if stack:
                out.append(f"</g{stack.pop()}>")
            else:
                atom("}")
            i += 1
            continue
        if c == "$":
            j = text.find("$$", i + 2) + 2 if text.startswith("$$", i) else text.find("$", i + 1) + 1
            j = j if j > i + 1 else n
            atom(text[i:j])
            i = j
            continue
        if c == "%":
            j = text.find("\n", i)
            j = n if j == -1 else j + 1
            atom(text[i:j])
            i = j
            continue
        if c in "~&<>^_#":
            atom(c)
            i += 1
            continue
        out.append(c)
        i += 1
    # paires restées ouvertes (paragraphe coupé dans un groupe) : on referme côté codes
    while stack:
        num = stack.pop()
        codes[f"/g{num}"] = ""
        out.append(f"</g{num}>")
    return "".join(out), codes


def restore(masked: str, codes: dict[str, str]) -> str:
    def sub(m: re.Match[str]) -> str:
        closing, kind, num, _self = m.groups()
        key = ("/" if closing else "") + kind + num
        return codes.get(key, m.group(0))

    return _CODE.sub(sub, masked)


def check(translated: str, codes: dict[str, str], strict: bool = False) -> list[str]:
    """Problèmes de la traduction (codes manquants, dupliqués, mal imbriqués, inconnus) ; [] si elle est sûre."""
    problems: list[str] = []
    if strict and re.search(r"[^\W\d_]", _outside_pairs(translated)):
        problems.append("texte hors des balises dans le préambule")
    seen: dict[str, int] = {}
    stack: list[str] = []
    for m in _CODE.finditer(translated):
        closing, kind, num, selfclose = m.groups()
        key = ("/" if closing else "") + kind + num
        if key not in codes:
            problems.append(f"code inconnu {m.group(0)}")
            continue
        seen[key] = seen.get(key, 0) + 1
        if kind == "g" and not closing:
            stack.append(num)
        elif kind == "g" and closing:
            if not stack or stack[-1] != num:
                problems.append(f"paire <g{num}> mal imbriquée")
            else:
                stack.pop()
        elif kind == "x" and not selfclose:
            problems.append(f"code {m.group(0)} mal formé")
    for key in codes:
        count = seen.get(key, 0)
        if count != 1:
            label = f"</{key[1:]}>" if key.startswith("/") else (f"<{key}/>" if key[0] == "x" else f"<{key}>")
            problems.append(f"{label} {'absent' if count == 0 else 'en double'}")
    if stack:
        problems.append("paires non refermées")
    return problems


_ENTITY = re.compile(r"(?<!\\)&(#[0-9]{1,7}|#[xX][0-9a-fA-F]{1,6}|[A-Za-z][A-Za-z0-9]{1,31});")
_PERCENT_AFTER_NUMBER = re.compile(r"(\d)[ \u00a0\u202f]+%")
_UNESCAPED_PERCENT = re.compile(r"(?<!\\)%")


def _decode_entities(text: str) -> str:
    """Entités HTML que le modèle écrit parfois (``&#8239;``, ``&nbsp;``, ``&amp;``) → caractères."""
    return _ENTITY.sub(lambda m: html.unescape(m.group(0)), text)


def _latex_spaces(text: str) -> str:
    """Espaces insécables Unicode → LaTeX, sûr avec pdfLaTeX comme avec LuaLaTeX."""
    return text.replace("\u202f", "\\,").replace("\u2009", "\\,").replace("\u00a0", "~")


def _escape_plain(text: str) -> str:
    text = _PERCENT_AFTER_NUMBER.sub("\\1\u00a0%", text)  # « 10 % » français : espace insécable gardé
    text = re.sub(r"(?<!\\)([%&#_$])", r"\\\1", text)
    text = re.sub(r"(?<!\\)~", r"\\textasciitilde{}", text)
    text = re.sub(r"(?<!\\)\^", r"\\textasciicircum{}", text)
    return _latex_spaces(text)


def clean_model_text(masked: str) -> str:
    """Texte rendu par le modèle, AVANT la restauration des codes : entités HTML décodées, caractères spéciaux
    de LaTeX ajoutés par le modèle (« 10 % », « 1 300 $ », « & ») protégés. Les codes restent intacts."""
    text = _decode_entities(masked)
    out: list[str] = []
    pos = 0
    for m in _CODE.finditer(text):
        out.append(_escape_plain(text[pos : m.start()]))
        out.append(m.group(0))
        pos = m.end()
    out.append(_escape_plain(text[pos:]))
    return "".join(out)


def fix_pasted(latex: str) -> str:
    """Traduction saisie ou collée à la main (LaTeX) : entités HTML et espaces insécables Unicode convertis."""
    return _latex_spaces(_decode_entities(latex))


def _brace_balance(text: str) -> tuple[int, int]:
    """(profondeur finale, profondeur minimale) des accolades, hors ``\\{`` (un ``%`` nu est contrôlé à part)."""
    depth = lowest = 0
    for m in re.finditer(r"\\.|[{}]", text, re.DOTALL):
        token = m.group(0)
        if token == "{":
            depth += 1
        elif token == "}":
            depth -= 1
            lowest = min(lowest, depth)
    return depth, lowest


def latex_problems(latex: str, source: str) -> list[str]:
    """Ce qui casserait la compilation dans une traduction de ``source`` : accolades déséquilibrées, ``%``
    nu ajouté (il met la suite de la ligne en commentaire, accolade fermante comprise)."""
    problems: list[str] = []
    # Un paragraphe peut ouvrir un groupe refermé dans un autre (``{\\def\\LTcaptype{none}`` avant un
    # longtable) : la traduction doit garder l'équilibre du source, pas forcément être équilibrée.
    if _brace_balance(latex) != _brace_balance(source):
        problems.append("accolades déséquilibrées")
    if len(_UNESCAPED_PERCENT.findall(latex)) > len(_UNESCAPED_PERCENT.findall(source)):
        problems.append("caractère % non protégé (il masque la suite de la ligne) : écrire \\%")
    return problems


def _outside_pairs(masked: str) -> str:
    """Texte au niveau 0 (hors de toute paire <gN>…</gN>)."""
    out: list[str] = []
    depth = 0
    pos = 0
    for m in _CODE.finditer(masked):
        if depth == 0:
            out.append(masked[pos : m.start()])
        closing, kind, _num, _self = m.groups()
        if kind == "g":
            depth += -1 if closing else 1
        pos = m.end()
    if depth == 0:
        out.append(masked[pos:])
    return " ".join(out)


def _env_name(line: str, pattern: re.Pattern[str]) -> str | None:
    m = pattern.search(line)
    return m.group(1) if m else None


def split(text: str, file_key: str = "") -> list[Segment]:
    """Découpe un fichier en segments ; ``"".join(s.text …)`` redonne le fichier à l'identique."""
    segments: list[Segment] = []
    lines = text.splitlines(keepends=True)
    para: list[str] = []
    verbatim: str | None = None
    occurrences: dict[str, int] = {}
    # Fichier principal : avant \begin{document}, seuls \title et \subtitle (une ligne chacun) sont traduits.
    preamble = "\\documentclass" in text and "\\begin{document}" in text

    def flush(strict: bool = False) -> None:
        if not para:
            return
        block = "".join(para)
        body = block.rstrip("\n")
        trail = block[len(body) :]
        masked, codes = protect(body)
        visible = _CODE.sub(" ", masked)
        if LETTERS.search(visible):
            digest = hashlib.sha1(body.encode("utf-8")).hexdigest()[:12]  # noqa: S324 - empreinte, pas sécurité
            occurrences[digest] = occurrences.get(digest, 0) + 1
            key = f"{digest}-{occurrences[digest]}"
            segments.append(Segment(body, Unit(key=key, source=body, masked=masked, codes=codes, strict=strict)))
            if trail:
                segments.append(Segment(trail))
        else:
            segments.append(Segment(block))
        para.clear()

    for line in lines:
        if preamble:
            if line.lstrip().startswith("\\begin{document}"):
                preamble = False
            elif re.match(r"\s*\\(title|subtitle)\{.*\}\s*$", line):
                para.append(line)
                flush(strict=True)
                continue
            segments.append(Segment(line))
            continue
        if verbatim is not None:
            segments.append(Segment(line))
            if (verbatim == "\\]" and "\\]" in line) or _env_name(line, _END) == verbatim:
                verbatim = None
            continue
        begin = _env_name(line, _BEGIN)
        if begin in VERBATIM_ENVS or line.lstrip().startswith("\\["):
            flush()
            segments.append(Segment(line))
            if begin in VERBATIM_ENVS and _env_name(line, _END) != begin:
                verbatim = begin
            elif line.lstrip().startswith("\\[") and "\\]" not in line:
                verbatim = "\\]"
            continue
        if not line.strip() or line.lstrip().startswith("%"):
            flush()
            segments.append(Segment(line))
            continue
        para.append(line)
    flush()
    return segments


def units_of(text: str) -> list[Unit]:
    return [s.unit for s in split(text) if s.unit is not None]


def assemble(segments: list[Segment], translations: dict[str, str]) -> tuple[str, int, int]:
    """Fichier traduit, nombre d'unités traduites, nombre d'unités laissées dans la langue d'origine."""
    out: list[str] = []
    done = missing = 0
    for s in segments:
        if s.unit is None:
            out.append(s.text)
        elif s.unit.key in translations:
            out.append(translations[s.unit.key])
            done += 1
        else:
            out.append(s.text)
            missing += 1
    return "".join(out), done, missing
