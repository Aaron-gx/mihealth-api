#!/usr/bin/env python3
"""Browse the offline APK evidence without loading the target application.

Examples: python tools/recon.py status
          python tools/recon.py classes --query Ota
          python tools/recon.py source com.xiaomi.fitness.app.CloudInterceptor
          python tools/recon.py contracts --query diet
          python tools/recon.py models --query LatestFitnessData
"""
import argparse
import hashlib
import json
from pathlib import Path

DEFAULT_ROOT = Path(__file__).resolve().parents[2] / "analysis" / "reconstruction"


def records(path):
    """The exporter can still be appending its last record."""
    with path.open(encoding="utf-8-sig") as stream:
        for line in stream:
            if not line.endswith("\n"):
                continue
            if line.strip():
                yield json.loads(line)


def source(root, name):
    requested = name
    owners_path = root / "jadx" / "class-source-owners.jsonl"
    digest = hashlib.sha256(name.encode("utf-8")).hexdigest()
    direct = root / "jadx" / "sources" / digest[:2] / (digest + ".java")
    if not direct.exists() and owners_path.exists():
        for row in records(owners_path):
            if row["class"] == name:
                name = row["source_owner"]
                break
    while name:
        digest = hashlib.sha256(name.encode("utf-8")).hexdigest()
        path = root / "jadx" / "sources" / digest[:2] / (digest + ".java")
        if path.is_file():
            result = {"requested_class": requested, "exported_class": name,
                      "source": str(path.resolve()),
                      "sha256": hashlib.sha256(path.read_bytes()).hexdigest()}
            smali = path.with_suffix(".smali")
            if smali.exists():
                result["smali"] = str(smali.resolve())
            return result
        if "$" not in name:
            break
        name = name.rsplit("$", 1)[0]
    raise FileNotFoundError("Class has no exported source yet: " + requested)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("action", choices=["status", "classes", "source", "contracts", "models"])
    parser.add_argument("class_name", nargs="?")
    parser.add_argument("--analysis-root", type=Path, default=DEFAULT_ROOT)
    parser.add_argument("--query", default="")
    parser.add_argument("--limit", type=int, default=30)
    parser.add_argument("--print-source", action="store_true")
    args = parser.parse_args()
    root = args.analysis_root.resolve()
    if args.limit < 1:
        parser.error("--limit must be positive")
    if args.action == "source":
        if not args.class_name:
            parser.error("source requires the exact original class name")
        result = source(root, args.class_name)
        if args.print_source:
            print(Path(result["source"]).read_text(encoding="utf-8"))
            return
    elif args.action == "status":
        result = {"analysis_root": str(root), "target_executed": False}
        for name, rel in [("dex", "dex-index/summary.json"), ("http", "dex-index/contract-index-summary.json"),
                          ("jadx", "jadx/summary.json"), ("class_coverage", "jadx/class-coverage.json")]:
            path = root / rel
            if path.is_file():
                result[name] = json.loads(path.read_text(encoding="utf-8-sig"))
        if (root / "jadx/completion.json").is_file():
            completion = json.loads((root / "jadx/completion.json").read_text(encoding="utf-8"))
            result["source_export"] = {k: len(v) if isinstance(v, list) else v for k, v in completion.items()}
        if "jadx" not in result and (root / "jadx/sources.jsonl").exists():
            result["jadx"] = {"finished": False, "exported_records": sum(1 for _ in records(root / "jadx/sources.jsonl"))}
    elif args.action == "classes":
        path = root / "dex-index/all-classes.txt"
        matches = []
        count = 0
        with path.open(encoding="utf-8") as stream:
            for line in stream:
                name = line.strip()
                if args.query.casefold() in name.casefold():
                    count += 1
                    if len(matches) < args.limit:
                        matches.append(name)
        result = {"matches": matches, "total_matches": count, "shown": len(matches)}
    else:
        rel = "http-contracts.jsonl" if args.action == "contracts" else "wire-models.jsonl"
        path = root / "dex-index" / rel
        count = 0
        matches = []
        for record in records(path):
            if args.query.casefold() in json.dumps(record, ensure_ascii=False).casefold():
                count += 1
                if len(matches) < args.limit:
                    matches.append(record)
        result = {"matches": matches, "total_matches": count, "shown": len(matches), "source": str(path)}
    print(json.dumps(result, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
