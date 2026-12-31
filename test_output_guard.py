"""Regression tests for Viper Ultimate output-set publication."""
from pathlib import Path
import os
import tempfile
from unittest import mock

from output_guard import publish_verified_outputs
from build_viperult_exe_offline import publish_build_outputs


def main() -> None:
    with tempfile.TemporaryDirectory() as td:
        root = Path(td)
        staged = [root / "stage-a.exe", root / "stage-b.exe"]
        final = [root / "final-a.exe", root / "final-b.exe"]
        marker = root / "complete.json"
        staged[0].write_bytes(b"verified-a")
        staged[1].write_bytes(b"verified-b")
        calls = []
        def verify(path: Path):
            calls.append(path.name)
            if path.read_bytes() not in (b"verified-a", b"verified-b"): raise ValueError("verification failed")
        publish_verified_outputs(staged, final, marker, b'{"status":"VERIFIED_COMPLETE"}', verify)
        assert [p.read_bytes() for p in final] == [b"verified-a", b"verified-b"]
        assert b'"status": "VERIFIED_COMPLETE"' in marker.read_bytes()
        assert b'"artifacts": [' in marker.read_bytes()
        assert len(calls) == 6


    with tempfile.TemporaryDirectory() as td:
        root = Path(td); staged = [root / "stage-a.exe", root / "stage-b.exe"]
        final = [root / "final-a.exe", root / "final-b.exe"]; marker = root / "complete.json"
        for p in staged: p.write_bytes(b"ok")
        sentinel = b"late-collision-sentinel"; real_link = os.link
        def collide_second(src, dst):
            if Path(dst) == final[1]:
                Path(dst).write_bytes(sentinel)
                raise FileExistsError("simulated late destination collision")
            return real_link(src, dst)
        try:
            with mock.patch("output_guard.os.link", side_effect=collide_second):
                publish_verified_outputs(staged, final, marker, b"marker", lambda p: p.read_bytes())
        except FileExistsError: pass
        else: raise AssertionError("second-output collision must fail the set")
        assert not final[0].exists()
        assert final[1].read_bytes() == sentinel
        assert not marker.exists()


    with tempfile.TemporaryDirectory() as td:
        root = Path(td); staged = [root / "stage-a.exe", root / "stage-b.exe"]
        final = [root / "final-a.exe", root / "final-b.exe"]; marker = root / "complete.json"
        for p in staged: p.write_bytes(b"ok")
        count = {"n": 0}
        def fail_final_verify(path: Path):
            count["n"] += 1
            if count["n"] == 4: raise ValueError("simulated final verification failure")
            return path.read_bytes()
        try: publish_verified_outputs(staged, final, marker, b"marker", fail_final_verify)
        except ValueError: pass
        else: raise AssertionError("final verification failure must abort the set")
        assert not any(p.exists() for p in final)
        assert not marker.exists()


    with tempfile.TemporaryDirectory() as td:
        root = Path(td); staged = [root / "stage-a.exe", root / "stage-b.exe"]
        final = [root / "final-a.exe", root / "final-b.exe"]; marker = root / "complete.json"
        for p in staged: p.write_bytes(b"ok")
        marker.write_bytes(b"preexisting-marker")
        try: publish_verified_outputs(staged, final, marker, b"new-marker", lambda p: p.read_bytes())
        except FileExistsError: pass
        else: raise AssertionError("preexisting marker must block publication")
        assert not any(p.exists() for p in final)
        assert marker.read_bytes() == b"preexisting-marker"


    with tempfile.TemporaryDirectory() as td:
        root = Path(td)
        staged = [root / "builder-stage.exe"]
        final = [root / "builder-final.exe"]
        marker = root / "builder-complete.json"
        staged[0].write_bytes(b"builder-entrypoint")
        publish_build_outputs(staged, final, marker, b'{"status":"VERIFIED_COMPLETE"}',
                              lambda p: p.read_bytes())
        assert final[0].read_bytes() == b"builder-entrypoint"
        assert marker.exists()
    with tempfile.TemporaryDirectory() as td:
        root = Path(td)
        staged = root / "stage-race.exe"
        final = root / "final-race.exe"
        marker = root / "race-complete.json"
        staged.write_bytes(b"owned-stage")
        sentinel = b"external-replacement"
        real_link = os.link

        def link_then_replace(src, dst):
            real_link(src, dst)
            if Path(dst) == final:
                Path(dst).unlink()
                Path(dst).write_bytes(sentinel)
                raise OSError("injected post-link replacement")

        try:
            with mock.patch("output_guard.os.link", side_effect=link_then_replace):
                publish_verified_outputs([staged], [final], marker, b"marker", lambda p: p.read_bytes())
        except OSError:
            pass
        else:
            raise AssertionError("post-link replacement injection must fail publication")
        assert final.read_bytes() == sentinel, "external replacement must be preserved"
        assert not marker.exists()

    with tempfile.TemporaryDirectory() as td:
        root = Path(td)
        staged = root / "stage-lstat.exe"
        final = root / "final-lstat.exe"
        marker = root / "lstat-complete.json"
        staged.write_bytes(b"owned-stage")
        real_identity = __import__("output_guard")._regular_identity
        failed = {"done": False}

        def fail_first_final_identity(path):
            if Path(path) == final and not failed["done"]:
                failed["done"] = True
                raise OSError("injected identity read failure")
            return real_identity(path)

        try:
            with mock.patch("output_guard._regular_identity", side_effect=fail_first_final_identity):
                publish_verified_outputs([staged], [final], marker, b"marker", lambda p: p.read_bytes())
        except OSError:
            pass
        else:
            raise AssertionError("post-link identity read failure must abort publication")
        assert failed["done"]
        assert not final.exists(), "pre-registered staged identity must allow rollback"
        assert not marker.exists()


    # R4 P0 regressions: marker binds final bytes; consumers rehash at use time.
    import json
    import warnings
    from output_guard import verify_completion_manifest

    with tempfile.TemporaryDirectory() as td:
        root = Path(td)
        staged = root / "stage-final.bin"
        final = root / "final.bin"
        marker = root / "complete.json"
        staged.write_bytes(b"R4-manifest-bound-output")
        status = publish_verified_outputs(
            [staged], [final], marker, b'{"build_id":"R4-test"}',
            lambda path: path.read_bytes(),
        )
        assert status == "VERIFIED_COMPLETE"
        payload = json.loads(marker.read_text(encoding="utf-8"))
        assert payload["status"] == "VERIFIED_COMPLETE"
        assert payload["manifest_version"] == 1
        assert payload["artifacts"] == [{
            "name": final.name,
            "size_bytes": len(staged.read_bytes()),
            "sha256": __import__("hashlib").sha256(staged.read_bytes()).hexdigest(),
        }]
        assert verify_completion_manifest(marker, [final]) is True
        final.write_bytes(b"tampered-after-commit")
        try:
            verify_completion_manifest(marker, [final])
        except RuntimeError:
            pass
        else:
            raise AssertionError("consumer verification must reject outputs changed after commit")

    # A replacement between pre-commit validation and marker publication must
    # abort and preserve the external replacement instead of certifying it.
    with tempfile.TemporaryDirectory() as td:
        root = Path(td)
        staged = root / "stage-race.bin"
        final = root / "final-race.bin"
        marker = root / "race-complete.json"
        staged.write_bytes(b"owned-output")
        sentinel = b"external-late-replacement"
        real_link = os.link

        def replace_before_marker(src, dst):
            if Path(dst) == marker:
                final.unlink()
                final.write_bytes(sentinel)
            return real_link(src, dst)

        try:
            with mock.patch("output_guard.os.link", side_effect=replace_before_marker):
                publish_verified_outputs([staged], [final], marker, b'{"status":"PENDING"}', lambda p: p.read_bytes())
        except RuntimeError:
            pass
        else:
            raise AssertionError("late output replacement must abort completion")
        assert final.read_bytes() == sentinel
        assert not marker.exists()

    # If another actor wins the name with a hard link to the same staged inode,
    # the failed link attempt must not make that directory entry rollback-owned.
    with tempfile.TemporaryDirectory() as td:
        root = Path(td)
        staged = root / "stage-collision.bin"
        final = root / "final-collision.bin"
        marker = root / "collision-complete.json"
        staged.write_bytes(b"staged")
        real_link = os.link

        def same_inode_collision(src, dst):
            if Path(dst) == final:
                real_link(src, dst)  # injected competing actor creates this link
                raise FileExistsError("injected same-inode name collision")
            return real_link(src, dst)

        try:
            with mock.patch("output_guard.os.link", side_effect=same_inode_collision):
                publish_verified_outputs([staged], [final], marker, b'{"status":"PENDING"}', lambda p: p.read_bytes())
        except FileExistsError:
            pass
        else:
            raise AssertionError("same-inode collision must abort publication")
        assert final.exists() and os.stat(final).st_ino == os.stat(staged).st_ino
        assert not marker.exists()

    # Cleanup after a valid commit is a warning state, not a false build failure.
    with tempfile.TemporaryDirectory() as td:
        root = Path(td)
        staged = root / "stage-cleanup.bin"
        final = root / "final-cleanup.bin"
        marker = root / "cleanup-complete.json"
        staged.write_bytes(b"committed-output")
        real_cleanup = __import__("output_guard").cleanup_owned_temp

        def fail_marker_temp_cleanup(path, identity):
            if Path(path).name.startswith(".cleanup-complete.json."):
                raise OSError("injected marker-temp cleanup failure")
            return real_cleanup(path, identity)

        with warnings.catch_warnings(record=True) as caught:
            warnings.simplefilter("always")
            with mock.patch("output_guard.cleanup_owned_temp", side_effect=fail_marker_temp_cleanup):
                status = publish_verified_outputs(
                    [staged], [final], marker, b'{"status":"PENDING"}',
                    lambda path: path.read_bytes(),
                )
        assert status == "COMMITTED_CLEANUP_WARNING"
        assert marker.exists() and final.exists()
        assert verify_completion_manifest(marker, [final]) is True
        assert any("COMMITTED_CLEANUP_WARNING" in str(item.message) for item in caught)

    print("PASS Viper Ultimate staged verification, collision rollback, final verification rollback, completion marker, and builder entrypoint")


if __name__ == "__main__": main()
