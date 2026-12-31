"""Safe ownership-aware temporary files for offline artifact builders."""
from __future__ import annotations

import os
import stat
import tempfile
from pathlib import Path
from typing import BinaryIO


def ensure_new_output(path: Path) -> None:
    """Refuse an existing file, directory, symlink, or dangling symlink."""
    if os.path.lexists(path):
        raise FileExistsError("Output already exists; choose a new path to preserve the existing artifact: " + str(path))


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

from collections.abc import Callable, Sequence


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
    for path in (*final_paths, marker_path):
        ensure_new_output(path)
    for path in staged_paths:
        verify(Path(path))

    published: list[tuple[Path, tuple[int, int]]] = []
    marker_tmp: Path | None = None
    marker_identity: tuple[int, int] | None = None
    try:
        for staged, final in zip(staged_paths, final_paths):
            os.link(staged, final)
            st = os.lstat(final)
            published.append((Path(final), (st.st_dev, st.st_ino)))
        for final in final_paths:
            verify(Path(final))
        marker_tmp, marker_stream, marker_identity = create_owned_temp(marker_path)
        with marker_stream as stream:
            stream.write(marker_bytes)
            stream.flush()
            os.fsync(stream.fileno())
        os.link(marker_tmp, marker_path)
        published.append((Path(marker_path), marker_identity))
    except BaseException as exc:
        cleanup_errors = []
        for path, identity in reversed(published):
            try:
                cleanup_owned_temp(path, identity)
            except BaseException as cleanup_exc:
                cleanup_errors.append(str(path) + ": " + str(cleanup_exc))
        if cleanup_errors:
            raise RuntimeError("Output-set publication failed and cleanup was incomplete: " + "; ".join(cleanup_errors)) from exc
        raise
    finally:
        if marker_tmp is not None and marker_identity is not None:
            cleanup_owned_temp(marker_tmp, marker_identity)
