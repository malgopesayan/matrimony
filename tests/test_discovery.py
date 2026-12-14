"""Regression tests: python -m unittest discover -s tests -v."""
import os
import tempfile
import unittest
from unittest.mock import patch
from fastapi import HTTPException

# Use a disposable database even when importing main initializes the schema.
_boot = tempfile.TemporaryDirectory()
with patch.dict(os.environ, {"MATRIMONY_DB": os.path.join(_boot.name, "boot.db"),
                            "MATRIMONY_UPLOADS": os.path.join(_boot.name, "uploads")}):
    import main as m


class DiscoveryTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        db = patch.object(m, "DB", os.path.join(self.tmp.name, "test.db"))
        db.start()
        self.addCleanup(db.stop)
        m.init()
        self.a = m.q("select * from users where email=?", ("rahul@demo.com",), one=True)
        self.b = m.q("select * from users where email=?", ("priya@demo.com",), one=True)
        self.c = m.q("select * from users where email=?", ("neha@demo.com",), one=True)
        self.aid, self.bid = self.a["id"], self.b["id"]

    def test_shortlist_is_private_and_idempotent(self):
        m.save_profile(self.bid, u=self.a)
        m.save_profile(self.bid, u=self.a)
        self.assertEqual([x["id"] for x in m.shortlist(u=self.a)], [self.bid])
        self.assertTrue(m.profile(self.bid, u=self.a)["saved"])
        self.assertNotIn("dob", m.profile(self.bid, u=self.a))
        self.assertEqual(m.shortlist(u=self.b), [])
        m.unsave_profile(self.bid, u=self.a)
        self.assertEqual(m.shortlist(u=self.a), [])

    def test_block_revokes_interests_and_chat_both_directions(self):
        m.save_profile(self.bid, u=self.a)
        m.save_profile(self.aid, u=self.b)
        m.send(m.Send(to_id=self.bid), u=self.a)
        m.send(m.Send(to_id=self.aid), u=self.b)
        self.assertEqual(len(m.chats(u=self.a)), 1)
        m.block_profile(self.bid, u=self.a)
        for viewer, target in ((self.a,self.bid),(self.b,self.aid)):
            self.assertNotIn(target, [x["id"] for x in m.matches(u=viewer)])
            self.assertEqual(m.interests(u=viewer), [])
            self.assertEqual(m.shortlist(u=viewer), [])
            with self.assertRaises(HTTPException):
                m.profile(target, u=viewer)
            with self.assertRaises(HTTPException):
                m.send(m.Send(to_id=target), u=viewer)
            with self.assertRaises(HTTPException):
                m.history(target, u=viewer)
            with self.assertRaises(HTTPException):
                m.say(target, m.Msg(body="hello"), u=viewer)
        self.assertEqual([x["id"] for x in m.list_blocks(u=self.a)], [self.bid])
        self.assertEqual(m.list_blocks(u=self.b), [])
        m.unblock_profile(self.bid, u=self.a)
        self.assertIn(self.bid, [x["id"] for x in m.matches(u=self.a)])
        self.assertEqual(m.interests(u=self.a), [])
        with self.assertRaises(HTTPException):
            m.history(self.bid, u=self.a)

    def test_search_filters_sort_and_validation(self):
        result = m.search(profession="software", u=self.a)
        self.assertEqual([x["id"] for x in result], [self.bid])
        self.assertEqual(m.search(photo_only=True, u=self.a), [])
        ages = [x["age"] for x in m.search(sort="age_asc", u=self.a)]
        self.assertEqual(ages, sorted(ages))
        with self.assertRaises(HTTPException):
            m.search(age_min=60, age_max=18, u=self.a)
        with self.assertRaises(HTTPException):
            m.save_profile(self.aid, u=self.a)


if __name__ == "__main__":
    unittest.main()
