import unittest
import zlib
from native_crypto import (GENERATOR, ORDER, _scale, decode_point, encode_point,
                           generate_public_key, generate_shared_point,
                           normalize_private_key, inflate_device_payload)


# Generated independently by tools/native_vectors.js using Node/OpenSSL.
PRIVATE_A = bytes.fromhex('efcdab896745230100000000000000000000000001000000')
PRIVATE_B = bytes.fromhex('8967452301efcdab00000000000000000000000002000000')
PUBLIC_A = bytes.fromhex('95ea9c075ca0a5bb0f1f504167742c021eac888202000000b80d764543dcc37e0554f97011ae77a3d3220dcf01000000')
PUBLIC_B = bytes.fromhex('6ab01b5039f349916ef758084320a102af607ab206000000e9cc46c0b4e12fdf150646263567574679b96e3c01000000')
SHARED = bytes.fromhex('869f6a0f9585f476c8dc4afff68e42438fab6f3d02000000006f1cf95585c3c213221c427c5c31c4350ced5e04000000')


class NativeCryptoTests(unittest.TestCase):
    def test_standard_generator_and_order(self):
        self.assertEqual(decode_point(encode_point(GENERATOR)), GENERATOR)
        self.assertIsNone(_scale(ORDER, GENERATOR))

    def test_public_keys_match_independent_openssl_vectors(self):
        self.assertEqual(generate_public_key(PRIVATE_A), PUBLIC_A)
        self.assertEqual(generate_public_key(PRIVATE_B), PUBLIC_B)

    def test_full_shared_point_matches_independent_openssl_vector(self):
        self.assertEqual(generate_shared_point(PRIVATE_A, PUBLIC_B), SHARED)
        self.assertEqual(generate_shared_point(PRIVATE_B, PUBLIC_A), SHARED)
        self.assertEqual(SHARED[:24][::-1].hex().lstrip('0'), '023d6fab8f43428ef6ff4adcc876f485950f6a9f86'.lstrip('0'))

    def test_native_public_entropy_check_and_mask(self):
        with self.assertRaises(ValueError):
            generate_public_key((1 << 79).to_bytes(24, 'little'))
        raw = ((1 << 191) | (1 << 161) | 123).to_bytes(24, 'little')
        self.assertEqual(int.from_bytes(normalize_private_key(raw), 'little'), (1 << 161) | 123)
        with self.assertRaises(ValueError):
            normalize_private_key((1 << 191).to_bytes(24, 'little'))

    def test_public_key_rejects_invalid_point_or_length(self):
        for point in [b'\x00' * 48, b'\x01' * 48, b'\x00' * 47]:
            with self.assertRaises(ValueError):
                decode_point(point)
        with self.assertRaises(ValueError):
            generate_public_key(b'\x00' * 25)

    def test_inflate_real_zlib_framing_and_truncation(self):
        data = b'synthetic health data\x00' * 100
        compressed = zlib.compress(data)
        self.assertEqual(inflate_device_payload(compressed), data)
        with self.assertRaises(ValueError):
            inflate_device_payload(compressed[:-1])
        with self.assertRaises(ValueError):
            inflate_device_payload(compressed + b'extra')

    def test_inflate_rejects_bomb_before_full_allocation(self):
        with self.assertRaises(ValueError):
            inflate_device_payload(zlib.compress(b'x' * 1000000), max_output=1000)


if __name__ == '__main__':
    unittest.main()
