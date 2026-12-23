"""Build the public download from version-controlled starter files only."""
from io import BytesIO
from pathlib import Path
import subprocess
import zipfile


ROOT = Path(__file__).resolve().parents[1]


def build():
    paths = subprocess.check_output(
        ["git", "ls-files", "-z", "--", "starter-kit/"], cwd=ROOT
    ).decode("utf-8").rstrip("\0").split("\0")
    if "starter-kit/tools/wiki.py" not in paths:
        raise SystemExit("Run the builder from a checkout of Alex Wiki.")
    data = BytesIO()
    with zipfile.ZipFile(data, "w") as archive:
        for name in sorted(paths):
            source = ROOT / name
            if source.resolve() != source or not source.is_file():
                raise SystemExit("Expected a regular tracked file at " + name)
            relative = source.relative_to(ROOT / "starter-kit").as_posix()
            # Fixed timestamps and modes keep release archives reproducible.
            entry = zipfile.ZipInfo("Alex-Wiki-Starter/" + relative)
            entry.create_system = 3
            entry.external_attr = 0o100644 << 16
            archive.writestr(entry, source.read_bytes(), compress_type=zipfile.ZIP_DEFLATED)
    target = ROOT / "Alex-Wiki-Starter.zip"
    if target.is_symlink():
        raise SystemExit("The archive path must not be a symlink.")
    target.write_bytes(data.getvalue())
    print(f"Packed {len(paths)} files into {target.name}")


if __name__ == "__main__":
    build()
