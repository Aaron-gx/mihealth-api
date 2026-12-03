#!/usr/bin/env python3
"""Offline, lossless declaration/annotation index for every DEX in an APK.

No third-party dependencies or target execution. This is a DEX table reader,
not a Java decompiler: code offsets are retained but bytecode is not interpreted.
Usage: python tools/apk_inventory.py sample.apk --out analysis/dex-index
"""
from __future__ import annotations

import argparse
import collections
import hashlib
import json
import re
import struct
import zipfile
import zlib
from pathlib import Path


class DexError(ValueError):
    """Invalid, unsupported or out-of-bounds DEX data."""


def descriptor_name(descriptor: str) -> str:
    return descriptor[1:-1].replace("/", ".") if descriptor.startswith("L") else descriptor


class Dex:
    def __init__(self, data: bytes, name: str = "classes.dex"):
        self.data, self.name = data, name
        self._annotation_cache = {}
        self._annotation_set_cache = {}
        self._type_list_cache = {}
        self._proto_cache = {}
        self._field_cache = {}
        self._method_cache = {}
        if len(data) < 112 or data[:4] != b"dex\n" or data[7] != 0:
            raise DexError(f"{name}: not a standard DEX file")
        self.version = data[4:7].decode("ascii")
        if self.version not in {"035", "037", "038", "039", "040"}:
            raise DexError(f"{name}: unsupported DEX version {self.version}")
        if self.u32(36) != 112 or self.u32(40) != 0x12345678:
            raise DexError(f"{name}: unsupported header size or byte order")
        if self.u32(32) != len(data):
            raise DexError(f"{name}: header file_size does not match actual bytes")
        if self.u32(8) != zlib.adler32(data[12:]) & 0xFFFFFFFF:
            raise DexError(f"{name}: Adler32 mismatch")
        if data[12:32] != hashlib.sha1(data[32:]).digest():
            raise DexError(f"{name}: SHA1 signature mismatch")
        self.sha256 = hashlib.sha256(data).hexdigest()
        self.counts = {}
        self.offsets = {}
        for label, at, size in [("strings", 56, 4), ("types", 64, 4),
                                ("protos", 72, 12), ("fields", 80, 8),
                                ("methods", 88, 8), ("classes", 96, 32)]:
            count, offset = self.u32(at), self.u32(at + 4)
            self.check(offset, count * size)
            if count and offset < 112:
                raise DexError(f"{name}: invalid {label} table offset")
            self.counts[label], self.offsets[label] = count, offset
        self.strings = [self.read_string(self.u32(self.offsets["strings"] + i * 4))
                        for i in range(self.counts["strings"])]
        self.types = [self.string(self.u32(self.offsets["types"] + i * 4))
                      for i in range(self.counts["types"])]

    def check(self, offset: int, size: int = 1):
        if offset < 0 or size < 0 or offset + size > len(self.data):
            raise DexError(f"{self.name}: out-of-bounds range {offset:#x}+{size:#x}")

    def u16(self, offset: int) -> int:
        self.check(offset, 2)
        return struct.unpack_from("<H", self.data, offset)[0]

    def u32(self, offset: int) -> int:
        self.check(offset, 4)
        return struct.unpack_from("<I", self.data, offset)[0]

    def uleb(self, offset: int) -> tuple[int, int]:
        result = 0
        for shift in range(0, 35, 7):
            self.check(offset)
            b = self.data[offset]
            offset += 1
            if shift == 28 and b > 0x0F:
                raise DexError(f"{self.name}: invalid uint32 ULEB128")
            result |= (b & 0x7F) << shift
            if not b & 0x80:
                return result, offset
        raise DexError(f"{self.name}: unterminated ULEB128")

    def read_string(self, offset: int) -> str:
        declared_size, offset = self.uleb(offset)
        end = self.data.find(b"\0", offset)
        if end < 0:
            raise DexError(f"{self.name}: unterminated string_data_item")
        raw = self.data[offset:end].replace(b"\xc0\x80", b"\x00")
        try:
            value = raw.decode("utf-8", "surrogatepass")
        except UnicodeDecodeError as exc:
            raise DexError(f"{self.name}: invalid MUTF8 string") from exc
        utf16 = value.encode("utf-16-le", "surrogatepass")
        if len(utf16) // 2 != declared_size:
            raise DexError(f"{self.name}: string UTF16 length mismatch")
        return utf16.decode("utf-16-le", "surrogatepass")

    def string(self, index: int) -> str:
        if index >= len(self.strings):
            raise DexError(f"{self.name}: invalid string index {index}")
        return self.strings[index]

    def type(self, index: int) -> str:
        if index >= len(self.types):
            raise DexError(f"{self.name}: invalid type index {index}")
        return self.types[index]

    def type_list(self, offset: int) -> list[str]:
        if not offset:
            return []
        if offset not in self._type_list_cache:
            size = self.u32(offset)
            self.check(offset + 4, size * 2)
            self._type_list_cache[offset] = [self.type(self.u16(offset + 4 + i * 2))
                                            for i in range(size)]
        return self._type_list_cache[offset]

    def proto(self, index: int) -> dict:
        if index not in self._proto_cache:
            if index >= self.counts["protos"]:
                raise DexError(f"{self.name}: invalid proto index {index}")
            off = self.offsets["protos"] + index * 12
            params = self.type_list(self.u32(off + 8))
            ret = self.type(self.u32(off + 4))
            self._proto_cache[index] = {"parameters": params, "return_type": ret,
                                        "descriptor": "(" + "".join(params) + ")" + ret}
        return self._proto_cache[index]

    def field(self, index: int) -> dict:
        if index not in self._field_cache:
            if index >= self.counts["fields"]:
                raise DexError(f"{self.name}: invalid field index {index}")
            off = self.offsets["fields"] + index * 8
            self._field_cache[index] = {"index": index,
                "owner": self.type(self.u16(off)), "type": self.type(self.u16(off + 2)),
                "name": self.string(self.u32(off + 4))}
        return self._field_cache[index]

    def method(self, index: int) -> dict:
        if index not in self._method_cache:
            if index >= self.counts["methods"]:
                raise DexError(f"{self.name}: invalid method index {index}")
            off = self.offsets["methods"] + index * 8
            self._method_cache[index] = {"index": index,
                "owner": self.type(self.u16(off)), "name": self.string(self.u32(off + 4)),
                **self.proto(self.u16(off + 2))}
        return self._method_cache[index]

    def encoded_annotation(self, offset: int, depth: int = 0) -> tuple[dict, int]:
        if depth > 64:
            raise DexError(f"{self.name}: annotation nesting limit exceeded")
        index, offset = self.uleb(offset)
        count, offset = self.uleb(offset)
        self.check(offset, count * 2)  # each pair has at least two bytes
        values = {}
        for _ in range(count):
            name, offset = self.uleb(offset)
            value, offset = self.encoded_value(offset, depth + 1)
            key = self.string(name)
            if key in values:
                raise DexError(f"{self.name}: duplicate annotation element")
            values[key] = value
        return {"type": self.type(index), "values": values}, offset

    def encoded_value(self, offset: int, depth: int = 0) -> tuple[object, int]:
        if depth > 64:
            raise DexError(f"{self.name}: encoded value nesting limit exceeded")
        self.check(offset)
        byte = self.data[offset]
        offset += 1
        kind, arg = byte & 0x1F, byte >> 5
        if kind == 0x1C:  # array
            if arg:
                raise DexError("VALUE_ARRAY has nonzero value_arg")
            count, offset = self.uleb(offset)
            self.check(offset, count)
            values = []
            for _ in range(count):
                value, offset = self.encoded_value(offset, depth + 1)
                values.append(value)
            return values, offset
        if kind == 0x1D:  # annotation
            if arg:
                raise DexError("VALUE_ANNOTATION has nonzero value_arg")
            return self.encoded_annotation(offset, depth + 1)
        if kind == 0x1E:
            if arg:
                raise DexError("VALUE_NULL has nonzero value_arg")
            return None, offset
        if kind == 0x1F:
            if arg > 1:
                raise DexError("VALUE_BOOLEAN has invalid value_arg")
            return bool(arg), offset
        maxima = {0x00: 0, 0x02: 1, 0x03: 1, 0x04: 3, 0x06: 7,
                  0x10: 3, 0x11: 7, 0x15: 3, 0x16: 3, 0x17: 3,
                  0x18: 3, 0x19: 3, 0x1A: 3, 0x1B: 3}
        if kind not in maxima or arg > maxima[kind]:
            raise DexError(f"{self.name}: invalid encoded value {byte:#x}")
        size = arg + 1
        self.check(offset, size)
        raw = self.data[offset:offset + size]
        offset += size
        unsigned = int.from_bytes(raw, "little")
        if kind in {0x00, 0x02, 0x04, 0x06}:
            return int.from_bytes(raw, "little", signed=True), offset
        if kind == 0x03:
            return unsigned, offset
        if kind in {0x10, 0x11}:
            # DEX floats are right-zero-extended; preserve IEEE bits including NaN.
            width = 4 if kind == 0x10 else 8
            bits = unsigned << ((width - size) * 8)
            return {"kind": "float" if width == 4 else "double",
                    "bits": f"{bits:0{width * 2}x}"}, offset
        if kind == 0x17:
            return self.string(unsigned), offset
        if kind == 0x18:
            return {"type_reference": self.type(unsigned)}, offset
        if kind in {0x19, 0x1B}:
            return {"enum" if kind == 0x1B else "field_reference": self.field(unsigned)}, offset
        if kind == 0x1A:
            return {"method_reference": self.method(unsigned)}, offset
        if kind == 0x15:
            return {"method_type": self.proto(unsigned)}, offset
        return {"method_handle_index": unsigned}, offset

    def annotation_set(self, offset: int) -> list[dict]:
        if not offset:
            return []
        if offset not in self._annotation_set_cache:
            count = self.u32(offset)
            self.check(offset + 4, count * 4)
            annotations = []
            for i in range(count):
                at = self.u32(offset + 4 + i * 4)
                if at not in self._annotation_cache:
                    self.check(at)
                    visibility = self.data[at]
                    if visibility > 2:
                        raise DexError(f"{self.name}: invalid annotation visibility")
                    ann, _ = self.encoded_annotation(at + 1)
                    self._annotation_cache[at] = {"visibility": visibility, **ann}
                annotations.append(self._annotation_cache[at])
            self._annotation_set_cache[offset] = annotations
        return self._annotation_set_cache[offset]

    def annotation_directory(self, offset: int) -> dict:
        if not offset:
            return {"class": [], "fields": {}, "methods": {}, "parameters": {}}
        self.check(offset, 16)
        result = {"class": self.annotation_set(self.u32(offset)),
                  "fields": {}, "methods": {}, "parameters": {}}
        counts = [self.u32(offset + i * 4) for i in range(1, 4)]
        self.check(offset + 16, sum(counts) * 8)
        cursor = offset + 16
        for key, count in zip(["fields", "methods", "parameters"], counts):
            for _ in range(count):
                index, annotation_offset = self.u32(cursor), self.u32(cursor + 4)
                cursor += 8
                (self.field if key == "fields" else self.method)(index)
                if key == "parameters":
                    size = self.u32(annotation_offset)
                    self.check(annotation_offset + 4, size * 4)
                    value = [self.annotation_set(self.u32(annotation_offset + 4 + i * 4))
                             for i in range(size)]
                else:
                    value = self.annotation_set(annotation_offset)
                result[key][index] = value
        return result

    def classes(self):
        for i in range(self.counts["classes"]):
            off = self.offsets["classes"] + i * 32
            class_id, flags, super_id, interfaces, source_id, anns, class_data, static_values = (
                self.u32(off + j * 4) for j in range(8))
            descriptor = self.type(class_id)
            annotations = self.annotation_directory(anns)
            record = {"dex": self.name, "class_def_index": i, "descriptor": descriptor,
                      "name": descriptor_name(descriptor), "access_flags": flags,
                      "superclass": None if super_id == 0xFFFFFFFF else self.type(super_id),
                      "interfaces": self.type_list(interfaces),
                      "source_file": None if source_id == 0xFFFFFFFF else self.string(source_id),
                      "annotations": annotations["class"], "fields": [], "methods": []}
            if class_data:
                counts = []
                cursor = class_data
                for _ in range(4):
                    count, cursor = self.uleb(cursor)
                    counts.append(count)
                for kind, count in zip(["static", "instance", "direct", "virtual"], counts):
                    index = 0
                    self.check(cursor, count * (2 if kind in {"static", "instance"} else 3))
                    for _ in range(count):
                        delta, cursor = self.uleb(cursor)
                        index += delta
                        access, cursor = self.uleb(cursor)
                        if kind in {"static", "instance"}:
                            member = {**self.field(index), "kind": kind,
                                      "access_flags": access,
                                      "annotations": annotations["fields"].get(index, [])}
                            record["fields"].append(member)
                        else:
                            code, cursor = self.uleb(cursor)
                            if code:
                                self.check(code, 16)
                                # The instruction array must fit in the DEX image.
                                self.check(code + 16, self.u32(code + 12) * 2)
                            member = {**self.method(index), "kind": kind,
                                      "access_flags": access, "code_offset": code,
                                      "annotations": annotations["methods"].get(index, []),
                                      "parameter_annotations": annotations["parameters"].get(index, [])}
                            record["methods"].append(member)
                        if member["owner"] != descriptor:
                            raise DexError(f"{self.name}: member declared by different class")
            if static_values:
                count, cursor = self.uleb(static_values)
                static_fields = [f for f in record["fields"] if f["kind"] == "static"]
                if count > len(static_fields):
                    raise DexError(f"{self.name}: static value count exceeds static field count")
                for field in static_fields[:count]:
                    field["initial_value"], cursor = self.encoded_value(cursor)
            yield record

    def instructions(self, code_offset):
        """Decode instruction boundaries and retain raw code units and references.

        Switch/array payloads are skipped structurally; bytes inside a payload
        are never mistaken for instructions. This is a reference locator, not
        control-flow analysis or execution.
        """
        if not code_offset:
            return
        self.check(code_offset, 16)
        count = self.u32(code_offset + 12)
        start = code_offset + 16
        self.check(start, count * 2)
        cursor = 0
        while cursor < count:
            at = start + cursor * 2
            word = self.u16(at)
            opcode = word & 0xFF
            if opcode == 0 and word:
                if word == 0x0100:  # packed-switch-payload
                    self.check(at, 8)
                    width = 4 + self.u16(at + 2) * 2
                elif word == 0x0200:  # sparse-switch-payload
                    self.check(at, 4)
                    width = 2 + self.u16(at + 2) * 4
                elif word == 0x0300:  # fill-array-data-payload
                    self.check(at, 8)
                    width = 4 + (self.u16(at + 2) * self.u32(at + 4) + 1) // 2
                else:
                    raise DexError(f"{self.name}: invalid pseudo-opcode {word:#x}")
            else:
                width = INSTRUCTION_WIDTHS[opcode]
                if not width:
                    raise DexError(f"{self.name}: unsupported opcode {opcode:#x}")
            if cursor + width > count:
                raise DexError(f"{self.name}: instruction exceeds code_item instruction array")
            row = {"instruction_offset": cursor, "file_offset": at,
                   "opcode": opcode, "words": [self.u16(at + i * 2) for i in range(width)]}
            if opcode in {0x1A, 0x1B}:
                index = self.u16(at + 2) if opcode == 0x1A else self.u32(at + 2)
                row.update({"string_index": index, "value": self.string(index)})
            if opcode in {0x1C, 0x1F, 0x20, 0x22, 0x23, 0x24, 0x25}:
                row["type_reference"] = self.type(self.u16(at + 2))
            if opcode in range(0x52, 0x6E):
                row["field_reference"] = self.field(self.u16(at + 2))
            if opcode in range(0x6E, 0x73) or opcode in range(0x74, 0x79) or opcode in {0xFA, 0xFB}:
                row["method_reference"] = self.method(self.u16(at + 2))
            if opcode == 0x28:
                row["branch_target"] = cursor + int.from_bytes(bytes([word >> 8]), signed=True)
            elif opcode == 0x29 or opcode in range(0x32, 0x3E):
                row["branch_target"] = cursor + int.from_bytes(self.data[at + 2:at + 4], "little", signed=True)
            elif opcode in {0x2A, 0x2B, 0x2C, 0x26}:
                row["branch_or_payload_target"] = cursor + int.from_bytes(self.data[at + 2:at + 6], "little", signed=True)
            yield row
            cursor += width

    def string_references(self, code_offset):
        for row in self.instructions(code_offset):
            if "string_index" in row:
                yield {key: row[key] for key in ("instruction_offset", "file_offset", "string_index", "value")}


def _instruction_widths():
    widths = [0] * 256
    def put(values, width):
        for opcode in values:
            widths[opcode] = width
    put([0x00, 0x01, 0x04, 0x07, *range(0x0A, 0x13), 0x1D, 0x1E,
         0x21, 0x27, 0x28, *range(0x7B, 0x90), *range(0xB0, 0xD0)], 1)
    put([0x02, 0x05, 0x08, 0x13, 0x15, 0x16, 0x19, 0x1A, 0x1C,
         0x1F, 0x20, 0x22, 0x23, 0x29, *range(0x2D, 0x3E),
         *range(0x44, 0x6E), *range(0x90, 0xB0), *range(0xD0, 0xE3), 0xFE, 0xFF], 2)
    put([0x03, 0x06, 0x09, 0x14, 0x17, 0x1B, 0x24, 0x25, 0x26,
         0x2A, 0x2B, 0x2C, *range(0x6E, 0x73), *range(0x74, 0x79), 0xFC, 0xFD], 3)
    put([0xFA, 0xFB], 4)
    widths[0x18] = 5
    return widths


INSTRUCTION_WIDTHS = _instruction_widths()


def find_string_references(apk_path: Path, out: Path, queries: list[str]) -> dict:
    """Bounded literal xrefs across root DEX; matching uses case-sensitive substrings."""
    counts = collections.Counter()
    out = Path(out)
    with zipfile.ZipFile(apk_path) as archive, out.open("w", encoding="utf-8") as output:
        for info in archive.infolist():
            if not re.fullmatch(r"classes(?:[2-9]|[1-9][0-9]+)?\.dex", info.filename):
                continue
            dex = Dex(archive.read(info), info.filename)
            interesting = {i for i, value in enumerate(dex.strings) if any(q in value for q in queries)}
            if not interesting:
                counts["dex_without_matching_strings"] += 1
                continue
            for record in dex.classes():
                for method in record["methods"]:
                    # Read all instruction boundaries, but retain only explicit query matches.
                    matches = [ref for ref in dex.string_references(method["code_offset"])
                               if ref["string_index"] in interesting]
                    counts["methods_scanned"] += 1
                    if matches:
                        json_line(output, {"dex": dex.name, "class": record["name"],
                            "method": method["name"], "descriptor": method["descriptor"],
                            "code_offset": method["code_offset"], "matches": matches})
                        counts["matching_methods"] += 1
                        counts["matching_instructions"] += len(matches)
    return {"counts": counts, "queries": queries, "out": str(out)}


def trace_class(apk_path: Path, out: Path, class_name: str) -> dict:
    out = Path(out)
    result = {"apk_sha256": hashlib.sha256(Path(apk_path).read_bytes()).hexdigest(),
              "class": class_name, "matches": [],
              "limitation": "Static Dalvik instruction boundaries/references; not execution, Java decompilation or whole-program control-flow analysis."}
    with zipfile.ZipFile(apk_path) as archive:
        for info in archive.infolist():
            if not re.fullmatch(r"classes(?:[2-9]|[1-9][0-9]+)?\.dex", info.filename):
                continue
            dex = Dex(archive.read(info), info.filename)
            if "L" + class_name.replace(".", "/") + ";" not in dex.types:
                continue
            for record in dex.classes():
                if record["name"] == class_name:
                    result["matches"].append({"dex": dex.name, "dex_sha256": dex.sha256,
                        "class": record["name"], "fields": record["fields"],
                        "methods": [{**method, "instructions": list(dex.instructions(method["code_offset"]))}
                                    for method in record["methods"]]})
    out.write_text(json.dumps(result, ensure_ascii=True, indent=2) + "\n", encoding="utf-8")
    return {"matches": len(result["matches"]), "out": str(out)}


def json_line(handle, obj):
    handle.write(json.dumps(obj, ensure_ascii=True, separators=(",", ":")) + "\n")


DEFAULT_HTTP_ANNOTATIONS = {f"Lretrofit2/http/{verb};": verb for verb in
                            ("GET", "POST", "PUT", "DELETE", "PATCH", "HEAD", "OPTIONS", "HTTP")}


def http_contracts(record, annotation_map=None):
    annotation_map = annotation_map or {}
    http_annotations = {**DEFAULT_HTTP_ANNOTATIONS, **annotation_map.get("http", {})}
    parameter_kinds = {f"Lretrofit2/http/{kind};": kind for kind in
        ("Url", "Path", "Query", "QueryName", "QueryMap", "Header", "HeaderMap",
         "Field", "FieldMap", "Part", "PartMap", "Body", "Tag")}
    parameter_kinds.update(annotation_map.get("parameter", {}))
    method_kinds = {f"Lretrofit2/http/{kind};": kind for kind in
                    ("Headers", "FormUrlEncoded", "Multipart", "Streaming", "SkipCallbackExecutor")}
    method_kinds.update(annotation_map.get("method", {}))
    defaults = annotation_map.get("defaults", {})
    for method in record["methods"]:
        http = [a for a in method["annotations"] if a["type"] in http_annotations]
        for annotation in http:
            values = annotation["values"]
            flattened_bindings = []
            for i, parameter_annotations in enumerate(method["parameter_annotations"]):
                for binding in parameter_annotations:
                    if binding["type"] in parameter_kinds:
                        binding_values = {**defaults.get(binding["type"], {}), **binding["values"]}
                        flattened_bindings.append({"index": i, "kind": parameter_kinds[binding["type"]],
                            "name": binding_values.get("value"), "encoded": binding_values.get("encoded"),
                            "values": binding_values, "annotation_type": binding["type"]})
            yield {"dex": record["dex"], "class": record["name"],
                   "class_descriptor": record["descriptor"],
                   "method": method["name"], "descriptor": method["descriptor"],
                   "http_method": values.get("method") or http_annotations[annotation["type"]],
                   "path": values.get("value", values.get("path", "")),
                   "dynamic_url": any(b["kind"] == "Url" for b in flattened_bindings),
                   "bindings": flattened_bindings,
                   "annotations": method["annotations"],
                   "method_annotations": method["annotations"],
                   "class_annotations": [a for a in record["annotations"] if a["visibility"] == 1
                                         and a["type"] != "Lkotlin/Metadata;"],
                   "decoded_method_annotations": [{"kind": method_kinds[a["type"]],
                       "type": a["type"], "values": {**defaults.get(a["type"], {}), **a["values"]}}
                       for a in method["annotations"] if a["type"] in method_kinds],
                   "parameters": method["parameters"],
                   "parameter_annotations": method["parameter_annotations"],
                   "parameter_bindings": [{"index": i, "java_type": java_type,
                       "bindings": [{"kind": parameter_kinds[a["type"]], "type": a["type"],
                                     "values": {**defaults.get(a["type"], {}), **a["values"]}}
                                    for a in (method["parameter_annotations"][i]
                                              if i < len(method["parameter_annotations"]) else [])
                                    if a["type"] in parameter_kinds]}
                       for i, java_type in enumerate(method["parameters"])],
                   "return_type": method["return_type"]}


def index_contracts(out: Path, annotation_map=None) -> dict:
    """Re-index retained declarations; no APK parse or network is needed.

    Obfuscated annotations cannot establish an HTTP verb by their shape alone.
    Caller-supplied mappings must be corroborated in the request parser bytecode.
    The raw candidate file intentionally retains that unresolved distinction.
    """
    out = Path(out)
    counts = collections.Counter()
    annotations_used = collections.Counter()
    with (out / "classes.jsonl").open(encoding="utf-8") as classes, \
            (out / "http-contracts.jsonl").open("w", encoding="utf-8") as contracts, \
            (out / "http-candidates.jsonl").open("w", encoding="utf-8") as candidates, \
            (out / "annotation-types.jsonl").open("w", encoding="utf-8") as annotation_types, \
            (out / "wire-models.jsonl").open("w", encoding="utf-8") as wire_models:
        for line in classes:
            record = json.loads(line)
            if record["access_flags"] & 0x2000:  # ACC_ANNOTATION
                json_line(annotation_types, record)
                counts["annotation_types"] += 1
            model_fields = []
            for field in record["fields"]:
                wire_annotations = [a for a in field["annotations"]
                    if a["type"] == "Lcom/google/gson/annotations/SerializedName;"]
                if wire_annotations:
                    model_fields.append({"java_name": field["name"], "type": field["type"],
                        "wire_name": wire_annotations[0]["values"].get("value"),
                        "alternate_names": wire_annotations[0]["values"].get("alternate", []),
                        "access_flags": field["access_flags"], "annotations": field["annotations"]})
            if model_fields:
                json_line(wire_models, {"dex": record["dex"], "class": record["name"],
                    "superclass": record["superclass"], "fields": model_fields,
                    "limitation": "Explicit SerializedName fields only; unannotated fields, custom adapters and inherited fields require the complete class declaration."})
                counts["wire_models"] += 1
                counts["wire_fields"] += len(model_fields)
            for contract in http_contracts(record, annotation_map):
                json_line(contracts, contract)
                counts["http_contracts"] += 1
            if record["access_flags"] & 0x200 and not record["access_flags"] & 0x2000:
                for method in record["methods"]:
                    path_annotations = [a for a in method["annotations"]
                        if a["visibility"] == 1 and isinstance(a["values"].get("value"), str)]
                    if path_annotations:
                        json_line(candidates, {"dex": record["dex"], "class": record["name"],
                            "method": method["name"], "descriptor": method["descriptor"],
                            "annotations": method["annotations"],
                            "parameter_annotations": method["parameter_annotations"],
                            "parameters": method["parameters"],
                            "limitation": "String-valued runtime annotation on interface method; HTTP semantics require annotation mapping evidence."})
                        counts["candidate_methods"] += 1
                        annotations_used.update(a["type"] for a in path_annotations)
    provenance = {"counts": counts, "candidate_annotation_types": annotations_used,
                  "annotation_map": annotation_map or {},
                  "mapping_requirement": "Confirm obfuscated annotation identity from request-parser branches; class/member shape alone is insufficient."}
    (out / "contract-index-summary.json").write_text(json.dumps(provenance, indent=2) + "\n", encoding="utf-8")
    return provenance


def digest_member(archive, info):
    hasher = hashlib.sha256()
    with archive.open(info) as stream:
        while block := stream.read(1024 * 1024):
            hasher.update(block)
    return hasher.hexdigest()


def inventory(apk_path: Path, out: Path) -> dict:
    apk_path, out = Path(apk_path).resolve(), Path(out).resolve()
    out.mkdir(parents=True, exist_ok=True)
    hasher = hashlib.sha256()
    with apk_path.open("rb") as stream:
        while block := stream.read(1024 * 1024):
            hasher.update(block)
    summary = {"apk": str(apk_path), "apk_sha256": hasher.hexdigest(),
               "apk_size": apk_path.stat().st_size, "dex": [],
               "counts": collections.Counter(), "limitations": [
                   "Static DEX declarations/annotations and ZIP member hashes only; no app execution.",
                   "Method bytecode is not decompiled or interpreted. Reflection, JNI, downloaded code and dynamic endpoints require additional analysis.",
                   "Retrofit annotations establish declared request contracts, not server acceptance or full application feature coverage.",
                   "Nested archives are inventoried by member path and hash; their internal bytecode is not indexed in this pass."]}
    names = []
    paths = collections.Counter()
    categories = collections.Counter()
    with zipfile.ZipFile(apk_path) as archive, \
            (out / "classes.jsonl").open("w", encoding="utf-8") as classes, \
            (out / "http-contracts.jsonl").open("w", encoding="utf-8") as endpoints, \
            (out / "members.jsonl").open("w", encoding="utf-8") as members:
        infos = archive.infolist()
        dex_infos = sorted((i for i in infos if re.fullmatch(r"classes(?:[2-9]|[1-9][0-9]+)?\.dex", i.filename)),
                           key=lambda i: (len(i.filename), i.filename))
        if not dex_infos:
            raise DexError("No root classes*.dex found")
        for info in infos:
            if info.is_dir():
                category = "directory"
            elif info.filename.startswith("lib/"):
                category = "native"
            elif info.filename.startswith("assets/"):
                category = "asset"
            elif info in dex_infos:
                category = "dex"
            else:
                category = "resource_or_metadata"
            nested = Path(info.filename).suffix.lower() in {".zip", ".apk", ".jar", ".aar", ".apks", ".xapk"}
            categories[category] += 1
            summary["counts"]["nested_archive_candidates"] += int(nested)
            paths[info.filename] += 1
            json_line(members, {"path": info.filename, "category": category,
                "nested_archive_candidate": nested, "size": info.file_size,
                "compressed_size": info.compress_size, "crc32": f"{info.CRC:08x}",
                "sha256": None if info.is_dir() else digest_member(archive, info)})
        for info in dex_infos:
            dex = Dex(archive.read(info), info.filename)
            defined = collections.Counter()
            for record in dex.classes():
                names.append(record["name"])
                json_line(classes, record)
                defined["classes"] += 1
                defined["methods"] += len(record["methods"])
                defined["fields"] += len(record["fields"])
                for endpoint in http_contracts(record):
                    json_line(endpoints, endpoint)
                    defined["http_contracts"] += 1
            summary["dex"].append({"name": dex.name, "version": dex.version,
                "sha256": dex.sha256, "size": len(dex.data), "tables": dex.counts,
                "defined": dict(defined), "integrity": "Adler32 and SHA1 verified"})
            summary["counts"].update(defined)
            print(json.dumps({"dex": dex.name, "defined": dict(defined)}), flush=True)
        summary["counts"].update({"dex": len(dex_infos), "zip_members": len(infos)})
    summary["member_categories"] = dict(categories)
    summary["duplicate_zip_names"] = {k: v for k, v in paths.items() if v > 1}
    duplicate_classes = {k: v for k, v in collections.Counter(names).items() if v > 1}
    summary["duplicate_class_names"] = duplicate_classes
    (out / "all-classes.txt").write_text("\n".join(sorted(names)) + "\n", encoding="utf-8")
    summary["contract_index"] = index_contracts(out)
    summary["counts"]["http_contracts"] = summary["contract_index"]["counts"].get("http_contracts", 0)
    (out / "summary.json").write_text(json.dumps(summary, ensure_ascii=True, indent=2) + "\n", encoding="utf-8")
    return summary


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("apk", type=Path)
    parser.add_argument("--out", type=Path, required=True)
    parser.add_argument("--annotation-map", type=Path,
                        help="JSON with http: {DEX annotation descriptor: verb} and corroborating evidence")
    parser.add_argument("--reindex-contracts", action="store_true",
                        help="Reuse classes.jsonl in --out; skip APK parsing")
    parser.add_argument("--find-string", action="append", default=[],
                        help="Locate const-string xrefs to this literal substring instead of indexing")
    parser.add_argument("--trace-class", help="Retain complete Dalvik instruction units/references for one class")
    args = parser.parse_args()
    if args.trace_class:
        args.out.mkdir(parents=True, exist_ok=True)
        filename = hashlib.sha256(args.trace_class.encode()).hexdigest() + ".json"
        print(json.dumps(trace_class(args.apk, args.out / filename, args.trace_class), indent=2))
        return
    if args.find_string:
        args.out.mkdir(parents=True, exist_ok=True)
        print(json.dumps(find_string_references(args.apk, args.out / "string-xrefs.jsonl", args.find_string), indent=2))
        return
    annotation_map = json.loads(args.annotation_map.read_text(encoding="utf-8")) if args.annotation_map else None
    if args.reindex_contracts:
        result = index_contracts(args.out, annotation_map)
        summary_path = args.out / "summary.json"
        if summary_path.exists():
            summary = json.loads(summary_path.read_text(encoding="utf-8"))
            summary["contract_index"] = result
            summary["counts"]["http_contracts"] = result["counts"].get("http_contracts", 0)
            summary_path.write_text(json.dumps(summary, indent=2) + "\n", encoding="utf-8")
        print(json.dumps({"out": str(args.out.resolve()), "counts": result["counts"]}, indent=2))
        return
    summary = inventory(args.apk, args.out)
    if annotation_map:
        summary["contract_index"] = index_contracts(args.out, annotation_map)
        summary["counts"]["http_contracts"] = summary["contract_index"]["counts"].get("http_contracts", 0)
        (args.out / "summary.json").write_text(json.dumps(summary, indent=2) + "\n", encoding="utf-8")
    print(json.dumps({"out": str(args.out.resolve()), "counts": summary["counts"]}, indent=2))


if __name__ == "__main__":
    main()
