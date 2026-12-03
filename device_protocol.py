"""Offline tools for the binary schemas shipped in com.mi.health 3.59.0.

Reads assets/schemas.zip directly from a caller-selected APK. Nothing in this
module connects to a watch, loads native libraries, downloads files, or changes
device state. Byte order must be chosen explicitly: synthetic codec tests are
not a substitute for a captured device file. Original schemas are never fixed
silently; inconsistent widths and unresolved references fail with a location.
"""
from __future__ import annotations

import argparse
from dataclasses import asdict, dataclass
import hashlib
import io
import json
from pathlib import Path
import re
import struct
from typing import Any
import zipfile


class ProtocolError(ValueError):
    """An input is truncated, unsupported, or conflicts with its schema."""


@dataclass(frozen=True)
class FileHeader:
    timestamp: int
    timezone_raw: int
    version: int
    category: int
    activity_type: int
    file_type: int
    encryption_mode: int
    compression_mode: int


def parse_file_header(data: bytes, *, byte_order: str) -> FileHeader:
    """Decode the common eight-byte prefix; validity bytes follow this prefix.

    Source: all 69 JSON structures in APK assets/schemas.zip. Timezone remains
    the signed raw int8 because its unit is not consistently specified there.
    The lower five activity bits need the category-specific index.json mapping.
    """
    _check_order(byte_order)
    if len(data) < 8:
        raise ProtocolError("file header requires 8 bytes")
    descriptor, mode = data[6:8]
    return FileHeader(
        int.from_bytes(data[:4], byte_order),
        int.from_bytes(data[4:5], byte_order, signed=True),
        data[5], descriptor >> 7, (descriptor >> 2) & 31,
        descriptor & 3, mode >> 4, mode & 15,
    )


def _check_order(order: str) -> None:
    if order not in ("little", "big"):
        raise ValueError("byte_order must be 'little' or 'big'")


def _json(data: bytes, name: str) -> Any:
    try:
        return json.loads(data)
    except (ValueError, UnicodeError) as exc:
        raise ProtocolError(f"invalid JSON in {name}: {exc}") from exc


def _bounded_member(archive: zipfile.ZipFile, name: str, limit: int) -> bytes:
    try:
        item = archive.getinfo(name)
    except KeyError as exc:
        raise ProtocolError(f"archive member missing: {name}") from exc
    if item.file_size > limit:
        raise ProtocolError(f"archive member exceeds {limit} bytes: {name}")
    return archive.read(item)


class SchemaCatalog:
    """Complete schema/route index without extracting arbitrary ZIP paths."""

    def __init__(self, data: bytes):
        self.archive_sha256 = hashlib.sha256(data).hexdigest()
        self.schemas: dict[str, dict] = {}
        self.schema_hashes: dict[str, str] = {}
        try:
            with zipfile.ZipFile(io.BytesIO(data)) as archive:
                names = archive.namelist()
                if len(names) != len(set(names)):
                    raise ProtocolError("duplicate schema ZIP member names")
                self.version = _json(_bounded_member(archive, ".version", 65536), ".version")
                self.index = _json(_bounded_member(archive, "index.json", 2_000_000), "index.json")
                self.storage = _json(_bounded_member(archive, "storage.json", 2_000_000), "storage.json")
                for name in names:
                    if name.endswith(".json") and name not in ("index.json", "storage.json"):
                        payload = _bounded_member(archive, name, 4_000_000)
                        schema = _json(payload, name)
                        if not isinstance(schema, dict) or "structure" not in schema:
                            raise ProtocolError(f"missing schema structure: {name}")
                        self.schemas[name] = schema
                        self.schema_hashes[name] = hashlib.sha256(payload).hexdigest()
        except zipfile.BadZipFile as exc:
            raise ProtocolError("invalid schema ZIP") from exc

    @classmethod
    def from_apk(cls, path: str | Path) -> "SchemaCatalog":
        try:
            with zipfile.ZipFile(path) as apk:
                data = _bounded_member(apk, "assets/schemas.zip", 32_000_000)
        except zipfile.BadZipFile as exc:
            raise ProtocolError("invalid APK ZIP") from exc
        return cls(data)

    def resolve(self, header: FileHeader) -> str:
        """Resolve exactly the declared category/activity/file/version route."""
        try:
            types = self.index["$types"]
            category = types["category"][str(header.category)]
            activity = types["activityType"][category][str(header.activity_type)]
            kind = types["fileType"][category][str(header.file_type)]
            name = self.index[activity][kind][f"v{header.version}"]
        except (KeyError, TypeError) as exc:
            raise ProtocolError(f"no packaged schema for header: {header}") from exc
        if name not in self.schemas:
            raise ProtocolError(f"index references missing schema: {name}")
        return name

    def inventory(self) -> dict:
        routes = []
        for activity, kinds in self.index.items():
            if activity.startswith("$"):
                continue
            for kind, versions in kinds.items():
                for version, name in versions.items():
                    routes.append({"activity": activity, "kind": kind,
                                   "version": version, "schema": name,
                                   "present": name in self.schemas})
        schemas = []
        for name, schema in sorted(self.schemas.items()):
            schemas.append({"path": name, "sha256": self.schema_hashes[name],
                            "version": schema.get("version"),
                            "title": schema.get("title"),
                            "issues": validate_schema(schema)})
        return {"source": "APK assets/schemas.zip", "evidence_type": "static resource",
                "archive_sha256": self.archive_sha256, "version": self.version,
                "schema_count": len(schemas), "route_count": len(routes),
                "schemas_with_structural_errors": sum(any(i["severity"] == "error" for i in s["issues"]) for s in schemas),
                "schemas": schemas, "routes": routes,
                "limitations": ["No device files or live BLE session were used.",
                                "Schema declarations can contain inconsistencies.",
                                "This is a file codec, not a BLE/OTA/NFC transport."]}


_WIDTHS = {"uint8": 1, "int8": 1, "uint16": 2, "int16": 2,
           "uint32": 4, "int32": 4, "uint64": 8, "int64": 8, "float": 4}


def validate_schema(schema: dict) -> list[dict]:
    """Find structural contradictions; retain the original schema verbatim.

    fieldOrder differences are informational: the shipped BinarySchemaDecoder
    iterates JSON properties in insertion order and never reads fieldOrder.
    """
    issues = []

    def visit(node, path):
        if not isinstance(node, dict):
            return
        kind = node.get("type")
        if isinstance(kind, str) and kind in _WIDTHS:
            width = node.get("byteSize")
            if width != _WIDTHS[kind]:
                issues.append({"path": path, "severity": "error",
                               "reason": f"{kind} requires {_WIDTHS[kind]} bytes; declares {width}"})
        if isinstance(kind, str) and kind in ("object", "bitField"):
            props = node.get("properties", {})
            order = node.get("fieldOrder")
            if not isinstance(order, list) or len(order) != len(set(order)):
                issues.append({"path": path, "severity": "info", "reason": "missing or duplicate fieldOrder; APK decoder uses properties insertion order"})
            elif set(order) != set(props):
                issues.append({"path": path, "severity": "info", "reason": "fieldOrder differs from properties; APK decoder uses properties insertion order"})
            if kind == "bitField":
                width = node.get("byteSize")
                if not isinstance(width, int) or width <= 0:
                    issues.append({"path": path, "severity": "error", "reason": "invalid bitField byteSize"})
                else:
                    for key, value in props.items():
                        a, b = value.get("startBit"), value.get("endBit")
                        if not (isinstance(a, int) and isinstance(b, int) and 0 <= b <= a < width * 8):
                            issues.append({"path": path + "/properties/" + key, "severity": "error",
                                           "reason": "bit range outside containing field"})
            for key, value in props.items():
                visit(value, path + "/properties/" + key)
        if "$ref" in node:
            ref = node["$ref"]
            if ref != "#/$defs/dataPoint" or "dataPoint" not in schema.get("$defs", {}):
                issues.append({"path": path, "severity": "error", "reason": f"unsupported or missing reference {ref}"})
        if "items" in node:
            visit(node["items"], path + "/items")
    visit(schema.get("structure", {}), "/structure")
    for key, value in schema.get("$defs", {}).items():
        visit(value, "/$defs/" + key)
    return issues


@dataclass
class DecodedFile:
    schema: str
    schema_sha256: str
    byte_order: str
    bytes_consumed: int
    invalid_fields: list[str]
    values: dict


class _Decoder:
    def __init__(self, schema: dict, data: bytes, byte_order: str, max_items: int):
        self.schema, self.data = schema, memoryview(data)
        self.byte_order, self.max_items = byte_order, max_items
        self.offset = 0
        self.root: dict = {}
        self.invalid: list[str] = []
        self.total_items = 0

    def take(self, count: int, path: str) -> bytes:
        if not isinstance(count, int) or count < 0 or count > len(self.data) - self.offset:
            raise ProtocolError(f"truncated field {path} at offset {self.offset}: needs {count} bytes")
        start = self.offset
        self.offset += count
        return bytes(self.data[start:self.offset])

    def reference(self, value: str, path: str):
        if value.startswith("/"):
            parts = value[1:].split("/")
        else:
            match = re.fullmatch(r"(\d+)/(.*)", value)
            if not match:
                raise ProtocolError(f"invalid data reference {value} at {path}")
            up = int(match[1])
            base = path.strip("/").split("/") if path else []
            if up > len(base):
                raise ProtocolError(f"data reference escapes root at {path}")
            parts = (base[:-up] if up else base) + match[2].split("/")
        current = self.root
        try:
            for part in parts:
                token = part.replace("~1", "/").replace("~0", "~")
                current = current[int(token)] if isinstance(current, list) else current[token]
        except (KeyError, IndexError, TypeError, ValueError) as exc:
            raise ProtocolError(f"unresolved data reference {value} at {path}") from exc
        return current

    def condition(self, expression, path: str) -> bool:
        if isinstance(expression, bool):
            return expression
        if not isinstance(expression, dict) or "$data" not in expression:
            raise ProtocolError(f"unsupported condition at {path}: {expression!r}")
        if set(expression) - {"$data", "$eq", "$gt", "$in"}:
            raise ProtocolError(f"unsupported condition operator at {path}")
        value = self.reference(expression["$data"], path)
        checks = []
        if "$eq" in expression:
            checks.append(value == expression["$eq"])
        if "$gt" in expression:
            checks.append(value > expression["$gt"])
        if "$in" in expression:
            checks.append(value in expression["$in"])
        return all(checks) if checks else bool(value)

    def decorate(self, node: dict, value, path: str):
        if "valid" in node and not self.condition(node["valid"], path):
            self.invalid.append(path)
        if "transform" in node:
            # Only the two scaling expressions present in this exact APK.
            transform = node["transform"]
            if transform == {"$data": "1/10"}:
                value /= 10
            elif transform == {"$data": "1/100"}:
                value /= 100
            else:
                raise ProtocolError(f"unsupported transform at {path}")
        return value

    def node(self, schema: dict, path: str, publish=None):
        if "$ref" in schema:
            schema = {**self.schema["$defs"]["dataPoint"], **{k: v for k, v in schema.items() if k != "$ref"}}
        kind = schema.get("type")
        if kind == "object":
            result = {}
            if publish:
                publish(result)
            if path == "":
                self.root = result
            for key in schema["properties"]:
                child = schema["properties"][key]
                child_path = path + "/" + key
                if "exists" in child and not self.condition(child["exists"], child_path):
                    continue
                result[key] = self.node(child, child_path, lambda v, k=key: result.__setitem__(k, v))
                if path == "" and key == "header":
                    mode = result[key].get("encryptionCompressionMode", {})
                    if mode.get("encryptionMode", 0) or mode.get("compressionMode", 0):
                        raise ProtocolError("encrypted/compressed body requires its separate device codec")
            return self.decorate(schema, result, path)
        if kind == "array":
            count = schema.get("itemCount")
            if isinstance(count, dict) and set(count) == {"$data"}:
                count = self.reference(count["$data"], path)
            if count != "EOF" and (not isinstance(count, int) or isinstance(count, bool) or count < 0):
                raise ProtocolError(f"invalid array count at {path}: {count!r}")
            if isinstance(count, int) and count > self.max_items:
                raise ProtocolError(f"array count exceeds max_items at {path}")
            result = []
            if publish:
                publish(result)
            while (self.offset < len(self.data)) if count == "EOF" else len(result) < count:
                self.total_items += 1
                if self.total_items > self.max_items:
                    raise ProtocolError(f"total array elements exceed max_items at {path}")
                before = self.offset
                slot = len(result)
                result.append(None)
                result[slot] = self.node(schema["items"], path + "/" + str(slot),
                                         lambda v, i=slot: result.__setitem__(i, v))
                if self.offset == before and count == "EOF":
                    raise ProtocolError(f"EOF array item consumes no bytes at {path}")
            return self.decorate(schema, result, path)
        if kind == "bitField":
            raw = self.take(schema["byteSize"], path)
            # BinarySchemaDecoder.parseBitField reads bytes independently of
            # ByteBuffer.order: highBitFirst=true is big endian, else little.
            bits = int.from_bytes(raw, "big" if schema.get("highBitFirst", False) else "little")
            result = {}
            if publish:
                publish(result)
            for key in schema["properties"]:
                child = schema["properties"][key]
                low, high = child["endBit"], child["startBit"]
                value = (bits >> low) & ((1 << (high - low + 1)) - 1)
                if child.get("valueType") == "float":
                    if high - low != 31:
                        raise ProtocolError(f"non-32-bit float field at {path}/{key}")
                    value = struct.unpack("<f", value.to_bytes(4, "little"))[0]
                result[key] = self.decorate(child, value, path + "/" + key)
            return self.decorate(schema, result, path)
        if isinstance(kind, str) and kind in _WIDTHS:
            raw = self.take(schema["byteSize"], path)
            if kind == "float":
                value = struct.unpack(("<" if self.byte_order == "little" else ">") + "f", raw)[0]
            else:
                value = int.from_bytes(raw, self.byte_order, signed=kind.startswith("int"))
            return self.decorate(schema, value, path)
        raise ProtocolError(f"unsupported schema type {kind!r} at {path}")


def decode_file(catalog: SchemaCatalog, data: bytes, *, byte_order: str,
                schema_name: str | None = None, max_items: int = 1_000_000) -> DecodedFile:
    """Interpret a plaintext, uncompressed file using its exact packaged schema.

    Invalid fields retain their raw value but are listed in invalid_fields.
    `exists` controls byte presence; `valid` never changes alignment. High and
    low bit positions are taken literally; highBitFirst controls packed byte
    order independently of the scalar byte_order. Unit conversion is limited to the
    explicit /10 and /100 transforms; descriptions alone do not change values.
    """
    _check_order(byte_order)
    if max_items < 1:
        raise ValueError("max_items must be positive")
    header = parse_file_header(data, byte_order=byte_order)
    if header.encryption_mode or header.compression_mode:
        raise ProtocolError("encrypted/compressed file is unsupported")
    name = schema_name or catalog.resolve(header)
    if name not in catalog.schemas:
        raise ProtocolError(f"schema missing: {name}")
    schema = catalog.schemas[name]
    issues = [issue for issue in validate_schema(schema) if issue["severity"] == "error"]
    if issues:
        first = issues[0]
        raise ProtocolError(f"inconsistent packaged schema {name} at {first['path']}: {first['reason']}")
    decoder = _Decoder(schema, data, byte_order, max_items)
    values = decoder.node(schema["structure"], "")
    if decoder.offset != len(data):
        raise ProtocolError(f"{len(data) - decoder.offset} unconsumed bytes after offset {decoder.offset}")
    return DecodedFile(name, catalog.schema_hashes[name], byte_order, decoder.offset,
                       decoder.invalid, values)


# HyOtaModel (classes7.dex) plus CRCUtil (classes10.dex). This is the HY
# transport family only; Mi GeneralOtaExecutor and Huami OtaModule are separate.
HY_OTA_MAX_SEGMENT = 4217


def crc16_ibm(data: bytes) -> int:
    """CRCUtil.CRC16: reflected 0xa001, init=0, no final XOR."""
    crc = 0
    for byte in data:
        crc ^= byte
        for _ in range(8):
            crc = (crc >> 1) ^ (0xA001 if crc & 1 else 0)
    return crc


@dataclass(frozen=True)
class HyOtaSegment:
    flag: int
    frame_number: int
    payload: bytes

    def build(self) -> bytes:
        if self.flag not in (0, 1, 2, 3) or not 0 <= self.frame_number <= 255:
            raise ProtocolError("invalid HY segment flag or frame number")
        if not 1 <= len(self.payload) <= HY_OTA_MAX_SEGMENT:
            raise ProtocolError("HY segment payload must contain 1..4217 bytes")
        # lk3.c(..., false, 2) is BIG endian, confirmed by classes7.dex
        # method code_offset=1554568 (the false branch decrements the index).
        body = struct.pack(">HBB", len(self.payload) + 2, self.flag, self.frame_number) + self.payload
        return b"\x5a" + body + struct.pack(">H", crc16_ibm(body))


def parse_hy_ota_segment(frame: bytes) -> HyOtaSegment:
    """Validate a complete HY frame, including the CRC the APK parser omits."""
    if len(frame) < 8 or frame[0] != 0x5A:
        raise ProtocolError("invalid or truncated HY segment header")
    declared = int.from_bytes(frame[1:3], "big")
    if declared + 5 != len(frame) or not 3 <= declared <= HY_OTA_MAX_SEGMENT + 2:
        raise ProtocolError("HY segment length mismatch")
    if crc16_ibm(frame[1:-2]) != int.from_bytes(frame[-2:], "big"):
        raise ProtocolError("HY segment CRC mismatch")
    segment = HyOtaSegment(frame[3], frame[4], frame[5:-2])
    # Enforce flag/frame limits as well as frame integrity.
    segment.build()
    return segment


def split_hy_ota_request(data: bytes) -> list[bytes]:
    """Encode request bytes locally; never sends or installs a firmware file."""
    if not data:
        return []
    count = (len(data) + HY_OTA_MAX_SEGMENT - 1) // HY_OTA_MAX_SEGMENT
    result = []
    for index in range(count):
        flag = 0 if count == 1 else 1 if index == 0 else 3 if index == count - 1 else 2
        result.append(HyOtaSegment(flag, index & 255,
                                  data[index * HY_OTA_MAX_SEGMENT:(index + 1) * HY_OTA_MAX_SEGMENT]).build())
    return result


def reassemble_hy_ota_request(frames, *, max_bytes: int = 16_000_000) -> bytes:
    """Require ordered, complete fragments and reject corrupted/incomplete input."""
    if max_bytes < 0:
        raise ValueError("max_bytes must be nonnegative")
    result = bytearray()
    started, finished = False, False
    for index, frame in enumerate(frames):
        segment = parse_hy_ota_segment(frame)
        if finished or segment.frame_number != (index & 255):
            raise ProtocolError("unexpected HY segment sequence")
        if index == 0:
            if segment.flag not in (0, 1):
                raise ProtocolError("HY sequence requires a single/first segment")
            started, finished = True, segment.flag == 0
        elif segment.flag not in (2, 3):
            raise ProtocolError("HY sequence requires continuation/last segment")
        else:
            finished = segment.flag == 3
        if len(result) + len(segment.payload) > max_bytes:
            raise ProtocolError("HY reassembly exceeds max_bytes")
        result.extend(segment.payload)
    if started and not finished:
        raise ProtocolError("incomplete HY segment sequence")
    return bytes(result)


def hy_ota_start_request(file_size: int, *, silent: bool = False) -> bytes:
    """Serialize HyOtaModel.StartRequest; this does not perform an OTA action."""
    if isinstance(file_size, bool) or not isinstance(file_size, int) or not 0 < file_size <= 0xFFFFFFFF:
        raise ValueError("file_size must fit an unsigned 32-bit positive value")
    return bytes([10, 6 if silent else 1]) + struct.pack(">II", file_size, 1024)


def parse_hy_ota_response(data: bytes) -> dict:
    """Parse the four response bodies declared by HyOtaModel.ParseResponse."""
    if len(data) < 2 or data[0] != 10:
        raise ProtocolError("invalid HY response service")
    command, body = data[1], data[2:]
    if command == 0:
        if len(body) != 3 or body[0] == 0:
            raise ProtocolError("invalid HY require response")
        return {"command": command, "package_max_size": body[0] * 32,
                "package_interval_ms": body[1] * 10, "timeout_ms": body[2] * 100}
    if command == 2:
        if len(body) < 8:
            raise ProtocolError("truncated HY data response")
        offset, length = struct.unpack(">II", body[:8])
        return {"command": command, "offset": offset, "length": length,
                "retransmission": body[8:]}
    if command == 3:
        if not body:
            raise ProtocolError("truncated HY error response")
        return {"command": command, "code": body[0], "description": body[1:].decode("utf8", errors="replace")}
    if command == 5:
        if len(body) != 1:
            raise ProtocolError("invalid HY progress response")
        return {"command": command, "progress": body[0]}
    raise ProtocolError(f"unsupported HY response command {command}")


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--apk", type=Path, required=True)
    commands = parser.add_subparsers(dest="command", required=True)
    inv = commands.add_parser("inventory")
    inv.add_argument("--out", type=Path, required=True)
    dec = commands.add_parser("decode")
    dec.add_argument("input", type=Path)
    dec.add_argument("--out", type=Path, required=True)
    dec.add_argument("--schema")
    dec.add_argument("--byte-order", choices=("little", "big"), required=True)
    args = parser.parse_args(argv)
    try:
        catalog = SchemaCatalog.from_apk(args.apk)
        result = catalog.inventory() if args.command == "inventory" else asdict(
            decode_file(catalog, args.input.read_bytes(), byte_order=args.byte_order, schema_name=args.schema))
        args.out.parent.mkdir(parents=True, exist_ok=True)
        args.out.write_text(json.dumps(result, ensure_ascii=False, indent=2), encoding="utf-8")
    except (OSError, ProtocolError) as exc:
        parser.exit(2, f"{exc}\n")


if __name__ == "__main__":
    main()
