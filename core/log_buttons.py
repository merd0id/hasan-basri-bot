"""Kalıcı log kartlarında her tıklamada sunucu ve komut yetkilerini yenile."""

import io
from datetime import datetime

import discord

from core.audit import destination
from core.log_cache import history
from core.permissions import access, policy_allows
from core.screens import ERROR, INFO, personal
from core.theme import ACCENT
from database.logbook import TR
from database.store import Denied


def authorize(i, name):
    access(i, name in ("yasakkaldır", "uyarısil"), admin=True)
    if not policy_allows(i, name):
        raise Denied("Bu kanalda bu işlemi yapamazsın.")


async def failure(i, exc):
    text = (
        str(exc)
        if isinstance(exc, Denied)
        else "Discord işlemi tamamlayamadı. Üyeyi ve izinleri kontrol et."
    )
    if i.response.is_done():
        return await i.followup.send(text, ephemeral=True)
    await personal(i, text, seconds=ERROR)


class Reason(discord.ui.Modal):
    def __init__(self, cmd, uid, case):
        super().__init__(title=f"/{cmd} · {uid}" if not case else f"#{case} · {cmd}")
        self.cmd, self.uid, self.case = cmd, uid, case
        self.reason = discord.ui.TextInput(
            label="İptal için uyarı numarasını yaz"
            if cmd == "uyarısil"
            else "Not veya kaldırma gerekçesi",
            min_length=1,
            max_length=180,
        )
        self.add_item(self.reason)

    async def on_submit(self, i):
        try:
            uid, cmd, case = self.uid, self.cmd, self.case
            authorize(i, cmd)
            reason = self.reason.value.strip()
            if not reason:
                raise Denied("Gerekçe boş olamaz.")
            member = i.guild.get_member(uid)
            if case:
                row = i.client.store.db.execute(
                    """SELECT action,actor,reason FROM cases WHERE guild=? AND id=? AND target=? AND status='completed'""",
                    (i.guild_id, case, uid),
                ).fetchone()
                if (
                    not row
                    or {"timeout": "susturmakaldır", "ban": "yasakkaldır", "warn": "uyarısil"}.get(
                        row[0]
                    )
                    != cmd
                ):
                    raise Denied("Bu vaka artık geçerli değil.")
                if cmd == "yasakkaldır":
                    ban = await i.guild.fetch_ban(discord.Object(id=uid))
                    if ban.reason != f"#{case} | {row[1]} | {row[2]}":
                        raise Denied("Güncel yasak bu vakayla eşleşmiyor.")
                if cmd == "susturmakaldır":
                    expiry = i.client.store.db.execute(
                        "SELECT until FROM expiry WHERE id=?", (case,)
                    ).fetchone()
                    member = await i.guild.fetch_member(uid)
                    if (
                        not expiry
                        or not member.is_timed_out()
                        or abs(member.timed_out_until.timestamp() - expiry[0]) > 5
                    ):
                        raise Denied("Güncel kısıtlama bu vakayla eşleşmiyor.")
            authorize(i, cmd)
            command = i.client.tree.get_command(cmd)
            if cmd == "uyarısil":
                if reason != str(case):
                    raise Denied("Uyarı numarası eşleşmedi.")
                await command.callback(command.binding, i, case)
            elif cmd == "yasakkaldır":
                await command.callback(command.binding, i, str(uid), reason)
            elif member:
                await command.callback(command.binding, i, member, reason)
            else:
                raise Denied("Üye sunucuda bulunamadı.")
        except (Denied, discord.HTTPException) as exc:
            await failure(i, exc)


LABELS = {
    "history": "🕓 Sürümler",
    "record": "📋 Sicil",
    "note": "📝 Not ekle",
    "undo": "🔓 Cezayı kaldır",
}


class Versions(discord.ui.View):
    def __init__(self, owner, cid, mid, page=0):
        super().__init__(timeout=180)
        self.owner, self.cid, self.mid, self.page = owner, cid, mid, page

    def read(self, i):
        authorize(i, "logara")
        channel, _ = destination(i.client, i.guild, "message")
        if (
            i.user.id != self.owner
            or not channel
            or channel.id != i.channel_id
            or not channel.permissions_for(i.user).read_message_history
        ):
            raise Denied("Güncel mesaj log kanalına erişim gerekli.")
        rows = history(i.client, i.guild, self.cid, self.mid)
        if not rows:
            raise Denied("Erişilebilir sürüm bulunamadı.")
        return rows

    def card(self, i):
        rows = self.read(i)
        self.page = max(0, min(self.page, len(rows) - 1))
        self.newer.disabled = self.page == 0
        self.older.disabled = self.page == len(rows) - 1
        uid, body, stamp, _ = rows[self.page]
        body = (body or "Metin yok").replace(chr(96), "ˋ")
        card = discord.Embed(
            title=f"🕓 Mesaj geçmişi · {len(rows) - self.page}/{len(rows)}",
            description=f"<@{uid}> · <t:{stamp}:F>\n```\n{body[:3900]}\n```",
            color=ACCENT,
        )
        card.set_footer(text="En fazla 20 sürüm • Metnin tamamı için indir")
        return card

    async def move(self, i, n):
        view = Versions(self.owner, self.cid, self.mid, self.page + n)
        await personal(i, embed=view.card(i), view=view, seconds=180, mode="edit")
        self.stop()

    async def on_error(self, i, exc, item):
        await failure(i, exc)

    @discord.ui.button(label="Daha eski", emoji="◀️")
    async def older(self, i, button):
        await self.move(i, 1)

    @discord.ui.button(label="Daha yeni", emoji="▶️")
    async def newer(self, i, button):
        await self.move(i, -1)

    @discord.ui.button(label="İndir", emoji="📥")
    async def download(self, i, button):
        data = "\n\n".join(
            f"{datetime.fromtimestamp(stamp, TR):%d.%m.%Y %H:%M:%S} · {uid}\n{body}"
            for uid, body, stamp, _ in reversed(self.read(i))
        )
        await personal(
            i, file=discord.File(io.BytesIO(data.encode()), filename="surumler.txt"), seconds=INFO
        )


class Action(
    discord.ui.DynamicItem[discord.ui.Button],
    template=r"hb:log:(history|record|note|undo):(\d+):(\d+):(\d+)",
):
    def __init__(self, kind, uid, a=0, b=0):
        self.kind, self.uid, self.a, self.b = kind, uid, a, b
        emoji, label = LABELS[kind].split(" ", 1)
        super().__init__(
            discord.ui.Button(label=label, emoji=emoji, custom_id=f"hb:log:{kind}:{uid}:{a}:{b}")
        )

    @classmethod
    async def from_custom_id(cls, interaction, item, match):
        return cls(match[1], int(match[2]), int(match[3]), int(match[4]))

    async def callback(self, i):
        try:
            access(i)
            if self.kind == "history":
                view = Versions(i.user.id, self.a, self.b)
                return await personal(i, embed=view.card(i), view=view, seconds=180)
            if self.kind == "record":
                authorize(i, "sicil")
                cmd = i.client.tree.get_command("sicil")
                return await cmd.callback(cmd.binding, i, member_id=str(self.uid))
            cmd = "notekle"
            if self.kind == "undo":
                row = i.client.store.db.execute(
                    "SELECT action FROM cases WHERE guild=? AND id=? AND target=?",
                    (i.guild_id, self.a, self.uid),
                ).fetchone()
                cmd = {"timeout": "susturmakaldır", "ban": "yasakkaldır", "warn": "uyarısil"}.get(
                    row[0] if row else None
                )
                if not cmd:
                    raise Denied("İptal edilebilir ceza bulunamadı.")
            authorize(i, cmd)
            await i.response.send_modal(Reason(cmd, self.uid, self.a))
        except (Denied, discord.HTTPException) as exc:
            await failure(i, exc)


def add_actions(
    view, uid, case=None, mid=None, cid=None, url=None, has_history=False, *, note=False
):
    """Düğmeleri kullanım sıklığına göre diz. uid yoksa üye düğmeleri eklenmez."""
    if uid and case:
        view.add_item(Action("undo", uid, case))
    if url and cid:
        view.add_item(discord.ui.Button(label="Konuma git", emoji="📍", url=url))
    if not uid:
        return
    if has_history:
        view.add_item(Action("history", uid, cid, mid))
    view.add_item(Action("record", uid))
    if case or note:
        view.add_item(Action("note", uid))
    view.add_item(
        discord.ui.Button(label="Profil", emoji="👤", url=f"https://discord.com/users/{uid}")
    )
