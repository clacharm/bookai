"""Gabarits LaTeX d'un livre importé : style ``livre-import.sty`` et ``livre.tex``."""

from __future__ import annotations

# Langue EPUB (BCP 47) → option babel.
BABEL = {
    "en": "english",
    "en-us": "american",
    "en-gb": "british",
    "fr": "french",
    "de": "ngerman",
    "es": "spanish",
    "it": "italian",
    "pt": "portuguese",
    "pt-br": "brazilian",
    "nl": "dutch",
    "ca": "catalan",
    "sv": "swedish",
    "da": "danish",
    "nb": "norsk",
    "no": "norsk",
    "fi": "finnish",
    "pl": "polish",
    "cs": "czech",
    "ru": "russian",
    "uk": "ukrainian",
    "el": "greek",
    "tr": "turkish",
    "ro": "romanian",
    "hu": "magyar",
}


def babel_language(code: str) -> str | None:
    code = code.strip().lower().replace("_", "-")
    return BABEL.get(code) or BABEL.get(code.split("-")[0])


STYLE = r"""\NeedsTeXFormat{LaTeX2e}
\ProvidesPackage{livre-import}[2026/11/28 bookai : style des livres importés d'un EPUB]
% Style autonome d'un livre importé d'un EPUB par « bookai import-epub ».
% Compilation : LuaLaTeX (latexmk -lualatex), seul moteur qui accepte tout le texte Unicode d'un EPUB.
% Les glyphes absents des polices principales (➊, ✓, flèches…) sont pris dans DejaVu ou FreeSerif.

\RequirePackage{iftex}
\iftutex
  \RequirePackage{fontspec}
  \IfFileExists{luaotfload.sty}{%
    \ifluatex
      \directlua{
        if luaotfload and luaotfload.add_fallback then
          luaotfload.add_fallback("bookaifallback", {
            "DejaVuSans:mode=node;", "FreeSerif:mode=node;", "DejaVuSansMono:mode=node;"
          })
        end
      }
      \setmainfont{Latin Modern Roman}[SmallCapsFont={Latin Modern Roman Caps}, RawFeature={fallback=bookaifallback}]
      \setsansfont{Latin Modern Sans}[RawFeature={fallback=bookaifallback}]
      \setmonofont{DejaVu Sans Mono}[Scale=0.85, RawFeature={fallback=bookaifallback}]
    \fi
  }{}
\else
  \RequirePackage[T1]{fontenc}
  \RequirePackage[utf8]{inputenc}
  \RequirePackage{lmodern}
\fi

\RequirePackage[a4paper, inner=2.6cm, outer=2.2cm, top=2.5cm, bottom=2.5cm]{geometry}
\RequirePackage[table]{xcolor}
\RequirePackage{graphicx}
\RequirePackage{amsmath, amssymb}
\RequirePackage{longtable, booktabs, array, calc, multirow}
\RequirePackage{fvextra}
\RequirePackage[most]{tcolorbox}
\RequirePackage[normalem]{ulem}
\RequirePackage{xurl}
\RequirePackage{footnotehyper}
\makesavenoteenv{longtable}
\RequirePackage[hyperfootnotes=true]{hyperref}
\hypersetup{colorlinks=true, linkcolor=blue!45!black, urlcolor=blue!45!black, citecolor=blue!45!black}
\RequirePackage{bookmark}
\RequirePackage{fancyhdr}
\RequirePackage[fit]{truncate}
\pagestyle{fancy}
\fancyhf{}
\fancyhead[LE,RO]{\thepage}
\fancyhead[RE]{\small\truncate{0.85\headwidth}{\nouppercase{\leftmark}}}
\fancyhead[LO]{\small\truncate{0.85\headwidth}{\nouppercase{\rightmark}}}
\renewcommand{\headrulewidth}{0.4pt}
\setlength{\headheight}{14pt}

\setcounter{tocdepth}{1}
% Pas de sections numérotées hors du corps du livre (avant-propos, introduction, fin)
\makeatletter
\g@addto@macro\frontmatter{\setcounter{secnumdepth}{-1}}
\g@addto@macro\mainmatter{\setcounter{secnumdepth}{2}}
\g@addto@macro\backmatter{\setcounter{secnumdepth}{-1}}
\makeatother
\setlength{\emergencystretch}{3em}
\raggedbottom

% --- Ce que pandoc produit ---
\providecommand{\tightlist}{\setlength{\itemsep}{0pt}\setlength{\parskip}{0pt}}
\providecommand{\st}[1]{\sout{#1}}
\providecommand{\ul}[1]{\uline{#1}}
\newcounter{none}
\makeatletter
\@ifundefined{KV@Gin@alt}{\define@key{Gin}{alt}{}}{}
\newsavebox\pandoc@box
\newcommand*\pandocbounded[1]{%
  \sbox\pandoc@box{#1}%
  \Gscale@div\@tempa{\textheight}{\dimexpr\ht\pandoc@box+\dp\pandoc@box\relax}%
  \Gscale@div\@tempb{\linewidth}{\wd\pandoc@box}%
  \ifdim\@tempb\p@<\@tempa\p@\let\@tempa\@tempb\fi
  \ifdim\@tempa\p@<\p@\scalebox{\@tempa}{\usebox\pandoc@box}%
  \else\usebox{\pandoc@box}%
  \fi}
\def\fps@figure{htbp}
\makeatother

% --- Code (blocs <pre> de l'EPUB) : longues lignes coupées ---
\DefineVerbatimEnvironment{codeblock}{Verbatim}{%
  breaklines, breakanywhere, fontsize=\small, frame=leftline, framerule=0.6pt,
  rulecolor=\color{black!35}, xleftmargin=0.8em, framesep=0.6em}

% --- Encadrés (notes, avertissements, sidebars de l'EPUB) ---
\newtcolorbox{encadre}[1][]{breakable, enhanced, colback=black!4, colframe=black!45, boxrule=0.5pt,
  arc=1mm, left=2mm, right=2mm, top=1mm, bottom=1mm, fonttitle=\bfseries\small, coltitle=black,
  colbacktitle=black!12, #1}

% --- Couverture en pleine page ---
\newcommand{\LivreCouverture}[1]{%
  \begin{titlepage}\centering\vspace*{\fill}%
  \includegraphics[width=\textwidth,height=0.92\textheight,keepaspectratio]{#1}%
  \vspace*{\fill}\end{titlepage}}

\endinput
"""

MAIN = r"""\documentclass[a4paper,11pt,twoside,openany]{book}
% Livre importé d'un EPUB par bookai (@DATE@) : @SOURCE@
\usepackage[@BABEL@]{babel}
\usepackage{livre-import}

\title{@TITLE@}
\author{@AUTHOR@}
\date{@DATELINE@}
\hypersetup{pdftitle={@PDFTITLE@}, pdfauthor={@PDFAUTHOR@}}

\begin{document}

\frontmatter
@COVER@\maketitle
@FRONT_UNTITLED@\tableofcontents
@FRONT@
\mainmatter
@MAIN@@APPENDIX@@BACK@
\end{document}
"""
