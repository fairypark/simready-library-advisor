"""Build an allowlisted, reproducible local marketplace archive."""
import hashlib
import json
from pathlib import Path
from zipfile import ZipFile, ZipInfo, ZIP_DEFLATED

ROOT = Path(__file__).resolve().parents[1]
NAME = "simready-library-advisor"
PLUGIN = Path("plugins") / NAME
SKILL = PLUGIN / "skills" / NAME
MANIFEST = PLUGIN/".codex-plugin/plugin.json"
FILES = [Path("README.md"), Path("LICENSE"), Path(".agents/plugins/marketplace.json"), MANIFEST,
         SKILL/"SKILL.md", SKILL/"agents/openai.yaml", SKILL/"references/operations.md",
         *(SKILL/"scripts"/f"{stem}.py" for stem in ("catalog", "simready", "ue_lab", "ue_probe",
                                                    "ue_import", "ue_organize", "ue_live", "ue_bridge"))]


def build():
    version = json.loads((ROOT/MANIFEST).read_bytes())["version"]
    out = ROOT/"dist"/f"{NAME}-{version}.zip"
    out.parent.mkdir(exist_ok=True)
    with ZipFile(out, "w") as z:
        for path in FILES:
            file = ROOT/path
            if file.resolve() != file or not file.is_file():
                raise ValueError(f"Unexpected source: {path}")
            info = ZipInfo(f"{NAME}/{path.as_posix()}", (2026, 1, 1, 0, 0, 0))
            info.create_system = 3
            info.external_attr = 0o100644 << 16
            z.writestr(info, file.read_bytes(), compress_type=ZIP_DEFLATED)
    with ZipFile(out) as z:
        if z.testzip() or len(z.namelist()) != len(FILES):
            raise ValueError("ZIP validation failed")
        print(*z.namelist(), sep="\n")
    checksum = hashlib.sha256(out.read_bytes()).hexdigest()
    out.with_suffix(".zip.sha256").write_text(f"{checksum}  {out.name}\n", encoding="ascii")
    print(checksum, out)


if __name__ == "__main__":
    build()
