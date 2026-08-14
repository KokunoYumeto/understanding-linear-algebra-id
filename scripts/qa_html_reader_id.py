#!/usr/bin/env python3
"""Read-only structural and link replay for the final Indonesian HTML reader.

PreTeXt knowl fragments are resolved in the host-page namespace.  A fragment
anchor is therefore valid when it exists either in the fragment itself or in
its exact ``dalam konteks`` host page.  This script models that two-surface
behavior instead of treating ``knowl/`` files as ordinary standalone pages.
It does not open external URLs and never exercises audible widgets.
"""

from __future__ import annotations

import json
import re
import sys
from collections import Counter
from html.parser import HTMLParser
from pathlib import Path
from urllib.parse import unquote, urlsplit

import finalize_public_html_id as public_finalizer


ROOT = public_finalizer.HTML_ROOT
EXPECTED = {
    "html_documents": 373,
    "href_src_references": 23852,
    "local_references": 23096,
    "external_references": 756,
    "fragment_references": 19000,
    "data_knowl": 421,
    "data_src": 527,
    "data_cml": 527,
    "css_urls": 26,
}
EXPECTED_EXTERNAL_SCHEMES = {"https": 749, "http": 6, "mailto": 1}
EXPECTED_CONTEXTLESS_KNOWLS = {
    "knowl/xref/interactive-eigen-if.html",
    "knowl/xref/interactive-eigen.html",
}
INCONTEXT_RE = re.compile(
    rb'<span class="incontext"><a class="internal" href="([^"]+)">'
)
CSS_URL_RE = re.compile(rb"url\(\s*([\"']?)(.*?)\1\s*\)", re.IGNORECASE)


class ReaderQAError(RuntimeError):
    """Raised when the final reader closure changes or breaks."""


class DocumentParser(HTMLParser):
    def __init__(self) -> None:
        super().__init__(convert_charrefs=True)
        self.ids: set[str] = set()
        self.references: list[tuple[str, str, str]] = []
        self.data_references: list[tuple[str, str]] = []

    def handle_starttag(
        self, tag: str, attrs: list[tuple[str, str | None]]
    ) -> None:
        values = dict(attrs)
        identifier = values.get("id")
        if identifier:
            self.ids.add(identifier)
        if tag == "a" and values.get("name"):
            self.ids.add(values["name"] or "")
        for name in ("href", "src"):
            value = values.get(name)
            if value is not None:
                self.references.append((tag, name, value))
        for name in ("data-knowl", "data-src", "data-cml"):
            value = values.get(name)
            if value is not None:
                self.data_references.append((name, value))

    def handle_startendtag(
        self, tag: str, attrs: list[tuple[str, str | None]]
    ) -> None:
        self.handle_starttag(tag, attrs)


def parse_documents() -> tuple[dict[Path, DocumentParser], dict[Path, bytes]]:
    parsers: dict[Path, DocumentParser] = {}
    payloads: dict[Path, bytes] = {}
    for path in sorted(ROOT.rglob("*.html")):
        resolved = path.resolve()
        payload = path.read_bytes()
        try:
            text = payload.decode("utf-8")
        except UnicodeDecodeError as exc:
            raise ReaderQAError(f"Non-UTF-8 HTML: {path}") from exc
        parser = DocumentParser()
        parser.feed(text)
        parser.close()
        parsers[resolved] = parser
        payloads[resolved] = payload
    if len(parsers) != EXPECTED["html_documents"]:
        raise ReaderQAError(
            f"Expected {EXPECTED['html_documents']} HTML documents, "
            f"found {len(parsers)}"
        )
    return parsers, payloads


def contained(path: Path) -> Path:
    resolved = path.resolve()
    try:
        resolved.relative_to(ROOT.resolve())
    except ValueError as exc:
        raise ReaderQAError(f"Local reference escapes HTML root: {path}") from exc
    return resolved


def host_for_knowl(
    source: Path,
    payload: bytes,
    parsers: dict[Path, DocumentParser],
) -> Path:
    matches = INCONTEXT_RE.findall(payload)
    relative = source.relative_to(ROOT).as_posix()
    if not matches:
        if relative not in EXPECTED_CONTEXTLESS_KNOWLS:
            raise ReaderQAError(f"Unexpected contextless knowl: {relative}")
        return source
    if len(matches) != 1:
        raise ReaderQAError(f"Ambiguous knowl host in {relative}: {len(matches)}")
    href = matches[0].decode("utf-8")
    split = urlsplit(href)
    if split.scheme or split.netloc or not split.path:
        raise ReaderQAError(f"Invalid knowl host in {relative}: {href}")
    host = contained(ROOT / unquote(split.path))
    if host not in parsers:
        raise ReaderQAError(f"Missing knowl host in {relative}: {href}")
    return host


def replay_html_links(
    parsers: dict[Path, DocumentParser], payloads: dict[Path, bytes]
) -> dict[str, object]:
    totals = Counter()
    schemes = Counter()
    contextless: set[str] = set()
    for source, parser in parsers.items():
        relative = source.relative_to(ROOT).as_posix()
        is_knowl = relative.startswith("knowl/")
        host = source
        base = source.parent
        if is_knowl:
            host = host_for_knowl(source, payloads[source], parsers)
            base = ROOT
            if host == source:
                contextless.add(relative)

        for _tag, _name, value in parser.references:
            totals["href_src_references"] += 1
            split = urlsplit(value)
            if split.scheme or value.startswith("//"):
                totals["external_references"] += 1
                schemes[split.scheme or "//"] += 1
                continue

            totals["local_references"] += 1
            raw_path = unquote(split.path)
            target = contained(base / raw_path) if raw_path else host
            if target.is_dir():
                target = target / "index.html"
            if not target.is_file():
                raise ReaderQAError(
                    f"Missing local target from {relative}: {value}"
                )

            if split.fragment:
                totals["fragment_references"] += 1
                fragment = unquote(split.fragment)
                target_parser = parsers.get(target)
                candidate_sets: list[set[str]] = []
                if target_parser is not None:
                    candidate_sets.append(target_parser.ids)
                if is_knowl and not raw_path:
                    candidate_sets.append(parser.ids)
                    candidate_sets.append(parsers[host].ids)
                if not any(fragment in identifiers for identifiers in candidate_sets):
                    raise ReaderQAError(
                        f"Missing fragment target from {relative}: {value}"
                    )

        for name, value in parser.data_references:
            totals[name.replace("-", "_")] += 1
            split = urlsplit(value)
            if split.scheme or split.netloc or not split.path:
                raise ReaderQAError(
                    f"Unexpected nonlocal {name} in {relative}: {value}"
                )
            target = contained(base / unquote(split.path))
            if not target.is_file():
                raise ReaderQAError(
                    f"Missing {name} target from {relative}: {value}"
                )

    for key, expected in EXPECTED.items():
        if key == "html_documents" or key == "css_urls":
            continue
        if totals[key] != expected:
            raise ReaderQAError(
                f"Reader reference count changed for {key}: "
                f"expected {expected}, found {totals[key]}"
            )
    if dict(schemes) != EXPECTED_EXTERNAL_SCHEMES:
        raise ReaderQAError(
            f"External-scheme profile changed: {dict(schemes)}"
        )
    if contextless != EXPECTED_CONTEXTLESS_KNOWLS:
        raise ReaderQAError(
            f"Contextless-knowl profile changed: {sorted(contextless)}"
        )
    return {
        **{key: totals[key] for key in totals},
        "external_schemes": dict(sorted(schemes.items())),
        "contextless_knowl_files": sorted(contextless),
        "missing_local_targets": 0,
        "missing_fragment_targets": 0,
        "missing_data_targets": 0,
    }


def replay_css_urls() -> dict[str, int]:
    total = 0
    local = 0
    external_or_data = 0
    for path in sorted(ROOT.rglob("*.css")):
        for match in CSS_URL_RE.finditer(path.read_bytes()):
            total += 1
            value = match.group(2).decode("utf-8", "replace").strip()
            split = urlsplit(value)
            if (
                not value
                or value.startswith(("data:", "#"))
                or split.scheme
                or value.startswith("//")
            ):
                external_or_data += 1
                continue
            local += 1
            target = contained(path.parent / unquote(split.path))
            if not target.is_file():
                raise ReaderQAError(
                    f"Missing CSS URL target from {path.relative_to(ROOT)}: {value}"
                )
    if total != EXPECTED["css_urls"]:
        raise ReaderQAError(
            f"Expected {EXPECTED['css_urls']} CSS URLs, found {total}"
        )
    if local != 0 or external_or_data != total:
        raise ReaderQAError(
            f"CSS URL profile changed: local={local}, external/data={external_or_data}"
        )
    return {
        "css_urls": total,
        "css_local_urls": local,
        "css_external_or_data_urls": external_or_data,
        "missing_css_targets": 0,
    }


def main() -> int:
    try:
        public_finalizer.require_clean_transaction_state(ROOT.parent)
        public_state = public_finalizer.validate_final(ROOT)
        parsers, payloads = parse_documents()
        links = replay_html_links(parsers, payloads)
        css = replay_css_urls()
    except (ReaderQAError, public_finalizer.FinalizationError, OSError) as exc:
        print(f"HTML READER QA FAILED: {exc}", file=sys.stderr)
        return 1
    print(json.dumps({
        "status": "pass",
        "public_finalization": public_state,
        "links": links,
        "css": css,
        "external_reachability_tested": False,
        "audio_widgets_exercised": False,
    }, ensure_ascii=False, indent=2, sort_keys=True))
    return 0


if __name__ == "__main__":
    sys.exit(main())
