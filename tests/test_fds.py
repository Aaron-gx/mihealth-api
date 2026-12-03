import tempfile
import unittest
from pathlib import Path
from unittest.mock import Mock

from fds import FDSDownloadError, download_fds_file


class FDSDownloadTests(unittest.TestCase):
    def transport(self, chunks=(b"abc", b"def"), status=200, headers=None):
        response = Mock(status_code=status, headers=headers or {})
        response.iter_content.return_value = iter(chunks)
        session = Mock()
        session.get.return_value = response
        return session, response

    def test_download_is_a_separate_streaming_get_without_cookies(self):
        session, response = self.transport()
        value = {"method": "GET", "url": "https://files.example.invalid/route?token=synthetic"}
        self.assertEqual(download_fds_file(value, session_factory=lambda: session), b"abcdef")
        session.get.assert_called_once_with(value["url"], stream=True, timeout=(5, 30))
        session.close.assert_called_once()
        response.close.assert_called_once()

    def test_size_limit_is_enforced_without_content_length(self):
        session, _ = self.transport()
        with self.assertRaises(FDSDownloadError):
            download_fds_file("https://files.example.invalid/x", max_bytes=4, session_factory=lambda: session)

    def test_declared_size_is_checked_before_reading(self):
        session, response = self.transport(headers={"Content-Length": "1000"})
        with self.assertRaises(FDSDownloadError):
            download_fds_file("https://files.example.invalid/x", max_bytes=4, session_factory=lambda: session)
        response.iter_content.assert_not_called()

    def test_no_write_for_upload_or_invalid_url(self):
        for value in [{"method": "PUT", "url": "https://example.invalid/x"},
                      "http://example.invalid/x", "https://user:password@example.invalid/x"]:
            factory = Mock()
            with self.assertRaises((ValueError, FDSDownloadError)):
                download_fds_file(value, session_factory=factory)
            factory.assert_not_called()

    def test_failure_preserves_existing_file_and_removes_partial_download(self):
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / "route.bin"
            path.write_bytes(b"original")
            session, _ = self.transport()
            with self.assertRaises(FDSDownloadError):
                download_fds_file("https://example.invalid/x", path, max_bytes=4, session_factory=lambda: session)
            self.assertEqual(path.read_bytes(), b"original")
            self.assertEqual(list(path.parent.glob(".fds-*.part")), [])

    def test_success_atomically_replaces_file(self):
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / "route.bin"
            session, _ = self.transport()
            self.assertEqual(download_fds_file("https://example.invalid/x", path, session_factory=lambda: session), path.resolve())
            self.assertEqual(path.read_bytes(), b"abcdef")

    def test_presigned_url_not_in_request_error_message(self):
        import requests
        session, _ = self.transport()
        url = "https://example.invalid/x?secret=SYNTHETIC"
        session.get.side_effect = requests.ConnectionError(url)
        with self.assertRaises(FDSDownloadError) as context:
            download_fds_file(url, session_factory=lambda: session)
        self.assertNotIn("SYNTHETIC", str(context.exception))
        session.close.assert_called_once()


if __name__ == "__main__":
    unittest.main()
