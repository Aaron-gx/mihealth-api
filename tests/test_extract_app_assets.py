"""Archive admission and protobuf declaration counting, without bundle execution."""
import io
import json
from pathlib import Path
import stat
import tarfile
import tempfile
import unittest
from unittest.mock import patch
import zipfile

from tools.extract_app_assets import (AssetError, Writer, javascript_kind,
                                      proto_declarations, safe_name, extract, BUNDLES,
                                      tar_members, zip_members)


def make_zip(entries):
    data = io.BytesIO()
    with zipfile.ZipFile(data, "w") as archive:
        for name, payload in entries:
            archive.writestr(name, payload)
    return data.getvalue()


def make_tar(entries):
    data = io.BytesIO()
    with tarfile.open(fileobj=data, mode="w") as archive:
        for name, payload, kind in entries:
            member = tarfile.TarInfo(name)
            member.type = kind
            if kind == tarfile.REGTYPE:
                member.size = len(payload)
                archive.addfile(member, io.BytesIO(payload))
            else:
                member.linkname = "../../outside"
                archive.addfile(member)
    return data.getvalue()


class ArchiveAdmissionTests(unittest.TestCase):
    def test_path_traversal_windows_aliases_and_ads(self):
        for name in ("../outside", "/absolute", "C:/windows", "a\\..\\b", "a//b",
                     "a/./b", "CON", "con.txt", "a/nul.bin", "a/file:stream", "a/trailing.", "a/end "):
            with self.subTest(name=name), self.assertRaises(AssetError):
                safe_name(name)
        self.assertEqual(safe_name("res/images/a.webp"), "res/images/a.webp")

    def test_zip_links_case_collisions_and_size_bounds(self):
        link = zipfile.ZipInfo("link")
        link.create_system = 3
        link.external_attr = (stat.S_IFLNK | 0o777) << 16
        for blob in (make_zip([(link, b"../../outside")]),
                     make_zip([("A.js", b"a"), ("a.js", b"b")]),
                     make_zip([("../outside", b"no")])):
            with self.assertRaises(AssetError):
                list(zip_members(blob))
        with patch("tools.extract_app_assets.MAX_FILE", 2), self.assertRaises(AssetError):
            list(zip_members(make_zip([("a.js", b"123")])))

    def test_tar_symlinks_hardlinks_traversal_and_case_collision(self):
        for kind in (tarfile.SYMTYPE, tarfile.LNKTYPE, tarfile.FIFOTYPE):
            with self.assertRaises(AssetError):
                list(tar_members(make_tar([("link", b"", kind)])))
        with self.assertRaises(AssetError):
            list(tar_members(make_tar([("../bad", b"x", tarfile.REGTYPE)])))
        with self.assertRaises(AssetError):
            list(tar_members(make_tar([("A", b"x", tarfile.REGTYPE), ("a", b"y", tarfile.REGTYPE)])))
        self.assertEqual(list(tar_members(make_tar([("index.js", b"var a=1", tarfile.REGTYPE)]))),
                         [("index.js", b"var a=1")])

    def test_writer_is_idempotent_and_refuses_existing_different_bytes(self):
        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary)
            Writer(root).write("a/index.js", b"var a=1", "APK")
            Writer(root).write("a/index.js", b"var a=1", "APK")
            with self.assertRaises(AssetError):
                Writer(root).write("a/index.js", b"var a=2", "APK")
            self.assertEqual((root / "a/index.js").read_bytes(), b"var a=1")
            with self.assertRaises(AssetError):
                Writer(root).write("../outside", b"no", "APK")

    def test_whole_extract_rerun_and_generated_manifest_preservation(self):
        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary)
            apk_path = root / "sample.apk"
            with zipfile.ZipFile(apk_path, "w") as apk:
                for name, member in BUNDLES.items():
                    if name == "plugin":
                        data = make_zip([("app.js", b"var a=1;")])
                    elif name == "sdk":
                        data = b"var sdk=1;"
                    else:
                        archive = make_tar([("index.android.bundle", b"var a=1;", tarfile.REGTYPE)])
                        data = make_zip([("bundle.tar", archive)])
                    apk.writestr(member, data)
                apk.writestr("example.proto", 'syntax="proto3";message Example { string value=1; }')
            output = root / "out"
            first = extract(apk_path, output)
            second = extract(apk_path, output)
            self.assertEqual(first, second)
            manifest = output / "app-assets-manifest.json"
            # Equivalent JSON with legacy CRLF formatting can be reused without
            # overwriting the original file's bytes.
            legacy = manifest.read_bytes().replace(b"\n", b"\r\n")
            manifest.write_bytes(legacy)
            self.assertEqual(extract(apk_path, output), first)
            self.assertEqual(manifest.read_bytes(), legacy)
            changed = json.loads(legacy)
            changed["bundle_count"] = 99
            manifest.write_text(json.dumps(changed), encoding="utf8")
            with self.assertRaises(AssetError):
                extract(apk_path, output)


class ProtobufDeclarationTests(unittest.TestCase):
    def test_comments_strings_nested_names_and_package_field(self):
        result = proto_declarations('''
            syntax = "proto2";
            package google.protobuf;
            option java_package = "example.generated";
            // message Fake { enum False { } }
            /* service Imaginary { rpc No(No) returns (No); } */
            import public "google/protobuf/descriptor.proto";
            message Outer {
              optional string package = 1;
              optional string message = 2 [default="message Bogus { service Fake {} }"];
              message Inner { optional int32 id = 1; }
              enum Status { UNKNOWN=0; }
            }
            service Query { rpc Read(Outer) returns (Outer); }
        ''')
        self.assertEqual(result["package"], "google.protobuf")
        self.assertEqual(result["syntax"], "proto2")
        self.assertEqual(result["java_package"], "example.generated")
        self.assertEqual(result["messages"], ["Outer", "Outer.Inner"])
        self.assertEqual(result["enums"], ["Outer.Status"])
        self.assertEqual(result["services"], ["Query"])
        self.assertEqual(result["rpcs"], ["Query.Read"])
        self.assertEqual(result["imports"], [{"path": "google/protobuf/descriptor.proto", "qualifier": "public"}])

    def test_unbalanced_schema_rejected(self):
        for content in ("message A {", "message A {} }"):
            with self.assertRaises(AssetError):
                proto_declarations(content)

    def test_kind_detection_does_not_execute_code(self):
        self.assertEqual(javascript_kind(b"var window = {};"), "javascript_text_candidate")
        self.assertEqual(javascript_kind(bytes.fromhex("c61fbc03c103191f")), "hermes_bytecode")
        self.assertEqual(javascript_kind(b"\x00\x00\xff\xff"), "binary_unknown")


if __name__ == "__main__":
    unittest.main()
