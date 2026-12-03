"""Offline compatibility primitives recovered from the APK's ARM64 libraries.

KeyShareApiImpl uses sect163r2/B-163 with 24-byte little-endian limbs, a
162-bit masked private scalar and x||y (48-byte) shared points. This module is
an auditable, variable-time reference for offline decoding/testing, not a
constant-time replacement for a production cryptography provider.

Evidence: analysis/reconstruction/native/{NATIVE_REPORT.md,libdevice-encrypt.so.c}.
No native APK code is loaded or executed by this module.
"""
import zlib

DEGREE = 163
POLYNOMIAL = (1 << 163) | (1 << 7) | (1 << 6) | (1 << 3) | 1
CURVE_B = 0x20A601907B8C953CA1481EB10512F78744A3205FD
ORDER = 0x40000000000000000000292FE77E70C12A4234C33
GENERATOR = (0x3F0EBA16286A2D57EA0991168D4994637E8343E36,
             0x0D51FBC6C71A0094FA2CDD545B11C5C0C797324F1)
SCALAR_MASK = (1 << 162) - 1


def _mul(a, b):
    result = 0
    while b:
        if b & 1:
            result ^= a
        b >>= 1
        a <<= 1
        if a >> DEGREE:
            a ^= POLYNOMIAL
    return result


def _inv(a):
    if not a:
        raise ValueError("zero has no field inverse")
    u, v, x, y = a, POLYNOMIAL, 1, 0
    while u != 1:
        shift = u.bit_length() - v.bit_length()
        if shift < 0:
            u, v, x, y = v, u, y, x
            shift = -shift
        u ^= v << shift
        x ^= y << shift
    return x


def _add(p, q):
    if p is None:
        return q
    if q is None:
        return p
    x1, y1 = p
    x2, y2 = q
    if x1 == x2:
        if y1 != y2 or x1 == 0:
            return None
        slope = x1 ^ _mul(y1, _inv(x1))
        x3 = _mul(slope, slope) ^ slope ^ 1
        y3 = _mul(x1, x1) ^ _mul(slope ^ 1, x3)
    else:
        slope = _mul(y1 ^ y2, _inv(x1 ^ x2))
        x3 = _mul(slope, slope) ^ slope ^ x1 ^ x2 ^ 1
        y3 = _mul(slope, x1 ^ x3) ^ x3 ^ y1
    return x3, y3


def _scale(scalar, point):
    result = None
    while scalar:
        if scalar & 1:
            result = _add(result, point)
        scalar >>= 1
        if scalar:
            point = _add(point, point)
    return result


def normalize_private_key(private_key, *, require_public_key_entropy=True):
    """Apply the native mask without changing the caller's input buffer.

    Public generation checks the original scalar's bit length before masking.
    We additionally reject a masked zero, where the native implementation can
    report success with an unusable all-zero public point.
    """
    private_key = bytes(private_key)
    if len(private_key) != 24:
        raise ValueError("private key must contain exactly 24 bytes")
    scalar = int.from_bytes(private_key, "little")
    if require_public_key_entropy and scalar.bit_length() <= 80:
        raise ValueError("native public-key generation rejects scalars of 80 bits or less")
    scalar &= SCALAR_MASK
    if scalar == 0:
        raise ValueError("private key becomes zero after the native mask")
    return scalar.to_bytes(24, "little")


def encode_point(point):
    """Encode a finite validated curve point as x[24] || y[24], little endian."""
    if point is None:
        raise ValueError("point at infinity is not a usable wire key")
    x, y = point
    if not (0 <= x < 1 << DEGREE and 0 <= y < 1 << DEGREE):
        raise ValueError("coordinate outside GF(2^163)")
    if _mul(y, y) ^ _mul(x, y) != _mul(_mul(x, x), x) ^ _mul(x, x) ^ CURVE_B:
        raise ValueError("point is not on sect163r2")
    return x.to_bytes(24, "little") + y.to_bytes(24, "little")


def decode_point(data):
    data = bytes(data)
    if len(data) != 48:
        raise ValueError("public/shared point must contain exactly 48 bytes")
    point = int.from_bytes(data[:24], "little"), int.from_bytes(data[24:], "little")
    encode_point(point)
    return point


def generate_public_key(private_key):
    scalar = int.from_bytes(normalize_private_key(private_key), "little")
    return encode_point(_scale(scalar, GENERATOR))


def generate_shared_point(private_key, public_key):
    """Return the full shared point used by the APK, not an x-only secret."""
    scalar = int.from_bytes(normalize_private_key(private_key, require_public_key_entropy=False), "little")
    return encode_point(_scale(scalar, decode_point(public_key)))


def inflate_device_payload(data, *, max_output=64 * 1024 * 1024):
    """Strict, bounded equivalent of the native zlib-wrapped inflate stream.

    This accepts a complete stream. The APK's chunked JNI interface is not
    exposed. The APK's compressExternal is an empty-array stub; no encoder is
    claimed as a reconstruction of that stub.
    """
    if isinstance(max_output, bool) or not isinstance(max_output, int) or max_output < 1:
        raise ValueError("max_output must be a positive integer")
    decoder = zlib.decompressobj(zlib.MAX_WBITS)
    output = decoder.decompress(bytes(data), max_output + 1)
    if len(output) > max_output or decoder.unconsumed_tail:
        raise ValueError("decompressed payload exceeds the output limit")
    if not decoder.eof:
        raise ValueError("truncated compressed payload")
    if decoder.unused_data:
        raise ValueError("trailing bytes after the compressed stream")
    return output
