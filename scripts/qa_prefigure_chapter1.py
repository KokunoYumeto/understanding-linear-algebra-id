#!/usr/bin/env python3
"""Portable, fail-closed QA for the Indonesian Chapter 1 PreFigure assets.

This program is the repository-local Python counterpart of the original
PowerShell audit.  It intentionally accepts only the exact, postprocessed
Chapter 1 asset surface and the pinned PreTeXt/PreFigure runtime.  It performs
no asset writes: the postprocessor is invoked only with ``--check-only`` and a
byte/size/mtime/mode snapshot must be identical before and after that invocation.

Generation logs are explicit inputs because a successful asset tree alone
does not prove that all 26 declared sources compiled without forbidden
diagnostics.  Optional manifest output is JSON and never may be written below
the audited asset directory.
"""

from __future__ import annotations

import argparse
from collections import Counter
from datetime import datetime, timezone
import hashlib
import importlib
import importlib.metadata
import inspect
import json
import os
from pathlib import Path
import re
import stat
import subprocess
import sys
import tempfile
from typing import Any
import xml.etree.ElementTree as ET


REPO_ROOT = Path(__file__).resolve().parents[1]
DEFAULT_ASSETS = REPO_ROOT / "generated-assets" / "prefigure"
DEFAULT_POSTPROCESSOR = REPO_ROOT / "scripts" / "postprocess_prefigure_id.py"
DEFAULT_REQUIREMENTS = REPO_ROOT / "requirements.txt"

BASES = (
    "pf-1-3-heat",
    "pf-2dy0",
    "pf-3dz0",
    "pf-cooordinates-2d",
    "pf-cooordinates-3d",
    "pf-empty-4-1-1-a",
    "pf-empty-4-1-1-b",
    "pf-empty-4-1-1-c",
    "pf-empty-4-1-1-d",
    "pf-interpolation-0",
    "pf-interpolation-1",
    "pf-intro-coincident",
    "pf-intro-parallel-2",
    "pf-intro-parallel",
    "pf-intro-single",
    "pf-intro-three",
    "pf-intro-two",
    "pf-plane-int-1",
    "pf-plane-int-2",
    "pf-plane-int-3",
    "pf-plane-simple",
    "pf-three-possibilities-1",
    "pf-three-possibilities-2",
    "pf-three-possibilities-3",
    "pf-traffic-a",
    "pf-traffic-b",
)

NONANNOTATED_BASES = {
    "pf-intro-parallel",
    "pf-intro-single",
    "pf-intro-three",
    "pf-intro-two",
}

GENERATED_ANNOTATION_FILES = {
    "pf-intro-coincident-annotations.xml",
    "pf-intro-parallel-2-annotations.xml",
    "pf-three-possibilities-1-annotations.xml",
    "pf-three-possibilities-2-annotations.xml",
    "pf-three-possibilities-3-annotations.xml",
}

GENERATED_ANNOTATION_EXPECTED = {
    "grid-axes": "Kisi koordinat dan sepasang sumbu koordinat",
    "grid": "Kisi koordinat",
    "axes": "Sepasang sumbu koordinat",
}

EXPECTED_SVG_SPEECH = {
    "negatif 2": 40,
    "T kapital": 18,
    "T kapital 1": 3,
    "T kapital 2": 3,
    "T kapital 3": 3,
    "T kapital 4": 3,
    "T kapital 5": 3,
    "T kapital 6": 3,
}

OLD_SVG_SPEECH = {
    "hyphen 2",
    "upper T",
    "upper T 1",
    "upper T 2",
    "upper T 3",
    "upper T 4",
    "upper T 5",
    "upper T 6",
}

OLD_ANNOTATION_SPEECH = {
    "The coordinate grid and axes",
    "The coordinate grid",
    "The coordinate axes",
}

THREE_D_MINIMUM_PATHS = {
    "pf-3dz0.svg": 5,
    "pf-cooordinates-3d.svg": 4,
    "pf-plane-simple.svg": 1,
    "pf-plane-int-1.svg": 4,
    "pf-plane-int-2.svg": 12,
    "pf-plane-int-3.svg": 6,
}

OTHER_VISUAL_PRIMITIVES = {
    "line",
    "polygon",
    "polyline",
    "circle",
    "rect",
    "ellipse",
    "text",
    "use",
}

FORBIDDEN_LOG_PATTERN = re.compile(
    r"Unable to load locale:|"
    r"Something went wrong computing speech|"
    r"Locale .* does not exist|"
    r"Unknown element|"
    r"No handler|"
    r"Traceback|"
    r"Failed to build|"
    r"Error compiling|"
    r"\bERROR\b|"
    r"\bFATAL\b",
    re.IGNORECASE,
)

COMPILED_SOURCE_PATTERN = re.compile(
    r"^compiling PreFigure source file (.+\.xml) to SVG\r?$", re.MULTILINE
)

EXPECTED_RUNTIME_SIGNATURE = (
    "(format, filename, publication=None, ignore_publication=False, "
    "suppress_caption=False, environment='pretext')"
)

PATCHED_SRE_SHA256 = (
    "07b9f83aeedab74a207e8083cc16385ed37887a60717d0bec8ca09990ad08cf8"
)


class QAError(RuntimeError):
    """Raised when any fail-closed QA invariant is not satisfied."""


def require(condition: bool, message: str) -> None:
    if not condition:
        raise QAError(message)


def absolute_without_resolving(path: Path) -> Path:
    """Make a path absolute while retaining a symlink/reparse final component."""
    return Path(os.path.abspath(os.fspath(path)))


def is_reparse_point(path: Path, metadata: os.stat_result | None = None) -> bool:
    if metadata is None:
        metadata = os.lstat(path)
    is_junction = getattr(path, "is_junction", lambda: False)
    reparse_flag = getattr(stat, "FILE_ATTRIBUTE_REPARSE_POINT", 0x0400)
    return (
        path.is_symlink()
        or bool(is_junction())
        or bool(getattr(metadata, "st_file_attributes", 0) & reparse_flag)
    )


def normalized_absolute(path: Path) -> str:
    return os.path.normcase(os.path.normpath(os.path.abspath(path)))


def require_normal_directory(path: Path, label: str) -> None:
    require(os.path.lexists(path), f"Missing {label}: {path}")
    try:
        metadata = os.lstat(path)
    except OSError as exc:
        raise QAError(f"Could not inspect {label} {path}: {exc}") from exc
    require(
        not is_reparse_point(path, metadata),
        f"{label.capitalize()} is a linked/reparse path: {path}",
    )
    require(stat.S_ISDIR(metadata.st_mode), f"{label.capitalize()} is not a directory: {path}")
    try:
        resolved = path.resolve(strict=True)
    except OSError as exc:
        raise QAError(f"Could not resolve {label} {path}: {exc}") from exc
    require(
        normalized_absolute(resolved) == normalized_absolute(path),
        f"{label.capitalize()} has a linked/reparse ancestor: {path} -> {resolved}",
    )


def require_regular_file(path: Path, label: str) -> None:
    require(os.path.lexists(path), f"Missing {label}: {path}")
    try:
        metadata = os.lstat(path)
    except OSError as exc:
        raise QAError(f"Could not inspect {label} {path}: {exc}") from exc
    require(
        not is_reparse_point(path, metadata),
        f"{label.capitalize()} is a linked/reparse path: {path}",
    )
    require(stat.S_ISREG(metadata.st_mode), f"{label.capitalize()} is not a regular file: {path}")


def sha256_bytes(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def sha256_file(path: Path) -> str:
    return sha256_bytes(path.read_bytes())


def expected_names() -> set[str]:
    names: set[str] = set()
    for base in BASES:
        names.add(f"{base}.svg")
        names.add(f"{base}-11.svg")
        if base not in NONANNOTATED_BASES:
            names.add(f"{base}-diagcess.svg")
            names.add(f"{base}-annotations.xml")
    require(len(BASES) == 26, "Internal expected-base list is not 26.")
    require(len(BASES) - len(NONANNOTATED_BASES) == 22, "Internal annotated-base list is not 22.")
    require(len(names) == 96, "Internal expected asset-name set is not 96.")
    return names


def load_exact_assets(
    asset_dir: Path,
) -> tuple[dict[str, bytes], dict[str, os.stat_result]]:
    require_normal_directory(asset_dir, "PreFigure asset directory")
    expected = expected_names()
    entries: list[tuple[str, Path, os.stat_result]] = []
    try:
        with os.scandir(asset_dir) as iterator:
            for entry in iterator:
                path = Path(entry.path)
                metadata = entry.stat(follow_symlinks=False)
                entries.append((entry.name, path, metadata))
    except OSError as exc:
        raise QAError(f"Could not enumerate asset directory {asset_dir}: {exc}") from exc

    invalid = sorted(
        name
        for name, path, metadata in entries
        if is_reparse_point(path, metadata) or not stat.S_ISREG(metadata.st_mode)
    )
    require(
        not invalid,
        "Generated asset directory contains non-regular or linked entries: "
        + ", ".join(invalid),
    )

    actual = {name for name, _path, _metadata in entries}
    missing = sorted(expected - actual)
    unexpected = sorted(actual - expected)
    require(
        len(entries) == 96 and not missing and not unexpected,
        "Unexpected generated file set: "
        f"count={len(entries)} missing={missing} unexpected={unexpected}",
    )

    metadata_by_name = {name: metadata for name, _path, metadata in entries}
    data = {name: (asset_dir / name).read_bytes() for name in sorted(expected)}
    return data, metadata_by_name


def tree_snapshot(asset_dir: Path) -> list[tuple[str, int, int, int, int, str]]:
    data, metadata = load_exact_assets(asset_dir)
    directory_metadata = os.lstat(asset_dir)
    snapshot = [
        (
            ".",
            directory_metadata.st_mode,
            int(getattr(directory_metadata, "st_file_attributes", 0)),
            directory_metadata.st_size,
            directory_metadata.st_mtime_ns,
            "",
        )
    ]
    snapshot.extend(
        (
            name,
            metadata[name].st_mode,
            int(getattr(metadata[name], "st_file_attributes", 0)),
            metadata[name].st_size,
            metadata[name].st_mtime_ns,
            sha256_bytes(data[name]),
        )
        for name in sorted(data)
    )
    return snapshot


def parse_document(data: bytes, name: str) -> ET.Element:
    try:
        return ET.fromstring(data)
    except ET.ParseError as exc:
        raise QAError(f"Malformed generated XML/SVG {name}: {exc}") from exc


def local_name(tag: str) -> str:
    return tag.rsplit("}", 1)[-1]


def direct_child(parent: ET.Element, name: str) -> ET.Element | None:
    for child in list(parent):
        if local_name(child.tag) == name:
            return child
    return None


def annotation_nodes(root: ET.Element, name: str) -> list[ET.Element]:
    require(local_name(root.tag) == "diagram", f"{name} lacks a diagram root.")
    container = direct_child(root, "annotations")
    require(container is not None, f"{name} lacks /diagram/annotations.")
    nodes = [child for child in list(container) if local_name(child.tag) == "annotation"]
    require(bool(nodes), f"{name} lacks a top-level annotation.")
    return nodes


def count_references(annotation: ET.Element) -> int:
    total = 0
    for section_name in ("children", "components", "parents"):
        section = direct_child(annotation, section_name)
        if section is not None:
            total += len(list(section))
    return total


def iso_utc(timestamp: float) -> str:
    return datetime.fromtimestamp(timestamp, tz=timezone.utc).isoformat().replace(
        "+00:00", "Z"
    )


def run_postprocessor_check(
    postprocessor: Path, asset_dir: Path
) -> tuple[dict[str, Any], str]:
    require_regular_file(postprocessor, "Indonesian PreFigure postprocessor")
    before = tree_snapshot(asset_dir)
    completed = subprocess.run(
        [
            sys.executable,
            os.fspath(postprocessor),
            "--assets",
            os.fspath(asset_dir),
            "--check-only",
        ],
        cwd=REPO_ROOT,
        stdout=subprocess.PIPE,
        stderr=subprocess.PIPE,
        text=True,
        encoding="utf-8",
        errors="replace",
        check=False,
    )
    after = tree_snapshot(asset_dir)
    require(
        before == after,
        "PreFigure postprocessor --check-only changed asset bytes or metadata/mode.",
    )
    combined = "\n".join(
        part.rstrip("\r\n")
        for part in (completed.stdout, completed.stderr)
        if part.rstrip("\r\n")
    )
    require(
        completed.returncode == 0,
        "PreFigure postprocess final-state check failed:\n" + combined,
    )
    stdout_lines = [line for line in completed.stdout.splitlines() if line.strip()]
    require(bool(stdout_lines), "PreFigure postprocessor produced no result JSON.")
    try:
        state = json.loads(stdout_lines[-1])
    except json.JSONDecodeError as exc:
        raise QAError(f"PreFigure postprocessor emitted invalid result JSON: {exc}") from exc
    require(isinstance(state, dict), "PreFigure postprocessor result is not an object.")
    require(state.get("status") == "pass", "PreFigure postprocessor did not report pass.")
    require(
        state.get("initial_state") == "final",
        "PreFigure postprocessor did not verify the exact final state.",
    )
    require(
        state.get("changed_files") == 0,
        "PreFigure final-state replay was not zero-write.",
    )
    require(
        state.get("annotation_ids") == 174,
        "PreFigure postprocessor did not verify 174 annotation IDs.",
    )
    require(
        state.get("graph_references") == 407,
        "PreFigure postprocessor did not verify 407 graph references.",
    )
    require(
        state.get("svg_semantic_speech") == 306,
        "PreFigure postprocessor did not verify 306 SVG speech attributes.",
    )
    require("dry_run" not in state, "PreFigure postprocessor unexpectedly reported dry-run mode.")
    return state, combined


def audit_runtime(requirements: Path) -> dict[str, Any]:
    require_regular_file(requirements, "requirements file")
    try:
        requirements_text = requirements.read_text(encoding="utf-8-sig")
    except UnicodeError as exc:
        raise QAError(f"requirements.txt is not valid UTF-8: {exc}") from exc
    require(
        re.search(r"^pretext == 2\.39\.0$", requirements_text, re.MULTILINE) is not None,
        "requirements.txt does not pin base PreTeXt 2.39.0.",
    )
    require(
        re.search(r"^prefig\[text\] == 0\.7\.2$", requirements_text, re.MULTILINE)
        is not None,
        "requirements.txt does not pin prefig[text] 0.7.2.",
    )
    require(
        "pretext[prefigure]" not in requirements_text,
        "The stale PreTeXt prefigure extra is still active.",
    )

    try:
        pretext_version = importlib.metadata.version("pretext")
        prefig_version = importlib.metadata.version("prefig")
        prefig = importlib.import_module("prefig")
        engine = importlib.import_module("prefig.engine")
    except (ImportError, importlib.metadata.PackageNotFoundError) as exc:
        raise QAError(f"Could not inspect the pinned project runtime: {exc}") from exc

    signature = str(inspect.signature(engine.build))
    require(pretext_version == "2.39.0", f"Unexpected PreTeXt version: {pretext_version}")
    require(prefig_version == "0.7.2", f"Unexpected PreFigure version: {prefig_version}")
    require(
        signature == EXPECTED_RUNTIME_SIGNATURE,
        f"Unexpected prefig.engine.build signature: {signature}",
    )

    pip_check = subprocess.run(
        [sys.executable, "-m", "pip", "check"],
        stdout=subprocess.PIPE,
        stderr=subprocess.PIPE,
        text=True,
        encoding="utf-8",
        errors="replace",
        check=False,
    )
    pip_text = pip_check.stdout.strip()
    require(
        pip_check.returncode == 0,
        "pip check failed: " + " ".join((pip_check.stdout + pip_check.stderr).split()),
    )
    require(
        pip_text == "No broken requirements found.",
        "Unexpected pip check result: " + " ".join(pip_check.stdout.split()),
    )

    module_file = getattr(prefig, "__file__", None)
    require(bool(module_file), "Could not locate the installed prefig package.")
    package_root = Path(str(module_file)).resolve().parent
    sre_paths = (
        package_root / "resources" / "js" / "mj-sre-page.js",
        package_root / "core" / "mj_sre" / "mj-sre-page.js",
    )
    sre_hashes: dict[str, str] = {}
    for path in sre_paths:
        require_regular_file(path, "patched SRE script")
        observed = sha256_file(path)
        require(
            observed == PATCHED_SRE_SHA256,
            f"Unexpected SRE script hash at {path}: {observed}",
        )
        sre_hashes[path.relative_to(package_root).as_posix()] = observed

    return {
        "python": sys.version.split()[0],
        "pretext": pretext_version,
        "prefig": prefig_version,
        "prefig_engine_build_signature": signature,
        "pip_check": pip_text,
        "patched_sre_sha256": sre_hashes,
        "requirements_sha256": sha256_file(requirements),
    }


def audit_assets(asset_dir: Path) -> tuple[dict[str, int], list[dict[str, Any]]]:
    data, metadata = load_exact_assets(asset_dir)
    rows: list[dict[str, Any]] = []
    svg_parse_count = 0
    annotation_parse_count = 0
    diagcess_math_count = 0
    diagcess_speech_attribute_count = 0
    diagcess_math_without_speech = 0
    all_semantic_speech_attribute_count = 0
    semantic_speech_counts: Counter[str] = Counter()
    semantic_prefix_counts: Counter[str] = Counter()
    annotation_node_count = 0
    annotation_speech2_count = 0
    annotation_reference_count = 0
    annotation_speech_counts: Counter[str] = Counter()
    annotation_ids: set[str] = set()
    generated_annotation_counts: Counter[str] = Counter()

    for name in sorted(data):
        root = parse_document(data[name], name)
        path_count = 0
        other_primitive_count = 0
        math_count = 0
        speech_attribute_count = 0
        math_without_speech = 0
        all_speech_attribute_count = 0
        is_svg = name.endswith(".svg")

        if is_svg:
            svg_parse_count += 1
            for element in root.iter():
                kind = local_name(element.tag)
                if kind == "path":
                    path_count += 1
                elif kind in OTHER_VISUAL_PRIMITIVES:
                    other_primitive_count += 1
                if "data-semantic-speech" in element.attrib:
                    value = element.attrib["data-semantic-speech"]
                    semantic_speech_counts[value] += 1
                    all_speech_attribute_count += 1
                if "data-semantic-prefix" in element.attrib:
                    semantic_prefix_counts[element.attrib["data-semantic-prefix"]] += 1
            require(
                path_count + other_primitive_count > 0,
                f"{name} contains no visual primitive.",
            )
            all_semantic_speech_attribute_count += all_speech_attribute_count

            if name.endswith("-diagcess.svg"):
                math_nodes = [
                    element
                    for element in root.iter()
                    if element.attrib.get("data-mml-node") == "math"
                ]
                math_count = len(math_nodes)
                diagcess_math_count += math_count
                for math_node in math_nodes:
                    speeches = [
                        element.attrib["data-semantic-speech"]
                        for element in math_node.iter()
                        if "data-semantic-speech" in element.attrib
                    ]
                    speech_attribute_count += len(speeches)
                    if not any(value.strip() for value in speeches):
                        math_without_speech += 1
                        diagcess_math_without_speech += 1
                diagcess_speech_attribute_count += speech_attribute_count
        else:
            annotation_parse_count += 1
            nodes = annotation_nodes(root, name)
            top_speech2 = nodes[0].attrib.get("speech2", "")
            require(top_speech2.strip() != "", f"{name} has blank top-level speech2.")
            for annotation in nodes:
                annotation_node_count += 1
                annotation_id = annotation.attrib.get("id", "")
                require(annotation_id.strip() != "", f"{name} contains an annotation with blank id.")
                require(
                    annotation_id not in annotation_ids,
                    f"Duplicate global annotation id: {annotation_id}",
                )
                annotation_ids.add(annotation_id)
                if "speech2" in annotation.attrib:
                    speech2 = annotation.attrib["speech2"]
                    require(speech2.strip() != "", f"{name}:{annotation_id} has blank speech2.")
                    annotation_speech2_count += 1
                    annotation_speech_counts[speech2] += 1
                annotation_reference_count += count_references(annotation)

            if name in GENERATED_ANNOTATION_FILES:
                base = name.removesuffix("-annotations.xml")
                nodes_by_id: dict[str, list[ET.Element]] = {}
                for annotation in nodes:
                    nodes_by_id.setdefault(annotation.attrib.get("id", ""), []).append(annotation)
                for suffix, expected_speech in GENERATED_ANNOTATION_EXPECTED.items():
                    expected_id = f"{base}-{suffix}"
                    matches = nodes_by_id.get(expected_id, [])
                    require(
                        len(matches) == 1,
                        f"{name} does not contain exactly one {expected_id}.",
                    )
                    require(
                        matches[0].attrib.get("speech2", "") == expected_speech,
                        f"{name}:{expected_id} has unexpected generated speech2.",
                    )
                    generated_annotation_counts[suffix] += 1

        row_metadata = metadata[name]
        rows.append(
            {
                "relative_path": f"repo/generated-assets/prefigure/{name}",
                "bytes": row_metadata.st_size,
                "sha256": sha256_bytes(data[name]),
                "last_write_utc": iso_utc(row_metadata.st_mtime),
                "path_primitives": path_count,
                "other_primitives": other_primitive_count,
                "diagcess_math_blocks": math_count,
                "semantic_speech_attributes": all_speech_attribute_count,
                "diagcess_semantic_speech_attributes": speech_attribute_count,
                "math_blocks_without_speech": math_without_speech,
                "top_speech2_nonblank": True if not is_svg else None,
            }
        )

    require(svg_parse_count == 74, f"Parsed {svg_parse_count} SVG files, expected 74.")
    require(
        annotation_parse_count == 22,
        f"Parsed {annotation_parse_count} annotation files, expected 22.",
    )
    require(
        diagcess_math_count == 74,
        f"Expected 74 diagcess math blocks after 3-D restoration; found {diagcess_math_count}.",
    )
    require(
        diagcess_speech_attribute_count == 86,
        "Expected 86 diagcess semantic-speech attributes; "
        f"found {diagcess_speech_attribute_count}.",
    )
    require(
        diagcess_math_without_speech == 0,
        f"{diagcess_math_without_speech} diagcess math blocks have no nonblank semantic speech.",
    )
    require(
        all_semantic_speech_attribute_count == 306,
        "Expected 306 semantic-speech attributes across all SVGs; "
        f"found {all_semantic_speech_attribute_count}.",
    )

    for value, expected_count in EXPECTED_SVG_SPEECH.items():
        require(
            semantic_speech_counts[value] == expected_count,
            f"Unexpected final semantic-speech count for '{value}'.",
        )
    for value in OLD_SVG_SPEECH:
        require(
            semantic_speech_counts[value] == 0,
            f"Old English semantic speech remains: '{value}'.",
        )
    require(
        semantic_prefix_counts == Counter({"Base": 18, "Subscript": 18}),
        "Unexpected data-semantic-prefix vocabulary/counts: "
        f"{dict(sorted(semantic_prefix_counts.items()))}",
    )

    require(
        annotation_node_count == 174,
        f"Expected 174 final annotation nodes; found {annotation_node_count}.",
    )
    require(
        len(annotation_ids) == 174,
        f"Expected 174 globally unique annotation ids; found {len(annotation_ids)}.",
    )
    require(
        annotation_speech2_count == 118,
        f"Expected 118 nonblank speech2 attributes; found {annotation_speech2_count}.",
    )
    require(
        annotation_reference_count == 407,
        f"Expected 407 graph references; found {annotation_reference_count}.",
    )
    for value in OLD_ANNOTATION_SPEECH:
        require(
            annotation_speech_counts[value] == 0,
            f"Old English annotation speech remains: '{value}'.",
        )
    for suffix in GENERATED_ANNOTATION_EXPECTED:
        require(
            generated_annotation_counts[suffix] == 5,
            f"Expected five localized generated annotation nodes for '{suffix}'.",
        )
    require(
        annotation_speech_counts["Kisi koordinat dan sepasang sumbu koordinat"] == 5,
        "Unexpected global grid-and-axes Indonesian speech count.",
    )
    require(
        annotation_speech_counts["Kisi koordinat"] == 5,
        "Unexpected global grid Indonesian speech count.",
    )
    require(
        annotation_speech_counts["Sepasang sumbu koordinat"] == 9,
        "Unexpected global axes Indonesian speech count; "
        "four source-bound values must remain.",
    )

    rows_by_name = {
        row["relative_path"].rsplit("/", 1)[-1]: row for row in rows
    }
    for name, minimum in THREE_D_MINIMUM_PATHS.items():
        require(name in rows_by_name, f"Missing 3-D baseline asset {name}.")
        observed = int(rows_by_name[name]["path_primitives"])
        require(
            observed >= minimum,
            f"{name} has {observed} paths; expected at least {minimum}.",
        )

    return (
        {
            "assets": len(data),
            "svg": svg_parse_count,
            "annotations_files": annotation_parse_count,
            "bases": len(BASES),
            "bytes": sum(item.st_size for item in metadata.values()),
            "diagcess_math": diagcess_math_count,
            "diagcess_semantic_speech": diagcess_speech_attribute_count,
            "all_semantic_speech": all_semantic_speech_attribute_count,
            "math_without_speech": diagcess_math_without_speech,
            "annotations": annotation_node_count,
            "speech2": annotation_speech2_count,
            "graph_refs": annotation_reference_count,
            "prefixes": sum(semantic_prefix_counts.values()),
            "restored_3d": len(THREE_D_MINIMUM_PATHS),
            "xml_parse_failures": 0,
        },
        rows,
    )


def read_utf8_file(path: Path, label: str) -> str:
    require_regular_file(path, label)
    try:
        return path.read_text(encoding="utf-8-sig")
    except UnicodeError as exc:
        raise QAError(f"{label.capitalize()} is not valid UTF-8: {path}: {exc}") from exc


def audit_logs(console_log: Path, pretext_log: Path) -> dict[str, Any]:
    console_text = read_utf8_file(console_log, "captured generation console")
    pretext_text = read_utf8_file(pretext_log, "PreTeXt generation log")

    console_bad = FORBIDDEN_LOG_PATTERN.search(console_text)
    pretext_bad = FORBIDDEN_LOG_PATTERN.search(pretext_text)
    require(
        console_bad is None,
        "Captured PreFigure console contains a forbidden failure diagnostic"
        + (f": {console_bad.group(0)!r}" if console_bad else "."),
    )
    require(
        pretext_bad is None,
        "PreTeXt generation log contains a forbidden failure diagnostic"
        + (f": {pretext_bad.group(0)!r}" if pretext_bad else "."),
    )

    compiled = COMPILED_SOURCE_PATTERN.findall(console_text)
    require(
        len(compiled) == 26,
        f"Captured console reports {len(compiled)} compiled sources, expected 26.",
    )
    compiled_names = [Path(item).name for item in compiled]
    expected_sources = {f"{base}.xml" for base in BASES}
    require(
        set(compiled_names) == expected_sources and len(set(compiled_names)) == 26,
        "Captured console source set is not exactly the 26 declared PreFigure sources: "
        f"observed={sorted(compiled_names)}",
    )
    require(
        "Finished generating assets successfully." in console_text,
        "Captured console lacks the terminal success marker.",
    )

    return {
        "compiled_sources": 26,
        "compiled_source_names": sorted(compiled_names),
        "console_forbidden_diagnostics": 0,
        "pretext_forbidden_diagnostics": 0,
        "console_sha256": sha256_file(console_log),
        "pretext_log_sha256": sha256_file(pretext_log),
    }


def path_is_within(path: Path, directory: Path) -> bool:
    try:
        return os.path.commonpath(
            [normalized_absolute(path), normalized_absolute(directory)]
        ) == normalized_absolute(directory)
    except ValueError:
        return False


def prepare_manifest_parent(path: Path, asset_dir: Path) -> None:
    """Safely create a manifest parent without traversing an unvetted link.

    The nearest existing ancestor must itself be a normal directory with no
    redirecting ancestor.  Containment is evaluated at that ancestor's actual
    filesystem location before any missing directory is created.
    """
    parent = path.parent
    missing: list[Path] = []
    cursor = parent
    while not os.path.lexists(cursor):
        missing.append(cursor)
        next_cursor = cursor.parent
        require(next_cursor != cursor, f"Could not find an existing manifest ancestor: {path}")
        cursor = next_cursor

    require_normal_directory(cursor, "manifest existing ancestor")
    try:
        relative_parent = parent.relative_to(cursor)
    except ValueError as exc:
        raise QAError(
            f"Manifest parent is not below its nearest existing ancestor: {parent}"
        ) from exc
    prospective_parent = cursor.resolve(strict=True) / relative_parent
    prospective_path = prospective_parent / path.name
    require(
        not path_is_within(prospective_path, asset_dir.resolve(strict=True)),
        "Manifest output may not resolve inside the audited asset directory: "
        f"{prospective_path}",
    )

    for directory in reversed(missing):
        try:
            directory.mkdir()
        except OSError as exc:
            raise QAError(f"Could not create manifest directory {directory}: {exc}") from exc
        require_normal_directory(directory, "new manifest directory")

    require_normal_directory(parent, "manifest parent directory")
    if os.path.lexists(path):
        require_regular_file(path, "existing manifest output")


def write_json_atomic(path: Path, payload: dict[str, Any], asset_dir: Path) -> None:
    path = absolute_without_resolving(path)
    require(
        not path_is_within(path, asset_dir),
        f"Manifest output may not be written inside the audited asset directory: {path}",
    )
    prepare_manifest_parent(path, asset_dir)
    encoded = (
        json.dumps(payload, ensure_ascii=False, indent=2, sort_keys=True) + "\n"
    ).encode("utf-8")
    temporary: Path | None = None
    try:
        with tempfile.NamedTemporaryFile(
            mode="wb", prefix=f".{path.name}.", suffix=".tmp", dir=path.parent, delete=False
        ) as handle:
            temporary = Path(handle.name)
            handle.write(encoded)
            handle.flush()
            os.fsync(handle.fileno())
        os.replace(temporary, path)
        temporary = None
    finally:
        if temporary is not None and os.path.lexists(temporary):
            temporary.unlink()


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        description="Fail-closed QA for Indonesian Chapter 1 PreFigure assets."
    )
    parser.add_argument("--assets", type=Path, default=DEFAULT_ASSETS)
    parser.add_argument("--postprocessor", type=Path, default=DEFAULT_POSTPROCESSOR)
    parser.add_argument("--requirements", type=Path, default=DEFAULT_REQUIREMENTS)
    parser.add_argument(
        "--console-log",
        type=Path,
        required=True,
        help="Captured stdout/stderr from the PreFigure generation command.",
    )
    parser.add_argument(
        "--pretext-log",
        type=Path,
        required=True,
        help="PreTeXt generation log for the same generation run.",
    )
    parser.add_argument(
        "--manifest",
        type=Path,
        help="Optional JSON manifest output; must be outside the asset directory.",
    )
    return parser


def main(argv: list[str] | None = None) -> int:
    args = build_parser().parse_args(argv)
    assets = absolute_without_resolving(args.assets)
    postprocessor = absolute_without_resolving(args.postprocessor)
    requirements = absolute_without_resolving(args.requirements)
    console_log = absolute_without_resolving(args.console_log)
    pretext_log = absolute_without_resolving(args.pretext_log)

    postprocess_state, _postprocess_output = run_postprocessor_check(
        postprocessor, assets
    )
    runtime = audit_runtime(requirements)
    summary, rows = audit_assets(assets)
    logs = audit_logs(console_log, pretext_log)
    summary["console_failures"] = 0

    result: dict[str, Any] = {
        "schema": "ula-id-prefigure-chapter1-qa-v1",
        "status": "pass",
        "asset_directory": os.fspath(assets),
        "postprocessor": {
            "path": os.fspath(postprocessor),
            "sha256": sha256_file(postprocessor),
            "result": postprocess_state,
        },
        "runtime": runtime,
        "logs": logs,
        "summary": summary,
        "files": rows,
    }

    if args.manifest is not None:
        write_json_atomic(args.manifest, result, assets)

    print("PreFigure Chapter 1 fail-closed QA: PASS")
    print(
        "assets=96 svg=74 annotations=22 bases=26 "
        f"bytes={summary['bytes']}"
    )
    print(
        "diagcess_math=74 diagcess_semantic_speech=86 "
        "all_semantic_speech=306 math_without_speech=0"
    )
    print(
        "annotations=174 speech2=118 graph_refs=407 prefixes=36 "
        "restored_3d=6 console_failures=0 xml_parse_failures=0"
    )
    if args.manifest is not None:
        print(f"manifest={absolute_without_resolving(args.manifest)}")
    print(
        json.dumps(
            {
                "schema": result["schema"],
                "status": result["status"],
                "summary": summary,
            },
            ensure_ascii=False,
            sort_keys=True,
        )
    )
    return 0


if __name__ == "__main__":
    try:
        raise SystemExit(main())
    except QAError as exc:
        print(f"QA ERROR: {exc}", file=sys.stderr)
        raise SystemExit(1)
    except (OSError, subprocess.SubprocessError) as exc:
        print(f"QA ERROR: unexpected I/O/process failure: {exc}", file=sys.stderr)
        raise SystemExit(1)
