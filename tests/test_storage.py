from pathlib import Path
import tempfile
import unittest

from app.storage import SQLiteSessionStore


class SQLiteSessionStoreTestCase(unittest.TestCase):
    def test_persists_sessions_and_tool_steps_across_restarts(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            db_path = Path(tmp) / "agent.db"
            store1 = SQLiteSessionStore(db_path)
            session = store1.get_or_create()
            store1.append_turn(
                session.id,
                user_text="2 + 2 nechchi?",
                assistant_text="Natija 4.",
                tool_steps=[{"name": "calculate", "output": {"ok": True, "result": 4}}],
                title="2 + 2 nechchi?",
            )

            # Re-open from disk as a fresh store instance (simulating server restart)
            store2 = SQLiteSessionStore(db_path)
            loaded = store2.get(session.id)
            self.assertIsNotNone(loaded)
            assert loaded is not None
            self.assertEqual(loaded.title, "2 + 2 nechchi?")
            self.assertEqual(len(loaded.history), 2)
            self.assertEqual(loaded.history[0], {"role": "user", "text": "2 + 2 nechchi?"})
            self.assertEqual(loaded.history[1]["text"], "Natija 4.")
            self.assertEqual(loaded.history[1]["tool_steps"][0]["output"]["result"], 4)

            listed = store2.list_sessions()
            self.assertEqual(len(listed), 1)
            self.assertEqual(listed[0]["message_count"], 2)

            self.assertTrue(store2.delete(session.id))
            self.assertIsNone(store2.get(session.id))

    def test_truncate_history_for_edit_and_regenerate(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            db_path = Path(tmp) / "agent.db"
            store = SQLiteSessionStore(db_path)
            s = store.get_or_create()
            store.append_turn(s.id, user_text="u1", assistant_text="a1", tool_steps=[], title="u1")
            store.append_turn(s.id, user_text="u2", assistant_text="a2", tool_steps=[])

            store.truncate_history(s.id, 2)
            loaded = store.get(s.id)
            assert loaded is not None
            self.assertEqual(len(loaded.history), 2)
            self.assertEqual([m["text"] for m in loaded.history], ["u1", "a1"])


if __name__ == "__main__":
    unittest.main()
