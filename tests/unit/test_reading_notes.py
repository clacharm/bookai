"""Consignes d'une note de lecture : extraction de « À traiter », passage en « Traité »."""

from __future__ import annotations

from bookai import reading

NOTE = """# Notes de lecture — ch11.tex

Source LaTeX : `ch11.tex`

## À traiter
le schéma de la figure 12 est a revoir : les lignes des clefs
sortent du tableau !


Dans le pour aller plus loin, tu donnes bien
- projection : Select
- selection : Where
mais pour le reste, pas de mots clés ?

- [ ] Corriger la page 2
- [ ] Vérifier la légende

## Traité
Ancienne consigne
"""


def test_todo_items_split_paragraphs_and_checklists() -> None:
    items = reading.todo_items(NOTE)
    assert items == [
        "le schéma de la figure 12 est a revoir : les lignes des clefs\nsortent du tableau !",
        "Dans le pour aller plus loin, tu donnes bien\n- projection : Select\n- selection : Where\n"
        "mais pour le reste, pas de mots clés ?",
        "- [ ] Corriger la page 2",
        "- [ ] Vérifier la légende",
    ]
    assert reading.todo_items("# Sans sections\n\nTexte libre") == []


def test_mark_done_moves_items_and_stamps() -> None:
    items = reading.todo_items(NOTE)
    out = reading.mark_done(
        NOTE, [items[0], items[2]], "→ 20/11/2026 : traité par l'IA (Claude), proposition acceptée."
    )
    todo = out.split("## À traiter")[1].split("## Traité")[0]
    done = out.split("## Traité")[1]
    assert "figure 12" not in todo and "Corriger la page 2" not in todo
    assert "pour aller plus loin" in todo and "Vérifier la légende" in todo
    assert "figure 12" in done and "- [x] Corriger la page 2" in done
    assert "traité par l'IA" in done and done.index("figure 12") < done.index("Ancienne consigne")
    # Une consigne modifiée depuis la demande n'est pas déplacée.
    assert reading.mark_done(NOTE, ["texte qui n'existe plus"], "x") == NOTE


def test_mark_done_creates_done_section_if_missing() -> None:
    note = "## À traiter\nUne consigne\n"
    out = reading.mark_done(note, ["Une consigne"], "→ fait")
    assert out.split("## À traiter")[1].split("## Traité")[0].strip() == ""
    assert "Une consigne" in out.split("## Traité")[1]
