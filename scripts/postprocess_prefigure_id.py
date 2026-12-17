"""Fail-closed Indonesian postprocessing for generated Chapter 1 PreFigure assets.

PreFigure 0.7.2 generates a structurally complete asset set for the pinned
book, but two deterministic generator surfaces require a target-language
repair after every generation:

* generated English accessibility speech must be localized to Indonesian;
* repeated annotation ``id`` attributes must be made unique without changing
  the runtime projection consumed by Diagcess 1.3.3.

The program accepts only one of two complete states: the exact raw generator
profile or the exact final postprocessed profile.  Mixed or unfamiliar states
fail.  All changes are assembled and validated in memory before any file is
replaced.  Check-only, dry-run, and already-final runs perform no writes.

The mutating path coordinates cooperating invocations with one atomic lock and
uses a randomly named, owned sibling transaction directory.  It rejects linked
or reparse-point roots and transaction artifacts.  Ordinary exceptions are
rolled back without masking the primary failure.  A hard process kill or power
loss may leave the live path and exact transaction evidence in an unresolved
state; every normal mode then fails closed for explicit inspection.  No defence
against a hostile process with concurrent write access, and no power-loss
durability beyond the filesystem's directory-rename semantics, is claimed.
"""

from __future__ import annotations

import argparse
import copy
import hashlib
import json
import os
import secrets
import shutil
import stat
from collections import Counter, OrderedDict
from dataclasses import dataclass
from pathlib import Path
import sys
import xml.etree.ElementTree as ET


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

ANNOTATION_SPEECH_MAP = OrderedDict(
    (
        (
            "The coordinate grid and axes",
            "Kisi koordinat dan sepasang sumbu koordinat",
        ),
        ("The coordinate grid", "Kisi koordinat"),
        ("The coordinate axes", "Sepasang sumbu koordinat"),
    )
)

ANNOTATION_LANGUAGE_FILES = {
    "pf-intro-coincident-annotations.xml",
    "pf-intro-parallel-2-annotations.xml",
    "pf-three-possibilities-1-annotations.xml",
    "pf-three-possibilities-2-annotations.xml",
    "pf-three-possibilities-3-annotations.xml",
}

ANNOTATION_GENERATED_SUFFIXES = OrderedDict(
    (
        (
            "grid-axes",
            (
                "The coordinate grid and axes",
                "Kisi koordinat dan sepasang sumbu koordinat",
            ),
        ),
        ("grid", ("The coordinate grid", "Kisi koordinat")),
        ("axes", ("The coordinate axes", "Sepasang sumbu koordinat")),
    )
)

SOURCE_BOUND_SPEECH2_COUNT = 103
SOURCE_BOUND_SPEECH2_MULTISET_SHA256 = (
    "00385efa3efbf6a784d38495f5be9d1c44502dec4f5bad3ce7cf7dae221bd331"
)

SVG_SPEECH_MAP = OrderedDict(
    (
        ("upper T 1", "T kapital 1"),
        ("upper T 2", "T kapital 2"),
        ("upper T 3", "T kapital 3"),
        ("upper T 4", "T kapital 4"),
        ("upper T 5", "T kapital 5"),
        ("upper T 6", "T kapital 6"),
        ("upper T", "T kapital"),
        ("hyphen 2", "negatif 2"),
    )
)

RAW_SVG_SPEECH = Counter(
    {
        "2": 55,
        "hyphen 2": 40,
        "x": 38,
        "y": 38,
        "upper T": 18,
        "1": 15,
        "3": 15,
        "4": 15,
        "z": 12,
        "10": 9,
        "20": 6,
        "w": 6,
        "30": 6,
        "40": 3,
        "5": 3,
        "25": 3,
        "15": 3,
        "upper T 1": 3,
        "upper T 2": 3,
        "upper T 3": 3,
        "upper T 4": 3,
        "upper T 5": 3,
        "upper T 6": 3,
        "6": 3,
    }
)

FINAL_SVG_SPEECH = Counter(RAW_SVG_SPEECH)
for _old, _new in SVG_SPEECH_MAP.items():
    FINAL_SVG_SPEECH[_new] = FINAL_SVG_SPEECH.pop(_old)

SVG_LANGUAGE_FILE_COUNTS = {
    "pf-1-3-heat-11.svg": 12,
    "pf-1-3-heat-diagcess.svg": 12,
    "pf-1-3-heat.svg": 12,
    "pf-empty-4-1-1-a-11.svg": 2,
    "pf-empty-4-1-1-a-diagcess.svg": 2,
    "pf-empty-4-1-1-a.svg": 2,
    "pf-empty-4-1-1-b-11.svg": 2,
    "pf-empty-4-1-1-b-diagcess.svg": 2,
    "pf-empty-4-1-1-b.svg": 2,
    "pf-empty-4-1-1-c-11.svg": 2,
    "pf-empty-4-1-1-c-diagcess.svg": 2,
    "pf-empty-4-1-1-c.svg": 2,
    "pf-empty-4-1-1-d-11.svg": 2,
    "pf-empty-4-1-1-d-diagcess.svg": 2,
    "pf-empty-4-1-1-d.svg": 2,
    "pf-intro-parallel-11.svg": 2,
    "pf-intro-parallel.svg": 2,
    "pf-intro-single-11.svg": 2,
    "pf-intro-single.svg": 2,
    "pf-intro-three-11.svg": 2,
    "pf-intro-three.svg": 2,
    "pf-intro-two-11.svg": 2,
    "pf-intro-two.svg": 2,
}

HEAT_FILE = "pf-1-3-heat-annotations.xml"
TRAFFIC_FILES = (
    "pf-traffic-a-annotations.xml",
    "pf-traffic-b-annotations.xml",
)

HEAT_DUPLICATES = OrderedDict(
    (
        ("pf-1-3-heat-edge-10-11", ("pf-1-3-heat-node-10", "pf-1-3-heat-node-11")),
        ("pf-1-3-heat-edge-5-10", ("pf-1-3-heat-node-10", "pf-1-3-heat-node-5")),
        ("pf-1-3-heat-edge-6-11", ("pf-1-3-heat-node-11", "pf-1-3-heat-node-6")),
        ("pf-1-3-heat-edge-11-12", ("pf-1-3-heat-node-11", "pf-1-3-heat-node-12")),
        ("pf-1-3-heat-edge-7-12", ("pf-1-3-heat-node-12", "pf-1-3-heat-node-7")),
        ("pf-1-3-heat-edge-5-6", ("pf-1-3-heat-node-5", "pf-1-3-heat-node-6")),
        ("pf-1-3-heat-edge-6-7", ("pf-1-3-heat-node-6", "pf-1-3-heat-node-7")),
    )
)

TRAFFIC_DUPLICATE_SUFFIXES = OrderedDict(
    (
        ("edge-2-3", ("node-2", "node-3")),
        ("edge-2-6", ("node-2", "node-6")),
        ("edge-6-7", ("node-6", "node-7")),
        ("edge-7-3", ("node-3", "node-7")),
    )
)

RAW_ID_FILE_SHA256 = {
    HEAT_FILE: "270336fcb6c087113b1690a5284ee94eaf59f7473a7d0f7d01f63ddcca672d53",
    "pf-traffic-a-annotations.xml": "cc73af17571549165e15f0acec61c783859b51240c3b1ab5bb41fc2adecb72cc",
    "pf-traffic-b-annotations.xml": "39261d4f1dc981ba4ffe26d3bc6c320263c17291f21933f47f3b9acd34153997",
}

FINAL_ID_FILE_SHA256 = {
    HEAT_FILE: "1e8de567065472b9e8e30891305af611f576d4705053fa280d0eae3613b03222",
    "pf-traffic-a-annotations.xml": "a006d325a128498655bd5fcd586fd17b383640ebeda21370e6e9836c1e1d1a73",
    "pf-traffic-b-annotations.xml": "8c94e21b3f241320991d2992d81646fb9cd53f88e83928c7577da893f0e725dc",
}

RUNTIME_PROJECTION_SHA256 = {
    HEAT_FILE: "c8e45584268afe4ff57b7f657482662157ce98475bab426409b34816f4ae328f",
    "pf-traffic-a-annotations.xml": "c7f4117eb05ea67106d4d98f68f782bba25a841af4d8e782d6136ebfea6e0d1c",
    "pf-traffic-b-annotations.xml": "48f8ff27222a2064daea7abedda881527d5fa0705ef1158db4b6bd164ec7c49d",
}

# These digests bind every one of the 96 expected paths to its exact SHA-256.
# The released ones record the independently reviewed margin-7 regeneration of
# the 18 August 2026 release, made in the authors' environment: exact raw
# generator output and the corresponding deterministic simulated-final bytes.
RELEASED_RAW_ASSET_SET_SHA256 = (
    "13f817a0edd0c1d05063ec196c1320a349d9d5216f5a29ca4f9d03bfd9b2984e"
)
RELEASED_FINAL_ASSET_SET_SHA256 = (
    "ce02e1b0b742390007fe8162ec6634efc32b296a57db4bdce19e7296502e9de9"
)
# CI's reference: the same 96 files as generated in the pinned CI container
# (.github/workflows/pretext-cli.yml).  There PreFigure measures label text with
# the container's sans-serif font and places labels 1-2 px differently; the
# three annotation files are byte-identical to the release.  CI checks against
# these digests, so it catches any change in the container's rendering.  The
# released reader is unaffected.
RAW_ASSET_SET_SHA256 = (
    "0506894b157a0d3635bdeb5bcd95c9e6a520a8f0ae9140df8613d3179c221b6c"
)
FINAL_ASSET_SET_SHA256 = (
    "4842b2c11a819eadc626c57fae326fd36082b91a6c97b0de03c1dd4241094f8a"
)


class PostprocessError(RuntimeError):
    """Raised when a generated asset set is not an exact accepted state."""


def local_name(tag: str) -> str:
    return tag.rsplit("}", 1)[-1]


def text_of(element: ET.Element | None) -> str:
    if element is None:
        return ""
    return (element.text or "").strip()


def parse_xml(data: bytes, name: str) -> ET.Element:
    try:
        return ET.fromstring(data)
    except ET.ParseError as exc:
        raise PostprocessError(f"Malformed XML/SVG {name}: {exc}") from exc


def serialize_xml(root: ET.Element) -> bytes:
    return ET.tostring(root, encoding="utf-8", short_empty_elements=True) + b"\n"


def sha256(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def lexists(path: Path) -> bool:
    """Return lexical existence without following a dangling link."""
    return os.path.lexists(path)


def is_reparse_point(path: Path, st: os.stat_result | None = None) -> bool:
    """Recognize symlinks, Windows junctions, and other reparse points."""
    if st is None:
        st = os.lstat(path)
    is_junction = getattr(path, "is_junction", lambda: False)
    reparse_flag = getattr(stat, "FILE_ATTRIBUTE_REPARSE_POINT", 0x0400)
    return (
        path.is_symlink()
        or bool(is_junction())
        or bool(getattr(st, "st_file_attributes", 0) & reparse_flag)
    )


def normalized_absolute(path: Path) -> str:
    return os.path.normcase(os.path.normpath(os.path.abspath(path)))


def assert_normal_directory(path: Path, label: str) -> None:
    """Require a real directory whose path contains no redirecting ancestor."""
    if not lexists(path):
        raise PostprocessError(f"Missing {label}: {path}")
    try:
        st = os.lstat(path)
    except OSError as exc:
        raise PostprocessError(f"Could not inspect {label} {path}: {exc}") from exc
    if is_reparse_point(path, st):
        raise PostprocessError(f"{label.capitalize()} is a linked/reparse path: {path}")
    if not stat.S_ISDIR(st.st_mode):
        raise PostprocessError(f"{label.capitalize()} is not a directory: {path}")
    try:
        resolved = path.resolve(strict=True)
    except OSError as exc:
        raise PostprocessError(f"Could not resolve {label} {path}: {exc}") from exc
    if normalized_absolute(resolved) != normalized_absolute(path):
        raise PostprocessError(
            f"{label.capitalize()} has a linked/reparse ancestor: {path} -> {resolved}"
        )


def asset_set_digest(data: dict[str, bytes]) -> str:
    payload = json.dumps(
        [(name, sha256(data[name])) for name in sorted(data)],
        separators=(",", ":"),
    ).encode("utf-8")
    return sha256(payload)


def expected_names() -> set[str]:
    names: set[str] = set()
    for base in BASES:
        names.add(f"{base}.svg")
        names.add(f"{base}-11.svg")
        if base not in NONANNOTATED_BASES:
            names.add(f"{base}-diagcess.svg")
            names.add(f"{base}-annotations.xml")
    return names


def load_assets(asset_dir: Path) -> dict[str, bytes]:
    assert_normal_directory(asset_dir, "asset directory")
    entries: list[tuple[str, Path, os.stat_result]] = []
    try:
        with os.scandir(asset_dir) as iterator:
            for entry in iterator:
                path = Path(entry.path)
                st = entry.stat(follow_symlinks=False)
                entries.append((entry.name, path, st))
    except OSError as exc:
        raise PostprocessError(f"Could not enumerate asset directory {asset_dir}: {exc}") from exc
    invalid_entries = sorted(
        name
        for name, path, st in entries
        if is_reparse_point(path, st) or not stat.S_ISREG(st.st_mode)
    )
    if invalid_entries:
        raise PostprocessError(
            "Generated asset directory contains non-regular or linked entries: "
            + ", ".join(invalid_entries)
        )
    actual = {name for name, _path, _st in entries}
    expected = expected_names()
    missing = sorted(expected - actual)
    unexpected = sorted(actual - expected)
    if missing or unexpected or len(actual) != 96:
        raise PostprocessError(
            "Unexpected generated file set: "
            f"count={len(actual)} missing={missing} unexpected={unexpected}"
        )
    return {name: (asset_dir / name).read_bytes() for name in sorted(expected)}


def annotations(root: ET.Element) -> list[ET.Element]:
    container = root.find("./annotations")
    if container is None:
        raise PostprocessError("Annotation XML lacks /diagram/annotations")
    return list(container.findall("annotation"))


def parent_id(annotation: ET.Element) -> str:
    parents = annotation.find("parents")
    if parents is None or not list(parents):
        return ""
    return text_of(list(parents)[0])


def duplicate_profile(root: ET.Element) -> dict[str, list[ET.Element]]:
    grouped: dict[str, list[ET.Element]] = {}
    for annotation in annotations(root):
        annotation_id = annotation.get("id")
        if not annotation_id:
            raise PostprocessError("Annotation without nonblank id")
        grouped.setdefault(annotation_id, []).append(annotation)
    return {key: value for key, value in grouped.items() if len(value) > 1}


def traffic_expected(prefix: str) -> OrderedDict[str, tuple[str, str]]:
    return OrderedDict(
        (
            (
                f"{prefix}-{edge}",
                (f"{prefix}-{parents[0]}", f"{prefix}-{parents[1]}"),
            )
            for edge, parents in TRAFFIC_DUPLICATE_SUFFIXES.items()
        )
    )


def validate_raw_duplicate_file(
    root: ET.Element,
    expected: OrderedDict[str, tuple[str, str]],
    first_child_kind: str,
    name: str,
) -> None:
    profile = duplicate_profile(root)
    if set(profile) != set(expected):
        raise PostprocessError(
            f"Unexpected duplicate-ID profile in {name}: {sorted(profile)}"
        )
    for annotation_id, expected_parents in expected.items():
        nodes = profile[annotation_id]
        if len(nodes) != 2:
            raise PostprocessError(
                f"Duplicate {annotation_id} in {name} is not cardinality two"
            )
        observed_parents = tuple(parent_id(node) for node in nodes)
        if observed_parents != expected_parents:
            raise PostprocessError(
                f"Unexpected parents for {annotation_id}: {observed_parents}"
            )
        for node in nodes:
            children = list(node)
            if not children or local_name(children[0].tag) != first_child_kind:
                raise PostprocessError(
                    f"Unexpected first-child kind for {annotation_id} in {name}"
                )
            if text_of(children[0]) != annotation_id:
                raise PostprocessError(
                    f"Annotation id and visual id diverge for {annotation_id}"
                )


def expected_traffic_suffix_ids(prefix: str) -> set[str]:
    result: set[str] = set()
    for edge, parents in TRAFFIC_DUPLICATE_SUFFIXES.items():
        base = f"{prefix}-{edge}"
        result.add(f"{base}--ctx--{prefix}-{parents[1]}")
    return result


def detect_id_state(data: dict[str, bytes]) -> str:
    roots = {
        name: parse_xml(value, name)
        for name, value in data.items()
        if name.endswith("-annotations.xml")
    }
    if len(roots) != 22:
        raise PostprocessError(f"Expected 22 annotation XMLs; found {len(roots)}")

    raw = True
    try:
        validate_raw_duplicate_file(
            roots[HEAT_FILE], HEAT_DUPLICATES, "passive", HEAT_FILE
        )
        for name in TRAFFIC_FILES:
            prefix = name.removesuffix("-annotations.xml")
            validate_raw_duplicate_file(
                roots[name], traffic_expected(prefix), "active", name
            )
        for name, root in roots.items():
            if name not in {HEAT_FILE, *TRAFFIC_FILES} and duplicate_profile(root):
                raise PostprocessError(f"Unexpected duplicate IDs in {name}")
        if sum(len(annotations(root)) for root in roots.values()) != 181:
            raise PostprocessError("Raw annotation cardinality is not 181")
        for name, expected_hash in RAW_ID_FILE_SHA256.items():
            if sha256(data[name]) != expected_hash:
                raise PostprocessError(f"Raw generator fingerprint changed: {name}")
    except PostprocessError:
        raw = False

    final = True
    try:
        all_ids: list[str] = []
        for name, root in roots.items():
            nodes = annotations(root)
            ids = [node.get("id", "") for node in nodes]
            if not all(ids) or len(ids) != len(set(ids)):
                raise PostprocessError(f"Final annotation IDs are not unique: {name}")
            all_ids.extend(ids)
        if len(all_ids) != 174 or len(all_ids) != len(set(all_ids)):
            raise PostprocessError("Final global annotation ID cardinality is not 174")
        if len(annotations(roots[HEAT_FILE])) != 25:
            raise PostprocessError("Final heat annotation cardinality is not 25")
        for name in TRAFFIC_FILES:
            nodes = annotations(roots[name])
            if len(nodes) != 17:
                raise PostprocessError(f"Final traffic cardinality is not 17: {name}")
            prefix = name.removesuffix("-annotations.xml")
            ids = {node.get("id", "") for node in nodes}
            if not expected_traffic_suffix_ids(prefix).issubset(ids):
                raise PostprocessError(f"Missing contextual traffic IDs in {name}")
        for name, expected_hash in FINAL_ID_FILE_SHA256.items():
            if sha256(data[name]) != expected_hash:
                raise PostprocessError(f"Final ID fingerprint changed: {name}")
    except PostprocessError:
        final = False

    if raw == final:
        raise PostprocessError(
            f"ID layer is neither one exact raw state nor one exact final state "
            f"(raw={raw}, final={final})"
        )
    return "raw" if raw else "final"


def speech2_counter(data: dict[str, bytes]) -> tuple[Counter[str], dict[str, Counter[str]]]:
    total: Counter[str] = Counter()
    per_file: dict[str, Counter[str]] = {}
    for name, value in data.items():
        if not name.endswith("-annotations.xml"):
            continue
        root = parse_xml(value, name)
        values = Counter(
            annotation.get("speech2", "")
            for annotation in annotations(root)
            if "speech2" in annotation.attrib
        )
        total.update(values)
        per_file[name] = values
    return total, per_file


def generated_annotation_speech_nodes(
    name: str,
) -> OrderedDict[str, tuple[str, str]]:
    if name not in ANNOTATION_LANGUAGE_FILES:
        return OrderedDict()
    base = name.removesuffix("-annotations.xml")
    return OrderedDict(
        (f"{base}-{suffix}", values)
        for suffix, values in ANNOTATION_GENERATED_SUFFIXES.items()
    )


def detect_annotation_language_state(data: dict[str, bytes]) -> str:
    counter, _per_file = speech2_counter(data)
    if sum(counter.values()) != 118:
        raise PostprocessError(
            f"Expected 118 annotation speech2 attributes; found {sum(counter.values())}"
        )

    source_bound: Counter[str] = Counter()
    generated_values: list[tuple[str, str, str, str, str]] = []
    for name, value in data.items():
        if not name.endswith("-annotations.xml"):
            continue
        root = parse_xml(value, name)
        expected_nodes = generated_annotation_speech_nodes(name)
        observed_generated: set[str] = set()
        for annotation in annotations(root):
            if "speech2" not in annotation.attrib:
                continue
            annotation_id = annotation.get("id", "")
            speech = annotation.get("speech2", "")
            if annotation_id in expected_nodes:
                old, new = expected_nodes[annotation_id]
                generated_values.append((name, annotation_id, speech, old, new))
                observed_generated.add(annotation_id)
            else:
                source_bound[speech] += 1
        if observed_generated != set(expected_nodes):
            raise PostprocessError(
                f"Generated annotation speech-node set changed in {name}: "
                f"{sorted(observed_generated)}"
            )
    payload = json.dumps(
        sorted(source_bound.items()), ensure_ascii=False, separators=(",", ":")
    ).encode("utf-8")
    if sum(source_bound.values()) != SOURCE_BOUND_SPEECH2_COUNT:
        raise PostprocessError("Source-bound speech2 cardinality changed")
    if sha256(payload) != SOURCE_BOUND_SPEECH2_MULTISET_SHA256:
        raise PostprocessError("Source-bound speech2 multiset changed")

    if len(generated_values) != 15:
        raise PostprocessError(
            f"Expected 15 generated annotation speech nodes; found {len(generated_values)}"
        )
    raw_count = sum(speech == old for _, _, speech, old, _ in generated_values)
    final_count = sum(speech == new for _, _, speech, _, new in generated_values)
    unfamiliar = [
        (name, annotation_id, speech)
        for name, annotation_id, speech, old, new in generated_values
        if speech not in {old, new}
    ]
    raw = raw_count == 15 and final_count == 0 and not unfamiliar
    final = final_count == 15 and raw_count == 0 and not unfamiliar
    if raw == final:
        raise PostprocessError(
            "Annotation language layer is mixed or unfamiliar: "
            f"raw={raw_count} final={final_count} unfamiliar={unfamiliar}"
        )
    return "raw" if raw else "final"


def svg_speech_counter(data: dict[str, bytes]) -> tuple[Counter[str], dict[str, Counter[str]]]:
    total: Counter[str] = Counter()
    per_file: dict[str, Counter[str]] = {}
    for name, value in data.items():
        if not name.endswith(".svg"):
            continue
        root = parse_xml(value, name)
        values = Counter(
            element.attrib["data-semantic-speech"]
            for element in root.iter()
            if "data-semantic-speech" in element.attrib
        )
        total.update(values)
        per_file[name] = values
    return total, per_file


def detect_svg_language_state(data: dict[str, bytes]) -> str:
    counter, per_file = svg_speech_counter(data)
    raw = counter == RAW_SVG_SPEECH
    final = counter == FINAL_SVG_SPEECH
    if raw == final:
        raise PostprocessError(
            "SVG semantic-speech layer is mixed or unfamiliar; "
            f"count={sum(counter.values())} unique={len(counter)}"
        )

    active_values = set(SVG_SPEECH_MAP) if raw else set(SVG_SPEECH_MAP.values())
    affected = {
        name
        for name, counts in per_file.items()
        if sum(counts[value] for value in active_values)
    }
    if affected != set(SVG_LANGUAGE_FILE_COUNTS):
        raise PostprocessError(f"Unexpected SVG-language file set: {sorted(affected)}")
    for name, expected_count in SVG_LANGUAGE_FILE_COUNTS.items():
        observed = sum(per_file[name][value] for value in active_values)
        if observed != expected_count:
            raise PostprocessError(
                f"Unexpected semantic-speech count in {name}: {observed}"
            )
    return "raw" if raw else "final"


def runtime_projection_digest(data: bytes, name: str) -> str:
    root = parse_xml(data, name)
    diagram: OrderedDict[tuple[str, str], dict[str, object]] = OrderedDict()
    for annotation in annotations(root):
        children = list(annotation)
        if not children:
            raise PostprocessError(f"Empty annotation in {name}")
        first = children[0]
        kind = local_name(first.tag)
        visual_id = text_of(first)
        parent = parent_id(annotation)
        key = (visual_id, parent if kind in {"active", "atom"} else "")
        if key in diagram:
            permitted_heat_overwrite = (
                name == HEAT_FILE
                and kind == "passive"
                and visual_id in HEAT_DUPLICATES
            )
            if not permitted_heat_overwrite:
                raise PostprocessError(
                    f"Diagcess runtime-key collision in {name}: {key!r}"
                )

        def section(section_name: str) -> list[list[str]]:
            node = annotation.find(section_name)
            if node is None:
                return []
            return [[local_name(child.tag), text_of(child)] for child in list(node)]

        position = annotation.find("position")
        diagram[key] = {
            "first": [kind, visual_id],
            "parent": parent,
            "position": text_of(position),
            "speech2": annotation.get("speech2", ""),
            "children": section("children"),
            "components": section("components"),
            "parents": section("parents"),
        }
    payload = json.dumps(
        [([key[0], key[1]], value) for key, value in diagram.items()],
        ensure_ascii=False,
        separators=(",", ":"),
    ).encode("utf-8")
    return sha256(payload)


def validate_runtime_projection(data: dict[str, bytes]) -> None:
    for name, expected in RUNTIME_PROJECTION_SHA256.items():
        observed = runtime_projection_digest(data[name], name)
        if observed != expected:
            raise PostprocessError(
                f"Diagcess runtime projection changed for {name}: {observed}"
            )


def repair_ids(data: dict[str, bytes]) -> None:
    heat_root = parse_xml(data[HEAT_FILE], HEAT_FILE)
    heat_container = heat_root.find("./annotations")
    assert heat_container is not None
    grouped: dict[str, list[ET.Element]] = {}
    for annotation in list(heat_container.findall("annotation")):
        grouped.setdefault(annotation.get("id", ""), []).append(annotation)
    for annotation_id in HEAT_DUPLICATES:
        first, last = grouped[annotation_id]
        current = list(heat_container)
        first_index = current.index(first)
        replacement = copy.deepcopy(last)
        heat_container.remove(first)
        heat_container.remove(last)
        heat_container.insert(first_index, replacement)
    data[HEAT_FILE] = serialize_xml(heat_root)

    for name in TRAFFIC_FILES:
        root = parse_xml(data[name], name)
        seen: set[str] = set()
        for annotation in annotations(root):
            annotation_id = annotation.get("id", "")
            if annotation_id in seen:
                parent = parent_id(annotation)
                new_id = f"{annotation_id}--ctx--{parent}"
                if any(node.get("id") == new_id for node in annotations(root)):
                    raise PostprocessError(f"Contextual ID collision in {name}: {new_id}")
                annotation.set("id", new_id)
            else:
                seen.add(annotation_id)
        data[name] = serialize_xml(root)


def localize_annotation_speech(data: dict[str, bytes]) -> None:
    for name in ANNOTATION_LANGUAGE_FILES:
        root = parse_xml(data[name], name)
        expected_nodes = generated_annotation_speech_nodes(name)
        changed = 0
        for annotation in annotations(root):
            annotation_id = annotation.get("id", "")
            if annotation_id not in expected_nodes:
                continue
            old, new = expected_nodes[annotation_id]
            if annotation.get("speech2") != old:
                raise PostprocessError(
                    f"Unexpected generated speech2 at {name}:{annotation_id}"
                )
            annotation.set("speech2", new)
            changed += 1
        if changed != 3:
            raise PostprocessError(
                f"Expected three generated speech2 replacements in {name}; found {changed}"
            )
        data[name] = serialize_xml(root)


def localize_svg_speech(data: dict[str, bytes]) -> None:
    for name, expected_count in SVG_LANGUAGE_FILE_COUNTS.items():
        value = data[name]
        changed = 0
        for old, new in SVG_SPEECH_MAP.items():
            old_bytes = f'data-semantic-speech="{old}"'.encode("utf-8")
            new_bytes = f'data-semantic-speech="{new}"'.encode("utf-8")
            count = value.count(old_bytes)
            if count:
                value = value.replace(old_bytes, new_bytes)
                changed += count
        if changed != expected_count:
            raise PostprocessError(
                f"Expected {expected_count} SVG speech replacements in {name}; "
                f"found {changed}"
            )
        data[name] = value


def validate_graph(data: dict[str, bytes]) -> dict[str, int]:
    annotation_files = sorted(
        name for name in data if name.endswith("-annotations.xml")
    )
    all_ids: list[str] = []
    reference_count = 0
    for name in annotation_files:
        base = name.removesuffix("-annotations.xml")
        root = parse_xml(data[name], name)
        nodes = annotations(root)
        ids = [node.get("id", "") for node in nodes]
        all_ids.extend(ids)
        runtime_targets: dict[str, list[tuple[str, str, str]]] = {}
        for runtime_node in nodes:
            runtime_children = list(runtime_node)
            if not runtime_children:
                continue
            runtime_id = text_of(runtime_children[0])
            runtime_targets.setdefault(runtime_id, []).append(
                (
                    local_name(runtime_children[0].tag),
                    parent_id(runtime_node),
                    runtime_node.get("id", ""),
                )
            )

        svg_name = f"{base}-diagcess.svg"
        svg = parse_xml(data[svg_name], svg_name)
        svg_ids = Counter(
            element.attrib["id"] for element in svg.iter() if "id" in element.attrib
        )

        for node in nodes:
            children = list(node)
            if not children:
                raise PostprocessError(f"Empty annotation in {name}")
            first_kind = local_name(children[0].tag)
            first_id = text_of(children[0])
            if first_kind in {"active", "passive", "atom", "bond"}:
                if svg_ids[first_id] != 1:
                    raise PostprocessError(
                        f"Visual target {first_id} in {name} occurs {svg_ids[first_id]} times"
                    )
            else:
                if svg_ids[first_id] > 1:
                    raise PostprocessError(
                        f"Composite visual target {first_id} in {name} occurs "
                        f"{svg_ids[first_id]} times"
                    )
                if svg_ids[first_id] == 0 and not (
                    node.find("children") is not None
                    or node.find("components") is not None
                ):
                    raise PostprocessError(
                        f"Composite annotation {first_id} in {name} has no resolution surface"
                    )

            for section_name in ("children", "components", "parents"):
                section = node.find(section_name)
                if section is None:
                    continue
                for reference in list(section):
                    reference_count += 1
                    value = text_of(reference)
                    if "--ctx--" in value:
                        raise PostprocessError(
                            f"Contextual logical ID leaked into graph reference: {value}"
                        )
                    runtime_candidates = runtime_targets.get(value, [])
                    if len(runtime_candidates) == 1:
                        continue
                    if len(runtime_candidates) > 1:
                        contextual = [
                            candidate
                            for candidate in runtime_candidates
                            if candidate[1] == first_id
                        ]
                        if len(contextual) == 1:
                            continue
                        raise PostprocessError(
                            f"Ambiguous runtime graph reference in {name}: {value}; "
                            f"owner={first_id} candidates={runtime_candidates}"
                        )
                    if svg_ids[value] != 1:
                        raise PostprocessError(
                            f"Unresolved graph reference in {name}: {value}"
                        )

    if len(all_ids) != 174 or len(all_ids) != len(set(all_ids)):
        raise PostprocessError(
            f"Expected 174 globally unique annotation IDs; found "
            f"{len(all_ids)}/{len(set(all_ids))}"
        )
    if reference_count != 407:
        raise PostprocessError(
            f"Expected 407 final graph references; found {reference_count}"
        )

    _, per_svg = svg_speech_counter(data)
    prefix_values = Counter()
    for name, value in data.items():
        if not name.endswith(".svg"):
            continue
        root = parse_xml(value, name)
        prefix_values.update(
            element.attrib["data-semantic-prefix"]
            for element in root.iter()
            if "data-semantic-prefix" in element.attrib
        )
    if prefix_values["Base"] != 18 or prefix_values["Subscript"] != 18:
        raise PostprocessError(
            "SRE structural-prefix witness changed: "
            f"Base={prefix_values['Base']} Subscript={prefix_values['Subscript']}"
        )
    if sum(per_svg_counter.total() for per_svg_counter in per_svg.values()) != 306:
        raise PostprocessError("Final SVG semantic-speech total is not 306")

    return {
        "annotation_ids": len(all_ids),
        "graph_references": reference_count,
        "svg_semantic_speech": 306,
    }


def detect_state(data: dict[str, bytes]) -> str:
    states = {
        "ids": detect_id_state(data),
        "annotation_language": detect_annotation_language_state(data),
        "svg_language": detect_svg_language_state(data),
    }
    if len(set(states.values())) != 1:
        raise PostprocessError(f"Mixed postprocess state: {states}")
    state = next(iter(states.values()))
    expected_digest = (
        RAW_ASSET_SET_SHA256 if state == "raw" else FINAL_ASSET_SET_SHA256
    )
    observed_digest = asset_set_digest(data)
    if observed_digest != expected_digest:
        raise PostprocessError(
            f"Exact 96-file {state} fingerprint changed: {observed_digest}"
        )
    validate_runtime_projection(data)
    return state


def planned_changes(
    original: dict[str, bytes], final: dict[str, bytes]
) -> list[str]:
    changed = sorted(name for name in final if final[name] != original[name])
    expected_changed = (
        {HEAT_FILE, *TRAFFIC_FILES}
        | ANNOTATION_LANGUAGE_FILES
        | set(SVG_LANGUAGE_FILE_COUNTS)
    )
    if set(changed) != expected_changed or len(changed) != 31:
        raise PostprocessError(
            f"Unexpected changed-file set ({len(changed)}): {changed}"
        )
    return changed


LOCK_OWNER_NAME = "owner.json"
LEGACY_TRANSACTION_SUFFIXES = (
    ".tmp-postprocess-id",
    ".raw-backup-postprocess-id",
    ".failed-postprocess-id",
)


@dataclass(frozen=True)
class TransactionLock:
    path: Path
    token: str
    owner_bytes: bytes


def transaction_lock_path(asset_dir: Path) -> Path:
    return asset_dir.with_name(asset_dir.name + ".lock-postprocess-id")


def transaction_root_prefix(asset_dir: Path) -> str:
    return f".{asset_dir.name}.postprocess-id-"


def matching_transaction_artifacts(asset_dir: Path) -> list[Path]:
    parent = asset_dir.parent
    assert_normal_directory(parent, "asset parent directory")
    # Windows resolves names case-insensitively even when callers spell the
    # asset path or a retained transaction artifact with different casing.
    # Match in the filesystem namespace, while retaining the actual DirEntry
    # path for the later lstat/reparse checks and diagnostic.
    lock_name = transaction_lock_path(asset_dir).name.casefold()
    prefix = transaction_root_prefix(asset_dir).casefold()
    legacy_names = {
        (asset_dir.name + suffix).casefold()
        for suffix in LEGACY_TRANSACTION_SUFFIXES
    }
    matches: list[Path] = []
    try:
        with os.scandir(parent) as iterator:
            for entry in iterator:
                entry_name = entry.name.casefold()
                if (
                    entry_name == lock_name
                    or entry_name.startswith(prefix)
                    or entry_name in legacy_names
                ):
                    matches.append(Path(entry.path))
    except OSError as exc:
        raise PostprocessError(
            f"Could not inspect transaction state beside {asset_dir}: {exc}"
        ) from exc
    return sorted(matches, key=lambda path: path.name)


def validate_owned_lock(lock: TransactionLock) -> None:
    assert_normal_directory(lock.path, "postprocess lock")
    owner = lock.path / LOCK_OWNER_NAME
    try:
        st = os.lstat(owner)
    except OSError as exc:
        raise PostprocessError(f"Could not inspect lock owner {owner}: {exc}") from exc
    if is_reparse_point(owner, st) or not stat.S_ISREG(st.st_mode):
        raise PostprocessError(f"Lock owner is not a regular unlinked file: {owner}")
    if owner.read_bytes() != lock.owner_bytes:
        raise PostprocessError(f"Postprocess lock ownership changed: {lock.path}")


def validate_owned_transaction_root(root: Path, lock: TransactionLock) -> None:
    assert_normal_directory(root, "postprocess transaction root")
    owner = root / LOCK_OWNER_NAME
    try:
        st = os.lstat(owner)
    except OSError as exc:
        raise PostprocessError(
            f"Could not inspect transaction owner {owner}: {exc}"
        ) from exc
    if is_reparse_point(owner, st) or not stat.S_ISREG(st.st_mode):
        raise PostprocessError(
            f"Transaction owner is not a regular unlinked file: {owner}"
        )
    if owner.read_bytes() != lock.owner_bytes:
        raise PostprocessError(f"Postprocess transaction ownership changed: {root}")


def require_clean_transaction_state(
    asset_dir: Path,
    owned_lock: TransactionLock | None = None,
    owned_transaction_root: Path | None = None,
) -> None:
    assert_normal_directory(asset_dir, "asset directory")
    allowed: set[str] = set()
    if owned_lock is not None:
        validate_owned_lock(owned_lock)
        allowed.add(normalized_absolute(owned_lock.path))
    if owned_transaction_root is not None:
        if owned_lock is None:
            raise PostprocessError("Owned transaction root requires an owned lock")
        validate_owned_transaction_root(owned_transaction_root, owned_lock)
        allowed.add(normalized_absolute(owned_transaction_root))

    unexpected: list[str] = []
    for path in matching_transaction_artifacts(asset_dir):
        try:
            st = os.lstat(path)
        except OSError as exc:
            raise PostprocessError(
                f"Could not inspect transaction artifact {path}: {exc}"
            ) from exc
        if is_reparse_point(path, st):
            raise PostprocessError(
                f"Linked/reparse transaction artifact requires inspection: {path}"
            )
        if normalized_absolute(path) not in allowed:
            unexpected.append(str(path))
    if unexpected:
        raise PostprocessError(
            "Unresolved postprocess transaction artifacts require inspection: "
            + ", ".join(unexpected)
        )


def combined_failure(
    context: str, primary: BaseException, secondary: list[tuple[str, BaseException]]
) -> PostprocessError:
    details = "; ".join(
        f"{label}: {type(error).__name__}: {error}" for label, error in secondary
    )
    message = f"{context}; primary {type(primary).__name__}: {primary}"
    if details:
        message += f"; secondary failures: {details}"
    return PostprocessError(message)


def write_owner_file(directory: Path, owner_bytes: bytes) -> None:
    owner = directory / LOCK_OWNER_NAME
    with owner.open("xb") as handle:
        handle.write(owner_bytes)
        handle.flush()
        os.fsync(handle.fileno())


def acquire_transaction_lock(asset_dir: Path) -> TransactionLock:
    assert_normal_directory(asset_dir, "asset directory")
    require_clean_transaction_state(asset_dir)
    lock_path = transaction_lock_path(asset_dir)
    token = secrets.token_hex(16)
    owner_bytes = (
        json.dumps(
            {"pid": os.getpid(), "token": token},
            separators=(",", ":"),
            sort_keys=True,
        )
        + "\n"
    ).encode("utf-8")
    try:
        lock_path.mkdir()
    except FileExistsError as exc:
        raise PostprocessError(
            f"Postprocess lock already exists and requires inspection: {lock_path}"
        ) from exc
    except OSError as exc:
        raise PostprocessError(
            f"Could not acquire postprocess lock {lock_path}: {exc}"
        ) from exc
    try:
        write_owner_file(lock_path, owner_bytes)
    except BaseException as primary:
        secondary: list[tuple[str, BaseException]] = []
        try:
            owner = lock_path / LOCK_OWNER_NAME
            if lexists(owner):
                owner.unlink()
            lock_path.rmdir()
        except BaseException as cleanup_error:
            secondary.append(("lock-acquisition cleanup", cleanup_error))
        raise combined_failure(
            "Could not materialize postprocess lock ownership", primary, secondary
        ) from primary
    lock = TransactionLock(lock_path, token, owner_bytes)
    validate_owned_lock(lock)
    return lock


def release_transaction_lock(lock: TransactionLock) -> None:
    validate_owned_lock(lock)
    owner = lock.path / LOCK_OWNER_NAME
    try:
        owner.unlink()
        lock.path.rmdir()
    except OSError as exc:
        raise PostprocessError(
            f"Could not release postprocess lock {lock.path}: {exc}"
        ) from exc


def create_transaction_root(asset_dir: Path, lock: TransactionLock) -> Path:
    root = asset_dir.parent / f"{transaction_root_prefix(asset_dir)}{lock.token}"
    try:
        root.mkdir()
        write_owner_file(root, lock.owner_bytes)
    except BaseException as primary:
        secondary: list[tuple[str, BaseException]] = []
        try:
            if lexists(root):
                owner = root / LOCK_OWNER_NAME
                if lexists(owner):
                    owner.unlink()
                root.rmdir()
        except BaseException as cleanup_error:
            secondary.append(("transaction-root cleanup", cleanup_error))
        raise combined_failure(
            "Could not create owned postprocess transaction root", primary, secondary
        ) from primary
    validate_owned_transaction_root(root, lock)
    return root


def remove_owned_asset_tree(
    path: Path, expected: dict[str, bytes] | None = None
) -> None:
    assert_normal_directory(path, "owned transaction asset tree")
    if expected is not None and load_assets(path) != expected:
        raise PostprocessError(f"Owned transaction bytes changed before cleanup: {path}")
    shutil.rmtree(path)
    if lexists(path):
        raise PostprocessError(f"Owned transaction tree survived cleanup: {path}")


def remove_empty_transaction_root(root: Path, lock: TransactionLock) -> None:
    validate_owned_transaction_root(root, lock)
    entries = [path.name for path in root.iterdir()]
    if entries != [LOCK_OWNER_NAME]:
        raise PostprocessError(
            f"Transaction root is not empty after cleanup: {root}: {entries}"
        )
    (root / LOCK_OWNER_NAME).unlink()
    root.rmdir()
    if lexists(root):
        raise PostprocessError(f"Transaction root survived cleanup: {root}")


def commit_changes(
    asset_dir: Path,
    original: dict[str, bytes],
    final: dict[str, bytes],
    lock: TransactionLock,
) -> list[str]:
    changed = planned_changes(original, final)
    require_clean_transaction_state(asset_dir, owned_lock=lock)
    transaction_root = create_transaction_root(asset_dir, lock)
    staging = transaction_root / "staging"
    backup = transaction_root / "raw-backup"
    failed = transaction_root / "failed-final"
    require_clean_transaction_state(
        asset_dir, owned_lock=lock, owned_transaction_root=transaction_root
    )

    try:
        shutil.copytree(asset_dir, staging, copy_function=shutil.copy2)
        assert_normal_directory(staging, "owned staging directory")
        for name in changed:
            assert_normal_directory(staging, "owned staging directory")
            target = staging / name
            target_stat = os.lstat(target)
            if is_reparse_point(target, target_stat) or not stat.S_ISREG(
                target_stat.st_mode
            ):
                raise PostprocessError(f"Staged target is not a regular file: {target}")
            target.write_bytes(final[name])

        staged = load_assets(staging)
        if staged != final:
            raise PostprocessError("Staged asset bytes differ from validated final bytes")
        if detect_state(staged) != "final":
            raise PostprocessError("Staged asset set is not in exact final state")
        validate_graph(staged)

        live = load_assets(asset_dir)
        if live != original:
            raise PostprocessError("Live raw assets changed during postprocessing")

        os.replace(asset_dir, backup)
        moved_raw = load_assets(backup)
        if moved_raw != original:
            raise PostprocessError(
                "Raw assets changed during the live-to-backup directory switch"
            )
        os.replace(staging, asset_dir)
        replay = load_assets(asset_dir)
        if replay != final or detect_state(replay) != "final":
            raise PostprocessError("Committed asset set failed exact final replay")
        validate_graph(replay)
        if load_assets(asset_dir) != final:
            raise PostprocessError("Committed assets changed before backup verification")
        if load_assets(backup) != original:
            raise PostprocessError("Raw backup changed before commit finalization")
    except BaseException as primary:
        secondary: list[tuple[str, BaseException]] = []
        try:
            if lexists(backup):
                if load_assets(backup) != original:
                    raise PostprocessError("Raw backup is not exact during rollback")
                if lexists(asset_dir):
                    assert_normal_directory(asset_dir, "failed live asset directory")
                    if lexists(failed):
                        raise PostprocessError(
                            f"Rollback failed-final destination already exists: {failed}"
                        )
                    os.replace(asset_dir, failed)
                os.replace(backup, asset_dir)
                if load_assets(asset_dir) != original:
                    raise PostprocessError("Rollback did not restore exact raw assets")
        except BaseException as rollback_error:
            secondary.append(("raw rollback", rollback_error))

        try:
            if lexists(staging):
                remove_owned_asset_tree(staging)
        except BaseException as staging_error:
            secondary.append(("staging cleanup", staging_error))

        try:
            if lexists(failed):
                failed_bytes = load_assets(failed)
                if failed_bytes == final:
                    if detect_state(failed_bytes) != "final":
                        raise PostprocessError("Failed-final tree has nonfinal state")
                    validate_graph(failed_bytes)
                    remove_owned_asset_tree(failed, final)
        except BaseException as failed_error:
            secondary.append(("failed-final inspection/cleanup", failed_error))

        try:
            if (
                lexists(transaction_root)
                and not lexists(staging)
                and not lexists(backup)
                and not lexists(failed)
            ):
                remove_empty_transaction_root(transaction_root, lock)
        except BaseException as root_error:
            secondary.append(("transaction-root cleanup", root_error))

        if secondary:
            raise combined_failure(
                "Postprocess commit failed and recovery was incomplete",
                primary,
                secondary,
            ) from primary
        raise

    # Commit is now fully verified. Cleanup failure leaves the exact final live
    # tree plus owned transaction evidence and therefore fails closed.
    try:
        remove_owned_asset_tree(backup, original)
        remove_empty_transaction_root(transaction_root, lock)
    except BaseException as cleanup_error:
        raise PostprocessError(
            "Final assets are exact, but verified transaction cleanup failed; "
            f"normal modes will reject the retained evidence: {cleanup_error}"
        ) from cleanup_error

    require_clean_transaction_state(asset_dir, owned_lock=lock)
    return changed


def process_assets(
    args: argparse.Namespace, lock: TransactionLock | None = None
) -> dict[str, object]:
    require_clean_transaction_state(args.assets, owned_lock=lock)
    original = load_assets(args.assets)
    state = detect_state(original)
    if state == "final":
        graph = validate_graph(original)
        return {
            "status": "pass",
            "initial_state": "final",
            "changed_files": 0,
            **graph,
        }

    if args.check_only:
        raise PostprocessError("Assets are in raw state; final state required")

    final = dict(original)
    repair_ids(final)
    localize_annotation_speech(final)
    localize_svg_speech(final)
    final_state = detect_state(final)
    if final_state != "final":
        raise PostprocessError(f"In-memory result is not final: {final_state}")
    graph = validate_graph(final)
    if args.dry_run:
        changed = planned_changes(original, final)
        return {
            "status": "pass",
            "initial_state": "raw",
            "dry_run": True,
            "changed_files": len(changed),
            "changed_names": changed,
            **graph,
        }
    if lock is None:
        raise PostprocessError("Mutating raw assets requires an owned transaction lock")
    changed = commit_changes(args.assets, original, final, lock)

    replay = load_assets(args.assets)
    if detect_state(replay) != "final":
        raise PostprocessError("Disk replay is not in exact final state")
    validate_graph(replay)
    return {
        "status": "pass",
        "initial_state": "raw",
        "changed_files": len(changed),
        "changed_names": changed,
        **graph,
    }


def print_result(result: dict[str, object]) -> None:
    print(json.dumps(result, ensure_ascii=False, sort_keys=True))


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument(
        "--assets",
        type=Path,
        default=Path(__file__).resolve().parents[1]
        / "generated-assets"
        / "prefigure",
    )
    mode = parser.add_mutually_exclusive_group()
    mode.add_argument(
        "--check-only",
        action="store_true",
        help="Require the exact final state and perform no filesystem writes.",
    )
    mode.add_argument(
        "--dry-run",
        action="store_true",
        help=(
            "Transform and validate an exact raw state entirely in memory; "
            "report planned changes and perform no filesystem writes."
        ),
    )
    args = parser.parse_args()

    # Read-only modes and the ordinary already-final no-op path never acquire a
    # lock, create a directory, or update metadata.
    if args.check_only or args.dry_run:
        print_result(process_assets(args))
        return 0
    require_clean_transaction_state(args.assets)
    initial = load_assets(args.assets)
    initial_state = detect_state(initial)
    if initial_state == "final":
        print_result(process_assets(args))
        return 0

    lock = acquire_transaction_lock(args.assets)
    try:
        result = process_assets(args, lock)
    except BaseException as primary:
        try:
            release_transaction_lock(lock)
        except BaseException as release_error:
            raise combined_failure(
                "Postprocess failed and lock release also failed",
                primary,
                [("lock release", release_error)],
            ) from primary
        raise
    try:
        release_transaction_lock(lock)
    except BaseException as release_error:
        raise PostprocessError(
            "Postprocess completed but no success result was emitted because "
            f"the owned lock could not be released: {release_error}"
        ) from release_error
    print_result(result)
    return 0


if __name__ == "__main__":
    try:
        raise SystemExit(main())
    except PostprocessError as exc:
        print(f"POSTPROCESS ERROR: {exc}", file=sys.stderr)
        raise SystemExit(1)
