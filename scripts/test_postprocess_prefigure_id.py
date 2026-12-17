"""Disposable fail-closed tests for postprocess_prefigure_id.py.

The production generated-assets tree is read only as the exact raw fixture.
Every mutating test runs beneath a fresh system temporary directory.  The
suite uses only the Python standard library and exits nonzero on the first
unmet safety contract.
"""

from __future__ import annotations

import argparse
from contextlib import redirect_stderr, redirect_stdout
import copy
import hashlib
import importlib.util
import io
import json
import os
from pathlib import Path
import shutil
import stat
import subprocess
import sys
import tempfile
from unittest import mock
import xml.etree.ElementTree as ET


REPO_ROOT = Path(__file__).resolve().parents[1]
SCRIPT = REPO_ROOT / "scripts" / "postprocess_prefigure_id.py"
SOURCE_ASSETS = REPO_ROOT / "generated-assets" / "prefigure"


class TestFailure(RuntimeError):
    """Raised when a fail-closed contract is not reproduced."""


def require(condition: bool, message: str) -> None:
    if not condition:
        raise TestFailure(message)


def load_module():
    spec = importlib.util.spec_from_file_location("ula_postprocess_under_test", SCRIPT)
    require(spec is not None and spec.loader is not None, "Could not load script spec")
    module = importlib.util.module_from_spec(spec)
    sys.modules[spec.name] = module
    spec.loader.exec_module(module)
    return module


MOD = load_module()


def sha256(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def is_reparse(path: Path, st: os.stat_result | None = None) -> bool:
    if st is None:
        st = os.lstat(path)
    junction = getattr(path, "is_junction", lambda: False)
    flag = getattr(stat, "FILE_ATTRIBUTE_REPARSE_POINT", 0x0400)
    return path.is_symlink() or bool(junction()) or bool(
        getattr(st, "st_file_attributes", 0) & flag
    )


def lexical_tree_snapshot(root: Path) -> str:
    """Hash paths, types, bytes, sizes, and mtimes without following links."""
    rows: list[list[object]] = []

    def visit(path: Path, relative: str) -> None:
        st = os.lstat(path)
        reparse = is_reparse(path, st)
        if stat.S_ISREG(st.st_mode) and not reparse:
            rows.append(
                [relative, "file", st.st_size, st.st_mtime_ns, sha256(path.read_bytes())]
            )
            return
        if stat.S_ISDIR(st.st_mode) and not reparse:
            rows.append([relative, "dir", st.st_mtime_ns])
            with os.scandir(path) as iterator:
                children = sorted(iterator, key=lambda item: item.name)
            for child in children:
                child_relative = f"{relative}/{child.name}" if relative else child.name
                visit(Path(child.path), child_relative)
            return
        target = ""
        if path.is_symlink():
            target = os.readlink(path)
        rows.append(
            [
                relative,
                "reparse" if reparse else "other",
                st.st_size,
                st.st_mtime_ns,
                target,
            ]
        )

    visit(root, "")
    return sha256(
        json.dumps(rows, ensure_ascii=False, separators=(",", ":")).encode("utf-8")
    )


def copy_fixture(parent: Path) -> Path:
    assets = parent / "prefigure"
    shutil.copytree(SOURCE_ASSETS, assets, copy_function=shutil.copy2)
    require(MOD.asset_set_digest(MOD.load_assets(assets)) == MOD.RAW_ASSET_SET_SHA256,
            "Copied fixture is not exact raw state")
    return assets


def transaction_artifacts(asset_dir: Path) -> list[str]:
    lock_name = MOD.transaction_lock_path(asset_dir).name.casefold()
    prefix = MOD.transaction_root_prefix(asset_dir).casefold()
    legacy = {
        (asset_dir.name + suffix).casefold()
        for suffix in MOD.LEGACY_TRANSACTION_SUFFIXES
    }
    with os.scandir(asset_dir.parent) as iterator:
        return sorted(
            item.name
            for item in iterator
            if item.name.casefold() == lock_name
            or item.name.casefold().startswith(prefix)
            or item.name.casefold() in legacy
        )


def cli(asset_dir: Path, *flags: str) -> subprocess.CompletedProcess[str]:
    return subprocess.run(
        [sys.executable, str(SCRIPT), "--assets", str(asset_dir), *flags],
        capture_output=True,
        text=True,
        check=False,
    )


def parse_json_output(result: subprocess.CompletedProcess[str]) -> dict[str, object]:
    require(result.returncode == 0, f"CLI failed: {result.stderr or result.stdout}")
    try:
        return json.loads(result.stdout)
    except json.JSONDecodeError as exc:
        raise TestFailure(f"CLI did not emit one JSON result: {result.stdout!r}") from exc


def call_imported_main(asset_dir: Path) -> tuple[BaseException | None, str, str]:
    stdout = io.StringIO()
    stderr = io.StringIO()
    error: BaseException | None = None
    argv = [str(SCRIPT), "--assets", str(asset_dir)]
    with mock.patch.object(sys, "argv", argv), redirect_stdout(stdout), redirect_stderr(stderr):
        try:
            MOD.main()
        except BaseException as exc:  # deliberately includes injected I/O failures
            error = exc
    return error, stdout.getvalue(), stderr.getvalue()


def require_raw(asset_dir: Path) -> None:
    require(asset_dir.exists(), f"Raw asset directory is missing: {asset_dir}")
    require(MOD.asset_set_digest(MOD.load_assets(asset_dir)) == MOD.RAW_ASSET_SET_SHA256,
            "Live disposable assets are not exact raw bytes")
    require(MOD.detect_state(MOD.load_assets(asset_dir)) == "raw", "State is not raw")


def require_final(asset_dir: Path) -> None:
    require(asset_dir.exists(), f"Final asset directory is missing: {asset_dir}")
    require(MOD.asset_set_digest(MOD.load_assets(asset_dir)) == MOD.FINAL_ASSET_SET_SHA256,
            "Live disposable assets are not exact final bytes")
    require(MOD.detect_state(MOD.load_assets(asset_dir)) == "final", "State is not final")
    graph = MOD.validate_graph(MOD.load_assets(asset_dir))
    require(
        graph == {
            "annotation_ids": 174,
            "graph_references": 407,
            "svg_semantic_speech": 306,
        },
        f"Final graph profile changed: {graph}",
    )


def create_junction(link: Path, target: Path) -> None:
    if os.name != "nt":
        # Outside Windows a directory symlink stands in for the junction; the
        # postprocessor refuses both as linked/reparse paths.
        os.symlink(target, link, target_is_directory=True)
        require(os.path.lexists(link) and is_reparse(link), f"Not a reparse point: {link}")
        return
    result = subprocess.run(
        ["cmd.exe", "/d", "/c", "mklink", "/J", str(link), str(target)],
        capture_output=True,
        text=True,
        check=False,
    )
    require(result.returncode == 0, f"Could not create junction: {result.stderr or result.stdout}")
    require(os.path.lexists(link) and is_reparse(link), f"Not a reparse point: {link}")


def remove_junction(path: Path) -> None:
    if os.path.lexists(path):
        if os.path.islink(path):
            os.unlink(path)
        else:
            os.rmdir(path)


def make_final(raw: dict[str, bytes]) -> dict[str, bytes]:
    final = dict(raw)
    MOD.repair_ids(final)
    MOD.localize_annotation_speech(final)
    MOD.localize_svg_speech(final)
    require(MOD.detect_state(final) == "final", "In-memory transform is not final")
    MOD.validate_graph(final)
    require(len(MOD.planned_changes(raw, final)) == 31, "Planned change count is not 31")
    return final


RAW_FIXTURE = MOD.load_assets(SOURCE_ASSETS)
FINAL_FIXTURE = make_final(RAW_FIXTURE)


def test_baseline() -> dict[str, object]:
    with tempfile.TemporaryDirectory(prefix="ula-postprocess-baseline-") as temp:
        root = Path(temp)
        assets = copy_fixture(root)
        before = lexical_tree_snapshot(root)

        check_raw = cli(assets, "--check-only")
        require(check_raw.returncode == 1, "Raw check-only did not fail")
        require("Assets are in raw state" in check_raw.stderr, "Wrong raw check failure")
        require(lexical_tree_snapshot(root) == before, "Raw check-only wrote metadata")

        dry_raw = parse_json_output(cli(assets, "--dry-run"))
        require(dry_raw.get("changed_files") == 31, "Raw dry-run did not plan 31 files")
        require(lexical_tree_snapshot(root) == before, "Raw dry-run wrote metadata")

        first = parse_json_output(cli(assets))
        require(first.get("changed_files") == 31, "Default transform did not change 31 files")
        require_final(assets)
        require(not transaction_artifacts(assets), "Success left transaction artifacts")

        final_before = lexical_tree_snapshot(root)
        for flags in (("--check-only",), ("--dry-run",), ()):
            result = parse_json_output(cli(assets, *flags))
            require(result.get("changed_files") == 0, f"Final no-op changed files: {flags}")
            require(lexical_tree_snapshot(root) == final_before,
                    f"Final no-op wrote metadata: {flags}")
        return {"raw_check": 1, "raw_dry_changes": 31, "final_noops": 3}


def assert_rejected_without_asset_change(asset_dir: Path, *flags: str) -> str:
    before = lexical_tree_snapshot(asset_dir)
    result = cli(asset_dir, *flags)
    require(result.returncode == 1, f"Unsafe topology passed: {flags}: {result.stdout}")
    require(lexical_tree_snapshot(asset_dir) == before, f"Rejected mode mutated assets: {flags}")
    return result.stderr.strip()


def test_reparse_and_artifact_gates() -> dict[str, object]:
    results: dict[str, object] = {}

    with tempfile.TemporaryDirectory(prefix="ula-postprocess-root-junction-") as temp:
        root = Path(temp)
        target = copy_fixture(root / "target-parent")
        link = root / "prefigure-link"
        create_junction(link, target)
        target_before = lexical_tree_snapshot(target)
        try:
            for flags in (("--check-only",), ("--dry-run",), ()):
                result = cli(link, *flags)
                require(result.returncode == 1, "Root junction was accepted")
                require("linked/reparse" in result.stderr, "Root junction error was not explicit")
                require(is_reparse(link), "Root junction topology was replaced")
                require(lexical_tree_snapshot(target) == target_before, "Junction target changed")
        finally:
            remove_junction(link)
        results["root_junction_modes"] = 3

    with tempfile.TemporaryDirectory(prefix="ula-postprocess-ancestor-junction-") as temp:
        root = Path(temp)
        real_parent = root / "real-parent"
        assets = copy_fixture(real_parent)
        link_parent = root / "linked-parent"
        create_junction(link_parent, real_parent)
        linked_assets = link_parent / assets.name
        before = lexical_tree_snapshot(assets)
        try:
            for flags in (("--check-only",), ("--dry-run",), ()):
                result = cli(linked_assets, *flags)
                require(result.returncode == 1, "Ancestor junction was accepted")
                require("ancestor" in result.stderr, "Ancestor junction error was not explicit")
                require(lexical_tree_snapshot(assets) == before, "Ancestor target changed")
        finally:
            remove_junction(link_parent)
        results["ancestor_junction_modes"] = 3

    with tempfile.TemporaryDirectory(prefix="ula-postprocess-dangling-") as temp:
        root = Path(temp)
        assets = copy_fixture(root)
        target = root / "soon-missing"
        target.mkdir()
        artifact = root / (assets.name + MOD.LEGACY_TRANSACTION_SUFFIXES[0])
        create_junction(artifact, target)
        os.rmdir(target)
        require(os.path.lexists(artifact) and not artifact.exists(), "Artifact is not dangling")
        before = lexical_tree_snapshot(assets)
        try:
            for flags in (("--check-only",), ("--dry-run",), ()):
                result = cli(assets, *flags)
                require(result.returncode == 1, "Dangling transaction artifact was ignored")
                require("transaction artifact" in result.stderr, "Dangling error was not explicit")
                require(lexical_tree_snapshot(assets) == before, "Dangling gate changed assets")
        finally:
            remove_junction(artifact)
        results["dangling_artifact_modes"] = 3

    with tempfile.TemporaryDirectory(prefix="ula-postprocess-extra-") as temp:
        root = Path(temp)
        assets = copy_fixture(root)
        (assets / "unexpected-directory").mkdir()
        for flags in (("--check-only",), ("--dry-run",), ()):
            message = assert_rejected_without_asset_change(assets, *flags)
            require("non-regular or linked" in message, "Unexpected directory error unclear")
        results["unexpected_directory_modes"] = 3

    with tempfile.TemporaryDirectory(prefix="ula-postprocess-lock-") as temp:
        root = Path(temp)
        assets = copy_fixture(root)
        lock = MOD.transaction_lock_path(assets)
        lock.mkdir()
        (lock / MOD.LOCK_OWNER_NAME).write_text('{"pid":0,"token":"foreign"}\n')
        before = lexical_tree_snapshot(assets)
        for flags in (("--check-only",), ("--dry-run",), ()):
            result = cli(assets, *flags)
            require(result.returncode == 1, "Foreign lock was accepted")
            require("transaction artifacts" in result.stderr, "Foreign lock error unclear")
            require(lexical_tree_snapshot(assets) == before, "Foreign lock gate changed assets")
        results["foreign_lock_modes"] = 3

    with tempfile.TemporaryDirectory(prefix="ula-postprocess-txn-") as temp:
        root = Path(temp)
        assets = copy_fixture(root)
        txn = root / f"{MOD.transaction_root_prefix(assets)}foreign"
        txn.mkdir()
        (txn / MOD.LOCK_OWNER_NAME).write_text("tampered\n")
        before = lexical_tree_snapshot(assets)
        for flags in (("--check-only",), ("--dry-run",), ()):
            result = cli(assets, *flags)
            require(result.returncode == 1, "Foreign transaction root was accepted")
            require("transaction artifacts" in result.stderr, "Foreign transaction error unclear")
            require(lexical_tree_snapshot(assets) == before, "Foreign transaction changed assets")
        results["foreign_transaction_modes"] = 3

    case_variants = (
        ("lock", lambda assets: assets.parent / MOD.transaction_lock_path(assets).name.upper()),
        (
            "transaction",
            lambda assets: assets.parent
            / f"{MOD.transaction_root_prefix(assets).upper()}FOREIGN",
        ),
        (
            "legacy",
            lambda assets: assets.parent
            / (assets.name + MOD.LEGACY_TRANSACTION_SUFFIXES[0]).upper(),
        ),
    )
    for label, artifact_path in case_variants:
        with tempfile.TemporaryDirectory(prefix=f"ula-postprocess-case-{label}-") as temp:
            assets = copy_fixture(Path(temp))
            artifact = artifact_path(assets)
            artifact.mkdir()
            before = lexical_tree_snapshot(assets)
            for flags in (("--check-only",), ("--dry-run",), ()):
                result = cli(assets, *flags)
                require(result.returncode == 1, f"Case-variant {label} artifact was accepted")
                require(
                    "transaction artifacts" in result.stderr,
                    f"Case-variant {label} error was unclear",
                )
                require(
                    lexical_tree_snapshot(assets) == before,
                    f"Case-variant {label} gate changed assets",
                )
            require(artifact.exists(), f"Case-variant {label} evidence disappeared")
            results[f"case_variant_{label}_modes"] = 3

    if os.name == "nt":
        with tempfile.TemporaryDirectory(prefix="ula-postprocess-case-assets-") as temp:
            root = Path(temp)
            assets = copy_fixture(root)
            mixed_case_assets = assets.with_name(assets.name.upper())
            artifact = root / f"{MOD.transaction_root_prefix(assets)}foreign"
            artifact.mkdir()
            before = lexical_tree_snapshot(assets)
            for flags in (("--check-only",), ("--dry-run",), ()):
                result = cli(mixed_case_assets, *flags)
                require(result.returncode == 1, "Case-variant --assets spelling was accepted")
                require(
                    "transaction artifacts" in result.stderr,
                    "Case-variant --assets error was unclear",
                )
                require(
                    lexical_tree_snapshot(assets) == before,
                    "Case-variant --assets gate changed assets",
                )
            results["case_variant_assets_spelling_modes"] = 3

    return results


def test_fault_injection() -> dict[str, object]:
    outcomes: dict[str, object] = {}

    with tempfile.TemporaryDirectory(prefix="ula-postprocess-copy-fault-") as temp:
        assets = copy_fixture(Path(temp))
        with mock.patch.object(MOD.shutil, "copytree", side_effect=OSError("injected copytree")):
            error, stdout, _stderr = call_imported_main(assets)
        require(error is not None and "injected copytree" in str(error), "Copy fault lost")
        require(stdout == "", "Failure emitted success output")
        require_raw(assets)
        require(not transaction_artifacts(assets), "Copy fault left transaction artifacts")
        outcomes["copy_fault"] = "raw_clean"

    with tempfile.TemporaryDirectory(prefix="ula-postprocess-first-rename-") as temp:
        assets = copy_fixture(Path(temp))
        real_replace = MOD.os.replace
        calls = 0

        def fail_first(source, destination):
            nonlocal calls
            calls += 1
            if calls == 1:
                raise OSError("injected first rename")
            return real_replace(source, destination)

        with mock.patch.object(MOD.os, "replace", side_effect=fail_first):
            error, stdout, _stderr = call_imported_main(assets)
        require(error is not None and "injected first rename" in str(error), "First rename fault lost")
        require(stdout == "", "First rename fault emitted success")
        require_raw(assets)
        require(not transaction_artifacts(assets), "First rename fault left artifacts")
        outcomes["first_rename_fault"] = "raw_clean"

    with tempfile.TemporaryDirectory(prefix="ula-postprocess-second-rename-") as temp:
        assets = copy_fixture(Path(temp))
        real_replace = MOD.os.replace
        calls = 0

        def fail_second(source, destination):
            nonlocal calls
            calls += 1
            if calls == 2:
                raise OSError("injected second rename")
            return real_replace(source, destination)

        with mock.patch.object(MOD.os, "replace", side_effect=fail_second):
            error, stdout, _stderr = call_imported_main(assets)
        require(error is not None and "injected second rename" in str(error), "Second rename fault lost")
        require(stdout == "", "Second rename fault emitted success")
        require_raw(assets)
        require(not transaction_artifacts(assets), "Second rename rollback left artifacts")
        outcomes["second_rename_fault"] = "raw_restored_clean"

    with tempfile.TemporaryDirectory(prefix="ula-postprocess-rollback-rename-") as temp:
        root = Path(temp)
        assets = copy_fixture(root)
        real_replace = MOD.os.replace
        calls = 0

        def fail_switch_and_restore(source, destination):
            nonlocal calls
            calls += 1
            if calls in {2, 3}:
                raise OSError(f"injected rename {calls}")
            return real_replace(source, destination)

        with mock.patch.object(MOD.os, "replace", side_effect=fail_switch_and_restore):
            error, stdout, _stderr = call_imported_main(assets)
        require(error is not None, "Rollback-rename failure unexpectedly passed")
        require("secondary failures" in str(error), "Rollback failure masked context")
        require(stdout == "", "Rollback failure emitted success")
        require(not assets.exists(), "Failed raw restoration unexpectedly left live path")
        require(transaction_artifacts(assets), "Failed rollback did not preserve evidence")
        outcomes["rollback_rename_fault"] = "live_absent_evidence_preserved"

    with tempfile.TemporaryDirectory(prefix="ula-postprocess-post-switch-") as temp:
        assets = copy_fixture(Path(temp))
        real_validate = MOD.validate_graph
        calls = 0

        def fail_third_graph(data):
            nonlocal calls
            calls += 1
            if calls == 3:
                raise MOD.PostprocessError("injected post-switch graph failure")
            return real_validate(data)

        with mock.patch.object(MOD, "validate_graph", side_effect=fail_third_graph):
            error, stdout, _stderr = call_imported_main(assets)
        require(error is not None and "post-switch graph" in str(error), "Post-switch fault lost")
        require(stdout == "", "Post-switch failure emitted success")
        require_raw(assets)
        require(not transaction_artifacts(assets), "Post-switch rollback left artifacts")
        outcomes["post_switch_fault"] = "raw_restored_clean"

    with tempfile.TemporaryDirectory(prefix="ula-postprocess-rollback-fault-") as temp:
        assets = copy_fixture(Path(temp))
        real_validate = MOD.validate_graph
        real_replace = MOD.os.replace
        graph_calls = 0
        replace_calls = 0

        def fail_third_graph(data):
            nonlocal graph_calls
            graph_calls += 1
            if graph_calls == 3:
                raise MOD.PostprocessError("injected primary after switch")
            return real_validate(data)

        def fail_rollback_move(source, destination):
            nonlocal replace_calls
            replace_calls += 1
            if replace_calls == 3:
                raise OSError("injected final-to-failed rollback rename")
            return real_replace(source, destination)

        with mock.patch.object(MOD, "validate_graph", side_effect=fail_third_graph), \
             mock.patch.object(MOD.os, "replace", side_effect=fail_rollback_move):
            error, stdout, _stderr = call_imported_main(assets)
        require(error is not None and "secondary failures" in str(error), "Rollback context lost")
        require("primary after switch" in str(error), "Primary failure was masked")
        require("rollback rename" in str(error), "Secondary rollback failure was masked")
        require(stdout == "", "Rollback failure emitted success")
        require_final(assets)
        require(transaction_artifacts(assets), "Incomplete rollback did not preserve evidence")
        outcomes["rollback_secondary_fault"] = "final_live_raw_backup_preserved"

    with tempfile.TemporaryDirectory(prefix="ula-postprocess-cleanup-fault-") as temp:
        assets = copy_fixture(Path(temp))
        real_remove = MOD.remove_owned_asset_tree

        def fail_backup_cleanup(path, expected=None):
            if Path(path).name == "raw-backup":
                raise OSError("injected raw-backup cleanup failure")
            return real_remove(path, expected)

        with mock.patch.object(MOD, "remove_owned_asset_tree", side_effect=fail_backup_cleanup):
            error, stdout, _stderr = call_imported_main(assets)
        require(error is not None and "cleanup failed" in str(error), "Cleanup failure lost")
        require(stdout == "", "Cleanup failure emitted success")
        require_final(assets)
        require(transaction_artifacts(assets), "Cleanup failure did not retain evidence")
        followup = cli(assets, "--check-only")
        require(followup.returncode == 1 and "transaction artifacts" in followup.stderr,
                "Future run ignored cleanup evidence")
        outcomes["backup_cleanup_fault"] = "final_live_evidence_rejected"

    with tempfile.TemporaryDirectory(prefix="ula-postprocess-release-fault-") as temp:
        assets = copy_fixture(Path(temp))
        with mock.patch.object(
            MOD,
            "release_transaction_lock",
            side_effect=MOD.PostprocessError("injected lock release failure"),
        ):
            error, stdout, _stderr = call_imported_main(assets)
        require(error is not None and "lock release" in str(error), "Lock release fault lost")
        require(stdout == "", "Lock release failure emitted success")
        require_final(assets)
        require(transaction_artifacts(assets), "Lock release failure lost lock evidence")
        outcomes["lock_release_fault"] = "final_live_lock_preserved"

    with tempfile.TemporaryDirectory(prefix="ula-postprocess-owner-fault-") as temp:
        assets = copy_fixture(Path(temp))
        real_create = MOD.create_transaction_root

        def tamper_owner(asset_dir, lock):
            root = real_create(asset_dir, lock)
            (root / MOD.LOCK_OWNER_NAME).write_bytes(b'{"tampered":true}\n')
            return root

        with mock.patch.object(MOD, "create_transaction_root", side_effect=tamper_owner):
            error, stdout, _stderr = call_imported_main(assets)
        require(error is not None and "ownership changed" in str(error), "Owner tamper passed")
        require(stdout == "", "Owner tamper emitted success")
        require_raw(assets)
        require(transaction_artifacts(assets), "Owner tamper evidence disappeared")
        outcomes["owner_tamper"] = "raw_live_evidence_preserved"

    return outcomes


def test_collision_and_fingerprint_gates() -> dict[str, object]:
    mutated = dict(RAW_FIXTURE)
    svg_name = "pf-2dy0.svg"
    mutated[svg_name] = mutated[svg_name].replace(
        b"<svg ", b'<svg data-audit-mutation="1" ', 1
    )
    try:
        MOD.detect_state(mutated)
    except MOD.PostprocessError as exc:
        require("fingerprint changed" in str(exc), "Unrelated mutation failed for wrong reason")
    else:
        raise TestFailure("Unrelated SVG mutation passed exact state detection")

    traffic_name = MOD.TRAFFIC_FILES[0]
    root = MOD.parse_xml(RAW_FIXTURE[traffic_name], traffic_name)
    duplicate = next(iter(MOD.duplicate_profile(root).values()))
    first_parent = duplicate[0].find("parents")
    second_parent = duplicate[1].find("parents")
    require(first_parent is not None and second_parent is not None, "Traffic parents missing")
    list(second_parent)[0].text = list(first_parent)[0].text
    try:
        MOD.runtime_projection_digest(MOD.serialize_xml(root), traffic_name)
    except MOD.PostprocessError as exc:
        require("runtime-key collision" in str(exc), "Runtime collision failed unclearly")
    else:
        raise TestFailure("Duplicate tuple runtime key passed")

    ambiguous = dict(FINAL_FIXTURE)
    root = MOD.parse_xml(ambiguous[traffic_name], traffic_name)
    profile: dict[str, list[ET.Element]] = {}
    for node in MOD.annotations(root):
        first = list(node)[0]
        profile.setdefault(MOD.text_of(first), []).append(node)
    visual_id, candidates = next((key, value) for key, value in profile.items() if len(value) > 1)
    parents = {MOD.parent_id(node) for node in candidates}
    owner = next(
        node
        for node in MOD.annotations(root)
        if MOD.text_of(list(node)[0]) not in parents | {visual_id}
    )
    children = owner.find("children")
    if children is None:
        children = ET.SubElement(owner, "children")
    ET.SubElement(children, "active").text = visual_id
    ambiguous[traffic_name] = MOD.serialize_xml(root)
    try:
        MOD.validate_graph(ambiguous)
    except MOD.PostprocessError as exc:
        require("Ambiguous runtime graph reference" in str(exc), "Ambiguity failed unclearly")
    else:
        raise TestFailure("Ambiguous graph reference passed")

    return {
        "unrelated_fingerprint_mutation": "rejected",
        "runtime_tuple_collision": "rejected",
        "ambiguous_graph_reference": "rejected",
    }


def test_concurrent_default_invocations() -> dict[str, object]:
    with tempfile.TemporaryDirectory(prefix="ula-postprocess-concurrent-") as temp:
        assets = copy_fixture(Path(temp))
        command = [sys.executable, str(SCRIPT), "--assets", str(assets)]
        processes = [
            subprocess.Popen(command, stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True)
            for _ in range(4)
        ]
        completed = []
        for process in processes:
            stdout, stderr = process.communicate(timeout=30)
            completed.append((process.returncode, stdout, stderr))

        changed_31 = 0
        acceptable_failures = 0
        final_noops = 0
        for returncode, stdout, stderr in completed:
            if returncode == 0:
                payload = json.loads(stdout)
                if payload.get("changed_files") == 31:
                    changed_31 += 1
                elif payload.get("changed_files") == 0:
                    final_noops += 1
                else:
                    raise TestFailure(f"Unexpected concurrent success: {payload}")
            else:
                require(
                    "lock" in stderr.lower() or "transaction" in stderr.lower(),
                    f"Unexpected concurrent failure: {stderr}",
                )
                acceptable_failures += 1
        require(changed_31 == 1, f"Expected exactly one writer; observed {changed_31}")
        require(changed_31 + final_noops + acceptable_failures == 4,
                "Concurrent result accounting mismatch")
        require_final(assets)
        require(not transaction_artifacts(assets), "Concurrent success left artifacts")
        return {
            "processes": 4,
            "writers": changed_31,
            "final_noops": final_noops,
            "lock_failures": acceptable_failures,
        }


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument(
        "--skip-concurrency",
        action="store_true",
        help="Skip the four-process cooperative-lock test.",
    )
    args = parser.parse_args()

    require(SCRIPT.is_file(), f"Missing script: {SCRIPT}")
    require(SOURCE_ASSETS.is_dir(), f"Missing raw fixture: {SOURCE_ASSETS}")
    source_before = lexical_tree_snapshot(SOURCE_ASSETS)
    results: dict[str, object] = {
        "script_sha256": sha256(SCRIPT.read_bytes()),
        "source_raw_digest": MOD.asset_set_digest(RAW_FIXTURE),
        "simulated_final_digest": MOD.asset_set_digest(FINAL_FIXTURE),
        "baseline": test_baseline(),
        "reparse_and_artifacts": test_reparse_and_artifact_gates(),
        "fault_injection": test_fault_injection(),
        "collision_and_fingerprints": test_collision_and_fingerprint_gates(),
    }
    if not args.skip_concurrency:
        results["concurrency"] = test_concurrent_default_invocations()
    source_after = lexical_tree_snapshot(SOURCE_ASSETS)
    require(source_before == source_after, "Production raw fixture changed during tests")
    results["production_fixture_unchanged"] = True
    results["status"] = "pass"
    print(json.dumps(results, ensure_ascii=False, indent=2, sort_keys=True))
    return 0


if __name__ == "__main__":
    try:
        raise SystemExit(main())
    except (TestFailure, MOD.PostprocessError) as exc:
        print(f"TEST FAILURE: {exc}", file=sys.stderr)
        raise SystemExit(1)
