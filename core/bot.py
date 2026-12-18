import logging
from logging.handlers import RotatingFileHandler
from time import monotonic

import discord
from discord.ext import commands

from cogs.admin import Admin
from cogs.community import Community
from cogs.guard import Guard
from cogs.moderation import Moderation
from core.config import settings
from core.errors import error
from database.store import Store


class Bot(commands.Bot):
    async def load_modules(self):
        for module in (Moderation(), Admin(), Community(), Guard(self)):
            await self.add_cog(module)

    async def setup_hook(self):
        await self.load_modules()
        for guild_id in self.allowed:
            guild = discord.Object(id=guild_id)
            self.tree.copy_global_to(guild=guild)
            try:
                await self.tree.sync(guild=guild)
            except discord.Forbidden:
                logging.getLogger(__name__).error("Sunucuya erişilemiyor: %s", guild_id)

    async def on_message(self, message):
        # Commands are slash-only. Message events are handled by the Guard cog.
        return

    async def on_ready(self):
        logging.getLogger(__name__).info("%s çevrimiçi", self.user)


def create_bot(store, allowed, events=False):
    intents = discord.Intents(
        guilds=True,
        voice_states=True,
        guild_messages=events,
        members=events,
        message_content=events,
    )
    bot = Bot(
        command_prefix=(),
        help_command=None,
        intents=intents,
        allowed_mentions=discord.AllowedMentions.none(),
    )
    bot.allowed = allowed
    bot.store = store
    bot.started = monotonic()
    bot.tree.error(error)
    return bot


def run():
    import os

    token, allowed, folder = settings()
    logging.basicConfig(
        level=logging.INFO,
        handlers=[
            logging.StreamHandler(),
            RotatingFileHandler(
                folder / "bot.log", maxBytes=1000000, backupCount=3, encoding="utf8"
            ),
        ],
        format="%(asctime)s %(levelname)s %(message)s",
    )
    store = Store(folder / "bot.sqlite3")
    try:
        create_bot(store, allowed, os.getenv("ENABLE_EVENTS") == "1").run(token, log_handler=None)
    finally:
        store.db.close()
