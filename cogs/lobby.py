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
from core.theme import ACCENT, GRAY, GREEN
from database.store import Denied
from services import quests


# Oyuncunun katılma, ayrılma veya hazır durumunu kadroya işler. Dolu yedek listesi ve kadro
# dışından hazır verme gibi durumları reddeder.
# Çağıran: LobbyView.press.
# Kullandığı: database.store.Denied.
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


# Kadroyu, yedekleri, hazır sayısını ve takımları karta dizer. Açık, kapanmış ve yenilenen ilan
# aynı çizimi kullanır.
# Çağıran: LobbyView.press, Lobbies.cleanup, Lobbies.publish.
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
        color=GRAY if closed else GREEN if full else ACCENT,
    )
    e.set_author(name=status)
    e.add_field(
        name=f"Kadro   ·   {len(team)}/{n}",
        value="\n".join(
            ("👑 " if not idx else "") + ("🟢" if uid in s["ready"] else "⚪") + f" <@{uid}>"
            for idx, uid in enumerate(team)
        )
        # Son oyuncu ayrılınca kadro boş kalır, Discord boş alanı reddeder.
        or "—",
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
    if s.get("start"):
        e.add_field(name="Başlangıç", value=f"<t:{s['start']}:f>\n<t:{s['start']}:R>")
    e.add_field(name="Bitiş", value=f"<t:{s['end']}:R>")
    for label, team_ids in zip(("🔵 Mavi takım", "🟠 Turuncu takım"), s.get("teams", [])):
        e.add_field(name=label, value=" ".join(f"<@{uid}>" for uid in team_ids), inline=False)
    if s.get("room"):
        e.add_field(name="Ekip odası", value=f"<#{s['room']}>")
    if not closed:
        e.set_footer(
            text="Bir oyuncu ayrıldığında ilk yedek kadroya geçer."
            if len(s["players"]) > n
            else "İlan sahibi ayrılırsa liderlik sıradaki oyuncuya geçer.   ·   5 yedek"
        )
    return e


# Ayrılan liderin yerine başka ilanı olmayan ilk oyuncuyu geçirir. Uygun kimse yoksa ilan kapanır.
# Çağıran: LobbyView.press.
def succeed(db, gid, s):
    """Ayrılan liderin yerine, başka açık ilanı olmayan ilk oyuncuyu geçir."""
    s["players"].pop(0)
    for uid in s["players"][: s["size"]]:
        if not db.execute("SELECT 1 FROM lobby WHERE guild=? AND host=?", (gid, uid)).fetchone():
            s["players"].remove(uid)
            s["players"].insert(0, uid)
            return True
    return False


# Açık ilan kaydını siler, ekibi bir gün saklar ve yeniden çağırma düğmesini verir. Tek kişilik
# ilan için düğme üretmez.
# Çağıran: LobbyView.press, Lobbies.cleanup.
# Kullandığı: Again.
def close_row(db, gid, mid, s):
    """İlanı kapat. Ekip tekrar kurulabilsin diye kadroyu bir gün sakla."""
    db.execute("DELETE FROM lobby WHERE message=?", (mid,))
    if len(s["players"]) > 1:
        db.execute(
            "INSERT OR REPLACE INTO lobby_past(guild,message,state) VALUES(?,?,?)",
            (gid, mid, json.dumps(s)),
        )
        return Again()
    return None


# Hazır ekip için yalnızca kadronun girebildiği ses odası açar. Lider taşınamazsa odayı silerek boş
# kanal bırakmaz.
# Çağıran: LobbyView.press.
# Kullandığı: cogs.hub.module, database.store.Denied, cogs.rooms.owned, cogs.rooms.forget,
# cogs.rooms.send_panel.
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
        raise Denied("Zaten bir odan var. /odapaneli ile davet et.")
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


# Ekip ilanının katılma, hazır olma ve lider düğmelerini taşır.
# Kullanan: Lobbies.cog_load, Lobbies.publish.
# Temel sınıf: View.
class LobbyView(View):
    # Bütün ilan düğmelerini sabit kimliklerle kurar. Süre verilmediğinde yeniden başlatmadan sonra
    # da çalışırlar.
    def __init__(self, timeout=None):
        """Zaman aşımı verilmezse kalıcı ilan düğmelerini kullan."""
        super().__init__(timeout=timeout)
        for key, label, style in (
            ("join", "Katıl", 3),
            ("ready", "Hazırım", 1),
            ("leave", "Ayrıl", 2),
            ("teams", "Takımları böl", 2),
            ("room", "Ekip odası aç", 2),
            ("extend", "30 dk uzat", 2),
            ("close", "İlanı kapat", 4),
        ):
            b = discord.ui.Button(
                label=label, style=discord.ButtonStyle(style), custom_id="hb:party:" + key
            )

            # Basılan düğmenin işlem adını press işlevine iletir. Adı parametrede sakladığı için
            # düğmeler birbirine karışmaz.
            # Çağıran: LobbyView.
            # Kullandığı: LobbyView.press.
            async def handle(i, action=key):
                """Üyenin ilan üzerindeki işlemini uygula."""
                await self.press(i, action)

            b.callback = handle
            self.add_item(b)

    # İlanın son durumunu kilit içinde okuyup işlemi uygular ve kartı yeniler. Aynı anda gelen iki
    # katılım kadroyu taşıramaz.
    # Çağıran: LobbyView.handle.
    # Kullandığı: core.permissions.policy_allows, database.store.Denied, room_for, succeed, change
    # ve 3 yer daha.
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
            close = False
            if action in ("teams", "room", "extend", "close") and not host:
                raise Denied("Bu işlemi yalnızca ekip lideri yapabilir.")
            if action == "teams":
                if len(s["players"]) < s["size"]:
                    raise Denied("Kadro dolduğunda takımlar oluşturulabilir.")
                import random

                roster = s["players"][: s["size"]]
                random.SystemRandom().shuffle(roster)
                s["teams"] = [roster[::2], roster[1::2]]
            elif action == "room":
                if len(s["ready"]) != s["size"]:
                    raise Denied("Tüm kadro hazır olduğunda ekip odası açılabilir.")
                async with i.client.get_cog("Guard").room_locks[i.guild_id]:
                    await room_for(i, s)
                close = True
            elif action == "extend":
                if s["end"] + 1800 > max(time.time(), s.get("start", 0)) + 7200:
                    raise Denied("İlan en fazla iki saat sonrasına uzatılabilir.")
                s["end"] += 1800
            elif action == "close":
                close = True
            elif action == "leave" and host:
                if i.user.id in s["ready"]:
                    s["ready"].remove(i.user.id)
                s.pop("teams", None)
                close = not succeed(db, i.guild_id, s)
            else:
                change(s, i.user.id, action)
                if action in ("join", "leave"):
                    s.pop("teams", None)
            full = (
                not close
                and action == "join"
                and not s.get("called")
                and len(s["players"]) == s["size"]
            )
            if full:
                s["called"] = True
            view = None
            with db:
                if close:
                    view = close_row(db, i.guild_id, i.message.id, s)
                else:
                    db.execute(
                        "UPDATE lobby SET state=?,host=?,expires=? WHERE message=?",
                        (json.dumps(s), s["players"][0], s["end"], i.message.id),
                    )
            if action == "join":
                for uid in (i.user.id, s["players"][0]):
                    quests.mark(db, i.guild_id, uid, i.message.id)
            await i.edit_original_response(
                embed=card(s, close and not s.get("room")),
                **({"view": view} if close else {}),
                allowed_mentions=discord.AllowedMentions.none(),
            )
            if full:
                team = s["players"]
                await i.followup.send(
                    "🎮 Kadro doldu. Hazır olanlar **Hazırım** düğmesine bassın.\n"
                    + " ".join(f"<@{uid}>" for uid in team),
                    allowed_mentions=discord.AllowedMentions(
                        users=[discord.Object(id=uid) for uid in team]
                    ),
                )


# Kapanan ilandaki ekibi yeniden çağıran kalıcı düğmedir.
# Kullanan: close_row, Lobbies.cog_load.
# Temel sınıf: View.
class Again(View):
    # Düğmeyi süresiz kurar, geçerliliğini kayıt zamanı belirler.
    def __init__(self):
        """Kapanan ilanda aynı ekibi yeniden çağıran kalıcı düğme."""
        super().__init__(timeout=None)

    # Eski kadrodaki bir oyuncunun aynı ayarlarla yeni ilan açmasını sağlar. Diğer oyuncuları bir
    # kez etiketler.
    # Çağıran: düğmeye basılması.
    # Kullandığı: core.permissions.policy_allows, database.store.Denied.
    @discord.ui.button(
        label="Aynı ekiple tekrar",
        emoji="🔁",
        style=discord.ButtonStyle.success,
        custom_id="hb:party:again",
    )
    async def again(self, i, button):
        """Yeni ilan aç ve önceki kadroyu etiketle."""
        if i.guild_id not in i.client.allowed or not policy_allows(i, "oyuncuara"):
            raise Denied("Bu kanalda ekip işlemi yapamazsın.")
        db = i.client.store.db
        row = db.execute(
            "SELECT state FROM lobby_past WHERE guild=? AND message=? AND created>unixepoch()-86400",
            (i.guild_id, i.message.id),
        ).fetchone()
        s = row and json.loads(row[0])
        if not s:
            raise Denied("Bu ekibin süresi doldu. /oyuncuara ile yeni ilan aç.")
        if i.user.id not in s["players"]:
            raise Denied("Yalnızca önceki ekipteki oyuncular tekrar çağırabilir.")
        await i.client.get_cog("Lobbies").publish(
            i,
            s["game"],
            s["size"],
            s["mode"],
            team=[uid for uid in s["players"] if uid != i.user.id],
            past=i.message.id,
        )
        await i.message.edit(view=None)


# Ekip ilanlarının yayımını, kapanışını ve kilidini yönetir. Community komutu ile ilan düğmeleri
# burada buluşur.
# Kullanan: core.bot.Bot.load_modules.
# Temel sınıf: commands.Cog.
class Lobbies(commands.Cog):
    # İlan kilidini ve rol etiketleme zamanlarını hazırlar.
    def __init__(self, bot):
        """Oyun ilanı yönetimini bota bağla."""
        self.bot = bot
        self.lock = asyncio.Lock()
        self.called = {}

    # Açık ve kapanmış ilan düğmelerini kaydeder.
    # Çağıran: modül yüklenince discord.py.
    # Kullandığı: LobbyView, Again.
    async def cog_load(self):
        """Kalıcı ilan kontrollerini yükle."""
        self.bot.add_view(LobbyView())
        self.bot.add_view(Again())

    # Silinen ilan mesajının kayıtlarını temizler. Sahibi yeni ilan açarken eski kayda takılmaz.
    # Çağıran: Discord olayı on_raw_message_delete.
    @commands.Cog.listener()
    async def on_raw_message_delete(self, payload):
        """Mesajı silinen ilanı temizle."""
        if payload.guild_id in self.bot.allowed:
            with self.bot.store.db:
                for table in ("lobby", "lobby_past"):
                    self.bot.store.db.execute(
                        f"DELETE FROM {table} WHERE guild=? AND message=?",
                        (payload.guild_id, payload.message_id),
                    )

    # Süresi dolan ilanları kapatan döngüyü bir kez başlatır.
    # Çağıran: Discord olayı on_ready.
    # Kullandığı: Lobbies.cleanup.
    @commands.Cog.listener()
    async def on_ready(self):
        """Bağlantı sonrası ilan takibini başlat."""
        if not self.cleanup.is_running():
            self.cleanup.start()

    # Bileşen kaldırılırken kapanış döngüsünü durdurur.
    # Çağıran: modül kaldırılınca discord.py.
    # Kullandığı: Lobbies.cleanup.
    def cog_unload(self):
        """Modül kaldırılırken arka plan işlerini sonlandır."""
        self.cleanup.cancel()

    # Dakikada bir süresi dolan ilanları kapatıp kartlarını günceller. Silinmiş mesaj diğer
    # ilanların kapanmasını engellemez.
    # Çağıran: zamanlayıcı (seconds=60), Lobbies.on_ready, Lobbies.cog_unload.
    # Kullandığı: close_row, card.
    @tasks.loop(seconds=60)
    @resilient
    async def cleanup(self):
        """Ömrü biten ilanları temizle."""
        db = self.bot.store.db
        await self.summon()
        async with self.lock:
            rows = db.execute(
                "SELECT guild,message,channel,state FROM lobby WHERE expires<=unixepoch() LIMIT 30"
            ).fetchall()
            with db:
                views = [close_row(db, gid, mid, json.loads(state)) for gid, mid, _, state in rows]
        for (_, mid, cid, state), view in zip(rows, views, strict=True):
            ch = self.bot.get_channel(cid)
            if ch:
                try:
                    await ch.get_partial_message(mid).edit(
                        embed=card(json.loads(state), True), view=view
                    )
                except discord.HTTPException:
                    continue

    # Başlangıç saati gelen ilanlarda kadroyu bir kez etiketler. İşaret gönderimden önce yazılır,
    # kesintide ikinci etiket gitmez.
    # Çağıran: Lobbies.cleanup.
    async def summon(self):
        """Saati gelen ekipleri oyuna çağır."""
        db, due = self.bot.store.db, []
        async with self.lock:
            for mid, cid, raw in db.execute(
                "SELECT message,channel,state FROM lobby WHERE expires>unixepoch()"
            ).fetchall():
                s = json.loads(raw)
                if s.get("start") and not s.get("summoned") and s["start"] <= time.time():
                    s["summoned"] = True
                    with db:
                        db.execute("UPDATE lobby SET state=? WHERE message=?", (json.dumps(s), mid))
                    due.append((mid, cid, s))
        for mid, cid, s in due:
            channel = self.bot.get_channel(cid)
            team = s["players"][: s["size"]]
            if not channel:
                continue
            game = discord.utils.escape_markdown(s["game"], ignore_links=False)
            try:
                await channel.send(
                    f"🎮 **{game}** zamanı geldi!\n" + " ".join(f"<@{uid}>" for uid in team),
                    reference=discord.MessageReference(
                        message_id=mid, channel_id=cid, fail_if_not_exists=False
                    ),
                    allowed_mentions=discord.AllowedMentions(
                        users=[discord.Object(id=uid) for uid in team], replied_user=False
                    ),
                )
            except discord.HTTPException:
                continue

    # Yeni ekip ilanını yayımlar ve kaydeder. Kişi başına tek ilan, rol başına on dakikada tek
    # etiket sınırını uygular.
    # Kullandığı: database.store.Denied, card, LobbyView.
    async def publish(self, i, game, size, mode, role=None, team=(), past=None, start=None):
        """İlanı yayınla. Oyun rolünü veya önceki ekibi bir kez etiketle."""
        store = self.bot.store
        db = store.db
        async with self.lock:
            if db.execute(
                "SELECT 1 FROM lobby WHERE guild=? AND host=?", (i.guild_id, i.user.id)
            ).fetchone():
                raise Denied("Bir açık ilanın var. Önce İlanı kapat düğmesini kullan.")
            if role:
                from services import club

                code = "game_" + game.strip()
                selected = code in club.SELF and store.get(i.guild_id, "club_role:" + code) == str(
                    role.id
                )
                if selected:
                    club.check(store, i.guild, role, code)
                    if not i.user.get_role(role.id):
                        raise Denied("Önce /profil üzerinden bu oyunu seç.")
                elif store.get(i.guild_id, f"role:{role.id}") != "1":
                    raise Denied("Yalnızca rol panelindeki oyun rolleri etiketlenebilir.")
                if self.called.get(role.id, 0) > time.time() - 600:
                    raise Denied("Bu rol son 10 dakikada etiketlendi. İlanı rol seçmeden aç.")
            with db:
                # Aynı düğmeye birlikte basan iki kişi iki ilan açamasın.
                if (
                    past
                    and not db.execute("DELETE FROM lobby_past WHERE message=?", (past,)).rowcount
                ):
                    raise Denied("Bu ekip zaten yeniden çağrıldı.")
            s = {
                "game": game,
                "mode": mode,
                "size": size,
                "players": [i.user.id],
                "ready": [],
                "end": (start or int(time.time())) + 1800,
            }
            if start:
                s["start"] = start
            calls = [role.mention] if role else [f"<@{uid}>" for uid in team]
            result = await i.response.send_message(
                " ".join(calls) or None,
                embed=card(s),
                view=LobbyView(),
                allowed_mentions=discord.AllowedMentions(
                    roles=[role] if role else False,
                    users=[discord.Object(id=uid) for uid in team] or False,
                    everyone=False,
                ),
            )
            if role:
                self.called[role.id] = time.time()
            mid = result.message_id or (await i.original_response()).id
            with db:
                db.execute(
                    "INSERT INTO lobby VALUES(?,?,?,?,?,?)",
                    (i.guild_id, mid, i.channel_id, i.user.id, s["end"], json.dumps(s)),
                )
                # Komut önerileri en çok açılan oyunları ve kişi sayılarını buradan okur.
                db.execute(
                    """INSERT INTO lobby_games VALUES(?,?,?,1,unixepoch())
                    ON CONFLICT(guild,game,size) DO UPDATE SET n=n+1,last=unixepoch()""",
                    (i.guild_id, game.strip(), size),
                )
