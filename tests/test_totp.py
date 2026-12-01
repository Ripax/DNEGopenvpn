import unittest

from core.totp import generate_totp


class TotpTests(unittest.TestCase):
    def test_rfc_6238_vector(self):
        self.assertEqual(generate_totp("GEZDGNBVGY3TQOJQGEZDGNBVGY3TQOJQ", 59), "287082")

    def test_invalid_secret_is_rejected(self):
        with self.assertRaises(ValueError):
            generate_totp("not-a-base32-secret!")