#!/usr/bin/env python3
"""Run an offline, memory-bounded and resumable full JADX source export."""
import argparse
import hashlib
import json
import os
from pathlib import Path
import subprocess
from concurrent.futures import ThreadPoolExecutor


def inspect_export_unit(out, original):
    row = dict(original)
    path = out / row["source"]
    if not path.is_file() or not path.stat().st_size:
        return row, 0, 0, True, False
    data = path.read_bytes()
    row["sha256"] = hashlib.sha256(data).hexdigest()
    row["has_decompiler_errors"] = any(marker in data for marker in [b"Method not decompiled", b"JADX ERROR", b"method dump skipped"])
    if data.startswith(b"// JADX ERROR: Java source unavailable"):
        row["java_unavailable"] = True
    smali_size, missing_smali = 0, False
    if row["has_decompiler_errors"]:
        smali = path.with_suffix(".smali")
        if not smali.is_file() or not smali.stat().st_size:
            missing_smali = True
        else:
            blob = smali.read_bytes()
            row["smali"] = str(smali.relative_to(out)).replace("\\", "/")
            row["smali_sha256"] = hashlib.sha256(blob).hexdigest()
            smali_size = len(blob)
    return row, len(data), smali_size, False, missing_smali


def audit_export(out):
    """Rebuild the canonical index and account for Java/Smali limitations."""
    missing, absent_smali, fallback_only = [], [], []
    source_bytes = smali_bytes = fallback_count = count = 0
    temporary_index = out / "sources.complete.tmp"
    with (out / "all-source-classes.jsonl").open(encoding="utf-8") as inventory:
        units = [json.loads(line) for line in inventory]
    with ThreadPoolExecutor(max_workers=8) as pool, temporary_index.open("w", encoding="utf-8") as index:
        for row, java_size, smali_size, missing_source, missing_fallback in pool.map(lambda row: inspect_export_unit(out, row), units):
            if missing_source:
                missing.append(row["class"])
                continue
            source_bytes += java_size
            smali_bytes += smali_size
            if row.get("java_unavailable"):
                fallback_only.append(row["class"])
            if row["has_decompiler_errors"]:
                fallback_count += 1
                if missing_fallback:
                    absent_smali.append(row["class"])
            index.write(json.dumps(row, ensure_ascii=False) + "\n")
            count += 1
            if count % 5000 == 0:
                print(json.dumps({"audited_source_units": count, "total": len(units)}), flush=True)
    os.replace(temporary_index, out / "sources.jsonl")
    result = {"exported_units": count, "missing_units": missing, "classes_with_decompiler_errors": fallback_count,
              "smali_missing_for_error_classes": absent_smali, "smali_only_units": fallback_only,
              "source_bytes": source_bytes, "fallback_smali_bytes": smali_bytes,
              "complete_export": not missing and not absent_smali, "target_executed": False,
              "all_method_semantics_verified": False}
    (out / "completion.json").write_text(json.dumps(result, ensure_ascii=False, indent=2), encoding="utf-8")
    if missing or absent_smali:
        raise RuntimeError("Export has missing evidence; inspect completion.json")
    return result


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("apk", type=Path)
    parser.add_argument("--out", required=True, type=Path)
    parser.add_argument("--jar", required=True, type=Path)
    parser.add_argument("--jdk", required=True, type=Path)
    parser.add_argument("--temp", required=True, type=Path)
    parser.add_argument("--batch-size", type=int, default=4000)
    parser.add_argument("--heap-mb", type=int, default=4096)
    parser.add_argument("--max-batches", type=int, default=40)
    args = parser.parse_args()
    if min(args.batch_size, args.heap_mb, args.max_batches) < 1:
        parser.error("positive limits are required")
    out, temporary = args.out.resolve(), args.temp.resolve()
    out.mkdir(parents=True, exist_ok=True)
    temporary.mkdir(parents=True, exist_ok=True)
    build = out / "exporter-build"
    build.mkdir(exist_ok=True)
    suffix = ".exe" if os.name == "nt" else ""
    java, javac = (args.jdk / "bin" / (name + suffix) for name in ["java", "javac"])
    env = dict(os.environ, TEMP=str(temporary), TMP=str(temporary))
    subprocess.run([str(javac), "-classpath", str(args.jar.resolve()), "-d", str(build),
                    str(Path(__file__).with_name("DecompileApk.java"))], check=True, env=env)
    previous = -1
    for number in range(1, args.max_batches + 1):
        log = out / ("run-%03d.log" % number)
        err = out / ("run-%03d.err.log" % number)
        # Do not pass '*': the Windows Java launcher expands that argument.
        command = [str(java), "-Xmx%dm" % args.heap_mb, "-Djava.io.tmpdir=" + str(temporary),
                   "-cp", str(args.jar.resolve()) + os.pathsep + str(build), "DecompileApk",
                   str(args.apk.resolve()), str(out), "_ALL_", str(args.batch_size)]
        with log.open("w", encoding="utf-8") as stdout, err.open("w", encoding="utf-8") as stderr:
            result = subprocess.run(command, env=env, stdout=stdout, stderr=stderr)
        count = sum(1 for _ in (out / "sources").rglob("*.java"))
        print(json.dumps({"batch": number, "exit": result.returncode, "source_files": count}), flush=True)
        summary = out / "summary.json"
        if result.returncode == 0 and summary.exists():
            if json.loads(summary.read_text(encoding="utf-8")).get("finished"):
                audit_export(out)
                return
        if count <= previous:
            raise RuntimeError("No source export progress; inspect " + str(err))
        previous = count
    raise RuntimeError("Batch limit reached; run again to resume the export")


if __name__ == "__main__":
    main()
