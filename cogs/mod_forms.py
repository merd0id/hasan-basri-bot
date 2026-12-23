"""Sağ tık menüsü, sicil ekranı ve bildirim kartının ortak ceza formları."""

import discord

from cogs.policy import target
from core.errors import error
from core.permissions import access, policy_allows
from core.screens import MENU, screen_modal
from database.store import Denied
from services.moderation import perform


def recheck(i, *names):
    """Form ve düğmeler komut ağacından geçmez. Komut sınırını yeniden uygula."""
    if not all(policy_allows(i, name) for name in names):
        raise Denied("Bu işlem mevcut rolünle veya bu kanalda kullanılamıyor.")


class Form(discord.ui.Modal):
    async def on_error(self, i, exc):
        """Form hatasını komutlarla aynı biçimde göster."""
        await error(i, exc)


def reason_field(label="Sebep"):
    return discord.ui.TextInput(
        label=label, style=discord.TextStyle.paragraph, min_length=1, max_length=180
    )


class MemberForm(Form):
    """Komutun işini formla yapan ortak akış. report doluysa bildirim de kapanır."""

    command = verb = None
    label = "Sebep"

    def __init__(self, member, report=None):
        super().__init__(title=f"{self.verb} · {member.display_name}"[:45])
        self.member, self.report = member, report
        self.reason = reason_field(self.label)
        self.add_item(self.reason)

    async def on_submit(self, i):
        """Yetki ve hedef, form açıkken değişmiş olabilir. perform ikisini de yeniler."""
        i.extras["shortcut"] = self.command
        recheck(i, self.command)
        access(i)
        await i.response.defer(ephemeral=True, thinking=True)
        await self.run(i)


class WarnForm(MemberForm):
    command, verb = "uyar", "Uyar"

    async def run(self, i):
        from services.reports import punish

        if self.report:
            return await punish(i, self.report, "warn", self.reason.value)
        await perform(i, self.member, "warn", self.reason.value)


class TimeoutForm(MemberForm):
    command, verb = "sustur", "Sustur"

    def __init__(self, member, report=None):
        super().__init__(member, report)
        self.duration = discord.ui.TextInput(
            label="Süre · en fazla 1 gün",
            placeholder="Örneğin 30 dakika, 2 saat veya 1 gün",
            default="1 saat",
            max_length=40,
        )
        self.clear_items()
        self.add_item(self.duration)
        self.add_item(self.reason)

    async def run(self, i):
        from services.reports import punish

        if self.report:
            return await punish(i, self.report, "timeout", self.reason.value, self.duration.value)
        cog = i.client.get_cog("Moderation")
        await cog.timeout.callback(cog, i, self.member, self.duration.value, self.reason.value)


class NoteForm(MemberForm):
    command, verb, label = "notekle", "Not", "Yalnızca yetkililerin göreceği not"

    async def run(self, i):
        await perform(i, self.member, "note", self.reason.value)


async def open_form(i, form, view=None):
    """Yetkisiz kullanıcıya veya uygun olmayan hedefe form açma."""
    recheck(i, form.command)
    access(i)
    target(i, form.member)
    await i.response.send_modal(screen_modal(view, form) if view else form)


class RecordView(discord.ui.View):
    """Sicili okuyan yetkili, üyeyi yeniden seçmeden işlem yapar."""

    def __init__(self, member):
        super().__init__(timeout=MENU)
        self.member = member

    async def on_error(self, i, exc, item):
        await error(i, exc)

    @discord.ui.button(label="Uyar", emoji="⚠️")
    async def warn(self, i, button):
        await open_form(i, WarnForm(self.member), self)

    @discord.ui.button(label="Sustur", emoji="🔇")
    async def mute(self, i, button):
        await open_form(i, TimeoutForm(self.member), self)

    @discord.ui.button(label="Not ekle", emoji="📝")
    async def note(self, i, button):
        await open_form(i, NoteForm(self.member), self)
