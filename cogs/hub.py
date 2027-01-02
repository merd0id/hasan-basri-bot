"""Modül paneli ve hızlı kurulum formları."""

from collections import Counter
from typing import Literal

import discord
from discord import app_commands as ac
from discord.ext import commands

from cogs.community import public
from core.audit import SettingsView, audit_event, dashboard
from core.errors import error
from core.permissions import access
from core.presentation import CATEGORY
from core.screens import SETTINGS, SUCCESS, personal
from core.theme import ACCENT, GREEN
from core.ui import confirm, reply, whole
from database.store import Denied

MODULES = {
    "rank": (
        "🏆",
        "Seviye",
        "/grafik /xpayar /seviyeödül /kart /seviye /sıralama /vakit",
    ),
    "draw": ("🎉", "Çekiliş", "/çekiliş /çekilişyönet"),
    "registration": (
        "📝",
        "Kayıt",
        "/karşılama /kayıtkur /kayıtpaneli /kayıtlar /kayıtraporu /onayla /üyekartı",
    ),
    "room": ("🎧", "Özel oda", "/ayarlar /odakur /odapaneli"),
    "invites": ("🔗", "Davet", "/davetler /davetayar"),
    "log": ("📜", "Günlükler", "/ayarlar • Tür seçerek hedef kanalı ve test mesajını ayarla."),
    "ticket": (
        "🎫",
        "Destek",
        "/destekkur /destekayar /destekraporu /destek /talep",
    ),
    "counter": ("📊", "Sayaçlar", "/sayaç /istatistik"),
    "roles": ("🎭", "Roller", "/otorol /roltanımla /rol /renk /rolyönet /rolbilgi"),
    "birthday": ("🎂", "Doğum günü", "/kutlama /doğumgünü /takvim"),
    "guard": (
        "🛡️",
        "Koruma",
        "/baskın /komutayar /ayarlar /filtre /korumaayar /güvenlik /acildurum",
    ),
    "tag": ("🏷️", "Tag", "/tag /taglılar"),
    "games": (
        "🎮",
        "Ekonomi ve Casino",
        "/görev /bakiye /günlük /çalış /market /satınal /envanter /transfer /casino /zenginler",
    ),
}
# Anahtarlar ek özellikleri yönetir. Önceki modüller kendi ayarlarını korur.
SWITCHES = {
    "draw",
    "ticket",
    "invites",
    "counter",
    "birthday",
    "tag",
    "games",
    "roles",
    "rank",
    "guard",
    "room",
    "registration",
}


# Başvuru durumlarının raporda görünen adları.
STATES = {
    "pending": "🕓 İncelemede",
    "approved": "🟢 Onaylandı",
    "rejected": "🔴 Reddedildi",
    "cancelled": "⚪ Geri çekildi",
    "left": "⚫ Üye sunucudan ayrıldı",
}


# Modülün bu sunucuda açık olup olmadığını okur. Kayıt yoksa açık sayar, bu yüzden yeni kurulum ek
# ayar istemez.
# Çağıran: cogs.arcade.Arcade.quest, cogs.automation.Automation.bonuses_enabled,
# cogs.automation.Automation.active_counter, cogs.automation.Automation.counters ve 23 yer daha.
def enabled(store, gid, key):
    """Modülün sunucuda etkin olup olmadığını döndür."""
    return store.get(gid, "module:" + key, "1") == "1"


# Modül kapalıysa anlaşılır ret verir, açıksa veri deposunu döndürür. Üye komutlarının ortak
# girişidir.
# Çağıran: cogs.arcade.Wardrobe.apply, cogs.arcade.checkout, cogs.arcade.Arcade.wallet,
# cogs.arcade.Arcade.daily ve 51 yer daha.
# Kullandığı: cogs.community.public, enabled, database.store.Denied.
def module(i, key):
    """Modül erişimini doğrulayıp depoyu döndür."""
    store = public(i)
    if not enabled(store, i.guild_id, key):
        raise Denied("Bu ek özellik sunucu sahibi tarafından kapatıldı.")
    return store


# Botun birçok ekranının temelidir. Hatalar burada yakalandığı için her ekran kendi hata yanıtını
# yazmaz.
# Kullanan: cogs.arcade (modül düzeyi), cogs.automation (modül düzeyi), cogs.bank (modül düzeyi),
# cogs.board (modül düzeyi) ve 8 yer daha.
# Temel sınıf: discord.ui.View.
class View(discord.ui.View):
    # Düğme veya menü hatasını error işleviyle kullanıcıya açıklar.
    # Çağıran: hata oluşunca discord.py.
    # Kullandığı: core.errors.error.
    async def on_error(self, i, exc, item):
        """Etkileşim hatasını kullanıcıya bildir."""
        await error(i, exc)


# Yönetim panelinden çekiliş açarken kullanılan formdur.
# Kullanan: Panel.quick.
# Temel sınıf: discord.ui.Modal.
class DrawForm(discord.ui.Modal, title="Çekiliş oluştur"):
    prize = discord.ui.TextInput(label="Ödül", max_length=120)
    minutes = discord.ui.TextInput(label="Dakika • 1–43200", default="60")
    winners = discord.ui.TextInput(label="Kazanan sayısı • 1–20", default="1")
    capacity = discord.ui.TextInput(label="Katılım sınırı • 0 sınırsız", default="0")
    minimum = discord.ui.TextInput(label="Gerekli XP", default="0")

    # Formdaki hatayı kullanıcıya kişisel yanıt olarak gösterir.
    # Çağıran: hata oluşunca discord.py.
    # Kullandığı: core.errors.error.
    async def on_error(self, i, exc):
        """Etkileşim hatasını kullanıcıya bildir."""
        await error(i, exc)

    # Sayı alanlarını sınırlarla denetler ve çekiliş komutunun aynı işlevini çağırır. İki yolun
    # kuralları ayrışmaz.
    # Çağıran: form gönderilince discord.py.
    # Kullandığı: core.permissions.access, database.store.Denied, cogs.events.Events.start_draw.
    async def on_submit(self, i):
        """Çekiliş formundaki sayı sınırlarını doğrula."""
        access(i)
        args = []
        for field, low, high in [
            (self.minutes, 1, 43200),
            (self.winners, 1, 20),
            (self.capacity, 0, 10000),
            (self.minimum, 0, 10000000),
        ]:
            v = whole(field.value)
            if v is None or not low <= v <= high:
                raise Denied(f"{field.label} için {low}–{high} arasında sayı gir.")
            args.append(v)
        minutes, winners, cap, xp = args
        await i.client.get_cog("Events").start_draw.callback(
            i.client.get_cog("Events"), i, self.prize.value, minutes, winners, cap, None, xp
        )


# Seçilen modülün tek kanal veya rolünü bağlayan küçük menüdür.
# Kullanan: Panel.quick.
# Temel sınıf: View.
class QuickSetup(View):
    # Modüle göre rol, ses kanalı veya metin kanalı seçicisini kurar.
    # Kullandığı: QuickSetup.apply.
    def __init__(self, key):
        """Hızlı ayar menüsünü seçili modül anahtarına bağla."""
        super().__init__(timeout=120)
        self.key = key
        if key == "roles":
            select = discord.ui.RoleSelect(placeholder="Üyelerin alabileceği kozmetik rol")
        else:
            kind = discord.ChannelType.voice if key == "room" else discord.ChannelType.text
            select = discord.ui.ChannelSelect(channel_types=[kind], placeholder="Hedef kanal seç")
        self.select = select
        select.callback = self.apply
        self.add_item(select)

    # Seçimi ilgili ayara kaydeder ve loglar. Rol seçiminde Community.validate ile ek yetki
    # denetimi yapar.
    # Çağıran: QuickSetup.
    # Kullandığı: core.permissions.access, module, cogs.community.Community.validate,
    # cogs.community.Community, core.screens.personal ve 1 yer daha.
    async def apply(self, i):
        """Seçilen hızlı ayarı uygula."""
        access(i, True)
        store = module(i, self.key)
        picked = self.select.values[0]
        if self.key == "roles":
            from cogs.community import Community

            Community.validate(i.guild, picked, store.roles(i.guild_id))
            store.put(i.guild_id, f"role:{picked.id}", 1)
        elif self.key == "room":
            store.put(i.guild_id, "lobby", picked.id)
        elif self.key == "birthday":
            import json

            _, role, text = json.loads(
                store.get(i.guild_id, "celebrate", '[0,0,"İyi ki doğdun {üye}! 🎂"]')
            )
            store.put(i.guild_id, "celebrate", json.dumps([picked.id, role, text]))
        else:
            store.put(i.guild_id, "level_channel", picked.id)
        await personal(i, content=f"Kaydedildi • {picked.mention}", mode="edit", seconds=SUCCESS)
        await audit_event(
            i.client, i.guild, f"Panel • {self.key} • {picked.id}", "bot", actor_id=i.user.id
        )


ACTIONS = {
    "room": "Giriş kanalı",
    "roles": "Rol ekle",
    "birthday": "Kutlama kanalı",
    "rank": "Duyuru kanalı",
    "draw": "Çekiliş oluştur",
    "ticket": "Buraya destek paneli kur",
}


# Kurucunun modülleri açtığı, kapattığı ve incelediği Discord ekranıdır. Web paneliyle aynı
# ayarları değiştirir.
# Kullanan: Hub.panel.
# Temel sınıf: View.
class Panel(View):
    # Modül menüsünü kurar ve genel bakışla başlar.
    # Kullandığı: Panel.select.
    def __init__(self):
        """Modül seçilmeden açılan yönetim menüsünü hazırla."""
        super().__init__(timeout=300)
        self.key = None
        self.menu = discord.ui.Select(
            placeholder="Yönetmek istediğin sistemi seç",
            options=[
                discord.SelectOption(label=label, value=key, emoji=icon)
                for key, (icon, label, _) in MODULES.items()
            ],
        )
        self.menu.callback = self.select
        self.add_item(self.menu)

    # Her etkileşimde kurucu yetkisini yeniden denetler.
    # Çağıran: her tıklamadan önce discord.py.
    # Kullandığı: core.permissions.access.
    async def interaction_check(self, i):
        """Panel düğmelerini yalnızca sunucu sahibine aç."""
        access(i, True)
        return True

    # Genel bakışı veya seçilen modülün durumunu ve komutlarını çizer. Uygun olmayan düğmeleri
    # kapatır.
    # Çağıran: Panel.select, Panel.switch, Panel.refresh, Panel.previous ve 2 yer daha.
    # Kullandığı: Panel.previous, Panel.home, Panel.forward, Panel.quick, Panel.switch ve 4 yer
    # daha.
    def card(self, i):
        """Seçili modülün yönetim kartını oluştur."""
        store = i.client.store
        from core.presentation import GROUPS, ICONS, heading, progress

        keys = list(MODULES)
        position = keys.index(self.key) + 1 if self.key else 0
        self.previous.disabled = self.home.disabled = not self.key
        self.forward.disabled = position == len(keys)
        for option in self.menu.options:
            option.default = option.value == self.key
            option.description = MODULES[option.value][2][:100]
        self.quick.disabled = self.key not in ACTIONS
        self.quick.label = ACTIONS.get(self.key, "Hızlı ayar")
        self.preview.disabled = not self.key
        # Açık sistem zaten varsayılan durumdadır.
        self.reset.disabled = self.key not in SWITCHES or enabled(store, i.guild_id, self.key)
        if not self.key:
            self.switch.disabled = True
            card = discord.Embed(
                title="⚙️ Yönetim merkezi",
                color=GROUPS["owner"][2],
            )
            count = sum(enabled(store, i.guild_id, key) for key in keys if key in SWITCHES)
            total = sum(key in SWITCHES for key in keys)
            card.set_author(name=heading("Yönetim", "Genel bakış"))
            card.description = f"`{progress(count, total)}`  **{count}/{total}** ek özellik açık\nAyarları ve komutları görmek için bir sistem seç."
            self.switch.label = "Ek özellikler"
            for key, (icon, label, shortcuts) in MODULES.items():
                state = (
                    ("🟢 Açık" if enabled(store, i.guild_id, key) else "⚪ Kapalı")
                    if key in SWITCHES
                    else "🔧 Ayarlar"
                )
                card.add_field(name=f"{icon} {label}", value=f"{state}\n`{shortcuts.split()[0]}`")
            return card.set_footer(text=f"{len(keys)} sistem • Yalnızca sunucu sahibi")
        icon, label, help_text = MODULES[self.key]
        self.switch.disabled = self.key not in SWITCHES
        active = enabled(store, i.guild_id, self.key)
        self.switch.label = "Ek özellikleri kapat" if active else "Ek özellikleri aç"
        from core.help_panel import summary

        lines = []
        for token in help_text.split():
            if token == "•":
                break
            name = token.lstrip("/")
            cmd = i.client.tree.get_command(name)
            if cmd:
                lines.append(f"{ICONS[name]}  **`/{name}`**\n{summary(cmd)}")
        desc = "\n\n".join(lines) or help_text
        if not self.switch.disabled:
            desc += f"\n\nEk özellikler • {'Açık' if active else 'Kapalı'}\nMevcut temel komutlar ve bekleyen işlemlerin kapanışı etkilenmez."
        return discord.Embed(
            title=f"{icon}  {label}", description=desc, color=GROUPS["owner"][2]
        ).set_author(name=heading("Yönetim", f"Sistem {position}/{len(keys)}"))

    # Menüden seçilen modülü ekrana getirir.
    # Çağıran: Panel.
    # Kullandığı: Panel.card.
    async def select(self, i):
        """Panelde gösterilen modülü değiştir."""
        self.key = self.menu.values[0]
        await i.response.edit_message(embed=self.card(i), view=self)

    # Modülün ek özelliklerini açar veya kapatır ve değişikliği loglar.
    # Çağıran: düğmeye basılması, Panel.card.
    # Kullandığı: database.store.Denied, enabled, Panel.card, core.audit.audit_event.
    @discord.ui.button(emoji="⚙️", label="Ek özellikler", row=1)
    async def switch(self, i, button):
        """Özelliğin açık veya kapalı durumunu değiştir."""
        if self.key not in SWITCHES:
            raise Denied("Önce bir sistem seç.")
        store = i.client.store
        value = int(not enabled(store, i.guild_id, self.key))
        store.put(i.guild_id, "module:" + self.key, value)
        await i.response.edit_message(embed=self.card(i), view=self)
        await audit_event(
            i.client, i.guild, f"Panel • {self.key} • {value}", "bot", actor_id=i.user.id
        )

    # Log ayarları ekranını ayrı kişisel yanıtta açar.
    # Çağıran: düğmeye basılması.
    # Kullandığı: core.screens.personal, core.audit.dashboard, core.audit.SettingsView.
    @discord.ui.button(emoji="📋", label="Log ayarları", row=1)
    async def logs(self, i, button):
        """Log ayarlarına geç."""
        await personal(i, embed=dashboard(i.client, i.guild), view=SettingsView(), seconds=SETTINGS)

    # Modül durumlarını ve açık talep, çekiliş, süreli rol sayılarını listeler.
    # Çağıran: düğmeye basılması.
    # Kullandığı: enabled, core.ui.reply.
    @discord.ui.button(emoji="📊", label="Sistem durumu", row=1)
    async def status(self, i, button):
        """Modül durumunu göster."""
        store = i.client.store
        lines = [
            f"{label} • {'Açık' if enabled(store, i.guild_id, k) else 'Kapalı'}"
            for k, (_, label, _) in MODULES.items()
            if k in SWITCHES
        ]
        for table, label in [
            ("tickets", "Açık talepler"),
            ("giveaways", "Çekilişler"),
            ("timed_roles", "Süreli roller"),
        ]:
            count = store.db.execute(
                f"SELECT count(*) FROM {table} WHERE guild=?", (i.guild_id,)
            ).fetchone()[0]
            lines.append(f"{label} • {count}")
        await reply(i, "Ek özellikler", "\n".join(lines))

    # Modüle göre çekiliş formunu, destek kurulumunu veya QuickSetup menüsünü açar.
    # Çağıran: düğmeye basılması, Panel.card.
    # Kullandığı: module, DrawForm, cogs.events.Events.setup_support, core.screens.personal,
    # QuickSetup.
    @discord.ui.button(emoji="⚡", label="Hızlı ayar", row=1, style=discord.ButtonStyle.primary)
    async def quick(self, i, button):
        """Seçilen özellik için hızlı kurulumu aç."""
        module(i, self.key)
        if self.key == "draw":
            return await i.response.send_modal(DrawForm())
        if self.key == "ticket":
            return await i.client.get_cog("Events").setup_support.callback(
                i.client.get_cog("Events"), i, 48
            )
        if self.key in ACTIONS:
            await personal(
                i, "Seçim anında kaydedilir.", view=QuickSetup(self.key), seconds=SETTINGS
            )

    # Modülün kayıtlı komutlarını açıklamalarıyla gösterir. Ayarı değiştirmez.
    # Çağıran: düğmeye basılması.
    # Kullandığı: database.store.Denied, core.ui.reply.
    @discord.ui.button(emoji="👁️", label="Komutları göster", row=2)
    async def preview(self, i, button):
        """Ayarın önizlemesini göster."""
        if not self.key:
            raise Denied("Önce bir sistem seç.")
        names = MODULES[self.key][2].split()
        lines = []
        for name in names:
            cmd = i.client.tree.get_command(name[1:]) if name.startswith("/") else None
            if cmd:
                lines.append(f"**{name}** • {cmd.description}")
        await reply(i, MODULES[self.key][1], "\n".join(lines))

    # Bot loguna deneme kaydı yollar. Kurucu kanal ve izin sorununu gerçek olay beklemeden görür.
    # Çağıran: düğmeye basılması.
    # Kullandığı: core.audit.audit_event, core.ui.reply.
    @discord.ui.button(emoji="🧪", label="Test kaydı", row=2)
    async def test(self, i, button):
        """Bot loguna deneme olayı gönder."""
        sent = await audit_event(
            i.client, i.guild, f"Panel testi • {self.key or 'genel'}", "bot", actor_id=i.user.id
        )
        await reply(
            i,
            "Kayıt testi",
            "Gönderildi." if sent else "Bot kayıt kanalı ve izinlerini kontrol et.",
        )

    # Onay alıp modül anahtarını varsayılana döndürür. Modülün kendi verisini silmez.
    # Çağıran: düğmeye basılması.
    # Kullandığı: database.store.Denied, core.ui.confirm, core.permissions.access,
    # core.audit.audit_event, core.ui.reply.
    @discord.ui.button(emoji="🔄", label="Varsayılana dön", row=2)
    async def reset(self, i, button):
        """Seçili özellik için varsayılanı geri yükle."""
        key = self.key
        if key not in SWITCHES:
            raise Denied("Bir ek özellik seç.")
        if not await confirm(
            i, f"{MODULES[key][1]} varsayılan açık durumuna dönecek. Veriler korunur."
        ):
            return
        access(i, True)
        i.client.store.put(i.guild_id, "module:" + key, None)
        await audit_event(
            i.client, i.guild, f"Anahtar sıfırlandı • {key}", "bot", actor_id=i.user.id
        )
        await reply(
            i, "Varsayılan durum", "Ek özellikler açıldı. Panelde **Yenile** düğmesine bas."
        )

    # Kartı güncel ayarlarla yeniden çizer.
    # Çağıran: düğmeye basılması.
    # Kullandığı: Panel.card.
    @discord.ui.button(emoji="🔄", label="Yenile", row=2)
    async def refresh(self, i, button):
        """Güncel ayarlarla paneli yenile."""
        await i.response.edit_message(embed=self.card(i), view=self)

    # Menü sırasındaki önceki modüle geçer.
    # Çağıran: düğmeye basılması, Panel.card.
    # Kullandığı: Panel.card.
    @discord.ui.button(label="Önceki", emoji="◀️", row=3)
    async def previous(self, i, button):
        keys = [None, *MODULES]
        self.key = keys[max(0, keys.index(self.key) - 1)]
        await i.response.edit_message(embed=self.card(i), view=self)

    # Menü sırasındaki sonraki modüle geçer.
    # Çağıran: düğmeye basılması, Panel.card.
    # Kullandığı: Panel.card.
    @discord.ui.button(label="Sonraki", emoji="▶️", row=3)
    async def forward(self, i, button):
        keys = [None, *MODULES]
        self.key = keys[min(len(keys) - 1, keys.index(self.key) + 1)]
        await i.response.edit_message(embed=self.card(i), view=self)

    # Seçimi temizleyip genel bakışa döner.
    # Çağıran: düğmeye basılması, Panel.card.
    # Kullandığı: Panel.card.
    @discord.ui.button(emoji="🏠", label="Ana menü", row=3)
    async def home(self, i, button):
        """Panelin başlangıç görünümüne dön."""
        self.key = None
        await i.response.edit_message(embed=self.card(i), view=self)


# Son 30 günde en çok kullanılan komutları ve hiç kullanılmayanları listeler. Kurucu hangi komutu
# sadeleştireceğine buna bakarak karar verir.
# Çağıran: Hub.panel.
def usage_card(db, gid, names):
    """Komut kullanım raporu."""
    counts = Counter()
    for name, n in db.execute(
        """SELECT item,sum(n) FROM stat_count WHERE guild=? AND kind='command'
        AND day>=date('now','+3 hours','-29 days') GROUP BY item""",
        (gid,),
    ):
        counts[name] += n
    used = [(name, n) for name, n in counts.most_common() if name in names]
    unused = sorted(set(names) - set(counts))
    card = discord.Embed(
        title="⌨️ Komut kullanımı · Son 30 gün",
        description="\n".join(f"`/{name}` · **{n}**" for name, n in used[:20])
        or "Henüz kullanım kaydı yok.",
        color=ACCENT,
    )
    if unused:
        text = " ".join(f"`/{name}`" for name in unused)
        if len(text) > 1000:
            text = text[:1000].rsplit(" ", 1)[0] + " …"
        card.add_field(name=f"Hiç kullanılmayan · {len(unused)}", value=text, inline=False)
    return card.set_footer(text="Yalnızca başarılı slash komutları sayılır.")


# Yönetim paneli ve kayıt raporu komutlarını sağlar.
# Kullanan: core.bot.Bot.load_modules.
# Temel sınıf: commands.Cog.
class Hub(commands.Cog):
    # Panel ekranını, etkinlik raporunu veya sistem denetimini açar. Kurucuya gidecek özet
    # sıklığını da buradan kaydeder.
    # Çağıran: Discord'da /panel komutu.
    # Kullandığı: core.permissions.access, core.screens.personal, services.operations.report,
    # services.inspection.inspection_card, Panel.
    @ac.command(name="panel", description="Sunucu sahibi sistemleri ve ek özellikleri yönetir.")
    @ac.describe(denetim="Rol sırasını, izinleri ve log hedeflerini denetle")
    @ac.describe(
        görünüm="Etkinlik raporu veya son ayar değişiklikleri",
        özet="Kurucuya saat 09.00 TSİ özel rapor gönder. Haftalık rapor pazartesi gelir.",
    )
    async def panel(
        self,
        i,
        denetim: bool = False,
        özet: Literal["Günlük", "Haftalık", "Kapalı"] | None = None,
        görünüm: Literal["Günlük", "Haftalık", "Aylık", "İşlem geçmişi", "Komut kullanımı"]
        | None = None,
    ):
        """Sunucu sahibi sistemleri ve ek özellikleri yönetir."""
        access(i, True)
        if özet:
            i.client.store.put(i.guild_id, "owner_digest", özet)
            return await personal(i, f"📬 Kurucu raporu · **{özet}**", seconds=SETTINGS)
        if görünüm:
            from services.operations import report

            store = i.client.store
            if görünüm == "Komut kullanımı":
                card = usage_card(store.db, i.guild_id, CATEGORY)
            elif görünüm == "İşlem geçmişi":
                rows = store.db.execute(
                    "SELECT actor,setting,value,created FROM panel_history WHERE guild=? ORDER BY id DESC LIMIT 15",
                    (i.guild_id,),
                )
                body = "\n".join(
                    f"<t:{ts}:R> · <@{actor}> · `{key}` → `{value}`"
                    for actor, key, value, ts in rows
                )
                card = discord.Embed(
                    title="📋 Panel işlemleri", description=body[:4000] or "Henüz işlem yok."
                )
            else:
                data = report(store, i.guild, {"Günlük": 1, "Haftalık": 7, "Aylık": 30}[görünüm])
                daily = data["daily"]
                card = discord.Embed(
                    title=f"📊 {görünüm} sunucu raporu",
                    description=f"Bugün mesaj yazan **{daily[-1][1]}** kişi · Dönemde **{sum(d[2] for d in daily)}** mesaj",
                    color=GREEN,
                )
                card.add_field(
                    name="Üye hareketi",
                    value=f"↗ {sum(d[3] for d in daily)} giriş · ↘ {sum(d[4] for d in daily)} çıkış",
                )
                card.add_field(
                    name="Yoğun saatler · TSİ",
                    value=" · ".join(f"{h:02}:00" for h, _ in data["hours"]) or "—",
                )
                card.add_field(
                    name="En aktif kanallar",
                    value="\n".join(f"<#{c}> · {n}" for c, n in data["channels"]) or "—",
                    inline=False,
                )
            return await personal(i, embed=card, seconds=SETTINGS)
        if denetim:
            from services.inspection import inspection_card

            card = inspection_card(i.client, i.guild)
            return await personal(i, embed=card, seconds=SETTINGS)
        view = Panel()
        await personal(i, embed=view.card(i), view=view, seconds=SETTINGS)

    # Kayıtları onaylayan yetkiliye göre sayar veya seçilen üyenin başvurularını listeler.
    # Çağıran: Discord'da /kayıtraporu komutu.
    # Kullandığı: core.permissions.access, module, core.ui.reply.
    @ac.command(
        name="kayıtraporu",
        description="Onaylanan kayıtları yetkiliye göre sıralar veya üye geçmişini gösterir.",
    )
    @ac.describe(üye="İşlem yapılacak sunucu üyesi")
    async def report(self, i, üye: discord.Member | None = None):
        """Onaylanan kayıtları yetkiliye göre sıralar veya üye geçmişini gösterir."""
        access(i)
        db = module(i, "registration").db
        if üye:
            rows = db.execute(
                "SELECT id,state,reviewer FROM applications WHERE guild=? AND user=? ORDER BY id DESC LIMIT 15",
                (i.guild_id, üye.id),
            )
            lines = [
                f"#{n} • {STATES.get(state, state)}" + (f" • <@{who}>" if who else "")
                for n, state, who in rows
            ]
        else:
            rows = db.execute(
                "SELECT reviewer,count(*) FROM applications WHERE guild=? AND state='approved' GROUP BY reviewer ORDER BY count(*) DESC LIMIT 20",
                (i.guild_id,),
            )
            lines = [
                f"{f'<@{who}>' if who else 'Onaylayan bilinmiyor'} • {count}" for who, count in rows
            ]
        await reply(i, "Kayıt raporu", "\n".join(lines) or "Kayıt yok.")
