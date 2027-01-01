"""Extract the requested XP update from an accepted Modpack ZIP."""

import argparse
import json
from pathlib import Path
from zipfile import ZipFile

from tools.build_release import _render_archive, _safe_relative_path, _sha256

ROOT = "chriz-bg-modpack/campaign-xp/"
MANIFEST = ROOT + "package-manifest.json"
PARTY_SOURCE = "chriz-bg-modpack/bg1-early-party-xp/m_czxpbg.lua"


def build_update(release: Path, *, party: bool = False) -> Path:
    """Package 695 separately from 650-652. Neither update changes WeiDU state."""
    with ZipFile(release) as archive:
        version = archive.read("VERSION").decode("utf-8").strip()
        _safe_relative_path(version, label="version")
        if "/" in version or not version.startswith("v"):
            raise ValueError("Expected a release version")
        if party:
            payloads = {"override/M_CZXPBG.lua": archive.read(PARTY_SOURCE)}
        else:
            payloads = _campaign_payloads(archive)
    kind = "party" if party else "campaign"
    output = release.with_name(f"{kind}-xp-update-{version}.zip")
    data = _render_archive(payloads)
    output.write_bytes(data)
    output.with_suffix(".zip.sha256").write_bytes(f"{_sha256(data)}  {output.name}\n".encode())
    return output


def _campaign_payloads(archive: ZipFile) -> dict[str, bytes]:
    manifest = archive.read(MANIFEST)
    payloads = {MANIFEST: manifest}
    groups = set()
    for name, entry in json.loads(manifest)["files"].items():
        path = _safe_relative_path(name, label="XP update path")
        if path.parts[0] not in {"native", "runtime"}:
            continue
        data = archive.read(ROOT + name)
        if _sha256(data) != entry["sha256"]:
            raise ValueError(f"XP package hash mismatch for {name}")
        groups.add(path.parts[0])
        payloads[ROOT + name] = data
    if groups != {"native", "runtime"}:
        raise ValueError("Incomplete XP runtime")
    return payloads


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("release", type=Path)
    parser.add_argument("--party", action="store_true", help="Build the component 695 override update")
    args = parser.parse_args()
    print(build_update(args.release, party=args.party))
