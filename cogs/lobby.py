"""Kalıcı ekip ilanları. Her sunucuda oda oluşturmayı Guard ile sıraya al."""

import asyncio
import json
import time

import discord
from discord.ext import commands, tasks

from cogs.hub import View, module
from cogs.rooms import forget, owned, send_panel
from core.loops import resilient
from core.permissions import policy_allows
from database.store import Denied


def change(s, uid, action):
    """İlanın katılım durumunu değiştir."""
    roster = s["players"]
    ready = s["ready"]
    if action == "join":
        if uid in roster:
            raise Denied("Zaten kadroda veya yedeklerdesin.")
        if len(roster) >= s["size"] + 5:
            raise Denied("Yedek listesi dolu.")
        roster.append(uid)
    elif action == "leave":
        if uid not in roster:
            raise Denied("Bu ekipte değilsin.")
        roster.remove(uid)
        if uid in ready:
            ready.remove(uid)
    elif action == "ready":
        if uid not in roster[: s["size"]]:
            raise Denied("Önce ana kadroya katıl.")
        if uid in ready:
            ready.remove(uid)
        else:
            ready.append(uid)


def card(s, closed=False):
    """Oyuncuları ve hazır durumunu kartta göster."""
    n = s["size"]
    team = s["players"][:n]
    full = len(s["ready"]) == n
    status = (
        "Kapandı"
        if closed
        else "Ekip hazır"
        if full
        else "Hazır kontrolü"
        if len(team) == n
        else "Oyuncu aranıyor"
    )
    e = discord.Embed(
        title="🎮  " + discord.utils.escape_markdown(s["game"], ignore_links=False),
        description=discord.utils.escape_markdown(s["mode"], ignore_links=False),
        color=0x737789 if closed else 0x45DBAB if full else 0x9274FF,
    )
    e.set_author(name="HASAN BASRİ    /    " + status)
    e.add_field(
        name=f"Kadro   ·   {len(team)}/{n}",
        value="\n".join(
            ("👑 " if not idx else "") + ("🟢" if uid in s["ready"] else "⚪") + f" <@{uid}>"
            for idx, uid in enumerate(team)
        ),
        inline=False,
    )
    if len(s["players"]) > n:
        e.add_field(
            name="Yedekler", value=" ".join(f"<@{uid}>" for uid in s["players"][n:]), inline=False
        )
    e.add_field(name="Hazır", value=f"{len(s['ready'])} / {n}")
    if not closed and not full:
        waiting = [f"<@{uid}>" for uid in team if uid not in s["ready"]]
        e.add_field(name="Boş yer", value=str(n - len(team)))
        if waiting:
            e.add_field(name="Hazır yanıtı beklenenler", value=" · ".join(waiting), inline=False)
    if len(s["players"]) > n:
        e.set_footer(text="Bir oyuncu ayrıldığında ilk yedek kadroya geçer.")
    e.add_field(name="Bitiş", value=f"<t:{s['end']}:R>")
    for label, team_ids in zip(("🔵 Mavi takım", "🟠 Turuncu takım"), s.get("teams", [])):
        e.add_field(name=label, value=" ".join(f"<@{uid}>" for uid in team_ids), inline=False)
    if s.get("room"):
        e.add_field(name="Ekip odası", value=f"<#{s['room']}>")
    e.set_footer(text="İlan sahibi ayrılırsa ilan kapanır.   ·   5 yedek")
    return e


async def room_for(i, s):
    """İlana bağlı takım odasını yönet."""
    store = module(i, "room")
    g = i.guild
    roles = store.roles(g.id)
    lobby = g.get_channel(int(store.get(g.id, "lobby", 0)))
    if not roles or not isinstance(lobby, discord.VoiceChannel) or store.get(g.id, "emergency"):
        raise Denied("Özel oda ayarlarını ve acil durum durumunu kontrol et.")
    if not i.user.voice or not i.user.voice.channel:
        raise Denied("Önce bir ses kanalına bağlan.")
    if owned(store, g.id, i.user.id):
        raise Denied("Zaten bir odan var. /odadavet kullan.")
    users = [g.get_member(uid) for uid in s["players"][: s["size"]]]
    if any(not u or u.bot or not u.get_role(roles[1]) for u in users):
        raise Denied("Tüm oyuncular onaylı üye olmalı.")
    perms = {
        g.default_role: discord.PermissionOverwrite(view_channel=False, connect=False),
        g.me: discord.PermissionOverwrite(
            view_channel=True, connect=True, manage_channels=True, move_members=True
        ),
    }
    perms.update({u: discord.PermissionOverwrite(view_channel=True, connect=True) for u in users})
    room = await g.create_voice_channel(
        "🎮 " + s["game"], category=lobby.category, overwrites=perms, user_limit=s["size"]
    )
    store.put(g.id, f"room:{room.id}", i.user.id)
    try:
        await i.user.move_to(room)
    except discord.HTTPException:
        await room.delete()
        forget(store, g.id, room.id)
        raise
    await send_panel(room, i.user)
    s["room"] = room.id


class LobbyView(View):
    def __init__(self, timeout=None):
        """Zaman aşımı verilmezse kalıcı ilan düğmelerini kullan."""
        super().__init__(timeout=timeout)
        for key, label, style in (
            ("join", "Katıl", 3),
            ("ready", "Hazırım", 1),
            ("leave", "Ayrıl", 2),
            ("teams", "Takımları böl", 2),
            ("room", "Ekip odası aç", 2),
        ):
            b = discord.ui.Button(
                label=label, style=discord.ButtonStyle(style), custom_id="hb:party:" + key
            )

            async def handle(i, action=key):
                """Üyenin ilan üzerindeki işlemini uygula."""
                await self.press(i, action)

            b.callback = handle
            self.add_item(b)

    async def press(self, i, action):
        """Düğme seçimini ilan işleyicisine ilet."""
        if i.guild_id not in i.client.allowed or not policy_allows(i, "oyuncuara"):
            raise Denied("Bu kanalda ekip işlemi yapamazsın.")
        await i.response.defer()
        async with i.client.get_cog("Lobbies").lock:
            db = i.client.store.db
            row = db.execute(
                "SELECT state FROM lobby WHERE guild=? AND message=? AND channel=? AND expires>unixepoch()",
                (i.guild_id, i.message.id, i.channel_id),
            ).fetchone()
            if not row:
                raise Denied("İlan kapandı. /oyuncuara ile yenisini aç.")
            s = json.loads(row[0])
            host = s["players"][0] == i.user.id
            close = host and action == "leave"
            if action == "teams":
                if not host or len(s["players"]) < s["size"]:
                    raise Denied("Kadro dolduğunda ilan sahibi takımları oluşturabilir.")
                import random

                roster = s["players"][: s["size"]]
                random.SystemRandom().shuffle(roster)
                s["teams"] = [roster[::2], roster[1::2]]
            elif action == "room":
                if not host or len(s["ready"]) != s["size"]:
                    raise Denied("Tüm kadro hazır olduğunda ilan sahibi oda açabilir.")
                async with i.client.get_cog("Guard").room_locks[i.guild_id]:
                    await room_for(i, s)
                close = True
            elif not close:
                change(s, i.user.id, action)
                if action in ("join", "leave"):
                    s.pop("teams", None)
            with db:
                if close:
                    db.execute("DELETE FROM lobby WHERE message=?", (i.message.id,))
                else:
                    db.execute(
                        "UPDATE lobby SET state=? WHERE message=?", (json.dumps(s), i.message.id)
                    )
            await i.edit_original_response(
                embed=card(s, close and not s.get("room")),
                **({"view": None} if close else {}),
                allowed_mentions=discord.AllowedMentions.none(),
            )


class Lobbies(commands.Cog):
    def __init__(self, bot):
        """Oyun ilanı yönetimini bota bağla."""
        self.bot = bot
        self.lock = asyncio.Lock()

    async def cog_load(self):
        """Kalıcı ilan kontrollerini yükle."""
        self.bot.add_view(LobbyView())

    @commands.Cog.listener()
    async def on_raw_message_delete(self, payload):
        """Mesajı silinen ilanı temizle."""
        if payload.guild_id in self.bot.allowed:
            with self.bot.store.db:
                self.bot.store.db.execute(
                    "DELETE FROM lobby WHERE guild=? AND message=?",
                    (payload.guild_id, payload.message_id),
                )

    @commands.Cog.listener()
    async def on_ready(self):
        """Bağlantı sonrası ilan takibini başlat."""
        if not self.cleanup.is_running():
            self.cleanup.start()

    def cog_unload(self):
        """Modül kaldırılırken arka plan işlerini sonlandır."""
        self.cleanup.cancel()

    @tasks.loop(seconds=60)
    @resilient
    async def cleanup(self):
        """Ömrü biten ilanları temizle."""
        db = self.bot.store.db
        async with self.lock:
            rows = db.execute(
                "SELECT message,channel,state FROM lobby WHERE expires<=unixepoch() LIMIT 30"
            ).fetchall()
            with db:
                db.executemany("DELETE FROM lobby WHERE message=?", [(m,) for m, _, _ in rows])
        for mid, cid, state in rows:
            ch = self.bot.get_channel(cid)
            if ch:
                try:
                    await ch.get_partial_message(mid).edit(
                        embed=card(json.loads(state), True), view=None
                    )
                except discord.HTTPException:
                    continue

    async def publish(self, i, game, size, mode):
        """İlanı Discord kanalında yayınla."""
        db = self.bot.store.db
        async with self.lock:
            if db.execute(
                "SELECT 1 FROM lobby WHERE guild=? AND host=?", (i.guild_id, i.user.id)
            ).fetchone():
                raise Denied(
                    "Bir açık ilanın var. Kapatmak için Ayrıl düğmesini kullan veya süre bitiminden sonra bir dakika bekle."
                )
            s = {
                "game": game,
                "mode": mode,
                "size": size,
                "players": [i.user.id],
                "ready": [],
                "end": int(time.time()) + 1800,
            }
            result = await i.response.send_message(
                embed=card(s),
                view=LobbyView(timeout=1800),
                allowed_mentions=discord.AllowedMentions.none(),
            )
            mid = result.message_id or (await i.original_response()).id
            with db:
                db.execute(
                    "INSERT INTO lobby VALUES(?,?,?,?,?,?)",
                    (
                        i.guild_id,
                        mid,
                        i.channel_id,
                        i.user.id,
                        s["end"],
                        json.dumps(s),
                    ),
                )
