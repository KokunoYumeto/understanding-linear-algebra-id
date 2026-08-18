"""Close and localize the generated Indonesian HTML accessibility runtime.

This postprocessor is deliberately separate from translation source.  It acts
only on the shipped frozen PreFigure XML/SVG asset tree, the corresponding
HTML copy, the copied Diagcess runtime, and the generated reader theme after a
full ``html-id`` build.  The theme receives one exact responsive layout block
that widens and centers the desktop reader without changing the upstream
mobile breakpoints.  The 22 Chapter 1 Diagcess SVGs omitted by the original
PreTeXt 2.39.0 full-copy path are now part of that tracked frozen tree, so
replay has no ignored or machine-local fixture dependency.

The mutating mode assembles and validates the complete final state in memory
before replacing any file.  Unknown graph structures, unresolved HTML asset
references, unrecognized speech vocabulary, non-Indonesian runtime defaults,
or a changed frozen asset set fail closed.  Normal write failures are rolled
back.  A hostile concurrent writer or a hard process/host failure remains
outside the guarantee; rerun ``--check-only`` after every build and before
packaging.
"""

from __future__ import annotations

import argparse
import copy
import hashlib
import html
import json
import os
import re
import secrets
import sys
import xml.etree.ElementTree as ET
from collections import Counter, OrderedDict
from pathlib import Path


ET.register_namespace("", "http://www.w3.org/2000/svg")
ET.register_namespace("xlink", "http://www.w3.org/1999/xlink")


REPO_ROOT = Path(__file__).resolve().parents[1]
FULL_ASSETS = REPO_ROOT / "generated-assets-id-full" / "prefigure"
HTML_ROOT = REPO_ROOT / "output" / "html-id"
HTML_ASSETS = HTML_ROOT / "generated" / "prefigure"
DIAGCESS_RUNTIME = (
    HTML_ROOT / "_static" / "pretext" / "js" / "diagcess" / "diagcess.js"
)
THEME_CSS = HTML_ROOT / "_static" / "pretext" / "css" / "theme.css"

LAYOUT_CSS_MARKER = b"/* ula-id-readable-layout-v1 */"
LAYOUT_CSS = b"""
/* ula-id-readable-layout-v1 */
@media screen and (min-width: 1200px) {
  body.pretext.book .ptx-page,
  body.pretext.book .ptx-masthead .ptx-banner,
  body.pretext.book .ptx-navbar .ptx-navbar-contents {
    max-width: 1440px;
  }

  body.pretext.book .ptx-main .ptx-content,
  body.pretext.book .ptx-content-footer {
    width: calc(100% - 240px);
    max-width: 960px;
  }

  body.pretext.book .ptx-sidebar.hidden + .ptx-main .ptx-content,
  body.pretext.book .ptx-sidebar.hidden + .ptx-main .ptx-content-footer {
    width: 960px;
    margin-inline: auto;
  }
}
"""

EXPECTED_FULL_ANNOTATIONS = 337
EXPECTED_FULL_SVGS_FINAL = 1063
EXPECTED_FULL_DIAGCESS_FINAL = 337
EXPECTED_FINAL_ASSET_SET_DIGEST = (
    "3c3f244fb9cb6c8d5b4e37b4f25d7ccb65e404df7c2021e11cdbab8706a7ac5b"
)
EXPECTED_FINAL_RUNTIME_DIGEST = (
    "20cbe875b01bb02fce5f5c855f2ea392bb3f81d46fbfc7901f9b289b0c89655a"
)
CHAPTER1_DIAGCESS_NAMES = (
    "pf-1-3-heat-diagcess.svg",
    "pf-2dy0-diagcess.svg",
    "pf-3dz0-diagcess.svg",
    "pf-cooordinates-2d-diagcess.svg",
    "pf-cooordinates-3d-diagcess.svg",
    "pf-empty-4-1-1-a-diagcess.svg",
    "pf-empty-4-1-1-b-diagcess.svg",
    "pf-empty-4-1-1-c-diagcess.svg",
    "pf-empty-4-1-1-d-diagcess.svg",
    "pf-interpolation-0-diagcess.svg",
    "pf-interpolation-1-diagcess.svg",
    "pf-intro-coincident-diagcess.svg",
    "pf-intro-parallel-2-diagcess.svg",
    "pf-plane-int-1-diagcess.svg",
    "pf-plane-int-2-diagcess.svg",
    "pf-plane-int-3-diagcess.svg",
    "pf-plane-simple-diagcess.svg",
    "pf-three-possibilities-1-diagcess.svg",
    "pf-three-possibilities-2-diagcess.svg",
    "pf-three-possibilities-3-diagcess.svg",
    "pf-traffic-a-diagcess.svg",
    "pf-traffic-b-diagcess.svg",
)
EXPECTED_HTML_CHEMACCESS_INSTANCES = 527
EXPECTED_HTML_CHEMACCESS_UNIQUE = 290
EXPECTED_SEMANTIC_SPEECH_FINAL = 6973
EXPECTED_SEMANTIC_PREFIX_FINAL = 1428

VISUAL_ID_RENAMES = {
    "pf-det-orientation-a-diagcess.svg": {
        "pf-det-orientation-a-__g-0": "pf-det-orientation-a-v",
        "pf-det-orientation-a-__g-1": "pf-det-orientation-a-w",
    },
    "pf-det-orientation-b-diagcess.svg": {
        "pf-det-orientation-b-__g-0": "pf-det-orientation-b-v",
        "pf-det-orientation-b-__g-1": "pf-det-orientation-b-w",
    },
    "pf-eigen-3d-saddle-a-diagcess.svg": {
        "pf-eigen-3d-saddle-a-axis-labels":
            "pf-eigen-3d-saddle-a-axes-labels",
    },
    "pf-eigen-3d-saddle-c-diagcess.svg": {
        "pf-eigen-3d-saddle-c-axis-labels":
            "pf-eigen-3d-saddle-c-axes-labels",
    },
    "pf-eigen-3d-saddle-d-diagcess.svg": {
        "pf-eigen-3d-saddle-d-axis-labels":
            "pf-eigen-3d-saddle-d-axes-labels",
    },
    "pf-eigen-3d-saddle-e-diagcess.svg": {
        "pf-eigen-3d-saddle-e-axis-labels":
            "pf-eigen-3d-saddle-e-axes-labels",
    },
}

VISUAL_WRAPPER_ALIASES = {
    "pf-eigen-phase-saddle-a-diagcess.svg": (
        "pf-eigen-phase-saddle-a-grid",
        "pf-eigen-phase-saddle-a-axes",
    ),
    "pf-ex-dynam-sol-c-a-diagcess.svg": (
        "pf-ex-dynam-sol-c-a-grid",
        "pf-ex-dynam-sol-c-a-axes",
    ),
}

VISUAL_DUPLICATE_RENAMES = {
    "pf-ex-basis-3-2-diagcess.svg": (
        "pf-ex-basis-3-2-grid",
        "g",
        "pf-ex-basis-3-2-coordinate-grid",
    ),
}

GRAPH_TEXT_REPAIRS = {
    "pf-eigen-3d-species-annotations.xml": (
        "pf-eigen-3d-species-yp-jp-label",
        "pf-eigen-3d-species-yp-ap-label",
        3,
    ),
}

REDUNDANT_PASSIVE_ALIASES = {
    "pf-line-param-annotations.xml": ("pf-line-param-w", 4),
}

AUTO_ANNOTATION_SPEECH = OrderedDict(
    (
        (
            "The coordinate grid and axes",
            "Kisi koordinat dan sepasang sumbu koordinat",
        ),
        ("The coordinate grid", "Kisi koordinat"),
        ("The coordinate axes", "Sepasang sumbu koordinat"),
    )
)

PREFIX_TRANSLATIONS = {
    "Base": "Basis",
    "Choice Quantity": "Kuantitas pilihan",
    "Exponent": "Eksponen",
    "Overscript": "Aksen atas",
    "Radicand": "Radikan",
    "Selection Quantity": "Kuantitas seleksi",
    "Subscript": "Subskrip",
}
FINAL_PREFIXES = set(PREFIX_TRANSLATIONS.values())

ATTRIBUTE_RE = re.compile(
    r'(?P<lead>\b(?:data-semantic-speech|data-semantic-prefix)=")'
    r'(?P<value>[^"]*)"'
)
SPEECH2_RE = re.compile(r'(?P<lead>\bspeech2=")(?P<value>[^"]*)"')
HTML_SRC_RE = re.compile(
    r'data-src="generated/prefigure/(?P<name>[^"]+-diagcess\.svg)"'
)
HTML_CML_RE = re.compile(
    r'data-cml="generated/prefigure/(?P<name>[^"]+-annotations\.xml)"'
)

FINAL_WORDS = {
    "akhir",
    "akar",
    "aksen",
    "atas",
    "atau",
    "baris",
    "baru",
    "basis",
    "berisi",
    "binomial",
    "buka",
    "dari",
    "dibagi",
    "dengan",
    "eksponen",
    "garis",
    "himpunan",
    "kaligrafis",
    "kali",
    "kapital",
    "koma",
    "kolom",
    "kuantitas",
    "kubik",
    "kuadrat",
    "kurang",
    "kurawal",
    "kurung",
    "lambda",
    "lurus",
    "matriks",
    "miring",
    "minus",
    "mulai",
    "mutlak",
    "negatif",
    "nilai",
    "nol",
    "pangkat",
    "pilihan",
    "radikan",
    "ruang",
    "sama",
    "seleksi",
    "siku",
    "subskrip",
    "tambah",
    "tebal",
    "tegak",
    "teta",
    "titik",
    "topi",
    "tutup",
    "vertikal",
}


class AccessibilityError(RuntimeError):
    """Raised when the generated accessibility surface is not admissible."""


def sha256(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def local_name(tag: str) -> str:
    return tag.rsplit("}", 1)[-1]


def text_of(element: ET.Element | None) -> str:
    return "" if element is None else (element.text or "").strip()


def parse_xml(data: bytes, name: str) -> ET.Element:
    try:
        return ET.fromstring(data)
    except ET.ParseError as exc:
        raise AccessibilityError(f"Malformed XML/SVG {name}: {exc}") from exc


def serialize_xml(root: ET.Element) -> bytes:
    return ET.tostring(root, encoding="utf-8", short_empty_elements=True) + b"\n"


def annotations(root: ET.Element, name: str) -> list[ET.Element]:
    container = root.find("./annotations")
    if container is None:
        raise AccessibilityError(f"{name} lacks /diagram/annotations")
    return list(container.findall("annotation"))


def parent_id(annotation: ET.Element) -> str:
    parents = annotation.find("parents")
    if parents is None or not list(parents):
        return ""
    return text_of(list(parents)[0])


def first_surface(annotation: ET.Element, name: str) -> tuple[str, str]:
    children = list(annotation)
    if not children:
        raise AccessibilityError(f"Empty annotation in {name}")
    return local_name(children[0].tag), text_of(children[0])


def runtime_key(annotation: ET.Element, name: str) -> tuple[str, str]:
    kind, visual_id = first_surface(annotation, name)
    return visual_id, parent_id(annotation) if kind in {"active", "atom"} else ""


def section_projection(annotation: ET.Element, section_name: str) -> list[list[str]]:
    section = annotation.find(section_name)
    if section is None:
        return []
    return [[local_name(node.tag), text_of(node)] for node in list(section)]


def annotation_projection(annotation: ET.Element, name: str) -> dict[str, object]:
    kind, visual_id = first_surface(annotation, name)
    return {
        "first": [kind, visual_id],
        "parent": parent_id(annotation),
        "position": text_of(annotation.find("position")),
        "speech2": annotation.get("speech2", ""),
        "children": section_projection(annotation, "children"),
        "components": section_projection(annotation, "components"),
        "parents": section_projection(annotation, "parents"),
    }


def effective_runtime_projection(root: ET.Element, name: str) -> list[object]:
    """Model Diagcess's effective last-write-wins runtime map."""
    effective: OrderedDict[tuple[str, str], dict[str, object]] = OrderedDict()
    for annotation in annotations(root, name):
        effective[runtime_key(annotation, name)] = annotation_projection(annotation, name)
    return [([key[0], key[1]], value) for key, value in effective.items()]


def load_svg_xml(directory: Path, label: str) -> dict[str, bytes]:
    if not directory.is_dir() or directory.is_symlink():
        raise AccessibilityError(f"Missing or linked {label}: {directory}")
    result: dict[str, bytes] = {}
    for path in sorted(directory.iterdir(), key=lambda item: item.name):
        if path.is_symlink():
            raise AccessibilityError(f"Linked entry in {label}: {path}")
        if path.is_file() and path.suffix.lower() in {".svg", ".xml"}:
            result[path.name] = path.read_bytes()
    return result


def asset_set_digest(data: dict[str, bytes]) -> str:
    payload = json.dumps(
        [(name, sha256(data[name])) for name in sorted(data)],
        separators=(",", ":"),
    ).encode("utf-8")
    return sha256(payload)


def source_bound_speech(data: dict[str, bytes]) -> Counter[str]:
    excluded = set(AUTO_ANNOTATION_SPEECH) | set(AUTO_ANNOTATION_SPEECH.values())
    values: Counter[str] = Counter()
    for name, payload in data.items():
        if not name.endswith("-annotations.xml"):
            continue
        root = parse_xml(payload, name)
        for annotation in annotations(root, name):
            value = annotation.get("speech2")
            if value and value not in excluded:
                values[value] += 1
    return values


def svg_geometry_projection(payload: bytes, name: str) -> list[object]:
    """Project rendered geometry while ignoring IDs and empty alias wrappers."""
    root = parse_xml(payload, name)
    ignored = {
        "id",
        "lang",
        "{http://www.w3.org/XML/1998/namespace}lang",
        "data-semantic-speech",
        "data-semantic-prefix",
    }
    projection: list[object] = []
    for node in root.iter():
        attributes = sorted(
            (key, value) for key, value in node.attrib.items() if key not in ignored
        )
        kind = local_name(node.tag)
        if kind == "g" and not attributes:
            continue
        projection.append([kind, attributes, (node.text or "").strip()])
    return projection


def repair_visual_surfaces(data: dict[str, bytes]) -> tuple[int, int, int, int, int]:
    renamed = 0
    wrappers = 0
    graph_text = 0
    duplicates_disambiguated = 0
    passive_aliases_removed = 0

    for name, (duplicate_id, unwanted_kind, replacement_id) in (
        VISUAL_DUPLICATE_RENAMES.items()
    ):
        if name not in data:
            raise AccessibilityError(f"Missing SVG requiring duplicate repair: {name}")
        before = data[name]
        root = parse_xml(before, name)
        duplicates = [
            node for node in root.iter() if node.get("id") == duplicate_id
        ]
        replacements = [
            node for node in root.iter() if node.get("id") == replacement_id
        ]
        unwanted = [node for node in duplicates if local_name(node.tag) == unwanted_kind]
        if len(duplicates) == 2 and len(unwanted) == 1 and not replacements:
            unwanted[0].set("id", replacement_id)
            duplicates_disambiguated += 1
        elif len(duplicates) == 1 and not unwanted and len(replacements) == 1:
            pass
        else:
            raise AccessibilityError(
                f"Unexpected duplicate visual state in {name}: "
                f"duplicates={len(duplicates)}, unwanted={len(unwanted)}, "
                f"replacement={len(replacements)}"
            )
        final = serialize_xml(root)
        if svg_geometry_projection(before, name) != svg_geometry_projection(final, name):
            raise AccessibilityError(f"Duplicate ID repair changed SVG geometry: {name}")
        data[name] = final

    for name, mappings in VISUAL_ID_RENAMES.items():
        if name not in data:
            raise AccessibilityError(f"Missing SVG requiring ID repair: {name}")
        before = data[name]
        root = parse_xml(before, name)
        by_id: dict[str, list[ET.Element]] = {}
        for node in root.iter():
            if "id" in node.attrib:
                by_id.setdefault(node.attrib["id"], []).append(node)
        for old, new in mappings.items():
            old_nodes = by_id.get(old, [])
            new_nodes = by_id.get(new, [])
            if len(old_nodes) == 1 and not new_nodes:
                old_nodes[0].set("id", new)
                renamed += 1
            elif not old_nodes and len(new_nodes) == 1:
                continue
            else:
                raise AccessibilityError(
                    f"Unexpected visual ID state in {name}: {old!r}->{new!r}; "
                    f"old={len(old_nodes)}, new={len(new_nodes)}"
                )
        final = serialize_xml(root)
        if svg_geometry_projection(before, name) != svg_geometry_projection(final, name):
            raise AccessibilityError(f"ID repair changed SVG geometry: {name}")
        data[name] = final

    for name, (surface_id, alias_id) in VISUAL_WRAPPER_ALIASES.items():
        if name not in data:
            raise AccessibilityError(f"Missing SVG requiring wrapper alias: {name}")
        before = data[name]
        root = parse_xml(before, name)
        parents: dict[ET.Element, ET.Element] = {}
        by_id: dict[str, list[ET.Element]] = {}
        for parent in root.iter():
            for child in list(parent):
                parents[child] = parent
            if "id" in parent.attrib:
                by_id.setdefault(parent.attrib["id"], []).append(parent)
        surfaces = by_id.get(surface_id, [])
        aliases = by_id.get(alias_id, [])
        surface = surfaces[0] if len(surfaces) == 1 else None
        if len(surfaces) == 1 and not aliases:
            assert surface is not None
            parent = parents.get(surface)
            if parent is None:
                raise AccessibilityError(
                    f"Cannot wrap root SVG surface {surface_id} in {name}"
                )
            index = list(parent).index(surface)
            wrapper = ET.Element("{http://www.w3.org/2000/svg}g", {"id": alias_id})
            parent.remove(surface)
            wrapper.append(surface)
            parent.insert(index, wrapper)
            wrappers += 1
        elif len(surfaces) == 1 and len(aliases) == 1:
            alias = aliases[0]
            assert surface is not None
            if surface not in list(alias):
                raise AccessibilityError(
                    f"Existing alias does not wrap {surface_id} in {name}"
                )
            continue
        else:
            raise AccessibilityError(
                f"Unexpected wrapper-alias state in {name}: "
                f"surface={len(surfaces)}, alias={len(aliases)}"
            )
        final = serialize_xml(root)
        if svg_geometry_projection(before, name) != svg_geometry_projection(final, name):
            raise AccessibilityError(f"Wrapper alias changed SVG geometry: {name}")
        data[name] = final

    for name, (old, new, expected_count) in GRAPH_TEXT_REPAIRS.items():
        if name not in data:
            raise AccessibilityError(f"Missing annotation graph requiring repair: {name}")
        payload = data[name]
        old_count = payload.count(old.encode("utf-8"))
        new_count = payload.count(new.encode("utf-8"))
        if (old_count, new_count) == (expected_count, 0):
            data[name] = payload.replace(old.encode("utf-8"), new.encode("utf-8"))
            graph_text += expected_count
        elif (old_count, new_count) != (0, expected_count):
            raise AccessibilityError(
                f"Unexpected graph-text repair state in {name}: "
                f"old={old_count}, new={new_count}"
            )

    for name, (visual_id, expected_count) in REDUNDANT_PASSIVE_ALIASES.items():
        if name not in data:
            raise AccessibilityError(f"Missing passive-alias graph: {name}")
        root = parse_xml(data[name], name)
        container = root.find("./annotations")
        assert container is not None
        matching = []
        active = []
        for node in list(container.findall("annotation")):
            kind, observed_id = first_surface(node, name)
            if observed_id != visual_id:
                continue
            if kind == "passive":
                matching.append(node)
            elif kind == "active":
                active.append(node)
        if len(matching) == expected_count and len(active) == 1:
            for node in matching:
                if node.get("speech2") or node.find("children") is not None or (
                    node.find("components") is not None
                ):
                    raise AccessibilityError(
                        f"Passive alias carries semantic content in {name}: {visual_id}"
                    )
                container.remove(node)
                passive_aliases_removed += 1
            data[name] = serialize_xml(root)
        elif not matching and len(active) == 1:
            pass
        else:
            raise AccessibilityError(
                f"Unexpected passive-alias state in {name}: "
                f"passive={len(matching)}, active={len(active)}"
            )
    return (
        renamed,
        wrappers,
        graph_text,
        duplicates_disambiguated,
        passive_aliases_removed,
    )


def repair_duplicate_runtime_ids(data: dict[str, bytes]) -> tuple[int, int, int]:
    repaired_files = 0
    collapsed_nodes = 0
    contextual_ids = 0
    for name in sorted(key for key in data if key.endswith("-annotations.xml")):
        root = parse_xml(data[name], name)
        container = root.find("./annotations")
        assert container is not None
        before_projection = effective_runtime_projection(root, name)
        nodes = list(container.findall("annotation"))
        grouped: OrderedDict[tuple[str, str], list[ET.Element]] = OrderedDict()
        for node in nodes:
            grouped.setdefault(runtime_key(node, name), []).append(node)

        changed = False
        for _key, group in grouped.items():
            if len(group) < 2:
                continue
            first_index = list(container).index(group[0])
            replacement = copy.deepcopy(group[-1])
            for node in group:
                container.remove(node)
            container.insert(first_index, replacement)
            collapsed_nodes += len(group) - 1
            changed = True

        seen: set[str] = set()
        for node in list(container.findall("annotation")):
            annotation_id = node.get("id", "")
            if not annotation_id:
                raise AccessibilityError(f"Blank annotation id in {name}")
            if annotation_id in seen:
                suffix = parent_id(node) or first_surface(node, name)[0]
                candidate = f"{annotation_id}--ctx--{suffix}"
                index = 2
                while candidate in seen:
                    candidate = f"{annotation_id}--ctx--{suffix}--{index}"
                    index += 1
                node.set("id", candidate)
                annotation_id = candidate
                contextual_ids += 1
                changed = True
            seen.add(annotation_id)

        after_projection = effective_runtime_projection(root, name)
        if before_projection != after_projection:
            raise AccessibilityError(
                f"Duplicate repair changed the effective Diagcess projection: {name}"
            )
        if changed:
            data[name] = serialize_xml(root)
            repaired_files += 1
    return repaired_files, collapsed_nodes, contextual_ids


def translate_semantic_speech(value: str) -> str:
    result = html.unescape(value)
    direct = (
        ("StartBinomialOrMatrix", "mulai matriks"),
        ("EndBinomialOrMatrix", "akhir matriks"),
        ("StartAbsoluteValue", "nilai mutlak dari"),
        ("EndAbsoluteValue", ""),
        ("StartRoot", "akar kuadrat dari"),
        ("EndRoot", ""),
        ("StartSet", "himpunan berisi"),
        ("EndSet", ""),
        ("ModifyingAbove", ""),
        ("With caret", "dengan topi"),
        ("left parenthesis", "buka kurung"),
        ("right parenthesis", "tutup kurung"),
        ("left bracket", "buka kurung siku"),
        ("right bracket", "tutup kurung siku"),
        ("left brace", "buka kurung kurawal"),
        ("right brace", "tutup kurung kurawal"),
        ("divided by", "dibagi"),
        ("up tack", "tegak lurus"),
        ("vertical bar", "garis vertikal"),
        ("overbar", "garis atas"),
        ("Superscript", "pangkat"),
        ("Subscript", "subskrip"),
        ("Baseline", ""),
        ("Choice Quantity", "kuantitas pilihan"),
        ("Selection Quantity", "kuantitas seleksi"),
        ("Choose", "baris baru"),
        ("squared", "kuadrat"),
        ("cubed", "kubik"),
        ("negative", "negatif"),
        ("hyphen", "negatif"),
        ("times", "kali"),
        ("equals", "sama dengan"),
        ("plus", "tambah"),
        ("minus", "minus"),
        ("comma", "koma"),
        ("slash", "garis miring"),
        ("dot", "titik"),
        ("theta", "teta"),
        ("lamda", "lambda"),
        ("caret", "topi"),
        ("Col", "kolom"),
        ("Nul", "ruang nol"),
    )
    for old, new in direct:
        result = result.replace(old, new)
    result = re.sub(r"\bscript upper ([A-Z])\b", r"\1 kaligrafis", result)
    result = re.sub(r"\bupper ([A-Z])\b", r"\1 kapital", result)
    result = re.sub(r"\bbold ([a-z])\b", r"\1 tebal", result)
    result = re.sub(r"\bof\b", "dari", result)
    result = re.sub(r"\bbar\b", "garis atas", result)
    result = re.sub(r"\s+", " ", result).strip()
    return result


def validate_final_speech(value: str, name: str) -> None:
    for token in re.findall(r"[A-Za-z]+", value):
        if len(token) == 1:
            continue
        if token.lower() not in FINAL_WORDS:
            raise AccessibilityError(
                f"Unlocalized or unknown semantic speech token {token!r} "
                f"in {name}: {value!r}"
            )


def add_language_attributes(text: str, root_name: str, name: str) -> str:
    match = re.search(rf"<{root_name}\b(?P<attrs>[^>]*)>", text, re.DOTALL)
    if match is None:
        raise AccessibilityError(f"Missing <{root_name}> root in {name}")
    attrs = match.group("attrs")
    existing_lang = re.search(r'(?<!:)\blang="([^"]*)"', attrs)
    existing_xml_lang = re.search(r'\bxml:lang="([^"]*)"', attrs)
    for found in (existing_lang, existing_xml_lang):
        if found is not None and found.group(1) != "id-ID":
            raise AccessibilityError(
                f"Unexpected language {found.group(1)!r} in {name}"
            )
    addition = ""
    if existing_lang is None:
        addition += ' lang="id-ID"'
    if existing_xml_lang is None:
        addition += ' xml:lang="id-ID"'
    if not addition:
        return text
    return text[: match.end() - 1] + addition + text[match.end() - 1 :]


def localize_annotation_payload(payload: bytes, name: str) -> tuple[bytes, int]:
    text = payload.decode("utf-8")
    changed = 0

    def replace_speech(match: re.Match[str]) -> str:
        nonlocal changed
        raw = html.unescape(match.group("value"))
        final = AUTO_ANNOTATION_SPEECH.get(raw, raw)
        if final != raw:
            changed += 1
        return match.group("lead") + html.escape(final, quote=True) + '"'

    text = SPEECH2_RE.sub(replace_speech, text)
    text = add_language_attributes(text, "diagram", name)
    return text.encode("utf-8"), changed


def normalize_svg_surface(text: str) -> str:
    text = ATTRIBUTE_RE.sub(lambda match: match.group("lead") + "__SPEECH__\"", text)
    text = re.sub(r'\s+(?:xml:)?lang="id-ID"', "", text)
    return text


def localize_svg_payload(payload: bytes, name: str) -> tuple[bytes, int, int]:
    raw_text = payload.decode("utf-8")
    speech_count = 0
    prefix_count = 0

    def replace_attribute(match: re.Match[str]) -> str:
        nonlocal speech_count, prefix_count
        lead = match.group("lead")
        raw = html.unescape(match.group("value"))
        if "data-semantic-prefix" in lead:
            final = PREFIX_TRANSLATIONS.get(raw, raw)
            if final not in FINAL_PREFIXES:
                raise AccessibilityError(
                    f"Unknown semantic prefix in {name}: {raw!r}"
                )
            prefix_count += 1
        else:
            final = translate_semantic_speech(raw)
            validate_final_speech(final, name)
            speech_count += 1
        return lead + html.escape(final, quote=True) + '"'

    final_text = ATTRIBUTE_RE.sub(replace_attribute, raw_text)
    final_text = add_language_attributes(final_text, "svg", name)
    if normalize_svg_surface(raw_text) != normalize_svg_surface(final_text):
        raise AccessibilityError(f"Speech localization changed SVG geometry: {name}")
    return final_text.encode("utf-8"), speech_count, prefix_count


def localize_all(data: dict[str, bytes]) -> tuple[int, int, int, int]:
    annotation_replacements = 0
    svg_speech = 0
    svg_prefix = 0
    changed_files = 0
    for name in sorted(data):
        payload = data[name]
        if name.endswith("-annotations.xml"):
            final, changed = localize_annotation_payload(payload, name)
            annotation_replacements += changed
        elif name.endswith(".svg"):
            final, speeches, prefixes = localize_svg_payload(payload, name)
            svg_speech += speeches
            svg_prefix += prefixes
        else:
            continue
        if final != payload:
            data[name] = final
            changed_files += 1
    return annotation_replacements, svg_speech, svg_prefix, changed_files


def html_references() -> tuple[list[str], list[str]]:
    if not HTML_ROOT.is_dir():
        raise AccessibilityError(f"Missing HTML root: {HTML_ROOT}")
    sources: list[str] = []
    annotations_list: list[str] = []
    for path in sorted(HTML_ROOT.rglob("*.html")):
        text = path.read_text(encoding="utf-8")
        sources.extend(match.group("name") for match in HTML_SRC_RE.finditer(text))
        annotations_list.extend(
            match.group("name") for match in HTML_CML_RE.finditer(text)
        )
    if len(sources) != EXPECTED_HTML_CHEMACCESS_INSTANCES:
        raise AccessibilityError(
            f"Expected {EXPECTED_HTML_CHEMACCESS_INSTANCES} data-src references; "
            f"found {len(sources)}"
        )
    if len(annotations_list) != EXPECTED_HTML_CHEMACCESS_INSTANCES:
        raise AccessibilityError(
            f"Expected {EXPECTED_HTML_CHEMACCESS_INSTANCES} data-cml references; "
            f"found {len(annotations_list)}"
        )
    if len(set(sources)) != EXPECTED_HTML_CHEMACCESS_UNIQUE:
        raise AccessibilityError(
            f"Expected {EXPECTED_HTML_CHEMACCESS_UNIQUE} unique Diagcess references; "
            f"found {len(set(sources))}"
        )
    if len(set(annotations_list)) != EXPECTED_HTML_CHEMACCESS_UNIQUE:
        raise AccessibilityError(
            f"Expected {EXPECTED_HTML_CHEMACCESS_UNIQUE} unique annotation references; "
            f"found {len(set(annotations_list))}"
        )
    paired = Counter(zip(sources, annotations_list))
    if any(
        source.removesuffix("-diagcess.svg")
        != cml.removesuffix("-annotations.xml")
        for source, cml in paired
    ):
        raise AccessibilityError("HTML contains a mismatched Diagcess/CML pair")
    return sources, annotations_list


def validate_graphs(data: dict[str, bytes]) -> dict[str, int]:
    annotation_files = sorted(
        name for name in data if name.endswith("-annotations.xml")
    )
    if len(annotation_files) != EXPECTED_FULL_ANNOTATIONS:
        raise AccessibilityError(
            f"Expected {EXPECTED_FULL_ANNOTATIONS} annotation files; "
            f"found {len(annotation_files)}"
        )
    reference_count = 0
    annotation_count = 0
    runtime_keys: set[tuple[str, str, str]] = set()
    for name in annotation_files:
        base = name.removesuffix("-annotations.xml")
        svg_name = f"{base}-diagcess.svg"
        if svg_name not in data:
            raise AccessibilityError(f"Missing Diagcess peer for {name}")
        root = parse_xml(data[name], name)
        nodes = annotations(root, name)
        annotation_count += len(nodes)
        ids = [node.get("id", "") for node in nodes]
        if not all(ids) or len(ids) != len(set(ids)):
            raise AccessibilityError(f"Nonunique annotation IDs in {name}")

        runtime_targets: dict[str, list[tuple[str, str, str]]] = {}
        for node in nodes:
            kind, visual_id = first_surface(node, name)
            key = runtime_key(node, name)
            global_key = (name, key[0], key[1])
            if global_key in runtime_keys:
                raise AccessibilityError(
                    f"Diagcess runtime-key collision in {name}: {key!r}"
                )
            runtime_keys.add(global_key)
            runtime_targets.setdefault(visual_id, []).append(
                (kind, parent_id(node), node.get("id", ""))
            )

        svg = parse_xml(data[svg_name], svg_name)
        svg_elements: dict[str, list[ET.Element]] = {}
        svg_parents: dict[ET.Element, ET.Element] = {}
        for parent in svg.iter():
            for child in list(parent):
                svg_parents[child] = parent
            if "id" in parent.attrib:
                svg_elements.setdefault(parent.attrib["id"], []).append(parent)

        def nested_single_surface(value: str) -> bool:
            """Accept PreFigure's wrapper/child duplicate ID as one surface."""
            elements = svg_elements.get(value, [])
            if len(elements) == 1:
                return True
            if not elements:
                return False
            for index, element in enumerate(elements):
                ancestors: set[ET.Element] = set()
                current = element
                while current in svg_parents:
                    current = svg_parents[current]
                    ancestors.add(current)
                for other in elements[index + 1 :]:
                    other_ancestors: set[ET.Element] = set()
                    current = other
                    while current in svg_parents:
                        current = svg_parents[current]
                        other_ancestors.add(current)
                    if other not in ancestors and element not in other_ancestors:
                        return False
            return True

        for node in nodes:
            kind, visual_id = first_surface(node, name)
            if kind in {"active", "passive", "atom", "bond"}:
                if not nested_single_surface(visual_id):
                    raise AccessibilityError(
                        f"Visual target {visual_id} in {name} occurs "
                        f"{len(svg_elements.get(visual_id, []))} non-nested times"
                    )
            elif len(svg_elements.get(visual_id, [])) > 1 and not nested_single_surface(
                visual_id
            ):
                raise AccessibilityError(
                    f"Composite target {visual_id} in {name} is duplicated"
                )
            elif not svg_elements.get(visual_id) and not (
                node.find("children") is not None
                or node.find("components") is not None
            ):
                raise AccessibilityError(
                    f"Composite target {visual_id} in {name} has no surface"
                )

            owner = visual_id
            for section_name in ("children", "components", "parents"):
                section = node.find(section_name)
                if section is None:
                    continue
                for reference in list(section):
                    reference_count += 1
                    value = text_of(reference)
                    candidates = runtime_targets.get(value, [])
                    if len(candidates) == 1:
                        continue
                    if len(candidates) > 1:
                        contextual = [item for item in candidates if item[1] == owner]
                        if len(contextual) == 1:
                            continue
                        raise AccessibilityError(
                            f"Ambiguous graph reference {value!r} in {name}; "
                            f"owner={owner!r}, candidates={candidates!r}"
                        )
                    if not nested_single_surface(value):
                        raise AccessibilityError(
                            f"Unresolved graph reference {value!r} in {name}"
                        )
    return {
        "annotation_files": len(annotation_files),
        "annotations": annotation_count,
        "graph_references": reference_count,
        "runtime_keys": len(runtime_keys),
    }


def validate_language_and_counts(data: dict[str, bytes]) -> dict[str, int]:
    svg_count = sum(name.endswith(".svg") for name in data)
    diagcess_count = sum(name.endswith("-diagcess.svg") for name in data)
    if svg_count != EXPECTED_FULL_SVGS_FINAL:
        raise AccessibilityError(
            f"Expected {EXPECTED_FULL_SVGS_FINAL} final SVGs; found {svg_count}"
        )
    if diagcess_count != EXPECTED_FULL_DIAGCESS_FINAL:
        raise AccessibilityError(
            f"Expected {EXPECTED_FULL_DIAGCESS_FINAL} final Diagcess SVGs; "
            f"found {diagcess_count}"
        )
    speech_count = 0
    prefix_count = 0
    auto_english = 0
    blank_speech2 = 0
    for name, payload in data.items():
        root = parse_xml(payload, name)
        if root.get("lang") != "id-ID":
            raise AccessibilityError(f"Missing lang=id-ID in {name}")
        xml_lang = root.get("{http://www.w3.org/XML/1998/namespace}lang")
        if xml_lang != "id-ID":
            raise AccessibilityError(f"Missing xml:lang=id-ID in {name}")
        if name.endswith("-annotations.xml"):
            for annotation in annotations(root, name):
                if "speech2" in annotation.attrib:
                    value = annotation.get("speech2", "")
                    blank_speech2 += int(not value.strip())
                    auto_english += int(value in AUTO_ANNOTATION_SPEECH)
        elif name.endswith(".svg"):
            for node in root.iter():
                if "data-semantic-speech" in node.attrib:
                    value = node.attrib["data-semantic-speech"]
                    validate_final_speech(value, name)
                    speech_count += 1
                if "data-semantic-prefix" in node.attrib:
                    if node.attrib["data-semantic-prefix"] not in FINAL_PREFIXES:
                        raise AccessibilityError(
                            f"Unlocalized semantic prefix in {name}: "
                            f"{node.attrib['data-semantic-prefix']!r}"
                        )
                    prefix_count += 1
    if auto_english:
        raise AccessibilityError(
            f"Found {auto_english} English generated annotation speech values"
        )
    if blank_speech2:
        raise AccessibilityError(f"Found {blank_speech2} blank speech2 values")
    if speech_count != EXPECTED_SEMANTIC_SPEECH_FINAL:
        raise AccessibilityError(
            f"Expected {EXPECTED_SEMANTIC_SPEECH_FINAL} semantic speech values; "
            f"found {speech_count}"
        )
    if prefix_count != EXPECTED_SEMANTIC_PREFIX_FINAL:
        raise AccessibilityError(
            f"Expected {EXPECTED_SEMANTIC_PREFIX_FINAL} semantic prefixes; "
            f"found {prefix_count}"
        )
    return {
        "svgs": svg_count,
        "diagcess_svgs": diagcess_count,
        "semantic_speech": speech_count,
        "semantic_prefixes": prefix_count,
        "blank_speech2": blank_speech2,
        "english_default_speech2": auto_english,
    }


def final_runtime_bytes(current: bytes) -> bytes:
    text = current.decode("utf-8")
    raw = 'VOICE_LANG:"en",ACTIVE_LANG:"en"'
    final = 'VOICE_LANG:"id-ID",ACTIVE_LANG:"id-ID"'
    raw_count = text.count(raw)
    final_count = text.count(final)
    if (raw_count, final_count) == (1, 0):
        text = text.replace(raw, final)
    elif (raw_count, final_count) != (0, 1):
        raise AccessibilityError(
            "Diagcess runtime language state is neither exact raw nor exact final: "
            f"raw={raw_count}, final={final_count}"
        )
    return text.encode("utf-8")


def build_final_state() -> tuple[dict[str, bytes], bytes, dict[str, object]]:
    current = load_svg_xml(FULL_ASSETS, "full generated asset tree")
    output = load_svg_xml(HTML_ASSETS, "HTML generated asset tree")
    before_svg = sum(name.endswith(".svg") for name in current)
    before_diag = sum(name.endswith("-diagcess.svg") for name in current)
    if (before_svg, before_diag) != (
        EXPECTED_FULL_SVGS_FINAL,
        EXPECTED_FULL_DIAGCESS_FINAL,
    ):
        raise AccessibilityError(
            f"Unexpected full asset state: SVG={before_svg}, Diagcess={before_diag}"
        )
    missing_chapter1 = sorted(set(CHAPTER1_DIAGCESS_NAMES) - set(current))
    if missing_chapter1:
        raise AccessibilityError(
            f"Tracked Chapter 1 Diagcess closure is incomplete: {missing_chapter1}"
        )
    if set(current) != set(output):
        generated_only = sorted(set(current) - set(output))
        output_only = sorted(set(output) - set(current))
        raise AccessibilityError(
            "Generated and HTML SVG/XML sets diverge before repair: "
            f"generated_only={generated_only}, output_only={output_only}"
        )
    mismatched = [name for name in current if current[name] != output[name]]
    if mismatched:
        raise AccessibilityError(
            "Generated and HTML assets differ before repair: "
            + ", ".join(sorted(mismatched)[:20])
        )

    author_speech_before = source_bound_speech(current)
    staged = dict(current)
    (
        visual_ids,
        visual_wrappers,
        graph_text_repairs,
        visual_duplicates,
        passive_aliases_removed,
    ) = repair_visual_surfaces(staged)
    repaired_files, collapsed_nodes, contextual_ids = repair_duplicate_runtime_ids(staged)
    annotation_replacements, semantic_speech, semantic_prefixes, localized_files = (
        localize_all(staged)
    )
    if source_bound_speech(staged) != author_speech_before:
        raise AccessibilityError("Repair changed Indonesian source-bound annotation speech")

    sources, cml = html_references()
    missing_sources = sorted(set(sources) - set(staged))
    missing_cml = sorted(set(cml) - set(staged))
    if missing_sources or missing_cml:
        raise AccessibilityError(
            f"Unresolved HTML accessibility assets: src={missing_sources}, "
            f"cml={missing_cml}"
        )
    graph = validate_graphs(staged)
    language = validate_language_and_counts(staged)
    final_asset_digest = asset_set_digest(staged)
    if final_asset_digest != EXPECTED_FINAL_ASSET_SET_DIGEST:
        raise AccessibilityError(
            "Frozen final asset-set fingerprint changed: " + final_asset_digest
        )

    if not DIAGCESS_RUNTIME.is_file() or DIAGCESS_RUNTIME.is_symlink():
        raise AccessibilityError(f"Missing or linked Diagcess runtime: {DIAGCESS_RUNTIME}")
    runtime = final_runtime_bytes(DIAGCESS_RUNTIME.read_bytes())
    final_runtime_digest = sha256(runtime)
    if final_runtime_digest != EXPECTED_FINAL_RUNTIME_DIGEST:
        raise AccessibilityError(
            "Frozen final Diagcess runtime fingerprint changed: "
            + final_runtime_digest
        )
    evidence: dict[str, object] = {
        "chapter1_diagcess_shipped": len(CHAPTER1_DIAGCESS_NAMES),
        "chapter1_authority": "tracked full generated asset tree",
        "visual_ids_repaired": visual_ids,
        "visual_wrappers_added": visual_wrappers,
        "graph_text_replacements": graph_text_repairs,
        "visual_duplicate_ids_disambiguated": visual_duplicates,
        "redundant_passive_aliases_removed": passive_aliases_removed,
        "duplicate_graph_files_repaired": repaired_files,
        "runtime_nodes_collapsed": collapsed_nodes,
        "contextual_ids_added": contextual_ids,
        "annotation_default_replacements": annotation_replacements,
        "localized_or_language_tagged_files": localized_files,
        "semantic_speech_visited": semantic_speech,
        "semantic_prefixes_visited": semantic_prefixes,
        "html_instances": len(sources),
        "html_unique_assets": len(set(sources)),
        "graph": graph,
        "language": language,
        "final_asset_set_sha256": final_asset_digest,
        "final_runtime_sha256": final_runtime_digest,
    }
    return staged, runtime, evidence


def atomic_apply(changes: dict[Path, bytes]) -> None:
    nonce = secrets.token_hex(8)
    old: dict[Path, bytes | None] = {
        path: path.read_bytes() if path.exists() else None for path in changes
    }
    temporary: dict[Path, Path] = {}
    applied: list[Path] = []
    try:
        for path, payload in changes.items():
            path.parent.mkdir(parents=True, exist_ok=True)
            temp = path.with_name(f".{path.name}.ula-id-access-{nonce}.tmp")
            if temp.exists():
                raise AccessibilityError(f"Transaction temp already exists: {temp}")
            with temp.open("xb") as handle:
                handle.write(payload)
                handle.flush()
                os.fsync(handle.fileno())
            temporary[path] = temp
        for path in sorted(changes, key=lambda item: str(item).casefold()):
            os.replace(temporary[path], path)
            applied.append(path)
    except BaseException as primary:
        rollback_errors: list[str] = []
        for path in reversed(applied):
            try:
                previous = old[path]
                if previous is None:
                    path.unlink(missing_ok=True)
                else:
                    rollback = path.with_name(
                        f".{path.name}.ula-id-access-rollback-{nonce}.tmp"
                    )
                    rollback.write_bytes(previous)
                    os.replace(rollback, path)
            except BaseException as exc:  # preserve every rollback failure
                rollback_errors.append(f"{path}: {exc}")
        for temp in temporary.values():
            try:
                temp.unlink(missing_ok=True)
            except OSError:
                pass
        if rollback_errors:
            raise AccessibilityError(
                f"Write failed: {primary}; rollback failures: {rollback_errors}"
            ) from primary
        raise


def final_theme_css() -> bytes:
    if not THEME_CSS.is_file():
        raise AccessibilityError(f"Missing generated reader theme: {THEME_CSS}")
    payload = THEME_CSS.read_bytes()
    marker_count = payload.count(LAYOUT_CSS_MARKER)
    if marker_count > 1:
        raise AccessibilityError(
            f"Reader layout marker occurs {marker_count} times in {THEME_CSS.name}"
        )
    if marker_count == 1:
        if not payload.endswith(LAYOUT_CSS):
            raise AccessibilityError("Reader layout marker has an unknown payload")
        return payload
    return payload.rstrip(b"\r\n") + LAYOUT_CSS


def live_changes(
    staged: dict[str, bytes], runtime: bytes, theme_css: bytes
) -> dict[Path, bytes]:
    changes: dict[Path, bytes] = {}
    for name, payload in staged.items():
        for directory in (FULL_ASSETS, HTML_ASSETS):
            path = directory / name
            if not path.exists() or path.read_bytes() != payload:
                changes[path] = payload
    if DIAGCESS_RUNTIME.read_bytes() != runtime:
        changes[DIAGCESS_RUNTIME] = runtime
    if THEME_CSS.read_bytes() != theme_css:
        changes[THEME_CSS] = theme_css
    return changes


def verify_live(staged: dict[str, bytes], runtime: bytes, theme_css: bytes) -> None:
    generated = load_svg_xml(FULL_ASSETS, "full generated asset tree")
    output = load_svg_xml(HTML_ASSETS, "HTML generated asset tree")
    if generated != staged:
        raise AccessibilityError("Live full generated assets differ from final state")
    if output != staged:
        raise AccessibilityError("Live HTML assets differ from final state")
    if DIAGCESS_RUNTIME.read_bytes() != runtime:
        raise AccessibilityError("Live Diagcess runtime differs from final state")
    if THEME_CSS.read_bytes() != theme_css:
        raise AccessibilityError("Live reader theme differs from final layout state")
    validate_graphs(generated)
    validate_language_and_counts(generated)
    sources, cml = html_references()
    if set(sources) - set(generated) or set(cml) - set(generated):
        raise AccessibilityError("Live HTML reference closure failed")


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument(
        "--check-only",
        action="store_true",
        help="Require the exact final generated/output/runtime state without writing.",
    )
    args = parser.parse_args()
    staged, runtime, evidence = build_final_state()
    theme_css = final_theme_css()
    changes = live_changes(staged, runtime, theme_css)
    evidence["changed_files"] = len(changes)
    evidence["layout_css_bytes"] = len(LAYOUT_CSS)
    evidence["layout_css_sha256"] = sha256(LAYOUT_CSS)
    evidence["theme_css_sha256"] = sha256(theme_css)
    evidence["mode"] = "check-only" if args.check_only else "apply"
    if args.check_only:
        if changes:
            raise AccessibilityError(
                f"Accessibility surface is not final; {len(changes)} files differ"
            )
    else:
        atomic_apply(changes)
        verify_live(staged, runtime, theme_css)
    evidence["status"] = "pass"
    print(json.dumps(evidence, ensure_ascii=False, indent=2, sort_keys=True))
    return 0


if __name__ == "__main__":
    try:
        raise SystemExit(main())
    except AccessibilityError as exc:
        print(f"ACCESSIBILITY FAILURE: {exc}", file=sys.stderr)
        raise SystemExit(1)
