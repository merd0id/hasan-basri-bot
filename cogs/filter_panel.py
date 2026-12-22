"""Kurucuya etkin kuralları ve ayarlanmış fakat devre dışı eşikleri göster."""

import re

import discord

from cogs.content_guard import require_log
from cogs.hub import enabled
from core.audit import audit_event, destination
from core.errors import error
from core.permissions import access
from core.presentation import heading
from core.screens import SETTINGS, personal, screen_modal
from core.theme import GREEN, ORANGE
from database.store import Denied
from services.content_filter import LISTED

LIMITS = {
    "caps": ("Büyük harf % · 0 kapatır", 0, 100, 0),
    "emoji": ("Emoji · 0 kapatır", 0, 100, 0),
    "mentions": ("Etiket", 1, 50, 5),
    "duplicates": ("Tekrar", 2, 20, 3),
    "flood": ("8 saniyede mesaj", 2, 20, 6),
}


def domains(text):
    values = [] if text.strip() == "-" else text.lower().split()
    if any(not re.fullmatch(r"(?:[a-z0-9-]{1,63}\.)+[a-z]{2,63}", d) for d in values):
        raise Denied("Yalnız alan adı gir. Örnek • site.example")
    return " ".join(dict.fromkeys(values))


def card(i):
    g = i.guild
    s = i.client.store

    def get(k, default="0"):
        return s.get(g.id, k, default)

    intent = i.client.intents.message_content
    protect = get("protect") == "1"
    mode = get("nsfw", "kapalı")
    active = protect and intent
    extra = active and enabled(s, g.id, "guard")

    def light(on):
        return "🟢 Açık" if on else "⚪ Kapalı"

    e = discord.Embed(
        title="🛡️  Mesaj filtreleri",
        description="Mesaj içeriği erişimi  ·  " + light(intent),
        color=GREEN if intent else ORANGE,
    )
    e.set_author(name=heading("Koruma", "/filtre"))
    log = destination(i.client, g, "moderation")[0]
    adult = {
        "kapalı": "⚪ Kapalı",
        "izle": "🟡 İzle · kaydet, silme",
        "kaldır": "🔴 Kaldır · sil ve kaydet",
    }[mode]
    if not intent:
        adult += " · çalışmıyor"
    e.add_field(
        name="Yetişkin ve yasadışı siteler  ·  " + adult,
        value=f"Yaş kısıtlı kanallar hariç. GIF ve diğer bağlantılar serbest. Ekler taranmaz.\n{LISTED} hazır alan adı + kaçak bahis ve sahte Discord/Steam kalıpları · Ek liste: {get('nsfw_domains', '') or 'yok'}\nKayıt: {log.mention if log else '⚠️ Özel moderasyon kanalı ayarla'}",
        inline=False,
    )
    e.add_field(
        name="Sohbet koruması  ·  " + light(active),
        value=f"Davet engeli · {get('mentions', 5)} etiket · {get('duplicates', 3)} tekrar · {get('flood', 6)} mesaj / 8 sn",
        inline=False,
    )
    role = get("filter_exempt")

    def limit(k):
        return get(k) if int(get(k)) else "Kapalı"

    e.add_field(
        name="Ek sohbet kuralları" + ("" if extra else "  ·  Pasif"),
        value=f"Büyük harf (%): {limit('caps')} · Emoji: {limit('emoji')}\nGenel bağlantı engeli: {light(extra and get('links') == '1')} · Muaf: "
        + (f"<@&{role}>" if role != "0" else "yok"),
        inline=False,
    )
    if not enabled(s, g.id, "guard"):
        e.add_field(
            name="Koruma modülü kapalı", value="Ek kurallar için /panel üzerinden etkinleştir."
        )
    e.set_footer(text="Site filtresi sohbet korumasından bağımsızdır.")
    return e


async def update(i, changes):
    g, _, _ = access(i, True)
    if changes.get("nsfw") in ("izle", "kaldır"):
        require_log(i.client, g)
    if changes.get("protect") == 1 and not i.client.intents.message_content:
        raise Denied("Mesaj içeriği erişimi kapalı.")
    for key, value in changes.items():
        if value is not None:
            i.client.store.put(g.id, key, value)
    kwargs = {"embed": card(i), "view": Filters(i)}
    if getattr(i, "message", None):
        await personal(i, **kwargs, mode="edit", seconds=SETTINGS)
    else:
        await personal(i, **kwargs, seconds=SETTINGS)
    if any(v is not None for v in changes.values()):
        await audit_event(i.client, g, "Mesaj filtreleri güncellendi.", "bot", actor_id=i.user.id)


class Settings(discord.ui.Modal, title="Filtre ayarları"):
    def __init__(self, i, sites):
        super().__init__()
        self.sites = sites
        for key, (label, lo, hi, default) in (
            {"nsfw_domains": ("Ek siteler · boş bırakırsan temizlenir", 0, 400, "")}
            if sites
            else LIMITS
        ).items():
            self.add_item(
                discord.ui.TextInput(
                    label=label if sites else f"{label} ({lo}–{hi})",
                    custom_id=key,
                    default=str(i.client.store.get(i.guild.id, key, default)),
                    required=not sites,
                    max_length=400 if sites else 3,
                    style=discord.TextStyle.paragraph if sites else discord.TextStyle.short,
                )
            )

    async def on_submit(self, i):
        data = {}
        for field in self.children:
            k = field.custom_id
            if self.sites:
                data[k] = domains(field.value)
            else:
                _, lo, hi, _ = LIMITS[k]
                if not field.value.isdecimal() or not lo <= int(field.value) <= hi:
                    raise Denied("Sayıları belirtilen aralıkta gir.")
                data[k] = int(field.value)
        await update(i, data)

    async def on_error(self, i, exc):
        await error(i, exc)


class Filters(discord.ui.View):
    def __init__(self, i):
        super().__init__(timeout=600)
        for button, key, label in [
            (self.chat, "protect", "Sohbet"),
            (self.links, "links", "Genel link engeli"),
        ]:
            button.label = label + (
                " · Kapat" if i.client.store.get(i.guild.id, key) == "1" else " · Aç"
            )

    async def interaction_check(self, i):
        access(i, True)
        return True

    async def on_error(self, i, exc, item):
        await error(i, exc)

    @discord.ui.select(
        placeholder="Yetişkin ve yasadışı siteler · işlem seç",
        options=[
            discord.SelectOption(label=t, value=v)
            for t, v in [
                ("Kapat", "kapalı"),
                ("Yalnızca izle", "izle"),
                ("Bağlantıları kaldır", "kaldır"),
            ]
        ],
    )
    async def adult(self, i, select):
        await update(i, {"nsfw": select.values[0]})

    @discord.ui.button(emoji="💬", label="Sohbet", row=1)
    async def chat(self, i, b):
        await update(i, {"protect": int(i.client.store.get(i.guild.id, "protect") != "1")})

    @discord.ui.button(emoji="🔗", label="Linkler", row=1)
    async def links(self, i, b):
        await update(i, {"links": int(i.client.store.get(i.guild.id, "links") != "1")})

    @discord.ui.button(
        emoji="🎚️", label="Eşikleri düzenle", row=2, style=discord.ButtonStyle.primary
    )
    async def limits(self, i, b):
        await i.response.send_modal(screen_modal(self, Settings(i, False)))

    @discord.ui.button(emoji="🌐", label="Ek siteler", row=2)
    async def sites(self, i, b):
        await i.response.send_modal(screen_modal(self, Settings(i, True)))

    @discord.ui.select(
        cls=discord.ui.RoleSelect,
        placeholder="Ek kurallardan muaf rol · boş seçim kaldırır",
        min_values=0,
        max_values=1,
        row=3,
    )
    async def role(self, i, select):
        await update(i, {"filter_exempt": select.values[0].id if select.values else 0})
