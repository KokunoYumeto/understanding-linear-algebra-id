"""Verify PreFigure 0.7.2 and make its SRE resource path cross-platform.

The source book uses the 3-D ``center``, ``set-eye``, ``scale3d``, and
``proj_2d`` vocabulary introduced after the stale PreTeXt 2.39.0 optional-extra
constraint.  PreFigure 0.7.2 supports that vocabulary and retains the two-arg
``prefig.engine.build`` API used by PreTeXt 2.39.0.

PreFigure's bundled MathJax/SRE script strips ``/base.json`` from a resolved
resource path with a slash-only regular expression.  Node returns backslashes
on Windows, causing false locale/speech errors.  This idempotent bootstrap
changes only that expression to accept either path separator.  The replacement
is equivalent on POSIX and is applied to both the package resource and an
already-created runtime copy.
"""

from __future__ import annotations

import hashlib
import importlib.metadata
import inspect
from pathlib import Path

import prefig
from prefig.core import math_utilities, tags


EXPECTED_PREFIG_VERSION = "0.7.2"
EXPECTED_BUILD_SIGNATURE = (
    "(format, filename, publication=None, ignore_publication=False, "
    "suppress_caption=False, environment='pretext')"
)
EXPECTED_RESOURCE_SHA256 = (
    "2c755e2387421f5ddb4efe7a9f3dd228da372464576ba8e83ccdc3df0a4a578d"
)
PATCHED_RESOURCE_SHA256 = (
    "07b9f83aeedab74a207e8083cc16385ed37887a60717d0bec8ca09990ad08cf8"
)
OLD = b"replace(/\\/base\\.json$/, '')"
NEW = b"replace(/[\\\\/]base\\.json$/, '')"


def sha256_bytes(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def patch_sre_path(path: Path) -> None:
    data = path.read_bytes()
    digest = sha256_bytes(data)
    if digest == PATCHED_RESOURCE_SHA256:
        print(f"PreFigure SRE path already patched and verified: {path}")
        return
    if digest != EXPECTED_RESOURCE_SHA256:
        raise SystemExit(
            f"Unexpected PreFigure SRE script hash at {path}: {digest}"
        )
    if data.count(OLD) != 1 or data.count(NEW) != 0:
        raise SystemExit(f"Unexpected PreFigure SRE path expression at {path}")
    patched = data.replace(OLD, NEW)
    if sha256_bytes(patched) != PATCHED_RESOURCE_SHA256:
        raise SystemExit(f"Patched PreFigure SRE hash mismatch at {path}")
    path.write_bytes(patched)
    print(f"PreFigure SRE path patched and verified: {path}")


def main() -> None:
    version = importlib.metadata.version("prefig")
    if version != EXPECTED_PREFIG_VERSION:
        raise SystemExit(
            f"Expected PreFigure {EXPECTED_PREFIG_VERSION}, found {version}"
        )

    signature = str(inspect.signature(prefig.engine.build))
    if signature != EXPECTED_BUILD_SIGNATURE:
        raise SystemExit(f"Unexpected prefig.engine.build signature: {signature}")

    required_tags = {"center", "set-eye", "scale3d"}
    missing_tags = required_tags.difference(tags.tag_dict)
    if missing_tags:
        raise SystemExit(f"Missing required PreFigure tags: {sorted(missing_tags)}")
    if not callable(math_utilities.proj_2d):
        raise SystemExit("PreFigure proj_2d is not callable")

    package_root = Path(prefig.__file__).resolve().parent
    resource = package_root / "resources" / "js" / "mj-sre-page.js"
    patch_sre_path(resource)

    runtime = package_root / "core" / "mj_sre" / "mj-sre-page.js"
    if runtime.exists():
        patch_sre_path(runtime)

    print(
        "PreFigure 0.7.2 API, 3-D vocabulary, and SRE path bootstrap verified"
    )


if __name__ == "__main__":
    main()

