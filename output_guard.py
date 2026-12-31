"""Safe ownership-aware temporary files and transactional artifact publication."""
from __future__ import annotations

import os
import stat
import tempfile
from collections.abc import Callable, Sequence
from pathlib import Path
from typing import BinaryIO


def ensure_new_output(path: Path) -> None:
    """Refuse an existing file, directory, symlink, or dangling symlink."""
    if os.path.lexists(path):
        raise FileExistsError("Output already exists; choose a new path to preserve the existing artifact: " + str(path))


def _regular_identity(path: Path) -> tuple[int, int]:
    st = os.lstat(path)
    if not stat.S_ISREG(st.st_mode):
        raise RuntimeError("Expected a regular file, refusing publication: " + str(path))
    return (st.st_dev, st.st_ino)


def create_owned_temp(target: str | os.PathLike[str]) -> tuple[Path, BinaryIO, tuple[int, int]]:
    """Create a unique same-directory temporary file and return its identity."""
    target_path = Path(target)
    fd, name = tempfile.mkstemp(prefix="." + target_path.name + ".", suffix=".tmp", dir=str(target_path.parent))
    st = os.fstat(fd)
    identity = (st.st_dev, st.st_ino)
    try:
        stream = os.fdopen(fd, "wb")
    except BaseException:
        os.close(fd)
        cleanup_owned_temp(Path(name), identity)
        raise
    return Path(name), stream, identity


def cleanup_owned_temp(path: Path, identity: tuple[int, int]) -> None:
    """Remove only the regular-file inode created by create_owned_temp."""
    try:
        st = os.lstat(path)
    except FileNotFoundError:
        return
    if not stat.S_ISREG(st.st_mode) or (st.st_dev, st.st_ino) != identity:
        raise RuntimeError("Temporary path ownership changed; refusing cleanup: " + str(path))
    os.unlink(path)


def _cleanup_published(path: Path, identity: tuple[int, int]) -> None:
    """Remove a published link only while it still names the staged inode."""
    try:
        st = os.lstat(path)
    except FileNotFoundError:
        return
    if not stat.S_ISREG(st.st_mode) or (st.st_dev, st.st_ino) != identity:
        # The path no longer names our staged inode. Preserve the replacement.
        return
    os.unlink(path)


def publish_verified_outputs(
    staged_paths: Sequence[Path],
    final_paths: Sequence[Path],
    marker_path: Path,
    marker_bytes: bytes,
    verify: Callable[[Path], object],
) -> None:
    """Publish a verified output set with a last-written completion marker."""
    if not staged_paths or len(staged_paths) != len(final_paths):
        raise ValueError("staged_paths and final_paths must have the same non-zero length")
    final_set = [Path(p) for p in final_paths]
    if len(set(final_set + [Path(marker_path)])) != len(final_set) + 1:
        raise ValueError("Final output and completion marker paths must be distinct")
    if len(set(Path(p) for p in staged_paths)) != len(staged_paths):
        raise ValueError("Staged output paths must be distinct")
    for path in (*final_set, Path(marker_path)):
        ensure_new_output(path)

    staged_identities: list[tuple[int, int]] = []
    for path in staged_paths:
        staged = Path(path)
        identity = _regular_identity(staged)
        verify(staged)
        if _regular_identity(staged) != identity:
            raise RuntimeError("Staged output identity changed during verification: " + str(staged))
        staged_identities.append(identity)

    # Register ownership before each link attempt. If a concurrent actor replaces
    # a destination, rollback checks the staged inode and never deletes the replacement.
    published: list[tuple[Path, tuple[int, int]]] = []
    marker_tmp: Path | None = None
    marker_identity: tuple[int, int] | None = None
    try:
        for staged, final, identity in zip(staged_paths, final_set, staged_identities):
            published.append((final, identity))
            os.link(staged, final)
            if _regular_identity(final) != identity:
                raise RuntimeError("Published output identity differs from staged inode: " + str(final))

        for final, identity in zip(final_set, staged_identities):
            if _regular_identity(final) != identity:
                raise RuntimeError("Published output was replaced before final verification: " + str(final))
            verify(final)
            if _regular_identity(final) != identity:
                raise RuntimeError("Published output was replaced during final verification: " + str(final))

        marker_tmp, marker_stream, marker_identity = create_owned_temp(marker_path)
        with marker_stream as stream:
            stream.write(marker_bytes)
            stream.flush()
            os.fsync(stream.fileno())
        published.append((Path(marker_path), marker_identity))
        os.link(marker_tmp, marker_path)
        if _regular_identity(Path(marker_path)) != marker_identity:
            raise RuntimeError("Completion marker identity differs from staged inode: " + str(marker_path))
        if Path(marker_path).read_bytes() != marker_bytes:
            raise RuntimeError("Completion marker readback mismatch")
    except BaseException:
        cleanup_errors = []
        for path, identity in reversed(published):
            try:
                _cleanup_published(path, identity)
            except BaseException as cleanup_exc:
                cleanup_errors.append(str(path) + ": " + str(cleanup_exc))
        if cleanup_errors:
            raise RuntimeError("Output-set publication failed and cleanup was incomplete: " + "; ".join(cleanup_errors))
        raise
    finally:
        if marker_tmp is not None and marker_identity is not None:
            cleanup_owned_temp(marker_tmp, marker_identity)
