"""Offline schema tests: synthetic byte vectors, never a Bluetooth connection."""
import io
import json
from pathlib import Path
import struct
import unittest
import zipfile

from device_protocol import (ProtocolError, SchemaCatalog, decode_file,
                             parse_file_header, validate_schema, HyOtaSegment,
                             crc16_ibm, split_hy_ota_request,
                             parse_hy_ota_segment, reassemble_hy_ota_request,
                             hy_ota_start_request, parse_hy_ota_response)


APK = Path(__file__).resolve().parents[2] / "sample" / "base.apk"


def make_catalog(schema, name="sample.json"):
    data = io.BytesIO()
    with zipfile.ZipFile(data, "w") as archive:
        for path, value in {".version": {"version": "test"},
                            "index.json": {}, "storage.json": {}, name: schema}.items():
            archive.writestr(path, json.dumps(value))
    return SchemaCatalog(data.getvalue())


def obj(**properties):
    return {"type": "object", "properties": properties, "fieldOrder": list(properties)}


class HeaderTests(unittest.TestCase):
    def test_common_header_and_signed_timezone(self):
        for order in ("little", "big"):
            raw = (1_700_000_000).to_bytes(4, order) + bytes([0xFC, 3, 0xE2, 0xA3])
            header = parse_file_header(raw, byte_order=order)
            self.assertEqual(header.timestamp, 1_700_000_000)
            self.assertEqual(header.timezone_raw, -4)
            self.assertEqual((header.version, header.category, header.activity_type,
                              header.file_type, header.encryption_mode, header.compression_mode),
                             (3, 1, 24, 2, 10, 3))

    def test_truncated_or_unknown_order(self):
        with self.assertRaises(ProtocolError):
            parse_file_header(b"\0" * 7, byte_order="little")
        with self.assertRaises(ValueError):
            parse_file_header(b"\0" * 8, byte_order="native")


class HyOtaTests(unittest.TestCase):
    def test_crc_standard_check_vector(self):
        self.assertEqual(crc16_ibm(b"123456789"), 0xBB3D)

    def test_single_frame_big_endian_length_and_crc(self):
        frame = HyOtaSegment(0, 0, b"\x0a\0").build()
        self.assertEqual(frame[:7], bytes.fromhex("5a000400000a00"))
        self.assertEqual(parse_hy_ota_segment(frame), HyOtaSegment(0, 0, b"\x0a\0"))
        with self.assertRaisesRegex(ProtocolError, "CRC"):
            parse_hy_ota_segment(frame[:-1] + bytes([frame[-1] ^ 1]))
        with self.assertRaisesRegex(ProtocolError, "length"):
            parse_hy_ota_segment(frame + b"\0")

    def test_fragmentation_boundary_and_missing_out_of_order_fragment(self):
        data = bytes(range(256)) * 34
        frames = split_hy_ota_request(data)
        self.assertEqual([parse_hy_ota_segment(f).flag for f in frames], [1, 2, 3])
        self.assertEqual(reassemble_hy_ota_request(frames), data)
        self.assertEqual(len(split_hy_ota_request(b"x" * 4217)), 1)
        self.assertEqual(len(split_hy_ota_request(b"x" * 4218)), 2)
        with self.assertRaisesRegex(ProtocolError, "sequence"):
            reassemble_hy_ota_request([frames[0], frames[2]])
        with self.assertRaisesRegex(ProtocolError, "incomplete"):
            reassemble_hy_ota_request(frames[:-1])
        with self.assertRaisesRegex(ProtocolError, "max_bytes"):
            reassemble_hy_ota_request(frames, max_bytes=10)

    def test_start_request_and_response_layout(self):
        self.assertEqual(hy_ota_start_request(0x12345678), bytes.fromhex("0a011234567800000400"))
        self.assertEqual(hy_ota_start_request(32, silent=True)[1], 6)
        self.assertEqual(parse_hy_ota_response(bytes.fromhex("0a00020503")),
                         {"command": 0, "package_max_size": 64, "package_interval_ms": 50, "timeout_ms": 300})
        self.assertEqual(parse_hy_ota_response(bytes.fromhex("0a02123456780000100080")),
                         {"command": 2, "offset": 0x12345678, "length": 4096, "retransmission": b"\x80"})
        with self.assertRaises(ProtocolError):
            parse_hy_ota_response(bytes.fromhex("0a00000503"))


class DecoderTests(unittest.TestCase):
    def test_relative_counts_exists_valid_and_scaled_bits(self):
        item = obj(count={"type": "uint8", "byteSize": 1},
                   values={"type": "array", "itemCount": {"$data": "1/count"},
                           "items": {"type": "uint8", "byteSize": 1}},
                   optional={"type": "uint8", "byteSize": 1,
                             "exists": {"$data": "1/count", "$gt": 0}},
                   packed={"type": "bitField", "byteSize": 1,
                           "properties": {"speed": {"startBit": 7, "endBit": 0,
                                                        "valid": {"$data": "2/count", "$eq": 0},
                                                        "transform": {"$data": "1/10"}}},
                           "fieldOrder": ["speed"]})
        schema = {"structure": obj(padding={"type": "uint64", "byteSize": 8},
                                    items={"type": "array", "itemCount": "EOF", "items": item})}
        # Every synthetic file keeps the common eight-byte header prefix.
        result = decode_file(make_catalog(schema), b"\0" * 8 + bytes([2, 6, 7, 9, 15, 0, 8]),
                             byte_order="little", schema_name="sample.json")
        self.assertEqual(result.values["items"][0]["values"], [6, 7])
        self.assertEqual(result.values["items"][0]["optional"], 9)
        self.assertNotIn("optional", result.values["items"][1])
        self.assertEqual(result.values["items"][0]["packed"]["speed"], 1.5)
        self.assertEqual(result.invalid_fields, ["/items/0/packed/speed"])

    def test_unresolved_reference_fails_instead_of_silently_using_zero(self):
        schema = {"structure": obj(padding={"type": "uint64", "byteSize": 8},
                                    missing={"type": "uint8", "byteSize": 1,
                                             "exists": {"$data": "/not_present"}})}
        with self.assertRaisesRegex(ProtocolError, "unresolved"):
            decode_file(make_catalog(schema), b"\0" * 8, byte_order="little", schema_name="sample.json")

    def test_schema_width_conflict_is_not_corrected(self):
        schema = {"structure": obj(value={"type": "uint64", "byteSize": 4})}
        self.assertTrue(validate_schema(schema))
        with self.assertRaisesRegex(ProtocolError, "inconsistent packaged schema"):
            decode_file(make_catalog(schema), b"\0" * 8, byte_order="little", schema_name="sample.json")

    def test_rejects_compression_encryption(self):
        catalog = make_catalog({"structure": obj()})
        for mode in (1, 16, 255):
            with self.assertRaisesRegex(ProtocolError, "encrypted/compressed"):
                decode_file(catalog, b"\0" * 7 + bytes([mode]), byte_order="little", schema_name="sample.json")

    def test_array_limit_and_zero_width_eof_item(self):
        schema = {"structure": obj(padding={"type": "uint64", "byteSize": 8},
                                    items={"type": "array", "itemCount": "EOF", "items": obj()})}
        with self.assertRaisesRegex(ProtocolError, "consumes no bytes"):
            decode_file(make_catalog(schema), b"\0" * 9, byte_order="little", schema_name="sample.json")
        schema["structure"]["properties"]["items"]["items"] = {"type": "uint8", "byteSize": 1}
        with self.assertRaisesRegex(ProtocolError, "max_items"):
            decode_file(make_catalog(schema), b"\0" * 11, byte_order="little", schema_name="sample.json", max_items=2)


@unittest.skipUnless(APK.is_file(), "optional shipped APK not present")
class ShippedSchemaTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.catalog = SchemaCatalog.from_apk(APK)

    def test_full_packaged_catalog(self):
        inventory = self.catalog.inventory()
        self.assertEqual(inventory["schema_count"], 69)
        self.assertEqual(inventory["version"]["version"], "1.2.3")
        self.assertTrue(all(route["present"] for route in inventory["routes"]))
        # The observed source typo stays visible to a caller.
        by_name = {s["path"]: s for s in inventory["schemas"]}
        self.assertTrue(by_name["abnormal/record/abnormal_record_v2.json"]["issues"])

    def test_gps_v3_wire_fields_both_selected_byte_orders(self):
        for order, prefix in (("little", "<"), ("big", ">")):
            # category=sport, activity=climbing24, file=gps2, version3.
            header = struct.pack(prefix + "IbBBBB", 1_700_000_000, 8, 3, 0xE2, 0, 0xFF)
            # Packed field bytes use highBitFirst independently of scalar order.
            point = struct.pack("<IfffHff", 1_700_000_123, 116.5, 39.75, 3.25, (123 << 4) | 2, 40.5, 0.9)
            result = decode_file(self.catalog, header + point, byte_order=order)
            self.assertEqual(result.schema, "climbing/gps/climbing_gps_v3.json")
            decoded = result.values["body"][0]
            self.assertEqual(decoded["longitude"]["longitude"], 116.5)
            self.assertEqual(decoded["speedAndSource"], {"speed": 123, "gpsSource": 2})
            self.assertEqual(result.invalid_fields, [])
            with self.assertRaisesRegex(ProtocolError, "truncated field"):
                decode_file(self.catalog, header + point[:-1], byte_order=order)

    def test_scalar_order_and_high_bit_first_are_independent(self):
        schema = {"structure": obj(padding={"type": "uint64", "byteSize": 8},
                                    value={"type": "bitField", "byteSize": 2,
                                           "highBitFirst": True,
                                           "properties": {"number": {"startBit": 15, "endBit": 0}}})}
        result = decode_file(make_catalog(schema), b"\0" * 8 + b"\x12\x34", byte_order="little", schema_name="sample.json")
        self.assertEqual(result.values["value"]["number"], 0x1234)

    def test_properties_order_matches_shipped_decoder_over_field_order(self):
        schema = {"structure": obj(padding={"type": "uint64", "byteSize": 8},
                                    first={"type": "uint8", "byteSize": 1},
                                    second={"type": "uint8", "byteSize": 1})}
        schema["structure"]["fieldOrder"] = ["padding", "second", "first"]
        result = decode_file(make_catalog(schema), b"\0" * 8 + bytes([4, 8]), byte_order="little", schema_name="sample.json")
        self.assertEqual((result.values["first"], result.values["second"]), (4, 8))


if __name__ == "__main__":
    unittest.main()
