"""Synthetic DEX fixtures: no account data, Java runtime or external dependency."""
import contextlib
import hashlib
import importlib.util
import io
import json
import struct
import tempfile
import unittest
import zipfile
import zlib
from pathlib import Path


SPEC = importlib.util.spec_from_file_location(
    "apk_inventory", Path(__file__).resolve().parents[1] / "tools" / "apk_inventory.py")
inventory = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(inventory)


def uleb(value):
    output = bytearray()
    while True:
        b = value & 0x7F
        value >>= 7
        output.append(b | (0x80 if value else 0))
        if not value:
            return bytes(output)


def rehash(data):
    data = bytearray(data)
    data[12:32] = hashlib.sha1(data[32:]).digest()
    struct.pack_into("<I", data, 8, zlib.adler32(data[12:]) & 0xFFFFFFFF)
    return bytes(data)


def fixture():
    strings = sorted({"Ltest/Api;", "Ljava/lang/Object;", "Ljava/lang/String;", "I", "V", "VL",
                      "Lretrofit2/http/POST;", "Lretrofit2/http/Field;",
                      "Lcom/google/gson/annotations/SerializedName;", "ID", "token", "request",
                      "value", "api/path", "data", "wire_token", "nul\0supplementary\U0001f601"})
    s = {v: i for i, v in enumerate(strings)}
    types = sorted(["Ltest/Api;", "Ljava/lang/Object;", "Ljava/lang/String;", "I", "V",
                    "Lretrofit2/http/POST;", "Lretrofit2/http/Field;",
                    "Lcom/google/gson/annotations/SerializedName;"], key=s.__getitem__)
    t = {v: i for i, v in enumerate(types)}
    strings_off = 112
    types_off = strings_off + len(strings) * 4
    protos_off = types_off + len(types) * 4
    fields_off = protos_off + 12
    methods_off = fields_off + 16
    classes_off = methods_off + 8
    data_off = classes_off + 32
    data = bytearray(data_off)

    def append(blob, align=1):
        data.extend(b"\0" * (-len(data) % align))
        off = len(data)
        data.extend(blob)
        return off

    for i, value in enumerate(strings):
        units = value.encode("utf-16-le", "surrogatepass")
        # Encode surrogate pairs as two three-byte MUTF8 code units.
        surrogate_text = "".join(chr(struct.unpack_from("<H", units, j)[0]) for j in range(0, len(units), 2))
        mutf8 = surrogate_text.encode("utf-8", "surrogatepass").replace(b"\0", b"\xc0\x80")
        off = append(uleb(len(units) // 2) + mutf8 + b"\0")
        struct.pack_into("<I", data, strings_off + i * 4, off)
    for i, value in enumerate(types):
        struct.pack_into("<I", data, types_off + i * 4, s[value])
    params_off = append(struct.pack("<IH", 1, t["Ljava/lang/String;"]), 4)
    struct.pack_into("<III", data, protos_off, s["VL"], t["V"], params_off)
    struct.pack_into("<HHI", data, fields_off, t["Ltest/Api;"], t["I"], s["ID"])
    struct.pack_into("<HHI", data, fields_off + 8, t["Ltest/Api;"], t["Ljava/lang/String;"], s["token"])
    struct.pack_into("<HHI", data, methods_off, t["Ltest/Api;"], 0, s["request"])

    def annotation(kind, value):
        off = append(b"\1" + uleb(t[kind]) + uleb(1) + uleb(s["value"]) + b"\x17" + uleb(s[value]))
        return append(struct.pack("<II", 1, off), 4)

    post = annotation("Lretrofit2/http/POST;", "api/path")
    field = annotation("Lretrofit2/http/Field;", "data")
    serial = annotation("Lcom/google/gson/annotations/SerializedName;", "wire_token")
    paramanns = append(struct.pack("<II", 1, field), 4)
    directory = append(struct.pack("<IIIIIIIIII", 0, 1, 1, 1, 1, serial, 0, post, 0, paramanns), 4)
    classdata = append(uleb(1) + uleb(1) + uleb(0) + uleb(1) +
                       uleb(0) + uleb(0x19) + uleb(1) + uleb(1) +
                       uleb(0) + uleb(0x401) + uleb(0))
    staticvalues = append(b"\1\x04\x2a")
    struct.pack_into("<IIIIIIII", data, classes_off, t["Ltest/Api;"], 0x601,
                     t["Ljava/lang/Object;"], 0, 0xFFFFFFFF, directory, classdata, staticvalues)
    data[:8] = b"dex\n035\0"
    struct.pack_into("<III", data, 32, len(data), 112, 0x12345678)
    for at, count, off in [(56, len(strings), strings_off), (64, len(types), types_off),
                           (72, 1, protos_off), (80, 2, fields_off), (88, 1, methods_off), (96, 1, classes_off)]:
        struct.pack_into("<II", data, at, count, off)
    struct.pack_into("<II", data, 104, len(data) - data_off, data_off)
    return rehash(data)


class DexTests(unittest.TestCase):
    def test_annotations_parameters_fields_and_initial_values(self):
        dex = inventory.Dex(fixture())
        records = list(dex.classes())
        self.assertEqual(len(records), 1)
        record = records[0]
        self.assertEqual(record["name"], "test.Api")
        self.assertEqual(record["fields"][0]["initial_value"], 42)
        self.assertEqual(record["fields"][1]["annotations"][0]["values"]["value"], "wire_token")
        contract, = inventory.http_contracts(record)
        self.assertEqual((contract["http_method"], contract["path"]), ("POST", "api/path"))
        self.assertEqual(contract["descriptor"], "(Ljava/lang/String;)V")
        self.assertEqual(contract["parameter_annotations"][0][0]["values"]["value"], "data")
        self.assertEqual(contract["bindings"][0]["kind"], "Field")
        self.assertEqual(contract["bindings"][0]["name"], "data")
        self.assertFalse(contract["dynamic_url"])

    def test_modified_utf8_zero_and_surrogate_pair(self):
        dex = inventory.Dex(fixture())
        self.assertIn("nul\0supplementary\U0001f601", dex.strings)

    def test_obfuscated_annotation_needs_explicit_mapping(self):
        record, = inventory.Dex(fixture()).classes()
        record["methods"][0]["annotations"][0]["type"] = "Lobfuscated;"
        self.assertEqual(list(inventory.http_contracts(record)), [])
        mapped, = inventory.http_contracts(record, {"http": {"Lobfuscated;": "POST"}})
        self.assertEqual((mapped["http_method"], mapped["path"]), ("POST", "api/path"))

    def test_parameter_mapping_defaults_and_dynamic_url(self):
        record, = inventory.Dex(fixture()).classes()
        record["methods"][0]["parameter_annotations"][0][0] = {
            "type": "Lurl;", "visibility": 1, "values": {}}
        contract, = inventory.http_contracts(record, {
            "parameter": {"Lurl;": "Url"}, "defaults": {"Lurl;": {"encoded": False}}})
        self.assertTrue(contract["dynamic_url"])
        self.assertEqual(contract["bindings"][0]["index"], 0)
        self.assertFalse(contract["bindings"][0]["encoded"])

    def test_rejects_tampered_integrity(self):
        data = bytearray(fixture())
        data[-1] ^= 1
        with self.assertRaisesRegex(inventory.DexError, "Adler32 mismatch"):
            inventory.Dex(bytes(data))
        data = bytearray(fixture())
        data[12] ^= 1
        struct.pack_into("<I", data, 8, zlib.adler32(data[12:]) & 0xFFFFFFFF)
        with self.assertRaisesRegex(inventory.DexError, "SHA1 signature mismatch"):
            inventory.Dex(bytes(data))

    def test_rejects_out_of_bounds_table_and_string(self):
        data = bytearray(fixture())
        struct.pack_into("<I", data, 60, len(data) - 1)
        with self.assertRaisesRegex(inventory.DexError, "out-of-bounds"):
            inventory.Dex(rehash(data))
        data = bytearray(fixture())
        struct.pack_into("<I", data, 112, len(data) - 1)
        with self.assertRaisesRegex(inventory.DexError, "unterminated string"):
            inventory.Dex(rehash(data))

    def test_rejects_invalid_type_reference(self):
        data = bytearray(fixture())
        types_off = struct.unpack_from("<I", data, 68)[0]
        struct.pack_into("<I", data, types_off, 0x7FFFFFFF)
        with self.assertRaisesRegex(inventory.DexError, "invalid string index"):
            inventory.Dex(rehash(data))

    def test_rejects_unbounded_or_overflowing_uleb(self):
        dex = inventory.Dex(fixture())
        dex.data = b"\x80" * 5
        with self.assertRaisesRegex(inventory.DexError, "ULEB128"):
            dex.uleb(0)
        dex.data = b"\x80"
        with self.assertRaisesRegex(inventory.DexError, "out-of-bounds"):
            dex.uleb(0)

    def test_encoded_values_numeric_and_array(self):
        dex = inventory.Dex(fixture())
        for raw, expected in [(b"\x00\xff", -1), (b"\x3f", True),
                              (b"\x1e", None), (b"\x1c\2\x04\x2a\x1f", [42, False])]:
            dex.data = raw
            value, end = dex.encoded_value(0)
            self.assertEqual(value, expected)
            self.assertEqual(end, len(raw))
        dex.data = b"\x30\x80\x3f"  # float 1.0, high bytes only
        self.assertEqual(dex.encoded_value(0)[0], {"kind": "float", "bits": "3f800000"})

    def test_const_string_xref_decodes_widths_and_skips_payload(self):
        dex = inventory.Dex(fixture())
        index = dex.strings.index("api/path")
        # const-wide's immediate contains a fake 1a opcode; packed-switch payload
        # contains another. Only the two actual const-string instructions count.
        words = [0x18, 0x1A, index, 0, 0, 0x1A, index, 0x1B, index, 0,
                 0x0100, 1, 0, 0, 0x1A, index, 0x0E]
        dex.data = b"\0" * 4 + struct.pack("<HHHHII", 1, 0, 0, 0, 0, len(words)) + struct.pack("<" + "H" * len(words), *words)
        refs = list(dex.string_references(4))
        self.assertEqual([r["instruction_offset"] for r in refs], [5, 7])
        self.assertEqual([r["value"] for r in refs], ["api/path", "api/path"])

    def test_const_string_xref_rejects_truncated_instruction_and_payload(self):
        dex = inventory.Dex(fixture())
        for words in ([0x1B, 0], [0x0100, 1, 0, 0], [0x0300, 4, 0xFFFF, 0xFFFF]):
            dex.data = b"\0" * 4 + struct.pack("<HHHHII", 1, 0, 0, 0, 0, len(words)) + struct.pack("<" + "H" * len(words), *words)
            with self.assertRaisesRegex(inventory.DexError, "instruction exceeds"):
                list(dex.string_references(4))

    def test_apk_run_has_exact_counts_and_hashes(self):
        with tempfile.TemporaryDirectory() as work:
            apk = Path(work) / "fixture.apk"
            out = Path(work) / "index"
            with zipfile.ZipFile(apk, "w") as archive:
                archive.writestr("classes.dex", fixture())
                archive.writestr("classes2.dex", fixture())
                archive.writestr("lib/arm64-v8a/libdemo.so", b"ELF-example")
                archive.writestr("assets/bundle.zip", b"PK-example")
            with contextlib.redirect_stdout(io.StringIO()):
                result = inventory.inventory(apk, out)
            self.assertEqual(result["counts"]["dex"], 2)
            self.assertEqual(result["counts"]["classes"], 2)
            self.assertEqual(result["counts"]["methods"], 2)
            self.assertEqual(result["counts"]["fields"], 4)
            self.assertEqual(result["counts"]["http_contracts"], 2)
            self.assertEqual(result["duplicate_class_names"], {"test.Api": 2})
            members = [json.loads(line) for line in (out / "members.jsonl").read_text().splitlines()]
            self.assertEqual(members[2]["sha256"], hashlib.sha256(b"ELF-example").hexdigest())
            self.assertEqual(members[3]["nested_archive_candidate"], True)
            self.assertEqual(len((out / "classes.jsonl").read_text().splitlines()), 2)
            contracts = json.loads((out / "contract-index-summary.json").read_text())
            self.assertEqual(contracts["counts"]["http_contracts"], 2)
            self.assertEqual(contracts["counts"]["wire_models"], 2)
            wire = json.loads((out / "wire-models.jsonl").read_text().splitlines()[0])
            self.assertEqual(wire["fields"][0]["wire_name"], "wire_token")


if __name__ == "__main__":
    unittest.main()
