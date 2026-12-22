import asyncio
import tempfile
import unittest
from pathlib import Path
from types import SimpleNamespace as Obj
from unittest.mock import Mock, patch

import discord

from core import permissions as main
from core.bot import create_bot
from database.store import Denied, Store


class Tests(unittest.TestCase):
    def setUp(self):
        self.db = Store(":memory:")
        self.addCleanup(self.db.db.close)
        self.db.setup(1, 5, 2)
        self.g = Obj(id=1, owner_id=10, me=Obj(top_role=9), get_role=lambda r: r)
        self.i = Obj(guild=self.g, user=Obj(id=11, get_role=lambda r: r == 5))
        self.i.client = Obj(allowed={1}, store=self.db)

    def test_access(self):
        self.assertFalse(main.access(self.i)[1])
        with self.assertRaises(Denied):
            main.access(self.i, True)
        self.i.user.get_role = lambda r: None
        with self.assertRaises(Denied):
            main.access(self.i)
        self.i.user.id = 10
        self.assertTrue(main.access(self.i, True)[1])
        self.g.id = 2
        with self.assertRaises(Denied):
            main.access(self.i)

    def test_targets(self):
        for uid, rank in [(10, 1), (11, 1), (12, 5), (13, 8)]:
            target = Obj(id=uid, top_role=rank, bot=False, get_role=lambda r: None)
            with self.assertRaises(Denied):
                main.check_target(self.g, self.i.user, target, False, 5)

    def test_role(self):
        role = Mock(managed=False, permissions=discord.Permissions.none())
        role.is_default.return_value = False
        self.g.channels = []
        role.permissions.update(create_instant_invite=True, request_to_speak=True)
        channel = Mock()
        channel.overwrites_for.return_value = discord.PermissionOverwrite(external_stickers=True)
        self.g.channels = [channel]
        main.safe_role(self.g, role)
        role.permissions.ban_members = True
        with self.assertRaises(Denied):
            main.safe_role(self.g, role)

    def test_restart(self):
        with tempfile.TemporaryDirectory() as folder:
            path = Path(folder) / "test.db"
            db = Store(path)
            for action in ("ban", "kick", "timeout"):
                db.reserve(1, 11, 12, action, "test")
            db.db.close()
            db = Store(path)
            try:
                with self.assertRaises(Denied):
                    db.reserve(1, 11, 13, "ban", "test")
                db.reserve(2, 11, 13, "ban", "test")
                self.assertEqual(len(db.history(2)), 1)
            finally:
                db.db.close()

    def test_total(self):
        for actor in range(5):
            self.db.reserve(1, actor, 20, "kick", "test")
        with self.assertRaises(Denied):
            self.db.reserve(1, 7, 20, "ban", "test")
        self.db.reserve(1, 10, 20, "ban", "test", True)

    def test_daily(self):
        for t in [1000, 2000]:
            with patch("database.store.time.time", return_value=t):
                for _ in range(3):
                    self.db.reserve(1, 11, 20, "kick", "test")
        with patch("database.store.time.time", return_value=3000), self.assertRaises(Denied):
            self.db.reserve(1, 11, 20, "kick", "test")

    def test_discord_language(self):
        expected = {
            "kurulum": {"moderator": "moderatör", "member": "üye"},
            "onayla": {"member": "üye"},
            "uyar": {"member": "üye", "reason": "sebep"},
            "sustur": {
                "member": "üye",
                "minutes": "dakika",
                "reason": "sebep",
                "karantina": "karantina",
            },
            "at": {"member": "üye", "reason": "sebep"},
            "yasakla": {"member": "üye", "reason": "sebep"},
            "sicil": {
                "member": "üye",
                "vaka": "vaka",
                "karar": "karar",
                "member_id": "üye_kimliği",
            },
        }
        bot = create_bot(self.db, {1})
        asyncio.run(bot.load_modules())
        commands = [command for command in bot.tree.get_commands() if command.name in expected]
        self.assertEqual({command.name for command in commands}, set(expected))
        for command in commands:
            data = command.to_dict(bot.tree)
            self.assertEqual(
                {param.name: param.display_name for param in command.parameters},
                expected[data["name"]],
            )
            for option in data["options"]:
                self.assertGreater(len(option["description"]), 5)

    def test_legacy_history_and_limits(self):
        with tempfile.TemporaryDirectory() as folder:
            path = Path(folder) / "legacy.db"
            old = Store(path)
            with old.db:
                old.db.execute("PRAGMA user_version=0")
                old.db.executemany(
                    "INSERT INTO cases VALUES(NULL,1,11,12,?,'test',unixepoch(),?)",
                    [
                        ("at", "tamamlandı"),
                        ("sustur", "bekliyor"),
                        ("ban", "belirsiz"),
                        ("uyar", "reddedildi"),
                        ("onayla", "tamamlandı"),
                    ],
                )
            old.db.close()
            new = Store(path)
            try:
                self.assertEqual(
                    [(row[3], row[6]) for row in new.history(1)],
                    [
                        ("approve", "completed"),
                        ("warn", "rejected"),
                        ("ban", "unknown"),
                        ("timeout", "pending"),
                        ("kick", "completed"),
                    ],
                )
                with self.assertRaisesRegex(Denied, "Ceza limiti"):
                    new.reserve(1, 11, 13, "kick", "test")
            finally:
                new.db.close()
