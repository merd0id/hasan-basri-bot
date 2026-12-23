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


# "mute:<tür>:<kanal>" ayarı 1 ise True döner. audit_event ve önbellek bu kanalı böyle atlar.
# Çağıran: core.audit.audit_event, core.log_cache.permitted.
def muted(store, gid, kind, cid):
    return store.get(gid, f"mute:{kind}:{cid}") == "1"


# Kayıtlı susturma anahtarlarını (tür, kanal) çiftlerine böler. Tanınmayan veya bozuk anahtarlar
# listeye alınmaz.
# Çağıran: core.audit.dashboard, Filters.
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


# İzinli sunucuda olduğunu ve kullanıcının kurucu olduğunu doğrular. Filtre bir olayı görünmez
# kıldığı için yalnızca kurucu değiştirebilir.
# Çağıran: change, MuteButton.callback, Filters.interaction_check.
def owner(i):
    return i.guild_id in i.client.allowed and i.guild and i.user.id == i.guild.owner_id


# Kurucuyu onaydan önce ve sonra denetler, ayarı yazar ve değişikliği bot loguna bildirir.
# Metindeki gelecek zaman, işlem bitince geçmiş zamana çevrilir.
# Çağıran: MuteButton.callback, Filters.restore, Filters.toggle.
# Kullandığı: owner, core.screens.personal, core.ui.confirm, core.audit.audit_event.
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


# Log kartının altındaki "Logu sustur" düğmesi. Kanal kimliği custom_id içinde olduğu için eski
# kartlarda da çalışır.
# Kullanan: core.audit.audit_event, core.bot.Bot.setup_hook.
# Temel sınıf: discord.ui.DynamicItem[discord.ui.Button].
class MuteButton(
    discord.ui.DynamicItem[discord.ui.Button],
    template=r"hb:mute:(message|server|invite|counter):([0-9]{1,20})",
):
    """Kartın kaynak kanalını yeniden başlatmadan sonra da koru."""

    # Türü ve kaynak kanalı saklar. counter türü tek bir kanalı değil bütün sayaç loglarını
    # susturur.
    def __init__(self, kind, cid):
        self.kind, self.cid = kind, cid
        super().__init__(
            discord.ui.Button(
                label="Sayaç loglarını sustur" if kind == "counter" else "Logu sustur",
                emoji="🔕",
                custom_id=f"hb:mute:{kind}:{cid}",
            )
        )

    # Mesajdaki düğme kimliğinden nesneyi yeniden kurar.
    # Çağıran: kalıcı düğmeye basılınca discord.py.
    @classmethod
    async def from_custom_id(cls, interaction, item, match):
        return cls(match[1], int(match[2]))

    # Kurucuyu ve kanalın varlığını denetler, ardından onaylı değişikliği change ile yapar.
    # Çağıran: tıklama veya seçim gelince discord.py.
    # Kullandığı: owner, core.screens.personal, change.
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


# Susturulmuş kaynakları listeleyen ve yeniden açan ekran. /ayarlar içindeki "Log filtreleri"
# düğmesinden açılır.
# Kullanan: core.audit.SettingsView.filters, Filters.navigate, Filters.refresh.
# Temel sınıf: discord.ui.View.
class Filters(discord.ui.View):
    # Kuralları onarlı sayfalara böler, kartı ve menüyü birlikte kurar. Kart da burada hazırlanır,
    # çünkü menü seçenekleriyle aynı satırları kullanır.
    # Kullandığı: rules.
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

            # Menüde seçilen kuralı None yazarak siler ve ekranı yeniler.
            # Çağıran: Filters.
            # Kullandığı: change, Filters.refresh.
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

            # target varsayılan değerle bağlanır. Böyle yapılmazsa döngüdeki bütün düğmeler son
            # sayfayı açardı.
            # Çağıran: Filters.
            # Kullandığı: Filters, core.screens.personal.
            async def navigate(j, target=index):
                view = Filters(j, target)
                await personal(j, embed=view.card, view=view, mode="edit", seconds=SETTINGS)
                self.stop()

            button.callback = navigate
            self.add_item(button)
        counter = discord.ui.Button(label="Sayaç logunu " + ("sustur" if visible else "aç"), row=2)

        # Otomatik sayaç loglarını açar veya kapatır. Sayaç kanalları sık güncellendiği için
        # varsayılan durum sessizdir.
        # Çağıran: Filters.
        # Kullandığı: change, Filters.refresh.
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

    # Kurucu olmayanların tıklamalarını durdurur.
    # Çağıran: her tıklamadan önce discord.py.
    # Kullandığı: owner.
    async def interaction_check(self, i):
        return bool(owner(i))

    # Değişiklikten sonra ilk mesajı güncel listeyle düzenler ve eski görünümü kapatır.
    # Çağıran: Filters.restore, Filters.toggle.
    # Kullandığı: core.screens.personal.
    async def refresh(self, i, page):
        view = Filters(i, page)
        await personal(i, embed=view.card, view=view, mode="original", seconds=SETTINGS)
        self.stop()
