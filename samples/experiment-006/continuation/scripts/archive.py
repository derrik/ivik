"""Archive completed local runs, exact replies and hash-verified executed code."""

import argparse
import gzip
import hashlib
import json
from pathlib import Path
import shutil
import subprocess
import zipfile

ROOT = Path(__file__).resolve().parents[4]
DEST = Path(__file__).resolve().parents[1]


def sha(data):
    return hashlib.sha256(data).hexdigest()


def source_archive(runtime, config, out, alternatives):
    if out.exists():
        pass  # Verified against the run's complete source manifest below.
    elif (runtime / "executed-source.zip").exists():
        shutil.copy2(runtime / "executed-source.zip", out)
    else:
        sources = {}
        for name, digest in config["sources"].items():
            options = []
            path = ROOT / name
            if path.exists():
                raw = path.read_bytes()
                options.extend([raw, raw.replace(b"from ivik.memory.associative import", b"from ivik.candidates.shared_memory import")])
            for archive in alternatives:
                with zipfile.ZipFile(archive) as z:
                    if name in z.namelist():
                        options.append(z.read(name))
            old = subprocess.run(["git", "show", "HEAD:" + name], cwd=ROOT, capture_output=True)
            if old.returncode == 0:
                options.append(old.stdout)
            match = next((raw for raw in options if sha(raw) == digest), None)
            if match is None:
                raise ValueError("cannot reconstruct executed source: " + name)
            sources[name] = match
        protocol = (ROOT / "docs/experiment-006-continuation-protocol.md").read_bytes()
        if sha(protocol) != config["protocol_sha256"]:
            raise ValueError("protocol changed since execution")
        with zipfile.ZipFile(out, "w", compression=zipfile.ZIP_DEFLATED) as z:
            for name, raw in sorted(sources.items()):
                z.writestr(name, raw)
            z.writestr("docs/experiment-006-continuation-protocol.md", protocol)
    with zipfile.ZipFile(out) as z:
        for name, digest in config["sources"].items():
            if sha(z.read(name)) != digest:
                raise ValueError("source archive mismatch: " + name)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--runtime", type=Path, default=ROOT / ".ivik_home/experiment-006-continuation")
    args = parser.parse_args()
    sections = {"mechanism": args.runtime / "mechanism", "capacity": args.runtime / "capacity-audit/capacity",
                "weaver": args.runtime / "weaver", "lm-poc": args.runtime / "lm-poc",
                "runtime": args.runtime / "runtime"}
    alternatives = list(args.runtime.glob("*/executed-source.zip"))
    for name, runtime in sections.items():
        report = json.loads((runtime / "report.json").read_text())
        config = json.loads((runtime / "config.json").read_text())
        target = DEST / name
        target.mkdir(parents=True, exist_ok=True)
        for p in [runtime / "config.json", runtime / "report.json", *sorted(runtime.glob("*.gz"))]:
            shutil.copy2(p, target / p.name)
        source_archive(runtime, config, target / "executed-source.zip", alternatives)
        if sha((target / "config.json").read_bytes()) != report["config_sha256"]:
            raise ValueError("run config changed")
        print(name, "archived")
    entries = [json.loads(p.read_text()) for p in sorted((sections["weaver"] / "replies").rglob("*.json"))]
    raw = "".join(json.dumps(row, sort_keys=True, ensure_ascii=False) + "\n" for row in entries).encode()
    (DEST / "weaver/replies.jsonl.gz").write_bytes(gzip.compress(raw, mtime=0))
    # Preserve the first capacity pass as a historical measurement, too.
    early = DEST / "capacity-initial"
    early.mkdir(exist_ok=True)
    for name in ("config.json", "report.json", "capacity.json.gz", "executed-source.zip"):
        shutil.copy2(args.runtime / "capacity" / name, early / name)
    # Check the original pilot JSON files against the reviewed commit.
    old_hashes = {}
    base = "b7de1f967384c21f72dea0ee9bbb9d81fb1cf4bb"
    for p in sorted((ROOT / "samples/experiment-006").glob("*.json")):
        name = str(p.relative_to(ROOT))
        original = subprocess.check_output(["git", "show", base + ":" + name], cwd=ROOT)
        if p.read_bytes() != original:
            raise ValueError("historical pilot changed: " + name)
        old_hashes[name] = sha(original)
    files = {str(p.relative_to(DEST)): {"sha256": sha(p.read_bytes()), "bytes": p.stat().st_size}
             for p in sorted(DEST.rglob("*")) if p.is_file() and p.suffix in (".json", ".gz", ".zip", ".png", ".svg", ".py", ".md")
             and p.name not in ("manifest.json", "verification.json")}
    manifest = {"schema": "ivik.experiment006-archive/v1", "reviewed_commit": base,
                "files": files, "historical_pilots_unchanged": old_hashes,
                "reply_entries": len(entries), "paid_calls": 0}
    (DEST / "manifest.json").write_text(json.dumps(manifest, indent=2, sort_keys=True) + "\n")
    print("manifest", len(files), "files", len(entries), "exact replies")


if __name__ == "__main__":
    main()
