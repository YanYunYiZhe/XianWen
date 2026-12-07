"""Build source-based runtime and independent extension ZIPs from a clean tag."""

from __future__ import annotations

import argparse
import hashlib
import json
import re
import subprocess
import tomllib
import zipfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]


def git(*args: str) -> str:
    return subprocess.check_output(
        ["git", "-C", str(ROOT), *args], text=True, encoding="utf-8"
    ).strip()


def build(output: Path, tag: str) -> dict[str, object]:
    if not re.fullmatch(r"v?[0-9][A-Za-z0-9._-]*", tag):
        raise SystemExit("Tag must be a filename-safe version identifier.")
    if git("status", "--porcelain"):
        raise SystemExit("Commit all delivery files before building packages.")
    commit = git("rev-parse", "HEAD")
    if git("rev-parse", f"{tag}^{{commit}}") != commit:
        raise SystemExit("Tag must identify the current commit.")
    output = output.resolve()
    if output == ROOT or ROOT in output.parents:
        raise SystemExit("Keep release outputs outside the project checkout.")
    label = tag.removeprefix("v")
    runtime = output / f"xianwen-{label}.zip"
    extensions = output / f"xianwen-extensions-{label}.zip"
    if any(p.exists() for p in (runtime, extensions, output / "SHA256SUMS.txt")):
        raise SystemExit("Release output already exists; choose a new empty directory.")
    output.mkdir(parents=True, exist_ok=True)
    tracked = subprocess.check_output(["git", "-C", str(ROOT), "ls-files", "-z"])
    names = [n.decode("utf-8") for n in tracked.split(b"\0") if n]
    for name in names:
        if Path(name).name.startswith(".env") and Path(name).name != ".env.example":
            raise SystemExit(f"Refusing secret/configuration file: {name}")
        if (ROOT / name).is_symlink():
            raise SystemExit(f"Review symlink before packaging: {name}")
    metadata = tomllib.loads((ROOT / "pyproject.toml").read_text(encoding="utf-8"))
    build_info = {
        "version": metadata["project"]["version"],
        "tag": tag,
        "commit": commit,
    }
    with zipfile.ZipFile(runtime, "w", zipfile.ZIP_DEFLATED) as archive:
        for name in sorted(names):
            archive.write(ROOT / name, f"xianwen/{name}")
        archive.writestr(
            "xianwen/BUILD-INFO.json",
            json.dumps(build_info, ensure_ascii=False, indent=2) + "\n",
        )
    selected = [n for n in names if n.startswith("plugins/")]
    selected += ["LICENSE"]
    manifest = {
        **build_info,
        "files": {
            name: hashlib.sha256((ROOT / name).read_bytes()).hexdigest()
            for name in sorted(selected)
        },
    }
    with zipfile.ZipFile(extensions, "w", zipfile.ZIP_DEFLATED) as archive:
        for name in sorted(selected):
            archive.write(ROOT / name, name)
        archive.write(ROOT / "docs/扩展交付与使用.md", "EXTENSIONS.md")
        archive.writestr(
            "EXTENSION-MANIFEST.json",
            json.dumps(manifest, ensure_ascii=False, indent=2) + "\n",
        )
    hashes = {
        path.name: hashlib.sha256(path.read_bytes()).hexdigest()
        for path in (runtime, extensions)
    }
    (output / "SHA256SUMS.txt").write_text(
        "".join(f"{digest}  {name}\n" for name, digest in hashes.items()),
        encoding="utf-8",
    )
    return {**build_info, "sha256": hashes}


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output", type=Path, required=True)
    parser.add_argument("--tag", required=True)
    options = parser.parse_args()
    print(json.dumps(build(options.output, options.tag), ensure_ascii=False, indent=2))
