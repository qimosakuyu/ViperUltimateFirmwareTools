"""Pure-stdlib regression for non-destructive Viper Ultimate SFX output creation."""
from pathlib import Path
import tempfile

import build_viperult_exe_offline as builder


def main() -> None:
    with tempfile.TemporaryDirectory() as td:
        output = Path(td) / "existing.exe"
        sentinel = b"preserve-existing-output"
        output.write_bytes(sentinel)
        try:
            builder.build_sfx_exe(b"", Path(td) / "missing.resources", str(output))
        except FileExistsError:
            pass
        else:
            raise AssertionError("SFX builder must refuse an existing output")
        assert output.read_bytes() == sentinel
    print("PASS Viper Ultimate output no-overwrite guard")


if __name__ == "__main__":
    main()
