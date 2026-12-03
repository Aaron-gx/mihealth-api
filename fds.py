"""Download an FDSResultValue using its presigned URL, without account cookies.

The APK's FDSApiService.downloadRoute uses a dynamic @Url GET and streaming
ResponseBody. FDSResultValue contains url/method/expires_time/obj_name/obj_key.
URL acquisition remains the signed healthapp/service/gen_download_url request.
"""
import os
import tempfile
from pathlib import Path
from urllib.parse import urlsplit


class FDSDownloadError(Exception):
    pass


def download_fds_file(value, destination=None, *, max_bytes=64 * 1024 * 1024,
                      timeout=(5, 30), session_factory=None):
    """Return bytes, or atomically save a file and return its absolute Path.

    ``value`` is a server FDSResultValue dictionary, or its HTTPS url. No Xiaomi
    credentials are forwarded. A failed transfer leaves an existing file intact.
    The injected session factory is for offline tests or caller-owned transports.
    """
    if isinstance(value, dict):
        if str(value.get("method", "GET")).upper() != "GET":
            raise FDSDownloadError("FDS value is not a download GET")
        value = value.get("url")
    if not isinstance(value, str):
        raise ValueError("an FDS URL or result dictionary is required")
    parsed = urlsplit(value)
    if parsed.scheme != "https" or not parsed.hostname or parsed.username or parsed.password:
        raise ValueError("FDS download requires an HTTPS URL without user information")
    if isinstance(max_bytes, bool) or not isinstance(max_bytes, int) or max_bytes < 1:
        raise ValueError("max_bytes must be a positive integer")
    if session_factory is None:
        import requests
        session_factory = requests.Session
    target = Path(destination).resolve() if destination is not None else None
    temporary = None
    response = None
    stream = None
    session = session_factory()
    try:
        # This is a fresh session: never reuse MiHealthClient.http or its cookies.
        response = session.get(value, stream=True, timeout=timeout)
        if response.status_code != 200:
            raise FDSDownloadError("FDS file returned HTTP " + str(response.status_code))
        declared = response.headers.get("Content-Length")
        if declared is not None:
            try:
                length = int(declared)
            except (TypeError, ValueError):
                length = None
            if length is not None and (length < 0 or length > max_bytes):
                raise FDSDownloadError("FDS file exceeds the size limit")
        if target is not None:
            # Select the destination directory explicitly; never use the C-drive
            # system temporary directory for downloaded data.
            target.parent.mkdir(parents=True, exist_ok=True)
            stream = tempfile.NamedTemporaryFile(mode="wb", prefix=".fds-", suffix=".part",
                                                 dir=target.parent, delete=False)
            temporary = Path(stream.name)
        chunks = []
        total = 0
        for chunk in response.iter_content(chunk_size=65536):
            if not chunk:
                continue
            total += len(chunk)
            if total > max_bytes:
                raise FDSDownloadError("FDS file exceeds the size limit")
            if stream is None:
                chunks.append(chunk)
            else:
                stream.write(chunk)
        if stream is None:
            return b"".join(chunks)
        stream.flush()
        os.fsync(stream.fileno())
        stream.close()
        stream = None
        os.replace(temporary, target)
        temporary = None
        return target
    except FDSDownloadError:
        raise
    except Exception as exc:
        # A presigned URL is a credential. Avoid including request exception
        # messages containing it in logs or user-facing failures.
        raise FDSDownloadError("FDS transfer failed (" + type(exc).__name__ + ")") from None
    finally:
        if stream is not None:
            stream.close()
        if temporary is not None:
            temporary.unlink(missing_ok=True)
        if response is not None:
            response.close()
        session.close()
