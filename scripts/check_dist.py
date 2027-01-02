"""Check the release files without extracting or importing them."""

import tarfile
import tomllib
from email import message_from_bytes
from pathlib import Path
from zipfile import ZipFile


def verify_metadata(data: bytes, version: str) -> None:
    metadata = message_from_bytes(data)
    expected = {
        "Name": "ofx2csv",
        "Version": version,
        "License-Expression": "MIT",
        "License-File": "LICENSE",
    }
    for key, value in expected.items():
        if metadata[key] != value:
            raise SystemExit(f"Expected {key} to be {value}")


def check_files(files: set[str], expected: set[str]) -> None:
    if files != expected:
        raise SystemExit(
            f"Unexpected distribution contents ({len(files - expected)} extra, "
            f"{len(expected - files)} missing). Check the package and dist/."
        )


def main() -> None:
    version = tomllib.loads(Path("pyproject.toml").read_text())["project"]["version"]
    base = f"ofx2csv-{version}"
    dist = Path("dist")
    wheel = dist / f"{base}-py3-none-any.whl"
    source = dist / f"{base}.tar.gz"
    check_files(
        {p.name for p in dist.glob("*") if not p.name.startswith(".")},
        {wheel.name, source.name},
    )
    modules = {f"ofx2csv/{p.name}" for p in Path("src/ofx2csv").glob("*.py")}
    license_text = Path("LICENSE").read_bytes()
    info = f"{base}.dist-info"
    with ZipFile(wheel) as package:
        names = {"METADATA", "WHEEL", "RECORD", "entry_points.txt", "licenses/LICENSE"}
        check_files(
            {f.filename for f in package.infolist() if not f.is_dir()},
            modules | {f"{info}/{name}" for name in names},
        )
        verify_metadata(package.read(f"{info}/METADATA"), version)
        if package.read(f"{info}/licenses/LICENSE") != license_text:
            raise SystemExit("Wheel license mismatch")
    with tarfile.open(source) as archive:
        expected = {
            "PKG-INFO",
            "pyproject.toml",
            "README.md",
            "LICENSE",
            "CHANGELOG.md",
            "SECURITY.md",
        }
        expected.update(f"src/{name}" for name in modules)
        files = {f.name for f in archive if not f.isdir()}
        files.discard(f"{base}/pyproject.toml.orig")
        check_files(files, {f"{base}/{name}" for name in expected})
        metadata = archive.extractfile(f"{base}/PKG-INFO")
        license_file = archive.extractfile(f"{base}/LICENSE")
        if (
            metadata is None
            or license_file is None
            or license_file.read() != license_text
        ):
            raise SystemExit("Source distribution metadata or license mismatch")
        verify_metadata(metadata.read(), version)
    print(f"Verified {wheel.name} and {source.name}")


if __name__ == "__main__":
    main()
