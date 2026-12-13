from pathlib import Path
import tempfile
import unittest

from app.auth import AuthManager, LoginRateLimiter, hash_password, verify_password
from app.config import AppSettings


class AuthTestCase(unittest.TestCase):
    def test_scrypt_and_plain_password_verification(self) -> None:
        hashed = hash_password("Parol123!")
        self.assertTrue(hashed.startswith("scrypt$"))
        self.assertTrue(verify_password("Parol123!", hashed))
        self.assertFalse(verify_password("Wrong!", hashed))
        self.assertTrue(verify_password("plain-secret", "plain-secret"))
        self.assertFalse(verify_password("other", "plain-secret"))

    def test_token_verification_and_password_rotation_invalidation(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            settings = AppSettings(
                data_dir=Path(tmp),
                auth_username="admin",
                auth_password="first-password",
                auth_secret="unit-test-secret",
            )
            auth = AuthManager(settings)
            token = auth.create_session_token("admin")
            self.assertEqual(auth.verify_session_token(token), "admin")
            self.assertIsNone(auth.verify_session_token(token + "tamper"))

            expired = auth.create_session_token("admin", ttl_seconds=-10)
            self.assertIsNone(auth.verify_session_token(expired))

            rotated_settings = AppSettings(
                data_dir=Path(tmp),
                auth_username="admin",
                auth_password="second-password",
                auth_secret="unit-test-secret",
            )
            rotated_auth = AuthManager(rotated_settings)
            self.assertIsNone(rotated_auth.verify_session_token(token))

    def test_rate_limiter_blocks_and_resets(self) -> None:
        limiter = LoginRateLimiter(max_attempts=3, window_seconds=60)
        for _ in range(3):
            blocked, _ = limiter.check_blocked("1.2.3.4")
            self.assertFalse(blocked)
            limiter.record_failure("1.2.3.4")
        blocked, retry = limiter.check_blocked("1.2.3.4")
        self.assertTrue(blocked)
        self.assertGreaterEqual(retry, 1)
        limiter.reset("1.2.3.4")
        self.assertFalse(limiter.check_blocked("1.2.3.4")[0])


if __name__ == "__main__":
    unittest.main()
