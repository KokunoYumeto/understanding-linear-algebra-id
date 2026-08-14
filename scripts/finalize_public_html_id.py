#!/usr/bin/env python3
"""Finalize the generated Indonesian HTML tree for public release.

The PreTeXt/Runestone build copies development source maps into the reader.
Those maps are not needed at runtime and can contain machine-local source
paths.  This script removes the exact known map profile, strips only the
matching terminal ``sourceMappingURL`` comments, rejects AppleDouble files,
and scans every remaining byte for local-profile or credential-like content.
It also closes three exact orphan figure-knowl anchors, removes their three
unavailable in-context fragments, and rewrites five generated duplicate DOM
IDs across three files.  Every final HTML document is then required to have
unique IDs.

One browser-shipped Runestone/Jobe client identifier is admitted by an exact
path, whole-file hash, match hash, value length, and value hash.  The literal
identifier is never stored in this script or in the public allowlist receipt.

Mutating mode works in a validated sibling copy and switches the complete
directory only after every gate passes.  ``--check-only`` never writes.
"""

from __future__ import annotations

import argparse
import hashlib
import json
import os
import re
import secrets
import shutil
import stat
import sys
from pathlib import Path


REPO_ROOT = Path(__file__).resolve().parents[1]
HTML_ROOT = REPO_ROOT / "output" / "html-id"
ALLOWLIST_PATH = (
    REPO_ROOT / "publication" / "PUBLIC_HTML_CLIENT_ALLOWLIST.json"
)

EXPECTED_RAW_MAPS = 104
EXPECTED_RAW_REAL_MAPS = 53
EXPECTED_RAW_APPLEDOUBLE = 221
EXPECTED_TERMINAL_MAP_REFERENCES = 53
EXPECTED_FINAL_FILES = 2943
EXPECTED_HTML_DOCUMENTS = 373
EXPECTED_TOP_LEVEL_HTML = 79
EXPECTED_XREF_KNOWLS = 219
EXPECTED_INDEX_KNOWLS = 75

KNOWL_FRAGMENT_REPAIRS = {
    "knowl/xref/fig-best-fit-line-ans.html": (
        "fig-best-fit-line-ans",
        "sec-least-squares.html",
    ),
    "knowl/xref/fig-best-fit-line.html": (
        "fig-best-fit-line",
        "sec-least-squares.html",
    ),
    "knowl/xref/fig-ex-graphite-sol.html": (
        "fig-ex-graphite-sol",
        "sec-bases.html",
    ),
}

ALLOWLIST_RELATIVE_PATH = "_static/717.4170ab50625a6753.js"
ALLOWLIST_RAW_FILE_SHA256 = (
    "cac2d40d91a7a5015e65935397e754f19bcfbdd6d4cb6fe40d5e53e8df3e0953"
)
ALLOWLIST_FINAL_FILE_SHA256 = (
    "24d7bb2739c098c6ad16b18f8fa6adc89d99ab4f62da9d297f1e5ea959cae2ec"
)
ALLOWLIST_MATCH_SHA256 = (
    "a3752186522e8b76104bfa7cebeab9fb204a1b6f66d36cd247386cf186779aee"
)
ALLOWLIST_VALUE_SHA256 = (
    "5fd73f00d919cd57f962d0d09726420b10b1639a1ecf308b69b72ea4dfe7a8f6"
)
ALLOWLIST_VALUE_LENGTH = 32

SECRET_ASSIGNMENT_RE = re.compile(
    rb"(?i)[`\"']?(?:api[_ -]?key|access[_ -]?token|client[_ -]?secret|"
    rb"secret|token|password)[`\"']?\s*[:=]\s*"
    rb"(?:[`\"'](?P<quoted_value>[A-Za-z0-9._-]{20,})"
    rb"|(?P<bare_value>[A-Za-z0-9_-]{20,})(?![A-Za-z0-9._-]))"
)
SECRET_PATTERNS = (
    re.compile(rb"ghp_[A-Za-z0-9]{20,}"),
    re.compile(rb"github_pat_[A-Za-z0-9_]{20,}"),
    re.compile(rb"(?i)authorization\s*:\s*(?:bearer|token)\s+\S+"),
    re.compile(rb"-----BEGIN (?:RSA |EC |DSA |OPENSSH )?PRIVATE KEY-----"),
    re.compile(rb"\bAKIA[0-9A-Z]{16}\b"),
    re.compile(rb"\bxox[baprs]-[A-Za-z0-9-]{20,}\b"),
    re.compile(rb"\bsk-(?:proj-)?[A-Za-z0-9_-]{20,}\b"),
    re.compile(
        rb"\beyJ[A-Za-z0-9_-]{10,}\.[A-Za-z0-9_-]{10,}\."
        rb"[A-Za-z0-9_-]{10,}\b"
    ),
)
LOCAL_PATH_PATTERNS = (
    re.compile(
        rb"(?i)\b[A-Z]:[\\/]+(?:Users|Documents and Settings)[\\/]+"
    ),
    re.compile(rb"(?i)(?:^|[^A-Za-z0-9])/(?:home|Users)/[A-Za-z0-9._-]+/"),
    re.compile(
        rb"(?i)file:[\\/]{2,8}[A-Z]:[\\/]+Users[\\/]+"
    ),
    re.compile(rb"(?i)(?:^|[^A-Za-z0-9])/" + b"root" + rb"/"),
)
ID_ATTRIBUTE_RE = re.compile(rb'\bid="([^"]+)"')

TRANSACTION_PREFIXES = (
    ".html-id-public-stage-",
    ".html-id-public-backup-",
    ".html-id-public-failed-",
)
LOCK_NAME = ".html-id-public-finalize.lock"


class FinalizationError(RuntimeError):
    """Raised when the public HTML closure is not admissible."""


def sha256_bytes(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def sha256_file(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as handle:
        for block in iter(lambda: handle.read(1024 * 1024), b""):
            digest.update(block)
    return digest.hexdigest()


def is_reparse(stat_result: os.stat_result) -> bool:
    attributes = getattr(stat_result, "st_file_attributes", 0)
    reparse_flag = getattr(stat, "FILE_ATTRIBUTE_REPARSE_POINT", 0x400)
    return bool(attributes & reparse_flag)


def reject_link_or_reparse(path: Path) -> os.stat_result:
    try:
        result = os.lstat(path)
    except FileNotFoundError as exc:
        raise FinalizationError(f"Missing path: {path}") from exc
    if stat.S_ISLNK(result.st_mode) or is_reparse(result):
        raise FinalizationError(f"Linked/reparse path rejected: {path}")
    return result


def validate_owned_paths() -> None:
    repo = REPO_ROOT.resolve(strict=True)
    for path in (HTML_ROOT.parent, ALLOWLIST_PATH.parent):
        result = reject_link_or_reparse(path)
        if not stat.S_ISDIR(result.st_mode):
            raise FinalizationError(f"Expected owned directory: {path}")
        resolved = path.resolve(strict=True)
        try:
            resolved.relative_to(repo)
        except ValueError as exc:
            raise FinalizationError(
                f"Owned path escapes repository: {path} -> {resolved}"
            ) from exc
    allowlist_stat = reject_link_or_reparse(ALLOWLIST_PATH)
    if not stat.S_ISREG(allowlist_stat.st_mode):
        raise FinalizationError(f"Expected regular allowlist file: {ALLOWLIST_PATH}")


def regular_tree(root: Path) -> list[Path]:
    root_stat = reject_link_or_reparse(root)
    if not stat.S_ISDIR(root_stat.st_mode):
        raise FinalizationError(f"Expected directory: {root}")
    files: list[Path] = []
    stack = [root]
    while stack:
        directory = stack.pop()
        with os.scandir(directory) as entries:
            for entry in entries:
                path = Path(entry.path)
                result = entry.stat(follow_symlinks=False)
                if entry.is_symlink() or is_reparse(result):
                    raise FinalizationError(
                        f"Linked/reparse entry rejected: {path}"
                    )
                if stat.S_ISDIR(result.st_mode):
                    stack.append(path)
                elif stat.S_ISREG(result.st_mode):
                    files.append(path)
                else:
                    raise FinalizationError(f"Non-regular entry rejected: {path}")
    return sorted(files, key=lambda path: path.relative_to(root).as_posix())


def relative(path: Path, root: Path) -> str:
    return path.relative_to(root).as_posix()


def is_appledouble(path: Path, root: Path) -> bool:
    return any(part.startswith("._") for part in path.relative_to(root).parts)


def terminal_map_pattern(map_name: str) -> re.Pattern[bytes]:
    escaped = re.escape(map_name.encode("utf-8"))
    return re.compile(
        rb"(?:\r?\n)?(?:"
        rb"//[#@]\s*sourceMappingURL=" + escaped + rb""
        rb"|/\*[#@]\s*sourceMappingURL=" + escaped + rb"\s*\*/"
        rb")\s*(?:\r?\n)?\Z"
    )


def terminal_reference_count(data: bytes) -> int:
    patterns = (
        rb"(?:\r?\n)?//[#@]\s*sourceMappingURL=[^\r\n]+\s*(?:\r?\n)?\Z",
        rb"(?:\r?\n)?/\*[#@]\s*sourceMappingURL=[^*]+\*/\s*(?:\r?\n)?\Z",
    )
    return sum(bool(re.search(pattern, data)) for pattern in patterns)


def load_allowlist() -> None:
    def unique_object(pairs: list[tuple[str, object]]) -> dict[str, object]:
        result: dict[str, object] = {}
        for key, value in pairs:
            if key in result:
                raise FinalizationError(
                    f"Duplicate public client allowlist key: {key}"
                )
            result[key] = value
        return result

    try:
        raw = ALLOWLIST_PATH.read_bytes()
        data = json.loads(
            raw.decode("utf-8"),
            object_pairs_hook=unique_object,
        )
    except (OSError, json.JSONDecodeError) as exc:
        raise FinalizationError(f"Invalid public client allowlist: {exc}") from exc
    expected = {
        "schema_version": 1,
        "classification": "public-browser-client-identifier",
        "relative_path": ALLOWLIST_RELATIVE_PATH,
        "raw_file_sha256": ALLOWLIST_RAW_FILE_SHA256,
        "final_file_sha256": ALLOWLIST_FINAL_FILE_SHA256,
        "assignment_occurrences": 1,
        "assignment_match_sha256": ALLOWLIST_MATCH_SHA256,
        "value_length": ALLOWLIST_VALUE_LENGTH,
        "value_sha256": ALLOWLIST_VALUE_SHA256,
    }
    expected_keys = set(expected) | {"rationale", "release_rule"}
    if set(data) != expected_keys:
        raise FinalizationError("Public client allowlist key set changed")
    for key, value in expected.items():
        if data.get(key) != value:
            raise FinalizationError(
                f"Public client allowlist mismatch for {key!r}"
            )
    if not isinstance(data["rationale"], str) or not data["rationale"].strip():
        raise FinalizationError("Public client allowlist rationale is missing")
    if not isinstance(data["release_rule"], str) or not data["release_rule"].strip():
        raise FinalizationError("Public client allowlist release rule is missing")
    for run in re.finditer(rb"[A-Za-z0-9._-]{32,}", raw):
        encoded = run.group(0)
        for index in range(len(encoded) - ALLOWLIST_VALUE_LENGTH + 1):
            candidate = encoded[index:index + ALLOWLIST_VALUE_LENGTH]
            if sha256_bytes(candidate) == ALLOWLIST_VALUE_SHA256:
                raise FinalizationError(
                    "Public client allowlist must not store the literal value"
                )
    for value in data.values():
        if not isinstance(value, str):
            continue
        encoded = value.encode("utf-8")
        for index in range(max(0, len(encoded) - ALLOWLIST_VALUE_LENGTH + 1)):
            candidate = encoded[index:index + ALLOWLIST_VALUE_LENGTH]
            if sha256_bytes(candidate) == ALLOWLIST_VALUE_SHA256:
                raise FinalizationError(
                    "Decoded public client allowlist must not store the literal value"
                )


def classify(root: Path) -> dict[str, object]:
    files = regular_tree(root)
    maps = [path for path in files if path.name.lower().endswith(".map")]
    appledouble = [path for path in files if is_appledouble(path, root)]
    real_maps = [path for path in maps if path not in appledouble]
    terminal = 0
    for path in files:
        if path.suffix.lower() in {".js", ".css"} and path not in maps:
            terminal += terminal_reference_count(path.read_bytes())
    return {
        "files": files,
        "maps": maps,
        "appledouble": appledouble,
        "real_maps": real_maps,
        "terminal_references": terminal,
    }


def require_raw_profile(root: Path, profile: dict[str, object]) -> None:
    maps = profile["maps"]
    appledouble = profile["appledouble"]
    real_maps = profile["real_maps"]
    terminal = profile["terminal_references"]
    if len(maps) != EXPECTED_RAW_MAPS:
        raise FinalizationError(
            f"Expected {EXPECTED_RAW_MAPS} raw maps, found {len(maps)}"
        )
    if len(real_maps) != EXPECTED_RAW_REAL_MAPS:
        raise FinalizationError(
            f"Expected {EXPECTED_RAW_REAL_MAPS} real maps, found {len(real_maps)}"
        )
    if len(appledouble) != EXPECTED_RAW_APPLEDOUBLE:
        raise FinalizationError(
            f"Expected {EXPECTED_RAW_APPLEDOUBLE} AppleDouble files, "
            f"found {len(appledouble)}"
        )
    for path in appledouble:
        if path.read_bytes()[:4] != b"\x00\x05\x16\x07":
            raise FinalizationError(
                f"Unexpected non-AppleDouble sidecar: {relative(path, root)}"
            )
    if terminal != EXPECTED_TERMINAL_MAP_REFERENCES:
        raise FinalizationError(
            f"Expected {EXPECTED_TERMINAL_MAP_REFERENCES} terminal map "
            f"references, found {terminal}"
        )
    for map_path in real_maps:
        source = map_path.with_name(map_path.name[:-4])
        if not source.is_file() or source.is_symlink():
            raise FinalizationError(f"Missing source-map owner: {source}")
        payload = source.read_bytes()
        matches = terminal_map_pattern(map_path.name).findall(payload)
        if len(matches) != 1:
            raise FinalizationError(
                f"Expected one terminal reference to {map_path.name} in "
                f"{relative(source, root)}; found {len(matches)}"
            )

    allowlisted = root / Path(ALLOWLIST_RELATIVE_PATH)
    if sha256_file(allowlisted) != ALLOWLIST_RAW_FILE_SHA256:
        raise FinalizationError("Raw allowlisted browser-client file changed")


def transform_staging(root: Path) -> dict[str, int]:
    profile = classify(root)
    require_raw_profile(root, profile)
    changed_sources = 0
    for map_path in profile["real_maps"]:
        source = map_path.with_name(map_path.name[:-4])
        payload = source.read_bytes()
        pattern = terminal_map_pattern(map_path.name)
        updated, count = pattern.subn(b"", payload)
        if count != 1 or updated == payload:
            raise FinalizationError(
                f"Failed exact terminal-reference removal: {relative(source, root)}"
            )
        temporary = source.with_name(source.name + ".public-finalize-tmp")
        if temporary.exists():
            raise FinalizationError(f"Unexpected temporary file: {temporary}")
        temporary.write_bytes(updated)
        os.replace(temporary, source)
        changed_sources += 1

    removals = sorted(
        set(profile["maps"]) | set(profile["appledouble"]),
        key=lambda path: len(path.parts),
        reverse=True,
    )
    for path in removals:
        path.unlink()
    knowl_repairs = apply_knowl_fragment_repairs(root)
    dom_id_repairs = apply_dom_id_repairs(root)
    return {
        "changed_sources": changed_sources,
        "removed_files": len(removals),
        "knowl_fragment_repairs": knowl_repairs,
        "dom_id_repairs": dom_id_repairs,
    }


def apply_knowl_fragment_repairs(root: Path) -> int:
    repaired = 0
    for relpath, (fragment_id, context_page) in KNOWL_FRAGMENT_REPAIRS.items():
        path = root / Path(relpath)
        payload = path.read_bytes()
        old_figure = b'<figure class="figure figure-like">'
        new_figure = (
            b'<figure class="figure figure-like" id="'
            + fragment_id.encode("ascii")
            + b'">'
        )
        old_context = (
            b'href="' + context_page.encode("ascii") + b"#"
            + fragment_id.encode("ascii") + b'"'
        )
        new_context = b'href="' + context_page.encode("ascii") + b'"'
        if payload.count(old_figure) != 1 or payload.count(old_context) != 1:
            raise FinalizationError(
                f"Unexpected generated knowl-fragment profile: {relpath}"
            )
        updated = payload.replace(old_figure, new_figure, 1).replace(
            old_context, new_context, 1
        )
        temporary = path.with_name(path.name + ".public-finalize-tmp")
        temporary.write_bytes(updated)
        os.replace(temporary, path)
        repaired += 1
    return repaired


def validate_knowl_fragment_repairs(root: Path) -> None:
    for relpath, (fragment_id, context_page) in KNOWL_FRAGMENT_REPAIRS.items():
        payload = (root / Path(relpath)).read_bytes()
        figure = (
            b'<figure class="figure figure-like" id="'
            + fragment_id.encode("ascii")
            + b'">'
        )
        context = b'href="' + context_page.encode("ascii") + b'"'
        stale_context = (
            b'href="' + context_page.encode("ascii") + b"#"
            + fragment_id.encode("ascii") + b'"'
        )
        if payload.count(figure) != 1 or payload.count(context) != 1:
            raise FinalizationError(
                f"Missing exact knowl-fragment repair: {relpath}"
            )
        if stale_context in payload:
            raise FinalizationError(
                f"Stale unavailable context fragment remains: {relpath}"
            )


def replace_nth(payload: bytes, old: bytes, new: bytes, occurrence: int) -> bytes:
    positions = [match.start() for match in re.finditer(re.escape(old), payload)]
    if len(positions) < occurrence:
        raise FinalizationError(
            f"Expected occurrence {occurrence} of generated DOM pattern; "
            f"found {len(positions)}"
        )
    position = positions[occurrence - 1]
    return payload[:position] + new + payload[position + len(old):]


def apply_dom_id_repairs(root: Path) -> int:
    repairs = 0

    ula = root / "ula.html"
    payload = ula.read_bytes()
    old = b'<body id="ula" class="pretext book ignore-math">'
    new = b'<body id="ula-body" class="pretext book ignore-math">'
    if payload.count(old) != 1:
        raise FinalizationError("Unexpected ULA body-ID profile")
    ula.write_bytes(payload.replace(old, new, 1))
    repairs += 1

    least_squares = root / "sec-least-squares.html"
    payload = least_squares.read_bytes()
    old = (
        b'<div class="ptx-footnote__contents" '
        b'id="sec-least-squares-5-10-1">'
    )
    new = (
        b'<div class="ptx-footnote__contents" '
        b'id="sec-least-squares-5-10-1-contents">'
    )
    if payload.count(old) != 1:
        raise FinalizationError("Unexpected footnote duplicate-ID profile")
    least_squares.write_bytes(payload.replace(old, new, 1))
    repairs += 1

    symmetric = root / "sec-symmetric-matrices.html"
    payload = symmetric.read_bytes()
    replacements = (
        (
            b'id="fig-variance-projection-2-2-description"',
            b'id="fig-variance-projection-2-image-description"',
        ),
        (
            b'id="fig-variance-projection-2-2-2-1"',
            b'id="fig-variance-projection-2-image-description-1"',
        ),
        (
            b'href="#fig-variance-projection-2-2-2-1"',
            b'href="#fig-variance-projection-2-image-description-1"',
        ),
    )
    for old, new in replacements:
        if payload.count(old) != 2:
            raise FinalizationError("Unexpected image-description duplicate-ID profile")
        payload = replace_nth(payload, old, new, 2)
    symmetric.write_bytes(payload)
    repairs += 3
    return repairs


def validate_unique_html_ids(root: Path, files: list[Path]) -> None:
    for path in files:
        if path.suffix.lower() != ".html":
            continue
        identifiers = ID_ATTRIBUTE_RE.findall(path.read_bytes())
        seen: set[bytes] = set()
        duplicates: set[bytes] = set()
        for identifier in identifiers:
            if identifier in seen:
                duplicates.add(identifier)
            seen.add(identifier)
        if duplicates:
            raise FinalizationError(
                f"Duplicate DOM ID(s) in {relative(path, root)}: "
                + ", ".join(sorted(value.decode("utf-8", "replace") for value in duplicates))
            )


def validate_html_shape(root: Path, files: list[Path]) -> None:
    html_files = [path for path in files if path.suffix.lower() == ".html"]
    top = [path for path in html_files if path.parent == root]
    xrefs = [
        path for path in html_files
        if relative(path, root).startswith("knowl/xref/")
    ]
    indexes = [
        path for path in html_files
        if relative(path, root).startswith("knowl/index/")
    ]
    if len(html_files) != EXPECTED_HTML_DOCUMENTS:
        raise FinalizationError(
            f"Expected {EXPECTED_HTML_DOCUMENTS} HTML documents, "
            f"found {len(html_files)}"
        )
    if len(top) != EXPECTED_TOP_LEVEL_HTML:
        raise FinalizationError(
            f"Expected {EXPECTED_TOP_LEVEL_HTML} top-level HTML documents, "
            f"found {len(top)}"
        )
    if len(xrefs) != EXPECTED_XREF_KNOWLS or len(indexes) != EXPECTED_INDEX_KNOWLS:
        raise FinalizationError(
            "HTML knowl profile changed: "
            f"xref={len(xrefs)} index={len(indexes)}"
        )
    index = root / "index.html"
    if not index.is_file() or index.stat().st_size == 0:
        raise FinalizationError("Missing or empty index.html")
    for path in html_files:
        payload = path.read_bytes()
        if not re.search(
            rb"<html\b[^>]*\s(?:lang|xml:lang)=['\"]id-ID['\"]",
            payload,
        ):
            raise FinalizationError(
                f"Missing id-ID document language: {relative(path, root)}"
            )


def validate_public_bytes(root: Path, files: list[Path]) -> None:
    credential_matches: list[tuple[str, bytes, bytes]] = []
    for path in files:
        payload = path.read_bytes()
        relpath = relative(path, root)
        for pattern in LOCAL_PATH_PATTERNS:
            if pattern.search(payload) or pattern.search(relpath.encode("utf-8")):
                raise FinalizationError(
                    f"Local-profile content rejected in {relpath}"
                )
        for pattern in SECRET_PATTERNS:
            if pattern.search(payload):
                raise FinalizationError(
                    f"Credential-like content rejected in {relative(path, root)}"
                )
        for match in SECRET_ASSIGNMENT_RE.finditer(payload):
            value = match.group("quoted_value") or match.group("bare_value")
            credential_matches.append(
                (relative(path, root), match.group(0), value)
            )

    if len(credential_matches) != 1:
        raise FinalizationError(
            f"Expected one allowlisted client assignment, found "
            f"{len(credential_matches)}"
        )
    path, match, value = credential_matches[0]
    allowlisted = root / Path(ALLOWLIST_RELATIVE_PATH)
    if path != ALLOWLIST_RELATIVE_PATH:
        raise FinalizationError(f"Unexpected credential-like path: {path}")
    if sha256_file(allowlisted) != ALLOWLIST_FINAL_FILE_SHA256:
        raise FinalizationError("Final allowlisted browser-client file changed")
    if sha256_bytes(match) != ALLOWLIST_MATCH_SHA256:
        raise FinalizationError("Allowlisted assignment bytes changed")
    if len(value) != ALLOWLIST_VALUE_LENGTH:
        raise FinalizationError("Allowlisted client value length changed")
    if sha256_bytes(value) != ALLOWLIST_VALUE_SHA256:
        raise FinalizationError("Allowlisted client value changed")
    occurrence_count = 0
    occurrence_paths: list[str] = []
    for candidate in files:
        count = candidate.read_bytes().count(value)
        if count:
            occurrence_count += count
            occurrence_paths.extend([relative(candidate, root)] * count)
    if occurrence_count != 1 or occurrence_paths != [ALLOWLIST_RELATIVE_PATH]:
        raise FinalizationError(
            "Allowlisted browser-client value occurs outside its exact one-file closure"
        )


def manifest_fingerprint(root: Path, files: list[Path]) -> str:
    rows = [
        [relative(path, root), path.stat().st_size, sha256_file(path)]
        for path in files
    ]
    payload = json.dumps(rows, ensure_ascii=False, separators=(",", ":")).encode(
        "utf-8"
    )
    return sha256_bytes(payload)


def validate_final(root: Path) -> dict[str, object]:
    validate_owned_paths()
    load_allowlist()
    profile = classify(root)
    files = profile["files"]
    if profile["maps"]:
        raise FinalizationError("Source maps remain in public HTML")
    if profile["appledouble"]:
        raise FinalizationError("AppleDouble files remain in public HTML")
    if profile["terminal_references"]:
        raise FinalizationError("Terminal sourceMappingURL references remain")
    if len(files) != EXPECTED_FINAL_FILES:
        raise FinalizationError(
            f"Expected {EXPECTED_FINAL_FILES} final files, found {len(files)}"
        )
    validate_knowl_fragment_repairs(root)
    validate_html_shape(root, files)
    validate_unique_html_ids(root, files)
    validate_public_bytes(root, files)
    return {
        "state": "final",
        "files": len(files),
        "bytes": sum(path.stat().st_size for path in files),
        "html_documents": EXPECTED_HTML_DOCUMENTS,
        "top_level_html": EXPECTED_TOP_LEVEL_HTML,
        "xref_knowl": EXPECTED_XREF_KNOWLS,
        "index_knowl": EXPECTED_INDEX_KNOWLS,
        "source_maps": 0,
        "appledouble": 0,
        "terminal_source_map_references": 0,
        "allowlisted_public_client_assignments": 1,
        "fingerprint": manifest_fingerprint(root, files),
    }


def transaction_artifacts(parent: Path) -> list[Path]:
    artifacts: list[Path] = []
    with os.scandir(parent) as entries:
        for entry in entries:
            name = entry.name.casefold()
            if name == LOCK_NAME.casefold() or any(
                name.startswith(prefix.casefold()) for prefix in TRANSACTION_PREFIXES
            ):
                artifacts.append(Path(entry.path))
    return sorted(artifacts, key=lambda path: path.name.casefold())


def require_clean_transaction_state(parent: Path) -> None:
    artifacts = transaction_artifacts(parent)
    if artifacts:
        raise FinalizationError(
            "Unresolved public-HTML transaction artifact(s): "
            + ", ".join(path.name for path in artifacts)
        )


def acquire_lock(parent: Path) -> tuple[int, Path]:
    require_clean_transaction_state(parent)
    lock = parent / LOCK_NAME
    try:
        descriptor = os.open(lock, os.O_CREAT | os.O_EXCL | os.O_WRONLY, 0o600)
    except FileExistsError as exc:
        raise FinalizationError(f"Public-HTML finalizer lock exists: {lock}") from exc
    os.write(descriptor, f"pid={os.getpid()}\n".encode("ascii"))
    os.fsync(descriptor)
    return descriptor, lock


def finalize() -> dict[str, object]:
    validate_owned_paths()
    load_allowlist()
    require_clean_transaction_state(HTML_ROOT.parent)
    initial = classify(HTML_ROOT)
    if not initial["maps"] and not initial["appledouble"]:
        result = validate_final(HTML_ROOT)
        result["changed_sources"] = 0
        result["removed_files"] = 0
        result["knowl_fragment_repairs"] = 0
        result["dom_id_repairs"] = 0
        return result

    parent = HTML_ROOT.parent
    descriptor, lock = acquire_lock(parent)
    token = f"{os.getpid()}-{secrets.token_hex(8)}"
    staging = parent / f"{TRANSACTION_PREFIXES[0]}{token}"
    backup = parent / f"{TRANSACTION_PREFIXES[1]}{token}"
    failed = parent / f"{TRANSACTION_PREFIXES[2]}{token}"
    live_switched = False
    try:
        initial_fingerprint = manifest_fingerprint(HTML_ROOT, initial["files"])
        shutil.copytree(HTML_ROOT, staging, symlinks=False)
        changes = transform_staging(staging)
        staged_result = validate_final(staging)

        # Close cooperative/noncooperative drift before the first rename.
        fresh = classify(HTML_ROOT)
        require_raw_profile(HTML_ROOT, fresh)
        if manifest_fingerprint(HTML_ROOT, fresh["files"]) != initial_fingerprint:
            raise FinalizationError("Live raw HTML changed during finalization")

        os.replace(HTML_ROOT, backup)
        # The moved raw tree must be the exact one that was validated.
        moved = classify(backup)
        require_raw_profile(backup, moved)
        if manifest_fingerprint(backup, moved["files"]) != initial_fingerprint:
            raise FinalizationError("Moved raw HTML differs from the initial witness")

        os.replace(staging, HTML_ROOT)
        live_switched = True
        result = validate_final(HTML_ROOT)
        if result != staged_result:
            raise FinalizationError("Post-switch HTML replay differs from staging")
        # Validation has closed; a backup-cleanup failure must preserve the
        # final live tree and leave a visible fail-closed artifact.
        live_switched = False
        shutil.rmtree(backup)
        result.update(changes)
        return result
    except Exception:
        if live_switched and HTML_ROOT.exists():
            try:
                os.replace(HTML_ROOT, failed)
                os.replace(backup, HTML_ROOT)
                live_switched = False
            except Exception as rollback_error:
                raise FinalizationError(
                    "Public-HTML rollback failed; preserve transaction artifacts: "
                    f"{rollback_error}"
                )
        elif not HTML_ROOT.exists() and backup.exists():
            os.replace(backup, HTML_ROOT)
        raise
    finally:
        if staging.exists():
            shutil.rmtree(staging)
        os.close(descriptor)
        try:
            lock.unlink()
        except FileNotFoundError:
            pass


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument(
        "--check-only",
        action="store_true",
        help="validate the already-final public HTML tree without writing",
    )
    args = parser.parse_args()
    try:
        if args.check_only:
            require_clean_transaction_state(HTML_ROOT.parent)
            result = validate_final(HTML_ROOT)
        else:
            result = finalize()
    except (FinalizationError, OSError) as exc:
        print(f"PUBLIC HTML FINALIZATION FAILED: {exc}", file=sys.stderr)
        return 1
    print(json.dumps(result, ensure_ascii=False, indent=2, sort_keys=True))
    return 0


if __name__ == "__main__":
    sys.exit(main())
