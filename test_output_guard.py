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
        assert marker.read_bytes() == b'{"status":"VERIFIED_COMPLETE"}'
        assert len(calls) == 4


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

    print("PASS Viper Ultimate staged verification, collision rollback, final verification rollback, completion marker, and builder entrypoint")


if __name__ == "__main__": main()
