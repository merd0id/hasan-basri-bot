"""Discord uygulamasının ortak profilini tek sunucunun sahibine açar."""

import discord

from core.screens import ERROR, SETTINGS, personal, screen_modal
from core.theme import ACCENT
from database.store import Denied
from services import presence as ps


# Bot profilini değiştirecek kişinin tek yetkili sunucunun sahibi olduğunu doğrular. Bütün
# düzenleme düğmeleri bu denetimi tekrarlar.
# Çağıran: open_editor, quick_set, Editor.interaction_check, Editor.describe ve 1 yer daha.
def permitted(i):
    # Profil her sunucuda değişir. Birden fazla kurucuya yetki devretme.
    return bool(i.guild and i.client.allowed == {i.guild.id} and i.user.id == i.guild.owner_id)


# Profil düzenleyicisini açar ve Discord'daki uygulama açıklamasını okumayı dener. Açıklama
# okunamasa da durum ayarları kullanılabilir.
# Çağıran: quick_set, cogs.community.Community.info.
# Kullandığı: permitted, core.screens.personal, Editor.
async def open_editor(i):
    if not permitted(i):
        await personal(i, "Bu panel yalnızca tek yetkili sunucunun sahibine açık.", seconds=ERROR)
        return
    await i.response.defer(ephemeral=True, thinking=True)
    view = Editor(i.client, i.guild)
    try:
        view.app = await i.client.application_info()
    except discord.HTTPException:
        pass
    await personal(i, embed=view.preview(), view=view, mode="followup", seconds=SETTINGS)


# Komutta yazılan durumu ekleyip sabitler, sonra düzenleyiciyi açar. Tek ekranlık değişiklik için
# menülerde gezmek gerekmez.
# Çağıran: cogs.community.Community.info.
# Kullandığı: permitted, services.presence.clean_item, services.presence.update, pinned,
# open_editor.
async def quick_set(i, kind, text):
    """Komuttan gelen ekranı ekle ve sabitle, sonucu düzenleyicide göster."""
    if permitted(i):
        item = ps.clean_item({"kind": kind, "text": text})
        await ps.update(i.client, i.guild, i.user.id, lambda show: pinned(show, item))
    await open_editor(i)


# Ekranı listeye gerekirse ekler ve dönüşümü kapatarak onu seçer. Komut ve Bunu göster düğmesi aynı
# davranışı kullanır.
# Çağıran: quick_set, Editor.pin.change.
def pinned(show, item):
    """Ekranı gerekirse ekleyip tek başına göster."""
    items = show["items"] if item in show["items"] else [*show["items"], item]
    return {**show, "items": items, "pick": items.index(item), "rotate": False}


# Liste değiştiğinde sabit ekranın yeni sırasını bulur. Silme sonrasında yanlış ekranın
# gösterilmesini önler.
# Çağıran: Editor.remove.
def kept(show, items):
    """Liste değişince sabit ekranı koru, silindiyse ilk ekrana dön."""
    old = show["items"][show["pick"]] if show["items"] else None
    return {**show, "items": items, "pick": items.index(old) if old in items else 0}


# Ekranın simgesini ve metnini menü sınırına göre kısaltır.
# Çağıran: Editor.draw, Editor.preview, Editor.
def label(item):
    return f"{ps.KINDS[item['kind']][0]} {item['text']}"[:100]


# Bot durumunu ve açıklamasını düzenleyen Discord ekranıdır. Web paneliyle aynı presence kaydını
# kullanır.
# Kullanan: open_editor.
# Temel sınıf: discord.ui.View.
class Editor(discord.ui.View):
    # Bot ve sunucuyu bağlar, o anda görünen ekranı seçili başlatır.
    # Kullandığı: services.presence.current, services.presence.load, Editor.draw.
    def __init__(self, bot, guild):
        super().__init__(timeout=300)
        self.bot, self.guild = bot, guild
        self.app = None
        self.chosen = ps.current(ps.load(bot.store, bot.allowed))
        self.draw()

    # Kayıtlı duruma göre menü seçeneklerini ve kapalı düğmeleri günceller. Ekran başka yerden
    # değiştiyse seçim yenilenir.
    # Çağıran: Editor, Editor.preview, services.bracket_card.bracket_card,
    # services.canvas.Canvas.box ve 5 yer daha.
    # Kullandığı: services.presence.load, services.presence.current, Editor.status, Editor.screens,
    # label ve 5 yer daha.
    def draw(self):
        """Seçenekleri ve düğmeleri son kayıtla eşitle."""
        show = self.show = ps.load(self.bot.store, self.bot.allowed)
        items = show["items"]
        if self.chosen not in items:
            self.chosen = ps.current(show)
        for option in self.status.options:
            option.default = option.value == show["status"]
        self.screens.options = [
            discord.SelectOption(
                label=label(item),
                value=str(n),
                description=(item["detail"] or ps.KINDS[item["kind"]][1])[:100],
                default=item == self.chosen,
            )
            for n, item in enumerate(items)
        ] or [discord.SelectOption(label="Henüz ekran yok", value="-")]
        self.screens.disabled = not items
        full = len(items) >= ps.LIMIT
        self.presets.disabled = self.add.disabled = full
        self.edit.disabled = self.remove.disabled = not self.chosen
        self.pin.disabled = not self.chosen or (
            not show["rotate"] and items[show["pick"]] == self.chosen
        )

    # Görünen durumu, ekran listesini ve profil açıklamasını kart olarak hazırlar.
    # Çağıran: Editor.refresh.
    # Kullandığı: Editor.draw, services.presence.current, services.presence.fill, label,
    # Editor.bio.
    def preview(self):
        self.draw()
        show, now = self.show, ps.current(self.show)
        escape = discord.utils.escape_markdown
        card = discord.Embed(
            title="Bot profili",
            description="Değişiklikler tüm sunucularda görünür. Görünmez modda komutlar çalışmaya devam eder.",
            color=ACCENT,
        )
        if self.bot.user:
            card.set_thumbnail(url=self.bot.user.display_avatar.url)
        card.add_field(name="Durum", value=ps.STATES[show["status"]])
        turning = show["rotate"] and len(show["items"]) > 1
        card.add_field(
            name="Gösterim", value=f"🔁 {show['every']} dakikada bir" if turning else "📌 Sabit"
        )
        if now:
            icon, kind = ps.KINDS[now["kind"]]
            body = f"{icon} **{kind}**\n{escape(ps.fill(now['text'], self.guild))}"
            if now["detail"]:
                body += "\n-# " + escape(ps.fill(now["detail"], self.guild))
        card.add_field(name="Şu anda görünen", value=body if now else "Yok", inline=False)
        if show["items"]:
            # On uzun ekran da tek alan sınırına sığmalı.
            card.add_field(
                name=f"Ekranlar · {len(show['items'])}/{ps.LIMIT}",
                value="\n".join(
                    ("▸ " if item == now else "▫️ ") + escape(label(item)[:42])
                    for item in show["items"]
                ),
                inline=False,
            )
        self.bio.disabled = self.app is None
        card.add_field(
            name="Profil açıklaması",
            value=(escape(self.app.description or "")[:1024] or "Yok")
            if self.app
            else "Discord’dan okunamadı. Paneli tekrar aç.",
            inline=False,
        )
        return card

    # Düzenleme yetkisini her etkileşimde yeniden sınar ve yetkisi olmayan kişiye kişisel yanıt
    # verir.
    # Çağıran: her tıklamadan önce discord.py, Editor.save, Editor.describe, Editor.screens.
    # Kullandığı: permitted, core.screens.personal.
    async def interaction_check(self, i):
        if permitted(i):
            return True
        await personal(i, "Profil düzenleme yetkin yok.", seconds=ERROR)
        return False

    # Kartı son kayıtla yeniden çizer ve alt yazıya işlem sonucunu koyar.
    # Çağıran: Editor.save, Editor.describe, Editor.screens.
    # Kullandığı: Editor.preview.
    async def refresh(self, i, note):
        await i.edit_original_response(embed=self.preview().set_footer(text=note), view=self)

    # Verilen değişiklik işlevini ps.update ile uygular. Ret nedenini ayrı mesajda göstererek
    # düzenleme kartını korur.
    # Çağıran: Editor.put, Editor.status, Editor.pin, Editor.remove.
    # Kullandığı: Editor.interaction_check, services.presence.update, database.store.Denied,
    # core.screens.personal, Editor.refresh.
    async def save(self, i, change, chosen=None):
        """Değişikliği uygula. Red gerekçesini kartı bozmadan göster."""
        if not await self.interaction_check(i):
            return
        await i.response.defer()
        try:
            await ps.update(self.bot, i.guild, i.user.id, change)
        except Denied as exc:
            return await personal(i, str(exc), mode="followup", seconds=ERROR)
        self.chosen = chosen or self.chosen
        await self.refresh(i, "✓ Profil güncellendi")

    # Uygulamanın profil açıklamasını Discord'a yazar. Kilit, durum değişikliğiyle aynı anda
    # çalışmasını önler.
    # Kullandığı: Editor.interaction_check, permitted, core.screens.personal, Editor.refresh.
    async def describe(self, i, value):
        if not await self.interaction_check(i):
            return
        await i.response.defer()
        async with self.bot.profile_lock:
            if not permitted(i):
                return await personal(i, "Yetkin değişti.", mode="followup", seconds=ERROR)
            try:
                self.app = await self.app.edit(description=value)
            except (discord.DiscordException, OSError):
                return await personal(
                    i,
                    "Discord değişikliği doğrulamadı. Profili yeniden açıp kontrol et.",
                    mode="followup",
                    seconds=ERROR,
                )
        await self.refresh(i, "✓ Profil güncellendi")

    # Yeni ekranı ekler veya seçilen eski ekranın yerine koyar. EditScreen formu sonucu buraya
    # verir.
    # Çağıran: Editor.presets.
    # Kullandığı: Editor.save.
    async def put(self, i, item, old=None):
        """Yeni ekranı ekle veya old yerine yaz."""

        # Güncel listedeki ekranı değiştirir. Eski ekran artık yoksa başka birinin düzenlemesini
        # silmemek için reddeder.
        # Çağıran: Editor.put.
        # Kullandığı: database.store.Denied.
        def change(show):
            items = list(show["items"])
            if old is None:
                return {**show, "items": [*items, item]}
            if old not in items:
                raise Denied("Bu ekran başka bir yerden değiştirildi. Yeniden seç.")
            items[items.index(old)] = item
            # Sabit ekranın sırası aynı kalır.
            return {**show, "items": items}

        await self.save(i, change, item)

    # Menüden seçilen çevrimiçi durumunu kaydeder.
    # Çağıran: menüden seçim, Editor.draw.
    # Kullandığı: Editor.save.
    @discord.ui.select(
        placeholder="Çevrimiçi durumunu seç",
        options=[discord.SelectOption(label=v, value=k) for k, v in ps.STATES.items()],
        row=0,
    )
    async def status(self, i, select):
        await self.save(i, lambda show: {**show, "status": select.values[0]})

    # Düzenlenecek ekranı seçer. Botun gösterdiği ekranı değiştirmez.
    # Çağıran: menüden seçim, Editor.draw.
    # Kullandığı: Editor.interaction_check, Editor.refresh.
    @discord.ui.select(
        placeholder="Düzenlenecek ekranı seç",
        options=[discord.SelectOption(label="-")],
        row=1,
    )
    async def screens(self, i, select):
        if not await self.interaction_check(i):
            return
        await i.response.defer()
        # Seçenekler çizildiği andaki listeyi gösterir. Kayıt sonradan değişmiş olabilir.
        self.chosen = self.show["items"][int(select.values[0])]
        await self.refresh(i, "Seçilen ekranı göster, düzenle veya sil.")

    # Seçilen hazır ekranı listeye ekler.
    # Çağıran: menüden seçim, Editor.draw.
    # Kullandığı: Editor.put.
    @discord.ui.select(
        placeholder="Hazır ekran ekle",
        options=[
            discord.SelectOption(label=label(p), value=str(n), description=p["detail"] or None)
            for n, p in enumerate(ps.PRESETS)
        ],
        row=2,
    )
    async def presets(self, i, select):
        await self.put(i, dict(ps.PRESETS[int(select.values[0])]))

    # Seçili ekranı sabit durum yapar ve dönüşümü kapatır.
    # Çağıran: düğmeye basılması, Editor.draw.
    # Kullandığı: Editor.save.
    @discord.ui.button(emoji="📌", label="Bunu göster", style=discord.ButtonStyle.primary, row=3)
    async def pin(self, i, button):
        item = self.chosen

        # Sabitlenecek ekranın listede durduğunu doğrulayıp pinned sonucunu verir.
        # Çağıran: Editor.pin.
        # Kullandığı: database.store.Denied, pinned.
        def change(show):
            if item not in show["items"]:
                raise Denied("Bu ekran başka bir yerden değiştirildi. Yeniden seç.")
            return pinned(show, item)

        await self.save(i, change)

    # Yeni ekran formunu açar.
    # Çağıran: düğmeye basılması, Editor.draw.
    # Kullandığı: core.screens.screen_modal, EditScreen.
    @discord.ui.button(emoji="🆕", label="Yeni", row=3)
    async def add(self, i, button):
        await i.response.send_modal(screen_modal(self, EditScreen(self)))

    # Seçili ekranı dolu alanlarla düzenleme formunda açar.
    # Çağıran: düğmeye basılması, Editor.draw.
    # Kullandığı: core.screens.screen_modal, EditScreen.
    @discord.ui.button(emoji="✏️", label="Düzenle", row=3)
    async def edit(self, i, button):
        await i.response.send_modal(screen_modal(self, EditScreen(self, self.chosen)))

    # Seçili ekranı siler ve sabit ekran sırasını kept ile korur.
    # Çağıran: düğmeye basılması, Editor.draw.
    # Kullandığı: Editor.save, kept.
    @discord.ui.button(emoji="🗑️", label="Sil", row=3)
    async def remove(self, i, button):
        item = self.chosen
        await self.save(i, lambda show: kept(show, [x for x in show["items"] if x != item]))

    # Ekran dönüşüm süresi formunu açar.
    # Çağıran: düğmeye basılması.
    # Kullandığı: core.screens.screen_modal, EditRotation.
    @discord.ui.button(emoji="🔁", label="Dönüşüm", row=3)
    async def rotation(self, i, button):
        await i.response.send_modal(screen_modal(self, EditRotation(self)))

    # Profil açıklaması formunu mevcut metinle açar.
    # Çağıran: düğmeye basılması, Editor.preview.
    # Kullandığı: core.screens.screen_modal, EditBio.
    @discord.ui.button(emoji="📝", label="Profil açıklaması", row=4)
    async def bio(self, i, button):
        await i.response.send_modal(screen_modal(self, EditBio(self, self.app.description)))


# Yeni veya var olan durum ekranının tür, metin ve bağlantı formudur.
# Kullanan: Editor.add, Editor.edit.
# Temel sınıf: discord.ui.Modal.
class EditScreen(discord.ui.Modal):
    # Alanları seçilen ekranla doldurur, yeni ekranda boş başlatır.
    def __init__(self, editor, item=None):
        super().__init__(title="Ekranı düzenle" if item else "Yeni ekran", timeout=300)
        self.editor, self.item = editor, item
        item = item or {"kind": "playing", "text": "", "detail": "", "url": ""}
        self.kind = discord.ui.Select(
            options=[
                discord.SelectOption(label=name, value=k, emoji=icon, default=k == item["kind"])
                for k, (icon, name) in ps.KINDS.items()
            ]
        )
        self.text = discord.ui.TextInput(default=item["text"], max_length=ps.TEXT)
        self.detail = discord.ui.TextInput(
            default=item["detail"], max_length=ps.TEXT, required=False
        )
        self.url = discord.ui.TextInput(default=item["url"], max_length=200, required=False)
        for text, hint, field in (
            ("Tür", None, self.kind),
            ("Metin", "{üye} {ses} {sunucu} {sürüm} kullanılabilir.", self.text),
            ("Alt satır", "Profil kartında metnin altında görünür. Özel durumda yok.", self.detail),
            ("Yayın bağlantısı", "Yalnızca Yayında türü için Twitch veya YouTube.", self.url),
        ):
            self.add_item(discord.ui.Label(text=text, description=hint, component=field))

    # Form değerlerini doğrulayıp Editor.put işlevine verir. Hata varsa kaydetmeden kişisel yanıt
    # gösterir.
    # Çağıran: form gönderilince discord.py.
    # Kullandığı: services.presence.clean_item, database.store.Denied, core.screens.personal.
    async def on_submit(self, i):
        item = {
            "kind": self.kind.values[0],
            "text": self.text.value,
            "detail": self.detail.value,
            "url": self.url.value,
        }
        try:
            item = ps.clean_item(item)
        except Denied as exc:
            return await personal(i, str(exc), seconds=ERROR)
        await self.editor.put(i, item, self.item)


# Ekranların sabit kalması veya belirli aralıkla değişmesi için kullanılan formdur.
# Kullanan: Editor.rotation.
# Temel sınıf: discord.ui.Modal.
class EditRotation(discord.ui.Modal):
    # Dönüşüm seçeneklerini güncel kayıt seçili olacak biçimde hazırlar.
    # Kullandığı: services.presence.load.
    def __init__(self, editor):
        super().__init__(title="Ekran dönüşümü", timeout=300)
        self.editor = editor
        show = ps.load(editor.bot.store, editor.bot.allowed)
        self.every = discord.ui.Select(
            options=[
                discord.SelectOption(
                    label="Kapalı · seçili ekran sabit kalsın",
                    value="0",
                    default=not show["rotate"],
                ),
                *(
                    discord.SelectOption(
                        label=f"{n} dakikada bir değiştir",
                        value=str(n),
                        default=show["rotate"] and n == show["every"],
                    )
                    for n in ps.EVERY
                ),
            ]
        )
        self.add_item(
            discord.ui.Label(
                text="Gösterim",
                description="Dönüşüm açıkken tüm ekranlar sırayla görünür.",
                component=self.every,
            )
        )

    # Seçilen aralığı düzenleyicinin kaydetme yoluna aktarır.
    # Çağıran: form gönderilince discord.py.
    async def on_submit(self, i):
        every = int(self.every.values[0])
        chosen = self.editor.chosen

        # Dönüşümü açar veya seçili ekranı sabitleyerek kapatır. En güncel kayıt üzerinde çalışır.
        # Çağıran: EditRotation.on_submit.
        def change(show):
            if every:
                return {**show, "rotate": True, "every": every}
            pick = show["items"].index(chosen) if chosen in show["items"] else show["pick"]
            return {**show, "rotate": False, "pick": pick}

        await self.editor.save(i, change)


# Botun herkese görünen profil açıklamasını düzenleyen formdur.
# Kullanan: Editor.bio.
# Temel sınıf: discord.ui.Modal.
class EditBio(discord.ui.Modal):
    # Alanı mevcut açıklamayla doldurur ve boş bırakmaya izin verir.
    def __init__(self, editor, current):
        super().__init__(title="Profil açıklaması", timeout=300)
        self.editor = editor
        self.field = discord.ui.TextInput(
            default=current,
            required=False,
            max_length=400,
            style=discord.TextStyle.paragraph,
        )
        self.add_item(
            discord.ui.Label(
                text="Yeni metin", description="Kaldırmak için boş bırak.", component=self.field
            )
        )

    # Yeni açıklamayı Editor.describe işlevine iletir.
    # Çağıran: form gönderilince discord.py.
    async def on_submit(self, i):
        await self.editor.describe(i, self.field.value.strip())
