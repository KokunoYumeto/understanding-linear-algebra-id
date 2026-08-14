"""Install the edition's id-ID localization into PreTeXt 2.39.0 resources.

PreTeXt auxiliary transforms (including PreFigure extraction) run directly
from the installed core and do not consume the edition's custom HTML/LaTeX
wrapper.  This idempotent bootstrap makes those transforms recognize id-ID.
"""

from __future__ import annotations

import hashlib
from pathlib import Path
import shutil

import pretext
from pretext import resources


EXPECTED_PRETEXT_VERSION = "2.39.0"
EXPECTED_LOCALE_SHA256 = (
    "9e3592141d606b5efd0c2b72d734536018ddfe392b3a54fd71104b01b1035ff1"
)
REGISTRY_ROW = "    <locale>id-ID</locale><filename>id-ID.xml</filename>"


def sha256(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as stream:
        for chunk in iter(lambda: stream.read(1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()


def main() -> None:
    if pretext.VERSION != EXPECTED_PRETEXT_VERSION:
        raise SystemExit(
            f"Expected PreTeXt {EXPECTED_PRETEXT_VERSION}, found {pretext.VERSION}"
        )

    repo_root = Path(__file__).resolve().parents[1]
    source = repo_root / "xsl" / "localizations" / "id-ID.xml"
    if sha256(source) != EXPECTED_LOCALE_SHA256:
        raise SystemExit("The project id-ID localization does not match its admitted hash")

    locale_dir = resources.resource_base_path() / "core" / "xsl" / "localizations"
    registry = locale_dir / "localizations.xml"
    target = locale_dir / "id-ID.xml"

    shutil.copyfile(source, target)
    registry_text = registry.read_text(encoding="utf-8")
    locale_count = registry_text.count("<locale>id-ID</locale>")
    filename_count = registry_text.count("<filename>id-ID.xml</filename>")
    if locale_count == 0 and filename_count == 0:
        registry_text = registry_text.replace(
            "</localizations>", f"{REGISTRY_ROW}\n</localizations>", 1
        )
        registry.write_text(registry_text, encoding="utf-8", newline="\n")
    elif locale_count != 1 or filename_count != 1:
        raise SystemExit("PreTeXt localization registry has an inconsistent id-ID row")

    if sha256(target) != EXPECTED_LOCALE_SHA256:
        raise SystemExit("Installed id-ID localization hash verification failed")
    print(f"PreTeXt {pretext.VERSION} id-ID localization installed and verified")


if __name__ == "__main__":
    main()
