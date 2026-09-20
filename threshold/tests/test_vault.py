import tempfile
import unittest
from pathlib import Path

from threshold.vault import Vault, VaultError, WrongPassphrase, seal, unseal

PAYLOAD = {"household": {"people": [{"label": "adult-1"}]}, "version": 1}


class SealAndOpen(unittest.TestCase):
    def test_round_trip(self):
        self.assertEqual(unseal(seal(PAYLOAD, "a long passphrase"), "a long passphrase"),
                         PAYLOAD)

    def test_wrong_passphrase_is_rejected(self):
        blob = seal(PAYLOAD, "right")
        with self.assertRaises(WrongPassphrase):
            unseal(blob, "wrong")

    def test_tampered_ciphertext_is_rejected(self):
        blob = bytearray(seal(PAYLOAD, "pw"))
        blob[-1] ^= 0x01
        with self.assertRaises(WrongPassphrase):
            unseal(bytes(blob), "pw")

    def test_tampered_header_is_rejected(self):
        blob = bytearray(seal(PAYLOAD, "pw"))
        blob[0] ^= 0x01
        with self.assertRaises(VaultError):
            unseal(bytes(blob), "pw")

    def test_truncated_file_is_rejected(self):
        with self.assertRaises(VaultError):
            unseal(seal(PAYLOAD, "pw")[:10], "pw")

    def test_empty_passphrase_refused(self):
        with self.assertRaises(VaultError):
            seal(PAYLOAD, "")

    def test_same_payload_encrypts_differently_each_time(self):
        # Fresh salt and nonce per save: two vaults with identical contents must
        # not be byte-identical, or their sameness is itself a disclosure.
        self.assertNotEqual(seal(PAYLOAD, "pw"), seal(PAYLOAD, "pw"))


class OnDisk(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.vault = Vault(Path(self.tmp.name) / "h.vault")

    def tearDown(self):
        self.tmp.cleanup()

    def test_save_and_load(self):
        self.vault.save(PAYLOAD, "pw")
        self.assertTrue(self.vault.exists())
        self.assertEqual(self.vault.load("pw"), PAYLOAD)

    def test_file_is_not_world_readable(self):
        import os
        self.vault.save(PAYLOAD, "pw")
        self.assertEqual(os.stat(self.vault.path).st_mode & 0o077, 0)

    def test_ciphertext_does_not_contain_plaintext(self):
        self.vault.save({"label": "a-real-name", "destination": "CAN"}, "pw")
        blob = self.vault.path.read_bytes()
        self.assertNotIn(b"a-real-name", blob)
        self.assertNotIn(b"CAN", blob)

    def test_missing_vault_explains_itself(self):
        with self.assertRaises(VaultError) as ctx:
            self.vault.load("pw")
        self.assertIn("threshold init", str(ctx.exception))

    def test_no_temp_file_is_left_behind(self):
        self.vault.save(PAYLOAD, "pw")
        leftovers = list(Path(self.tmp.name).glob("*.tmp"))
        self.assertEqual(leftovers, [])

    def test_change_passphrase(self):
        self.vault.save(PAYLOAD, "old")
        self.vault.change_passphrase("old", "new")
        self.assertEqual(self.vault.load("new"), PAYLOAD)
        with self.assertRaises(WrongPassphrase):
            self.vault.load("old")


if __name__ == "__main__":
    unittest.main()
