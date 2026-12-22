"""Yalnızca log gönderimini süzer. Koruma ve istatistikler çalışmaya devam eder."""

import discord

from core.screens import ERROR, SETTINGS, SUCCESS, personal
from core.theme import ACCENT
from core.ui import confirm

LABELS = {
    "message": "Mesaj hareketleri",
    "server": "Kanal adı değişiklikleri",
    "invite": "Davet oluşturma ve silme",
}
COUNTER = "counter_log_visible"


def muted(store, gid, kind, cid):
    return store.get(gid, f"mute:{kind}:{cid}") == "1"


def rules(store, gid):
    return [
        (kind, int(cid))
        for (key,) in store.db.execute(
            "SELECT key FROM preferences WHERE guild=? AND key GLOB 'mute:*:*' AND value='1' ORDER BY key",
            (gid,),
        )
        for _, kind, cid in [key.split(":", 2)]
        if kind in LABELS and cid.isdecimal()
    ]


def owner(i):
    return i.guild_id in i.client.allowed and i.guild and i.user.id == i.guild.owner_id


async def change(i, key, value, detail):
    from core.audit import audit_event

    if not owner(i):
        return await personal(i, "Yalnızca sunucu sahibi yönetebilir.", seconds=ERROR)
    if not await confirm(i, detail) or not owner(i):
        return
    i.client.store.put(i.guild_id, key, value)
    detail = (
        detail.replace("kapatılacak", "kapatıldı")
        .replace("kaldırılacak", "kaldırıldı")
        .replace("susturulacak", "susturuldu")
        .replace("gösterilecek", "açıldı")
    )
    await personal(
        i,
        content=f"✅ {detail}\nTüm kurallar için /ayarlar → Log filtreleri.",
        view=None,
        mode="original",
        seconds=SUCCESS,
    )
    await audit_event(
        i.client, i.guild, detail, "bot", title="Log filtresi değişti", actor_id=i.user.id
    )


class MuteButton(
    discord.ui.DynamicItem[discord.ui.Button],
    template=r"hb:mute:(message|server|invite|counter):([0-9]{1,20})",
):
    """Kartın kaynak kanalını yeniden başlatmadan sonra da koru."""

    def __init__(self, kind, cid):
        self.kind, self.cid = kind, cid
        super().__init__(
            discord.ui.Button(
                label="Sayaç loglarını sustur"
                if kind == "counter"
                else "Bu kanaldan bu logu kapat",
                emoji="🔕",
                custom_id=f"hb:mute:{kind}:{cid}",
            )
        )

    @classmethod
    async def from_custom_id(cls, interaction, item, match):
        return cls(match[1], int(match[2]))

    async def callback(self, i):
        if not owner(i) or not i.guild.get_channel_or_thread(self.cid):
            return await personal(
                i, "Sunucu sahibi olmalısın ve kaynak kanal mevcut olmalı.", seconds=ERROR
            )
        if self.kind == "counter":
            return await change(i, COUNTER, None, "Sunucudaki otomatik sayaç logları susturulacak.")
        await change(
            i,
            f"mute:{self.kind}:{self.cid}",
            1,
            f"<#{self.cid}> · {LABELS[self.kind]} kayıtları kapatılacak. Diğer loglar etkilenmez.",
        )


class Filters(discord.ui.View):
    def __init__(self, i, page=0):
        super().__init__(timeout=300)
        store = i.client.store
        gid = i.guild_id
        rows = rules(store, gid)
        pages = max(1, (len(rows) + 9) // 10)
        page = min(max(page, 0), pages - 1)
        visible = store.get(gid, COUNTER) == "1"
        self.card = discord.Embed(
            title="🔎 Log filtreleri",
            description="Otomatik aktif üye güncellemeleri · **"
            + ("Gösteriliyor" if visible else "Sessiz")
            + "**\nSayaç ölçümleri devam eder. Kanal silme ve izin kayıtları bu filtrelerden etkilenmez.",
            color=ACCENT,
        )
        self.card.set_footer(
            text=f"{len(rows)} kanal filtresi · Sayfa {page + 1}/{pages} · Genel log hedefleri /ayarlar içinde"
        )
        options = []
        lines = []
        for n, (kind, cid) in enumerate(rows[page * 10 : page * 10 + 10], 1):
            ch = i.guild.get_channel_or_thread(cid)
            lines.append(f"{n}. <#{cid}> · {LABELS[kind]} · `{cid}`")
            options.append(
                discord.SelectOption(
                    label=f"{n}. {getattr(ch, 'name', 'Silinmiş kanal')}"[:100],
                    description=LABELS[kind],
                    value=f"{kind}:{cid}",
                )
            )
        self.card.add_field(
            name="Susturulan kaynaklar",
            value="\n".join(lines) or "Elle eklenmiş filtre yok.",
            inline=False,
        )
        if options:
            menu = discord.ui.Select(
                placeholder="Yeniden açılacak kaydı seç", options=options, row=0
            )

            async def restore(j):
                kind, cid = menu.values[0].split(":")
                await change(
                    j,
                    "mute:" + menu.values[0],
                    None,
                    f"<#{cid}> · {LABELS[kind]} filtresi kaldırılacak.",
                )
                await self.refresh(i, page)

            menu.callback = restore
            self.add_item(menu)
        for label, index, disabled in [
            ("Önceki", page - 1, page == 0),
            ("Yenile", page, False),
            ("Sonraki", page + 1, page >= pages - 1),
        ]:
            button = discord.ui.Button(label=label, disabled=disabled, row=1)

            async def navigate(j, target=index):
                view = Filters(j, target)
                await personal(j, embed=view.card, view=view, mode="edit", seconds=SETTINGS)
                self.stop()

            button.callback = navigate
            self.add_item(button)
        counter = discord.ui.Button(label="Sayaç logunu " + ("sustur" if visible else "aç"), row=2)

        async def toggle(j):
            await change(
                j,
                COUNTER,
                None if visible else 1,
                "Otomatik sayaç logları " + ("susturulacak." if visible else "gösterilecek."),
            )
            await self.refresh(i, page)

        counter.callback = toggle
        self.add_item(counter)

    async def interaction_check(self, i):
        return bool(owner(i))

    async def refresh(self, i, page):
        view = Filters(i, page)
        await personal(i, embed=view.card, view=view, mode="original", seconds=SETTINGS)
        self.stop()
