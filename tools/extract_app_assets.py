#!/usr/bin/env python3
"""Safely extract packaged RN/protobuf evidence; never execute bundled code.

python tools/extract_app_assets.py ../sample/base.apk --out ../analysis/reconstruction

Archives are handled as data. Links, special files, path traversal, Windows
aliases, case collisions and oversized payloads are rejected. Existing output
must have identical bytes; this tool never silently overwrites other work.
"""
from __future__ import annotations

import argparse
from collections import Counter
import hashlib
import io
import json
from pathlib import Path, PurePosixPath
import re
import stat
import tarfile
import zipfile


MAX_FILE = 64 * 1024 * 1024
MAX_TOTAL = 512 * 1024 * 1024
MAX_ENTRIES = 20000
MAX_RATIO = 1000
BUNDLES = {"plugin": "assets/plugin/app.bundle", "sdk": "assets/plugin_rn_sdk/sdk.bundle",
           **{name: f"assets/builtin_bundles_skytree/{name}.zip"
              for name in ("common", "dial", "health", "init", "mine", "sport")}}


class AssetError(ValueError):
    pass


def digest(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def safe_name(name: str) -> str:
    """Return a portable relative archive name, rejecting Windows aliases."""
    if not name or "\\" in name or "\0" in name or ":" in name or name.startswith("/"):
        raise AssetError(f"unsafe archive path: {name!r}")
    clean = name[:-1] if name.endswith("/") else name
    parts = clean.split("/")
    for part in parts:
        if (not part or part in (".", "..") or part.endswith((".", " "))
                or any(ord(c) < 32 for c in part)
                or re.match(r"^(CON|PRN|AUX|NUL|COM[1-9]|LPT[1-9])(?:\.|$)", part, re.I)):
            raise AssetError(f"unsafe archive path: {name!r}")
    return "/".join(parts)


def no_links(path: Path):
    path = path.absolute()
    for parent in reversed([path, *path.parents]):
        try:
            info = parent.lstat()
        except FileNotFoundError:
            continue
        if stat.S_ISLNK(info.st_mode) or getattr(info, "st_file_attributes", 0) & 0x400:
            raise AssetError(f"symlink/reparse output path refused: {parent}")


class Writer:
    def __init__(self, root: Path):
        no_links(root)
        self.root = root.absolute()
        self.root.mkdir(parents=True, exist_ok=True)
        self.rows = []
        self.seen = {}
        self.total = 0

    def write(self, path: str, data: bytes, source: str, *, alias_of=None):
        name = safe_name(path)
        folded = name.casefold()
        if folded in self.seen:
            raise AssetError(f"duplicate/case-colliding output: {name}")
        if len(data) > MAX_FILE or self.total + len(data) > MAX_TOTAL:
            raise AssetError(f"output size limit exceeded: {name}")
        if len(self.seen) >= MAX_ENTRIES:
            raise AssetError("output entry limit exceeded")
        self.seen[folded] = name
        target = self.root.joinpath(*PurePosixPath(name).parts)
        no_links(target)
        target.parent.mkdir(parents=True, exist_ok=True)
        if target.exists():
            if not target.is_file() or target.stat().st_size != len(data) or digest(target.read_bytes()) != digest(data):
                raise AssetError(f"existing output differs; refusing overwrite: {target}")
        else:
            with target.open("xb") as stream:
                stream.write(data)
        self.total += len(data)
        row = {"path": name, "source": source, "size": len(data), "sha256": digest(data)}
        if alias_of:
            row["alias_of"] = alias_of
        self.rows.append(row)
        return row


def zip_members(data: bytes):
    with zipfile.ZipFile(io.BytesIO(data)) as archive:
        members = archive.infolist()
        if len(members) > MAX_ENTRIES:
            raise AssetError("too many ZIP members")
        seen, total = set(), 0
        for item in members:
            name = safe_name(item.filename)
            if name.casefold() in seen:
                raise AssetError(f"duplicate/case-colliding ZIP member: {name}")
            seen.add(name.casefold())
            mode = item.external_attr >> 16
            if stat.S_ISLNK(mode) or (stat.S_IFMT(mode) not in (0, stat.S_IFREG, stat.S_IFDIR)):
                raise AssetError(f"ZIP special file/link refused: {name}")
            if item.flag_bits & 1:
                raise AssetError(f"encrypted ZIP member refused: {name}")
            total += item.file_size
            if (item.file_size > MAX_FILE or total > MAX_TOTAL
                    or item.file_size > max(1, item.compress_size) * MAX_RATIO):
                raise AssetError(f"ZIP expansion limit exceeded: {name}")
            if not item.is_dir():
                yield name, archive.read(item)


def tar_members(data: bytes):
    with tarfile.open(fileobj=io.BytesIO(data), mode="r:*") as archive:
        seen, total, count = set(), 0, 0
        for item in archive:
            count += 1
            if count > MAX_ENTRIES:
                raise AssetError("too many TAR members")
            name = safe_name(item.name)
            if name.casefold() in seen:
                raise AssetError(f"duplicate/case-colliding TAR member: {name}")
            seen.add(name.casefold())
            if not (item.isdir() or item.isreg()) or item.sparse:
                raise AssetError(f"TAR special file/link refused: {name}")
            total += item.size
            if item.size > MAX_FILE or total > MAX_TOTAL:
                raise AssetError(f"TAR expansion limit exceeded: {name}")
            if item.isreg():
                file = archive.extractfile(item)
                if file is None:
                    raise AssetError(f"unreadable TAR member: {name}")
                with file:
                    payload = file.read(MAX_FILE + 1)
                if len(payload) != item.size:
                    raise AssetError(f"TAR member size mismatch: {name}")
                yield name, payload


def javascript_kind(data: bytes) -> str:
    if data[:4] == b"PK\x03\x04":
        return "zip"
    if data[:8] == bytes.fromhex("c61fbc03c103191f"):
        return "hermes_bytecode"
    try:
        sample = data[:4096].decode("utf-8-sig")
    except UnicodeError:
        return "binary_unknown"
    if "\0" not in sample and re.search(r"\b(?:var|const|let|function|require|__d|global|exports|import)\b|!function|\(function", sample):
        return "javascript_text_candidate"
    return "text_or_binary_unknown"


# Tokenize before counting declarations so comments/string literals cannot add
# phantom messages, services or imports. This does not claim protoc validation.
_TOKEN = re.compile(r'(?P<space>\s+)|(?P<line>//[^\r\n]*)|(?P<block>/\*.*?\*/)|(?P<string>"(?:\\.|[^"\\])*"|\'(?:\\.|[^\'\\])*\')|(?P<id>[A-Za-z_][A-Za-z_0-9]*)|(?P<num>-?\d+)|(?P<punct>.)', re.S)


def proto_declarations(text: str) -> dict:
    tokens = [m.group() for m in _TOKEN.finditer(text) if m.lastgroup not in ("space", "line", "block")]
    result = {"syntax": None, "package": None, "java_package": None,
              "messages": [], "enums": [], "services": [], "rpcs": [], "imports": []}
    stack, pending, i = [], None, 0
    ident = re.compile(r"^[A-Za-z_][A-Za-z_0-9]*$")
    while i < len(tokens):
        word = tokens[i]
        if word in ("message", "enum", "service") and i + 2 < len(tokens) and ident.match(tokens[i + 1]) and tokens[i + 2] == "{":
            names = [name for name in stack if name]
            full = ".".join(names + [tokens[i + 1]])
            result[{"message": "messages", "enum": "enums", "service": "services"}[word]].append(full)
            pending = tokens[i + 1]
        elif word == "rpc" and i + 2 < len(tokens) and ident.match(tokens[i + 1]) and tokens[i + 2] == "(":
            result["rpcs"].append(".".join([n for n in stack if n] + [tokens[i + 1]]))
        elif word == "{":
            stack.append(pending)
            pending = None
        elif word == "}":
            if not stack:
                raise AssetError("unbalanced protobuf closing brace")
            stack.pop()
        elif word == "import" and not stack:
            start = i + 1
            qualifier = tokens[start] if start < len(tokens) and tokens[start] in ("public", "weak") else None
            start += bool(qualifier)
            if start < len(tokens) and tokens[start].startswith(('"', "'")):
                result["imports"].append({"path": tokens[start][1:-1], "qualifier": qualifier})
        elif word == "package" and not stack:
            end = i + 1
            while end < len(tokens) and tokens[end] != ";":
                end += 1
            result["package"] = "".join(tokens[i + 1:end])
        elif word in ("syntax", "java_package") and not stack and i + 2 < len(tokens) and tokens[i + 1] == "=":
            result[word] = tokens[i + 2].strip('"\'')
        i += 1
    if stack:
        raise AssetError("unbalanced protobuf opening brace")
    return result


def proto_category(path: str, declarations: dict) -> tuple[str, str]:
    base = PurePosixPath(path).name
    if path.startswith("google/") or declarations["package"] == "google.protobuf":
        return "protobuf_standard", "Google well-known types/compiler descriptors; not wearable control"
    if base == "nanopb.proto":
        return "protobuf_tooling", "nanopb code-generation options"
    if declarations["package"] and ("idm" in declarations["package"] or "mi_connect_service" in declarations["package"]):
        return "interprocess_or_connectivity", "IDM/security/property IPC schema; no BLE command mapping established"
    if base in ("phn.proto", "sport_efect.proto", "sport_summary2.proto"):
        return "health_or_sport_data", "exercise/result/summary records; not transport/control by themselves"
    if base in ("como_setting_upload.proto", "silence_mode.proto", "standbydial.proto"):
        return "settings_or_snapshot", "setting/state/enum definitions; write direction is not proven by a declaration"
    if (base in ("nfc.proto", "backlightTime.proto", "use_time_slot.proto", "event.proto", "event_base.proto", "statis_base.proto")
            or any("Event" in name or "Statistics" in name or "Statistic" in name for name in declarations["messages"])):
        return "device_telemetry_or_usage", "event/counter/usage/state reports; names such as NFC/Alipay/OTA do not establish control protocols"
    return "unclassified", "requires call-site evidence"


def extract(apk_path: Path, out: Path):
    writer = Writer(out)
    bundle_summary, proto_summary, source_maps = [], [], []
    with zipfile.ZipFile(apk_path) as apk:
        names = apk.namelist()
        if len(names) != len(set(names)):
            raise AssetError("duplicate APK member names")
        for group, source in BUNDLES.items():
            item = apk.getinfo(source)
            if item.file_size > MAX_FILE:
                raise AssetError(f"APK bundle exceeds file limit: {source}")
            blob = apk.read(item)
            root = f"javascript/{group}"
            kind = javascript_kind(blob)
            bundle_summary.append({"bundle": group, "source": source, "size": len(blob), "sha256": digest(blob), "kind": kind})
            if kind == "zip":
                members = list(zip_members(blob))
                if group == "plugin":
                    extracted = [(name, payload, source + "!/" + name) for name, payload in members]
                else:
                    if len(members) != 1 or not members[0][0].endswith(".tar"):
                        raise AssetError(f"unexpected RN wrapper layout: {source}")
                    tar_name, tar_data = members[0]
                    extracted = [(name, payload, source + "!/" + tar_name + "!/" + name)
                                 for name, payload in tar_members(tar_data)]
            else:
                extracted = [("index.android.bundle", blob, source)]
            for name, payload, origin in extracted:
                row = writer.write(root + "/" + name, payload, origin)
                if name.endswith((".js", ".hbc", ".kbc", ".bundle")):
                    row["kind"] = javascript_kind(payload)
                if name == "index.android.bundle":
                    row["kind"] = javascript_kind(payload)
                    if row["kind"] == "javascript_text_candidate":
                        writer.write(root + "/index.js", payload, origin, alias_of=row["path"])
                elif name.endswith(".map"):
                    value = json.loads(payload)
                    source_maps.append({"path": row["path"], "version": value.get("version"),
                                        "file": value.get("file"), "sourceRoot": value.get("sourceRoot"),
                                        "source_count": len(value.get("sources", [])),
                                        "embedded_source_count": sum(s is not None for s in value.get("sourcesContent", [])),
                                        "sources": value.get("sources", []),
                                        "limitations": "Source paths are metadata; no referenced file was read or fetched."})
        proto_names = {safe_name(n) for n in names if n.endswith(".proto")}
        for name in sorted(proto_names):
            item = apk.getinfo(name)
            if item.file_size > MAX_FILE:
                raise AssetError(f"proto file exceeds limit: {name}")
            payload = apk.read(item)
            row = writer.write("protobuf/" + name, payload, name)
            declarations = proto_declarations(payload.decode("utf-8-sig"))
            category, reason = proto_category(name, declarations)
            for dependency in declarations["imports"]:
                dependency["present_at_apk_root"] = dependency["path"] in proto_names
            proto_summary.append({**row, **declarations, "category": category, "category_reason": reason})
    totals = {kind: sum(len(row[kind]) for row in proto_summary) for kind in ("messages", "enums", "services", "rpcs")}
    report = {"artifact": str(apk_path.resolve()), "apk_sha256": digest(apk_path.read_bytes()),
              "evidence_type": "static packaged assets", "bundle_count": len(bundle_summary),
              "bundles": bundle_summary, "source_maps": source_maps,
              "protobuf": {"file_count": len(proto_summary), **totals,
                           "category_counts": dict(Counter(r["category"] for r in proto_summary)),
                           "missing_imports": [{"source": r["path"], **d} for r in proto_summary for d in r["imports"] if not d["present_at_apk_root"]],
                           "files": proto_summary},
              "files": list(writer.rows), "output_bytes": writer.total,
              "limitations": ["No JavaScript, bytecode, native library or target app was executed.",
                              "Text/magic classification and protobuf lexical declarations are static evidence, not runtime behavior or protoc validation.",
                              "No untrusted sourcemap path was fetched or materialized.",
                              "Protobuf categories describe schema content; directions/commands require call sites."]}
    report_path = out / "app-assets-manifest.json"
    no_links(report_path)
    # A previous release wrote CRLF on Windows; equivalent generated JSON can
    # be reused without rewriting those bytes. Different content still fails.
    equivalent = False
    if report_path.is_file():
        try:
            equivalent = json.loads(report_path.read_bytes()) == report
        except (ValueError, UnicodeError):
            pass
    if not equivalent:
        writer.write("app-assets-manifest.json", json.dumps(report, ensure_ascii=False, indent=2).encode("utf8"),
                     "generated static inventory")
    return report


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("apk", type=Path)
    parser.add_argument("--out", type=Path, required=True)
    args = parser.parse_args(argv)
    try:
        result = extract(args.apk, args.out)
    except (OSError, AssetError, zipfile.BadZipFile, tarfile.TarError, UnicodeError, json.JSONDecodeError) as exc:
        parser.exit(2, f"{exc}\n")
    print(json.dumps({"bundle_count": result["bundle_count"], "protobuf_files": result["protobuf"]["file_count"],
                      **{k: result["protobuf"][k] for k in ("messages", "enums", "services", "rpcs")},
                      "missing_imports": len(result["protobuf"]["missing_imports"]),
                      "output_bytes": result["output_bytes"]}))


if __name__ == "__main__":
    main()
