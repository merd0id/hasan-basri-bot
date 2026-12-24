"""Karşılama merkezi için kurucuya özel kişisel ekran."""

import discord

from core.errors import error
from core.permissions import access
from core.screens import personal, screen_modal
from core.ui import confirm
from database.store import Denied
from services import welcome_center as wc


# Karşılama mesajını, kanalını veya kart tasarımını düzenleyen formdur.
# Kullanan: Center.body, Center.design.
# Temel sınıf: discord.ui.Modal.
class Edit(discord.ui.Modal):
    # Seçilen bölüme göre alanları mevcut ayarlarla kurar. Discord form sınırı nedeniyle tasarımı
    # ayrı sayfada açar.
    # Kullandığı: services.welcome_center.settings.
    def __init__(self, i, kind, design=False):
        super().__init__(title=wc.LABELS[kind], timeout=300)
        self.kind = kind
        self.gid = i.guild_id
        self.original = wc.settings(i.client.store, self.gid, kind)
        self.fields = {}

        # Aynı biçimde etiketli metin alanı ekler ve kaydederken okunması için saklar.
        # Çağıran: Edit.
        def field(key, label, limit, required=True):
            comp = discord.ui.TextInput(
                default=self.original[key],
                max_length=limit,
                style=discord.TextStyle.paragraph if limit > 100 else discord.TextStyle.short,
                required=required,
            )
            self.fields[key] = comp
            self.add_item(discord.ui.Label(text=label, component=comp))

        if design:
            opts = [
                discord.SelectOption(label=t, default=t == self.original["theme"])
                for t in wc.THEMES
            ]
            self.theme = discord.ui.Select(options=opts)
            self.add_item(discord.ui.Label(text="Tema", component=self.theme))
            field("title", "Başlık · Onay DM’sinde sabit", 50, False)
            field("subtitle", "Alt başlık", 50, False)
            field("color", "Yazı rengi · #FFFFFF", 7)
            field("ring", "Çerçeve · #FFD68B", 7)
        else:
            field("body", "Mesaj · {üye} {isim} {sunucu} {üye_sayısı}", 1000)
            if kind in ("join", "leave", "intro"):
                self.channel = discord.ui.ChannelSelect(
                    channel_types=[discord.ChannelType.text], required=False, min_values=0
                )
                self.add_item(
                    discord.ui.Label(
                        text="Kanal · boşsa mevcut kanal korunur", component=self.channel
                    )
                )
            flags = {
                "enabled": "Etkin",
                "embed": "Embed",
                "card": "Görsel kart",
                "bold": "Kalın başlık",
                "skip": "Botları atla",
            }
            self.flags = discord.ui.Select(
                options=[
                    discord.SelectOption(label=v, value=k, default=self.original[k])
                    for k, v in flags.items()
                ],
                min_values=0,
                max_values=5,
                required=False,
            )
            self.add_item(discord.ui.Label(text="Açık olacak seçenekler", component=self.flags))
            self.upload = discord.ui.FileUpload(required=False, min_values=0, max_values=1)
            self.add_item(
                discord.ui.Label(
                    text="Özel fon · PNG, JPEG veya WebP (1 MB)", component=self.upload
                )
            )
            self.clear = discord.ui.Checkbox()
            self.add_item(discord.ui.Label(text="Özel fonu kaldır", component=self.clear))

    # Form hatasını kurucuya gösterir.
    # Çağıran: hata oluşunca discord.py.
    # Kullandığı: core.errors.error.
    async def on_error(self, i, exc):
        await error(i, exc)

    # Görseli ve ayarları doğrulayıp kaydeder. Form açıldıktan sonra değişen ayarın üzerine yazmaz.
    # Çağıran: form gönderilince discord.py.
    # Kullandığı: core.permissions.access, database.store.Denied,
    # services.welcome_center.normalize, services.welcome_center.settings,
    # services.welcome_center.save.
    async def on_submit(self, i):
        g = access(i, True)[0]
        if g.id != self.gid:
            raise Denied("Sunucu değişti.")
        await i.response.defer(ephemeral=True, thinking=True)
        store = i.client.store
        data = self.original.copy()
        data.update({k: f.value.strip() for k, f in self.fields.items()})
        if hasattr(self, "theme"):
            data["theme"] = self.theme.values[0]
        else:
            if hasattr(self, "channel") and self.channel.values:
                data["channel"] = str(self.channel.values[0].id)
            for k in ("enabled", "embed", "card", "bold", "skip"):
                data[k] = k in self.flags.values
            if self.upload.values:
                asset = self.upload.values[0]
                if asset.size > 1000000:
                    raise Denied("Görsel en fazla 1 MB olabilir.")
                import asyncio

                background = await asyncio.to_thread(wc.normalize, await asset.read())
        if wc.settings(store, g.id, self.kind) != self.original:
            raise Denied("Ayar değişti. Düzenleyiciyi yeniden aç.")
        wc.save(store, g, self.kind, data)
        if hasattr(self, "upload"):
            if self.upload.values:
                store.put(g.id, "bg:" + self.kind, background)
            elif self.clear.value:
                store.put(g.id, "bg:" + self.kind, None)
        await i.followup.send(
            "Kaydedildi. Önizleme ile sonucu kontrol edebilirsin."
            + (
                " Kanalı kimin göreceğini **Kanal izinlerini ayarla** düğmesiyle belirle."
                if self.kind in ("join", "leave")
                else ""
            ),
            ephemeral=True,
        )


# Karşılama, veda, onay ve tanıtım mesajlarının kurucu ekranıdır.
# Kullanan: cogs.registration_setup.SetupWizard.welcome_center, cogs.welcome.Welcome.greet.
# Temel sınıf: discord.ui.View.
class Center(discord.ui.View):
    kind = "join"

    # Her düğmede sunucu sahibi olma şartını denetler.
    # Çağıran: her tıklamadan önce discord.py.
    # Kullandığı: core.permissions.access.
    async def interaction_check(self, i):
        access(i, True)
        return True

    # Düğme hatasını kurucuya gösterir.
    # Çağıran: hata oluşunca discord.py.
    # Kullandığı: core.errors.error.
    async def on_error(self, i, exc, item):
        await error(i, exc)

    # Düzenlenecek mesaj türünü seçer.
    # Çağıran: menüden seçim.
    @discord.ui.select(
        options=[discord.SelectOption(label=v, value=k) for k, v in wc.LABELS.items()],
        placeholder="Karşılama",
    )
    async def choose(self, i, select):
        self.kind = select.values[0]
        select.placeholder = wc.LABELS[self.kind]
        for o in select.options:
            o.default = o.value == self.kind
        await i.response.edit_message(view=self)

    # Seçilen türün mesaj ve kanal formunu açar.
    # Çağıran: düğmeye basılması.
    # Kullandığı: Edit.
    @discord.ui.button(label="Mesaj ve kanal", style=discord.ButtonStyle.primary)
    async def body(self, i, b):
        await i.response.send_modal(screen_modal(self, Edit(i, self.kind)))

    # Seçilen türün kart tasarımı formunu açar.
    # Çağıran: düğmeye basılması.
    # Kullandığı: Edit.
    @discord.ui.button(label="Kart tasarımı")
    async def design(self, i, b):
        await i.response.send_modal(screen_modal(self, Edit(i, self.kind, True)))

    # Kayıtlı tasarımın sonucunu yalnızca kurucuya gösterir.
    # Çağıran: düğmeye basılması.
    # Kullandığı: services.welcome_center.payload, services.welcome_center.settings.
    @discord.ui.button(label="Önizleme")
    async def preview(self, i, b):
        kind = self.kind
        await i.response.defer(ephemeral=True, thinking=True)
        data = await wc.payload(
            i.client.store, i.guild, i.user, kind, wc.settings(i.client.store, i.guild_id, kind)
        )
        await i.followup.send(ephemeral=True, **data)

    # Sunucu tanıtım mesajını ayarlanan kanalda yayımlar.
    # Çağıran: düğmeye basılması.
    # Kullandığı: services.welcome_center.publish.
    @discord.ui.button(label="Tanıtımı yayımla", row=2)
    async def intro(self, i, b):
        await i.response.defer(ephemeral=True, thinking=True)
        await wc.publish(i.client, i.guild)
        await i.followup.send("Tanıtım yayımlandı.", ephemeral=True)

    # Sunucu istatistiği kanallarını kurar.
    # Çağıran: düğmeye basılması.
    # Kullandığı: services.welcome_center.install_counters.
    @discord.ui.button(label="İstatistik kanallarını kur", row=2)
    async def counters(self, i, b):
        await i.response.defer(ephemeral=True, thinking=True)
        await wc.install_counters(i.client, i.guild)
        await i.followup.send(
            "Sayaçlar hazır. Değerler 10 dakika içinde yenilenir.", ephemeral=True
        )

    # Karşılama ve veda kanallarını kimin göreceğini açıklayıp onaydan sonra izinleri değiştirir.
    # Çağıran: düğmeye basılması.
    # Kullandığı: services.welcome_center.visibility_plan, core.ui.confirm,
    # core.permissions.access, core.screens.personal, services.welcome_center.set_visibility.
    @discord.ui.button(label="Kanal izinlerini ayarla", emoji="👁️", row=3)
    async def visibility(self, i, b):
        plan = wc.visibility_plan(i.client, i.guild)
        scopes = {
            "join": "sunucuya giren herkes görür",
            "leave": "yalnızca Üye rolü ve yetkililer görür",
        }
        text = "\n".join(f"{ch.mention} · {scopes[kind]}" for kind, (ch, _) in plan.items())
        if not await confirm(i, text + "\n\nYazma izinleri ve diğer rollerin erişimi korunur."):
            return
        g = access(i, True)[0]
        await personal(i, await wc.set_visibility(i.client, g), mode="followup", seconds=0)

    # Üyelerin yazamadığı sunucu tanıtım kanalını kurar.
    # Çağıran: düğmeye basılması.
    # Kullandığı: services.welcome_center.intro_channel.
    @discord.ui.button(label="Tanıtım kanalı kur", row=3)
    async def create_intro(self, i, b):
        await i.response.defer(ephemeral=True, thinking=True)
        await wc.intro_channel(i.client, i.guild)
        await i.followup.send(
            "Salt okunur #sunucu-tanıtımı hazır. Yayımlamadan önce tanıtımı önizle.", ephemeral=True
        )
