"""Rendu lisible (HTML) d'un fragment LaTeX : lecture côte à côte de l'original et de la traduction.

Pas un compilateur : un rendu tolérant de ce que contiennent les livres de
Bookai (titres, emphase, listes, code, figures, tableaux, encadrés, notes),
qui accepte les fragments déséquilibrés (une unité de traduction peut ouvrir
une liste sans la fermer). Tout le texte est échappé ; seules les balises
produites ici apparaissent dans le HTML. Les images sont montrées par l'URL que
donne ``asset`` (``None`` : vignette remplacée par le nom du fichier).
"""

from __future__ import annotations

import html
import re
from collections.abc import Callable

Asset = Callable[[str], str | None]

HEADINGS = {
    "part": 1,
    "chapter": 2,
    "section": 3,
    "subsection": 4,
    "subsubsection": 5,
    "paragraph": 6,
    "subparagraph": 6,
}
LISTS = {"itemize": "ul", "enumerate": "ol", "description": "dl"}
VERBATIM = {"codeblock", "verbatim", "Verbatim", "lstlisting", "minted", "alltt", "pythoncode", "bashcode", "cppcode",
            "latexcode", "vhdlcode", "xmlcode"}  # fmt: skip
MATH = {"equation", "equation*", "align", "align*", "gather", "gather*", "multline", "multline*", "displaymath",
        "eqnarray", "math"}  # fmt: skip
TABLES = {"longtable", "tabular", "tabularx", "tabular*", "supertabular"}
FLOATS = {"figure", "figure*", "table", "table*"}
SKIPPED = {"tikzpicture", "circuitikz", "pgfpicture", "comment"}
FORMAT = {
    "emph": "em",
    "textit": "em",
    "textsl": "em",
    "textbf": "strong",
    "texttt": "code",
    "underline": "u",
    "uline": "u",
    "ul": "u",
    "sout": "s",
    "st": "s",
    "textsuperscript": "sup",
    "textsubscript": "sub",
}
PLAIN = {"textrm", "textsf", "textup", "textmd", "textnormal", "mbox", "text", "hbox", "motcle", "concept", "anglais",
         "attention", "api", "sigle", "foreignlanguage", "pandocbounded", "hyperlink", "hypertarget"}  # fmt: skip
# Commandes sans rendu, avec le nombre de groupes {…} qu'elles prennent.
NOISE = {
    "label": 1, "index": 1, "phantomsection": 0, "protect": 0, "addcontentsline": 3, "markboth": 2, "markright": 1,
    "setlength": 2, "addtolength": 2, "setcounter": 2, "vspace": 1, "hspace": 1, "newpage": 0, "clearpage": 0,
    "cleardoublepage": 0, "centering": 0, "raggedright": 0, "raggedleft": 0, "noindent": 0, "tightlist": 0,
    "toprule": 0, "midrule": 0, "bottomrule": 0, "hline": 0, "cline": 1, "noalign": 1, "tabularnewline": 0,
    "endhead": 0, "endfirsthead": 0, "endfoot": 0, "endlastfoot": 0, "small": 0, "footnotesize": 0,
    "scriptsize": 0, "tiny": 0, "large": 0, "Large": 0, "LARGE": 0, "huge": 0, "Huge": 0, "normalsize": 0,
    "bfseries": 0, "itshape": 0, "ttfamily": 0, "sffamily": 0, "rmfamily": 0, "normalfont": 0, "color": 1,
    "BookaiVO": 0, "BookaiVOfin": 0, "maketitle": 0, "tableofcontents": 0, "frontmatter": 0, "mainmatter": 0,
    "backmatter": 0, "appendix": 0, "pagestyle": 1, "thispagestyle": 1, "linebreak": 0, "pagebreak": 0,
    "nopagebreak": 0, "smallskip": 0, "medskip": 0, "bigskip": 0, "relax": 0, "LivreCouverture": 1,
    "arraybackslash": 0, "strut": 0, "selectlanguage": 1, "hfill": 0, "vfill": 0, "newline": 0,
}  # fmt: skip
SYMBOLS = {
    "textbackslash": "\\", "textasciitilde": "~", "textasciicircum": "^", "textless": "<", "textgreater": ">",
    "ldots": "…", "dots": "…", "textellipsis": "…", "LaTeX": "LaTeX", "TeX": "TeX", "S": "§", "P": "¶",
    "copyright": "©", "textcopyright": "©", "textregistered": "®", "texttrademark": "™", "textquotesingle": "'",
    "textbar": "|", "textendash": "–", "textemdash": "—", "textbullet": "•", "textdegree": "°", "euro": "€",
    "guillemotleft": "«", "guillemotright": "»", "og": "« ", "fg": " »", "quad": " ", "qquad": "  ",
}  # fmt: skip
REFS = {"ref", "pageref", "autoref", "cref", "Cref", "eqref", "nameref", "vref"}
_HOLD = re.compile(r"\ue000(\d+)\ue001")
_BLANK = re.compile(r"\n[ \t]*\n\s*")
_COMMENT = re.compile(r"(?<!\\)%[^\n]*")
_ENV = re.compile(r"\\(begin|end)\{([^{}]+)\}")
_CMD = re.compile(r"\\([A-Za-z@]+)(\*?)")
_SPACES = re.compile(r"[ \t\r\n]+")  # pas \s : l'espace insécable (~) doit rester
_SAFE_URL = re.compile(r"^(https?://|mailto:)", re.IGNORECASE)


def _esc(text: str) -> str:
    return html.escape(text, quote=False)


def _attr(text: str) -> str:
    return html.escape(text, quote=True)


def group_end(text: str, i: int, open_c: str = "{", close_c: str = "}") -> int:
    """Index juste après le groupe qui commence en ``i`` ; fin du texte si le groupe n'est pas refermé."""
    return _group(text, i, open_c, close_c)[1]


def _group(text: str, i: int, open_c: str = "{", close_c: str = "}") -> tuple[str, int]:
    """(contenu, index après) du groupe qui commence en ``i`` ; tolère un groupe jamais refermé."""
    depth = 0
    n = len(text)
    j = i
    while j < n:
        c = text[j]
        if c == "\\":
            j += 2
            continue
        if c == open_c:
            depth += 1
        elif c == close_c:
            depth -= 1
            if depth == 0:
                return text[i + 1 : j], j + 1
        j += 1
    return text[i + 1 :], n


def _inner(text: str, start: int, end: int) -> str:
    """Contenu du groupe qui commence en ``start`` (accolades retirées, même si la fermante manque)."""
    return _group(text, start)[0]


def _skip_ws(text: str, i: int) -> int:
    while i < len(text) and text[i] in " \t\n":
        i += 1
    return i


def _args(text: str, i: int, count: int) -> tuple[list[str], list[str], int]:
    """Après une commande : options ``[…]`` et ``count`` groupes ``{…}`` (espaces et un saut de ligne permis
    entre les groupes)."""
    options: list[str] = []
    groups: list[str] = []
    n = len(text)
    while True:
        if i < n and text[i] == "[" and (len(groups) < count or (count == 0 and not options)):
            body, i = _group(text, i, "[", "]")
            options.append(body)
            continue
        if len(groups) < count:
            j = i
            while j < n and text[j] in " \t":
                j += 1
            if j < n and text[j] == "\n":
                j += 1
                while j < n and text[j] in " \t":
                    j += 1
            if j < n and text[j] == "{":
                body, i = _group(text, j)
                groups.append(body)
                continue
        return options, groups, i


def _env_end(text: str, start: int, name: str) -> tuple[int, int]:
    """(début de ``\\end{name}`` correspondant, index après) ; fin du texte s'il manque."""
    depth = 1
    for m in _ENV.finditer(text, start):
        if m.group(2) != name:
            continue
        depth += 1 if m.group(1) == "begin" else -1
        if depth == 0:
            return m.start(), m.end()
    return len(text), len(text)


def _balance(text: str) -> str:
    """Environnements ouverts dans un autre fragment : ``\\begin`` ajouté devant, ``\\end`` ajouté derrière."""
    stack: list[str] = []
    missing_begins: list[str] = []
    for m in _ENV.finditer(text):
        name = m.group(2)
        if m.group(1) == "begin":
            stack.append(name)
        elif stack and stack[-1] == name:
            stack.pop()
        elif name in stack:
            while stack and stack.pop() != name:
                pass
        else:
            missing_begins.append(name)
    prefix = "".join(f"\\begin{{{n}}}" for n in reversed(missing_begins))
    suffix = "".join(f"\\end{{{n}}}" for n in reversed(stack))
    return prefix + text + suffix


class _Renderer:
    def __init__(self, asset: Asset | None) -> None:
        self.asset = asset
        self.held: list[str] = []

    # -------------------------------------------------------------- préparation
    def hold(self, fragment: str) -> str:
        self.held.append(fragment)
        return f"\ue000{len(self.held) - 1}\ue001"

    def prepare(self, text: str) -> str:
        """Code, maths en display et dessins mis de côté (jamais interprétés), commentaires retirés."""
        out: list[str] = []
        pos = 0
        pattern = re.compile(r"\\begin\{([^{}]+)\}|\\\[")
        while True:
            m = pattern.search(text, pos)
            if m is None:
                out.append(_COMMENT.sub("", text[pos:]))
                break
            name = m.group(1)
            if m.group(0) == "\\[":
                end = text.find("\\]", m.end())
                stop, after = (len(text), len(text)) if end < 0 else (end, end + 2)
                out.append(_COMMENT.sub("", text[pos : m.start()]))
                out.append(self.hold(f'<div class="tex-math">{_esc(text[m.end() : stop].strip())}</div>'))
                pos = after
                continue
            if name not in VERBATIM | MATH | SKIPPED:
                out.append(_COMMENT.sub("", text[pos : m.end()]))
                pos = m.end()
                continue
            stop, after = _env_end(text, m.end(), name)
            body = text[m.end() : stop]
            out.append(_COMMENT.sub("", text[pos : m.start()]))
            if name in VERBATIM:
                body = re.sub(r"^\[[^\]\n]*\]", "", body)  # options de lstlisting / minted
                body = re.sub(r"^\{[^}\n]*\}", "", body) if name == "minted" else body
                out.append(self.hold(f"<pre>{_esc(body.strip(chr(10)))}</pre>"))
            elif name in MATH:
                out.append(self.hold(f'<div class="tex-math">{_esc(body.strip())}</div>'))
            else:
                out.append(self.hold(f'<div class="tex-figure-placeholder">[{_esc(name)}]</div>'))
            pos = after
        return "".join(out)

    # -------------------------------------------------------------- blocs
    def blocks(self, text: str) -> str:
        out: list[str] = []
        buf: list[str] = []

        def flush() -> None:
            para = self.inline("".join(buf)).strip()
            buf.clear()
            para = re.sub(_SPACES, " ", para) if "<pre" not in para else para
            if para:
                out.append(f"<p>{para}</p>")

        i, n = 0, len(text)
        while i < n:
            c = text[i]
            if c == "\ue000":
                end = text.find("\ue001", i)
                flush()
                out.append(self.held[int(text[i + 1 : end])])
                i = end + 1
                continue
            if c == "\n":
                m = _BLANK.match(text, i)
                if m:
                    flush()
                    i = m.end()
                    continue
            if c == "{":
                end = group_end(text, i)
                inner = _inner(text, i, end)
                if re.search(r"\\begin\{|\ue000", inner):  # groupe qui enveloppe un tableau (pandoc)
                    flush()
                    out.append(self.blocks(inner))
                else:
                    buf.append(text[i:end])
                i = end
                continue
            if c == "\\":
                m = _CMD.match(text, i)
                if m:
                    name = m.group(1)
                    if name == "begin":
                        env_m = _ENV.match(text, i)
                        if env_m:
                            env = env_m.group(2)
                            stop, after = _env_end(text, env_m.end(), env)
                            flush()
                            out.append(self.environment(env, text[env_m.end() : stop]))
                            i = after
                            continue
                    if name == "end":
                        env_m = _ENV.match(text, i)
                        i = env_m.end() if env_m else m.end()
                        continue
                    if name in HEADINGS:
                        _opts, groups, after = _args(text, m.end(), 1)
                        flush()
                        level = HEADINGS[name]
                        title = re.sub(_SPACES, " ", self.inline(groups[0] if groups else "")).strip()
                        out.append(f'<h{level} class="tex-{name}">{title}</h{level}>')
                        i = after
                        continue
                    if name == "par":
                        flush()
                        i = m.end()
                        continue
                buf.append(text[i : (m.end() if m else i + 2)])
                i = m.end() if m else i + 2
                continue
            j = i + 1
            while j < n and text[j] not in "\\{\n\ue000":
                j += 1
            buf.append(text[i:j])
            i = j
        flush()
        return "".join(out)

    def _unwrap(self, html_text: str) -> str:
        m = re.fullmatch(r"<p>(.*)</p>", html_text, re.DOTALL)
        return m.group(1) if m and "<p>" not in m.group(1) else html_text

    def environment(self, name: str, body: str) -> str:
        if name in LISTS:
            return self.list_env(name, body)
        if name in ("quote", "quotation", "verse"):
            return f"<blockquote>{self.blocks(body)}</blockquote>"
        if name in TABLES:
            return self.table(name, body)
        if name in FLOATS:
            return self.float_env(body)
        if name == "encadre":
            options, _g, after = _args(body, 0, 0)
            title = ""
            if options:
                t = re.search(r"title=\{", options[0])
                if t:
                    end = group_end(options[0], t.end() - 1)
                    title = _inner(options[0], t.end() - 1, end)
            head = f'<div class="tex-box-title">{self.inline(title).strip()}</div>' if title else ""
            return f'<div class="tex-box">{head}{self.blocks(body[after:])}</div>'
        if name == "minipage":
            _o, _g, after = _args(body, 0, 1)
            return self.blocks(body[after:])
        return self.blocks(body)

    def _top_level(self, body: str, token: re.Pattern[str]) -> list[tuple[int, int]]:
        """Positions de ``token`` hors des groupes et des environnements imbriqués."""
        found: list[tuple[int, int]] = []
        depth = env = 0
        i, n = 0, len(body)
        while i < n:
            c = body[i]
            if c == "\\":
                em = _ENV.match(body, i)
                if em:
                    env += 1 if em.group(1) == "begin" else -1
                    i = em.end()
                    continue
                tm = token.match(body, i)
                if tm and depth == 0 and env == 0:
                    found.append((tm.start(), tm.end()))
                    i = tm.end()
                    continue
                i += 2
                continue
            if c == "{":
                depth += 1
            elif c == "}":
                depth = max(0, depth - 1)
            elif depth == 0 and env == 0:
                tm = token.match(body, i)
                if tm:
                    found.append((tm.start(), tm.end()))
                    i = tm.end()
                    continue
            i += 1
        return found

    def list_env(self, name: str, body: str) -> str:
        tag = LISTS[name]
        marks = self._top_level(body, re.compile(r"\\item(?![A-Za-z])"))
        items: list[str] = []
        for k, (_s, e) in enumerate(marks):
            stop = marks[k + 1][0] if k + 1 < len(marks) else len(body)
            chunk = body[e:stop]
            label = ""
            j = _skip_ws(chunk, 0)
            if j < len(chunk) and chunk[j] == "[":
                end = group_end(chunk, j, "[", "]")
                label = chunk[j + 1 : end - 1]
                chunk = chunk[end:]
            content = self._unwrap(self.blocks(chunk))
            if tag == "dl":
                items.append(f"<dt>{self.inline(label).strip()}</dt><dd>{content}</dd>")
            else:
                items.append(f"<li>{content}</li>")
        return f"<{tag}>{''.join(items)}</{tag}>"

    def images(self, body: str) -> list[str]:
        out: list[str] = []
        for m in re.finditer(r"\\includegraphics", body):
            _o, groups, _after = _args(body, m.end(), 1)
            if groups:
                out.append(self.image(groups[0].strip()))
        return out

    def image(self, path: str) -> str:
        url = self.asset(path) if self.asset else None
        if url:
            return f'<img src="{_attr(url)}" alt="" loading="lazy">'
        return f'<span class="tex-image">[image : {_esc(path.rsplit("/", 1)[-1])}]</span>'

    def _caption(self, body: str) -> tuple[str, str]:
        m = re.search(r"\\caption\*?", body)
        if not m:
            return "", body
        _o, groups, after = _args(body, m.end(), 1)
        return (groups[0] if groups else ""), body[: m.start()] + body[after:]

    def float_env(self, body: str) -> str:
        body = re.sub(r"^\s*\[[^\]]*\]", "", body)
        caption, rest = self._caption(body)
        cap = f"<figcaption>{re.sub(_SPACES, ' ', self.inline(caption)).strip()}</figcaption>" if caption else ""
        if re.search(r"\\begin\{(longtable|tabular)", rest):
            return f"<figure>{self.blocks(rest)}{cap}</figure>"
        imgs = self.images(rest)
        if not imgs:
            return f"<figure>{self.blocks(rest)}{cap}</figure>"
        return f"<figure>{''.join(imgs)}{cap}</figure>"

    def table(self, name: str, body: str) -> str:
        _o, _g, after = _args(body, 0, 1 if name in ("longtable", "tabular", "supertabular") else 2)
        caption, t = self._caption(body[after:])
        if "\\endlastfoot" in t:
            before, rows_text = t.split("\\endlastfoot", 1)
        elif "\\endhead" in t:
            before, rows_text = "", t
        else:
            before, rows_text = "", t
        if "\\endfirsthead" in rows_text and not before:
            head, _sep, rest = rows_text.partition("\\endfirsthead")
            _skip, _sep, rows_text = rest.partition("\\endhead")
            before = head
        for marker in ("\\endfirsthead", "\\endhead"):
            if marker in before:
                before = before.split(marker, 1)[0]
        rows_html: list[str] = []
        for part in (before, rows_text):
            for row in self._split(part, re.compile(r"\\\\(?:\[[^\]]*\])?|\\tabularnewline(?![A-Za-z])")):
                cells = self._split(row, re.compile(r"&"))
                rendered = [self.cell(c) for c in cells]
                if any(r[0] for r in rendered):
                    rows_html.append("<tr>" + "".join(r[1] for r in rendered) + "</tr>")
        cap = f"<caption>{self.inline(caption).strip()}</caption>" if caption else ""
        return f"<table>{cap}{''.join(rows_html)}</table>"

    def _split(self, text: str, sep: re.Pattern[str]) -> list[str]:
        cuts = self._top_level(text, sep)
        pieces: list[str] = []
        pos = 0
        for s, e in cuts:
            pieces.append(text[pos:s])
            pos = e
        pieces.append(text[pos:])
        return pieces

    def cell(self, text: str) -> tuple[str, str]:
        span = ""
        m = re.match(r"\s*\\multicolumn", text)
        if m:
            _o, groups, _after = _args(text, m.end(), 3)
            if len(groups) == 3:
                span = f' colspan="{_attr(groups[0].strip())}"' if groups[0].strip().isdigit() else ""
                text = groups[2]
        content = re.sub(_SPACES, " ", self._unwrap(self.blocks(text))).strip()
        return content, f"<td{span}>{content}</td>"

    # -------------------------------------------------------------- en ligne
    def inline(self, text: str, code: bool = False) -> str:
        out: list[str] = []
        i, n = 0, len(text)
        while i < n:
            c = text[i]
            if c == "\\":
                i = self._command(text, i, out, code)
                continue
            if c == "{":
                end = group_end(text, i)
                out.append(self.inline(_inner(text, i, end), code))
                i = end
                continue
            if c == "}":
                i += 1
                continue
            if c == "$":
                double = text.startswith("$$", i)
                start = i + (2 if double else 1)
                end = text.find("$$" if double else "$", start)
                stop = n if end < 0 else end
                out.append(f'<span class="tex-math">{_esc(text[start:stop].strip())}</span>')
                i = n if end < 0 else end + (2 if double else 1)
                continue
            if c == "~":
                out.append("\xa0")
                i += 1
                continue
            if c == "\ue000":
                end = text.find("\ue001", i)
                out.append(self.held[int(text[i + 1 : end])])
                i = end + 1
                continue
            if c == "&":
                out.append(" ")
                i += 1
                continue
            j = i + 1
            while j < n and text[j] not in "\\{}$~\ue000&":
                j += 1
            chunk = text[i:j]
            if not code:
                chunk = chunk.replace("---", "—").replace("--", "–").replace("``", "“").replace("''", "”")
            out.append(_esc(chunk))
            i = j
        return "".join(out)

    def _command(self, text: str, i: int, out: list[str], code: bool) -> int:
        m = _CMD.match(text, i)
        if m is None:
            nxt = text[i + 1 : i + 2]
            if nxt in "%&$#_{} ,;:!":
                out.append(_esc({",": "\u202f", ";": " ", ":": " ", "!": ""}.get(nxt, nxt)))
                return i + 2
            if nxt == "\\":
                _o, _g, after = _args(text, i + 2, 0)
                out.append("<br>")
                return after
            if nxt in "([":
                close = "\\)" if nxt == "(" else "\\]"
                end = text.find(close, i + 2)
                stop = len(text) if end < 0 else end
                tag = "span" if nxt == "(" else "div"
                out.append(f'<{tag} class="tex-math">{_esc(text[i + 2 : stop].strip())}</{tag}>')
                return len(text) if end < 0 else end + 2
            return i + 2 if nxt in "-@/" else i + 1
        name, after = m.group(1), m.end()
        if name in FORMAT:
            _o, groups, end = _args(text, after, 1)
            tag = FORMAT[name]
            inner = self.inline(groups[0] if groups else "", code or tag == "code")
            out.append(f"<{tag}>{inner}</{tag}>")
            return end
        if name == "textsc":
            _o, groups, end = _args(text, after, 1)
            out.append(f'<span class="tex-sc">{self.inline(groups[0] if groups else "", code)}</span>')
            return end
        if name == "enquote":
            _o, groups, end = _args(text, after, 1)
            out.append(f"“{self.inline(groups[0] if groups else '', code)}”")
            return end
        if name == "footnote":
            _o, groups, end = _args(text, after, 1)
            note = re.sub(_SPACES, " ", self._unwrap(self.blocks(groups[0] if groups else ""))).strip()
            out.append(f'<span class="tex-note">{note}</span>')
            return end
        if name == "href":
            _o, groups, end = _args(text, after, 2)
            url, label = (groups + ["", ""])[:2]
            shown = self.inline(label, code)
            url = url.replace("\\#", "#").replace("\\%", "%").replace("\\_", "_").replace("\\&", "&").strip()
            out.append(
                f'<a href="{_attr(url)}" target="_blank" rel="noreferrer">{shown}</a>'
                if _SAFE_URL.match(url)
                else shown
            )
            return end
        if name == "url":
            _o, groups, end = _args(text, after, 1)
            url = (groups[0] if groups else "").strip()
            out.append(
                f'<a href="{_attr(url)}" target="_blank" rel="noreferrer">{_esc(url)}</a>'
                if _SAFE_URL.match(url)
                else _esc(url)
            )
            return end
        if name == "hyperref":
            _o, groups, end = _args(text, after, 1)
            out.append(self.inline(groups[0] if groups else "", code))
            return end
        if name in REFS:
            _o, _g, end = _args(text, after, 1)
            out.append('<span class="tex-ref">↗</span>')
            return end
        if name == "includegraphics":
            _o, groups, end = _args(text, after, 1)
            if groups:
                out.append(self.image(groups[0].strip()))
            return end
        if name in ("include", "input"):
            _o, groups, end = _args(text, after, 1)
            out.append(f'<span class="tex-include">[{_esc((groups or [""])[0])}]</span>')
            return end
        if name == "caption":
            _o, groups, end = _args(text, after, 1)
            out.append(f'<span class="tex-caption">{self.inline(groups[0] if groups else "", code)}</span>')
            return end
        if name == "def":
            j = _CMD.match(text, after)
            k = j.end() if j else after
            while k < len(text) and text[k] != "{":
                k += 1
            return group_end(text, k) if k < len(text) else k
        if name == "item":
            _o, _g, end = _args(text, after, 0)
            out.append("• ")
            return end
        if name in HEADINGS:
            _o, groups, end = _args(text, after, 1)
            out.append(f"<strong>{self.inline(groups[0] if groups else '', code)}</strong>")
            return end
        if name in ("begin", "end"):
            em = _ENV.match(text, i)
            if em and em.group(2) == "minipage" and em.group(1) == "begin":
                _o, _g, end = _args(text, em.end(), 1)
                return end
            return em.end() if em else after
        if name in SYMBOLS:
            out.append(_esc(SYMBOLS[name]))
            _o, _g, end = _args(text, after, 0)
            return end if text[after : after + 2] == "{}" else after
        if name in NOISE:
            _o, _g, end = _args(text, after, NOISE[name])
            return end
        # commande inconnue : son texte (arguments entre accolades), sans les options
        _o, groups, end = _args(text, after, 3 if name in PLAIN else 1)
        out.append(" ".join(self.inline(g, code) for g in groups))
        return end


def render(latex: str, asset: Asset | None = None) -> str:
    """HTML lisible d'un fragment LaTeX (une unité de traduction, ou un passage hors traduction)."""
    if not latex.strip():
        return ""
    r = _Renderer(asset)
    text = _balance(r.prepare(latex))
    if re.search(r"\\item(?![A-Za-z])", text) and not re.search(r"\\begin\{(itemize|enumerate|description)\}", text):
        text = "\\begin{itemize}" + text + "\\end{itemize}"
    return r.blocks(text)


def plain(html_text: str) -> str:
    """Texte d'un rendu (titres de chapitre)."""
    return " ".join(html.unescape(re.sub(r"<[^>]+>", " ", html_text)).split())
