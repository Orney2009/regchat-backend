"""
Génère requirements.txt (scripts d'ingestion de la racine) depuis backend/uv.lock,
ou vérifie avec --check que la version commitée est à jour.
"""

import argparse
import os
import subprocess
import sys
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parents[1]
DEFAULT_OUTPUT = REPO_ROOT / "requirements.txt"

HEADER = """\
# Fichier généré depuis backend/uv.lock par `make requirements` : ne pas modifier.
#
# Les versions se changent dans backend/, y compris pour une alerte Dependabot
# ouverte sur ce fichier : borne dans pyproject.toml puis `uv lock` pour une
# dépendance directe, `uv lock --upgrade-package <nom>` pour une indirecte.
# Installation des scripts d'ingestion (Python 3.11 ou plus, comme backend/) :
# pip install -r requirements.txt
"""


def render_requirements() -> str:
    # `uv run` expose son propre binaire dans UV : on reste sur la même version
    # de uv que celle qui fait tourner les tests, donc le même format d'export.
    uv = os.environ.get("UV", "uv")
    # --locked plutôt que --frozen : un pyproject.toml modifié sans `uv lock`
    # doit faire échouer l'export au lieu de produire des versions périmées.
    # --no-annotate : les blocs « # via » changent de forme d'une version de uv
    # à l'autre et feraient échouer --check sans changement de dépendances ;
    # `uv tree --invert --package <nom>` redonne l'origine d'une dépendance.
    exported = subprocess.run(
        [
            uv, "export",
            "--project", str(REPO_ROOT / "backend"),
            "--locked", "--no-hashes", "--no-dev", "--no-emit-project", "--no-header",
            "--no-annotate",
            "--quiet",
        ],
        capture_output=True,
        text=True,
        check=True,
    ).stdout
    return HEADER + exported


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--check",
        action="store_true",
        help="vérifier sans écrire : code 1 si le fichier est périmé, 2 si l'export échoue",
    )
    parser.add_argument("--output", type=Path, default=DEFAULT_OUTPUT)
    args = parser.parse_args(argv)

    try:
        expected = render_requirements()
    except FileNotFoundError:
        sys.stderr.write("uv introuvable : l'installer (https://docs.astral.sh/uv/).\n")
        return 2
    except subprocess.CalledProcessError as error:
        sys.stderr.write(error.stderr)
        return 2

    if not args.check:
        args.output.write_text(expected, encoding="utf-8", newline="\n")
        return 0

    current = args.output.read_text(encoding="utf-8") if args.output.exists() else ""
    if current != expected:
        sys.stderr.write(
            f"{args.output} ne correspond plus à backend/uv.lock : lancer `make requirements`.\n"
        )
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
