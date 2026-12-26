"""Kurucuya değişiklikleri göster, yalnızca onaylanan kayıt kaynaklarını hazırla."""

import asyncio
import re

import discord

from cogs.hub import View, module
from cogs.registration import DEFAULT_DM, Form, publish_panel
from core.audit import audit_event, destination, usable
from core.audit_details import PERMISSIONS
from core.permissions import access, safe_role
from core.presentation import heading
from core.screens import INFO, SETTINGS, personal, screen_modal
from core.theme import ACCENT, GREEN, RED
from database.store import Denied
from services.registration import (
    DEFAULT_NICK,
    config,
    nick_template,
    private_channel,
    registration_nick,
    registration_roles,
)

ROLES = ("Moderatör", "Kayıt Yetkilisi", "Üye", "Kayıtsız")
CHANNELS = ("kayıt-talep", "kayıt-işlemleri", "kayıt-bildirim", "kurallar")
REASON = "Kurucu onaylı kayıt kurulumu"


# Rol veya kanalı baştaki simgeleri gözetmeden adıyla bulur. Aynı ad birden çoksa tahmin etmek
# yerine kurucudan ayırmasını ister.
# Çağıran: discover.
# Kullandığı: database.store.Denied.
def find(items, name):
    # Emoji ile başlayan kanal adlarını da bul, benzer isimlerde tahmin yürütme.
    # Karşılaştırılacak adı küçük harfe çevirir ve baştaki emoji ile işaretleri atar.
    # Çağıran: find.
    def key(text):
        return re.sub(r"^[\W_]+", "", text.lower().replace("̇", ""))

    matches = [obj for obj in items if key(obj.name) == key(name)]
    if len(matches) > 1:
        raise Denied(f"Birden fazla {name} var. Adları ayır veya rol ve kanalları elle seç.")
    return next(iter(matches), None)


# Kayıtlı ayarları ve sunucudaki adları kullanarak dört rol ile dört kanalı bulur. Eksikleri boş
# bırakır, sihirbaz bunları oluşturulacak diye gösterir.
# Çağıran: SetupWizard, SetupWizard.run, services.setup_panel.registration_auto.
# Kullandığı: services.registration.config, find, database.store.Denied.
def discover(bot, g):
    store = bot.store
    mod, member = store.roles(g.id) or (0, 0)
    cfg = config(bot, g) if store.get(g.id, "registration") else None
    ids = (mod, cfg.staff if cfg else 0, member, cfg.visitor if cfg else 0)
    roles = [g.get_role(rid) or find(g.roles, name) for rid, name in zip(ids, ROLES)]
    if not roles[-1]:
        roles[-1] = find(g.roles, "Ziyaretçi")
    channels = []
    for field, name in zip(("public", "review", "results", "rules"), CHANNELS):
        ch = g.get_channel(getattr(cfg, field, 0)) or find(g.text_channels, name)
        if ch and not isinstance(ch, discord.TextChannel):
            raise Denied("Kayıt için metin kanalı seç.")
        channels.append(ch)
    existing = [x.id for x in roles + channels if x]
    if len(existing) != len(set(existing)):
        raise Denied(
            "Sihirbaz için dört farklı kanal ve dört farklı rol gerekli. Elle kurulum da kullanabilirsin."
        )
    category = find(g.categories, "Kayıt") if not all(channels) else None
    return roles, channels, category


# Bot, moderatör, kayıt yetkilisi, üye ve kayıtsız rol sırasını doğrular. Yanlış sırada botun rol
# verememesi önlenir.
# Çağıran: inspect, prepare_roles.
# Kullandığı: database.store.Denied, core.permissions.safe_role.
def check_roles(g, roles):
    prev = g.me.top_role
    for index, role in enumerate(roles):
        if not role:
            continue
        if role.managed or role.is_default() or not prev > role:
            raise Denied("Rol sırasını düzelt: Bot > Moderatör > Kayıt Yetkilisi > Üye > Kayıtsız.")
        if index != 1:
            safe_role(g, role, moderator=index == 0, registration=index in (0, 2))
        prev = role


# Her kayıt kanalı için gereken izinleri mevcutlarla birleştirir. Özel kanalda beklenmeyen erişim
# varsa bunu sessizce korumaz, kurulumu durdurur.
# Çağıran: inspect, apply, SetupWizard.
# Kullandığı: database.store.Denied.
def permissions(g, roles, index, channel=None):
    """Mevcut ek izinleri silme. Özel kanalda beklenmeyen erişim varsa dur."""
    mod, staff, member, guest = roles
    private = index in (1, 2)
    overwrites = channel.overwrites if channel else {}
    if private:
        for subject, ow in overwrites.items():
            if (
                ow.view_channel
                and subject not in (g.default_role, mod, staff, g.me, member, guest)
                and subject.id != g.owner_id
                # private_channel ile aynı sınır. Yalnızca zaten var olan erişimi koru.
                and not (
                    isinstance(subject, discord.Role)
                    and (
                        subject.permissions.administrator
                        or subject.permissions.view_audit_log
                        or (subject.tags and subject.tags.bot_id == g.me.id)
                    )
                )
            ):
                raise Denied(
                    f"{channel.mention} üzerinde ek erişim var. Önce kanal izinlerini incele."
                )
    for target in (g.default_role, member, guest, mod, staff, g.me):
        if not target:
            continue
        ow = overwrites.setdefault(target, discord.PermissionOverwrite())
        ow.view_channel = (
            target in (mod, staff, g.me) or not private and (index == 3 or target != member)
        )
        if ow.view_channel:
            ow.read_message_history = True
        if target == g.me:
            ow.send_messages = True
            ow.embed_links = True
        elif not private and target in (g.default_role, member, guest):
            ow.send_messages = False
    return overwrites


# Kurulumu uygulamadan denetler ve o anki durumun özetini alır. Aynı özet kurma anında
# karşılaştırılır.
# Çağıran: SetupWizard, SetupWizard.run, services.setup_panel.registration_auto.
# Kullandığı: check_roles, database.store.Denied, permissions.
def inspect(bot, g, roles, channels):
    check_roles(g, roles)
    if not g.me.guild_permissions.manage_roles or not g.me.guild_permissions.manage_channels:
        raise Denied("Bota Rolleri Yönet ve Kanalları Yönet izinlerini ver.")
    for index, ch in enumerate(channels):
        if ch:
            permissions(g, roles, index, ch)
    # Eski önizlemeyle sonradan değişen izinleri veya ayarları ezme.
    return (
        tuple((x.id, x.name) if x else None for x in roles + channels),
        tuple(ch.overwrites if ch else None for ch in channels),
        bot.store.roles(g.id),
        bot.store.get(g.id, "registration"),
        bot.store.get(g.id, "registration_guest"),
    )


# Eksik rolleri izinsiz oluşturup doğru sıraya yerleştirir. Var olan rollerin birbirine göre
# sırasını değiştirmez.
# Çağıran: apply.
# Kullandığı: database.store.Denied, check_roles.
async def prepare_roles(g, roles):
    # Sadece yeni rolleri konumlandır. Mevcut rollerin birbirine göre sırası değişmez.
    for idx, role in enumerate(roles):
        if role:
            continue
        new = await g.create_role(
            name=ROLES[idx], permissions=discord.Permissions.none(), reason=REASON
        )
        roles[idx] = new
        for _ in range(30):
            if g.get_role(new.id):
                break
            await asyncio.sleep(0.1)
        if not g.get_role(new.id):
            raise Denied("Discord rol güncellemesi bekleniyor. /kayıtkur ile tekrar denetle.")
        lower = next((r for r in roles[idx + 1 :] if r), None)
        if lower:
            await g.edit_role_positions({new: g.get_role(lower.id).position + 1}, reason=REASON)
        roles[:] = [g.get_role(r.id) if r else None for r in roles]
    check_roles(g, roles)


# Rolleri, kanalları ve izinleri kurar, Discord güncellemesini doğruladıktan sonra ayarları tek
# işlemde kaydeder.
# Çağıran: SetupWizard.run, services.setup_panel.registration_auto.
# Kullandığı: check_guest, prepare_roles, permissions, database.store.Denied,
# services.registration.registration_roles ve 1 yer daha.
async def apply(bot, g, roles, channels, category, auto):
    if auto and roles[-1]:
        check_guest(g, roles[-1], {ch.id for ch in (channels[0], channels[3]) if ch})
    await prepare_roles(g, roles)
    if not all(channels) and not category:
        category = await g.create_category("Kayıt", reason=REASON)
    for idx, ch in enumerate(channels):
        ow = permissions(g, roles, idx, ch)
        if not ch:
            channels[idx] = await g.create_text_channel(
                CHANNELS[idx], category=category, overwrites=ow, reason=REASON
            )
        elif ow != ch.overwrites:
            await ch.edit(overwrites=ow, reason=REASON)
    mod, staff, member, guest = roles
    if guest.name == "Ziyaretçi":
        await guest.edit(name="Kayıtsız", reason=REASON)
    # Discord kanal düzenlemeleri Gateway önbelleğine gecikmeli gelebilir.
    for _ in range(30):
        if all(
            g.get_channel(ch.id)
            and permissions(g, roles, k, g.get_channel(ch.id)) == g.get_channel(ch.id).overwrites
            for k, ch in enumerate(channels)
        ):
            break
        await asyncio.sleep(0.1)
    else:
        raise Denied("Kanal izinleri doğrulanamadı. /kayıtkur ile tekrar denetle.")
    store = bot.store
    cfg = ",".join(str(x.id) for x in [*channels, staff, guest])
    with store.db:
        store.db.execute("INSERT OR REPLACE INTO settings VALUES(?,?,?)", (g.id, mod.id, member.id))
        for key, value in (
            ("registration", cfg),
            ("registration_guest", str(guest.id) if auto else "0"),
        ):
            store.db.execute("INSERT OR REPLACE INTO preferences VALUES(?,?,?)", (g.id, key, value))
        registration_roles(bot, g)
        for key in ("review", "results"):
            private_channel(bot, g, key)


# Onay sonrası takma ad şablonunun formudur.
# Kullanan: SetupWizard.edit_nick.
# Temel sınıf: Form.
class NickEditor(Form, title="Kayıt · Sunucu takma adı"):
    # Kayıtlı şablonu alana yazar ve önizlemesi yenilenecek sihirbazı saklar.
    # Kullandığı: services.registration.nick_template.
    def __init__(self, i, wizard):
        super().__init__(timeout=300)
        self.wizard = wizard
        self.pattern = discord.ui.TextInput(
            default=nick_template(i.client.store, i.guild_id), max_length=36, required=False
        )
        self.add_item(
            discord.ui.Label(
                text="Takma ad şablonu",
                description="{adı} zorunlu, {yaş} isteğe bağlı. Boş bırakırsan varsayılan biçime döner.",
                component=self.pattern,
            )
        )

    # Şablonu örnek üyeyle sınayıp kaydeder ve sihirbaz kartındaki önizlemeyi günceller.
    # Çağıran: form gönderilince discord.py.
    # Kullandığı: core.permissions.access, cogs.hub.module, database.store.Denied,
    # services.registration.registration_nick.
    async def on_submit(self, i):
        access(i, True)
        module(i, "registration")
        if i.guild_id != self.wizard.gid:
            raise Denied("Sunucu değişti.")
        template = self.pattern.value.strip() or DEFAULT_NICK
        preview = registration_nick(template, "Mert", 24)
        i.client.store.put(i.guild_id, "registration_nick", template)
        self.wizard.card.set_field_at(
            0,
            name="🏷️ Onay sonrası takma ad",
            value=f"`{template}` → **{discord.utils.escape_markdown(preview)}**",
            inline=False,
        )
        await i.response.edit_message(embed=self.wizard.card, view=self.wizard)


# Üyelik onayında gidecek özel mesajın formudur.
# Kullanan: SetupWizard.edit_dm.
# Temel sınıf: Form.
class WelcomeDM(Form, title="Üyelik onayı · Özel mesaj"):
    # Kayıtlı metni veya varsayılanı alana yazar.
    def __init__(self, i):
        super().__init__(timeout=300)
        self.gid = i.guild_id
        self.body = discord.ui.TextInput(
            style=discord.TextStyle.paragraph,
            max_length=1000,
            required=False,
            default=i.client.store.get(self.gid, "approval_dm") or DEFAULT_DM,
        )
        self.add_item(
            discord.ui.Label(
                text="Karşılama metni · {üye} ve {sunucu}",
                description="Boş bırakırsan varsayılan metin kullanılır. Onay başlığı ve /yardım sabittir.",
                component=self.body,
            )
        )

    # Yeni metni kaydeder, boş bırakılırsa varsayılana döner.
    # Çağıran: form gönderilince discord.py.
    # Kullandığı: core.permissions.access, cogs.hub.module, database.store.Denied.
    async def on_submit(self, i):
        access(i, True)
        module(i, "registration")
        if i.guild_id != self.gid:
            raise Denied("Sunucu değişti.")
        i.client.store.put(self.gid, "approval_dm", self.body.value.strip() or None)
        await i.response.send_message("Onay mesajı kaydedildi.", ephemeral=True)


# Bekleyen başvurunun kaç saat sonra hatırlatılacağını ayarlayan formdur.
# Kullanan: SetupWizard.reminder.
# Temel sınıf: Form.
class ReminderForm(Form, title="Bekleyen başvuru hatırlatması"):
    # Kayıtlı saati alana yazar.
    def __init__(self, i):
        super().__init__(timeout=300)
        self.hours = discord.ui.TextInput(
            max_length=3, default=i.client.store.get(i.guild_id, "registration_reminder") or "0"
        )
        self.add_item(
            discord.ui.Label(
                text="Kaç saat sonra? · 0–168",
                description="Kayıt yetkilisi rolü her başvuru için bir kez etiketlenir. 0 kapatır.",
                component=self.hours,
            )
        )

    # Süreyi en çok bir hafta olacak biçimde doğrular, sıfırda hatırlatmayı kapatır.
    # Çağıran: form gönderilince discord.py.
    # Kullandığı: core.permissions.access, cogs.hub.module, database.store.Denied.
    async def on_submit(self, i):
        access(i, True)
        module(i, "registration")
        text = self.hours.value.strip()
        if not text.isdecimal() or int(text) > 168:
            raise Denied("0 ile 168 arasında bir saat yaz.")
        hours = int(text)
        i.client.store.put(i.guild_id, "registration_reminder", hours or None)
        await i.response.send_message(
            f"⏰ {hours} saat yanıt almayan başvurular kayıt ekibine hatırlatılacak."
            if hours
            else "Başvuru hatırlatması kapatıldı.",
            ephemeral=True,
        )


# Kayıt için yapılacak değişiklikleri önce gösteren, onayla uygulayan kurulum ekranıdır.
# Kullanan: cogs.controls.Controls.setup_registration.
# Temel sınıf: View.
class SetupWizard(View):
    # Rol, kanal ve izinleri inceleyip hazır, eksik ve sorunlu kısımları kartta listeler. Sorun
    # varken kurma düğmesini kapatır.
    # Kullandığı: discover, SetupWizard.cards, services.registration.nick_template,
    # services.registration.registration_nick, permissions ve 6 yer daha.
    def __init__(self, i):
        super().__init__(timeout=SETTINGS)
        g = i.guild
        bot = i.client
        roles, channels, category = discover(bot, g)
        self.auto = (
            bot.store.get(
                g.id, "registration_guest", "0" if bot.store.get(g.id, "registration") else "1"
            )
            != "0"
        )
        self.gid = g.id
        if bot.store.get(g.id, "arrival_cards"):
            self.cards.label = "Giriş-çıkış logunu kapat"
        self.card = discord.Embed(title="📝 Kayıt merkezi · Kurulum denetimi", color=ACCENT)
        template = nick_template(bot.store, g.id)
        preview = registration_nick(template, "Mert", 24)
        self.card.add_field(
            name="🏷️ Onay sonrası takma ad",
            value=f"`{template}` → **{discord.utils.escape_markdown(preview)}**",
            inline=False,
        )
        self.card.description = (
            "Henüz değişiklik yapılmadı. Eksikler oluşturulur, mevcut kanallar taşınmaz."
        )
        self.card.add_field(
            name="🏷️ Rol sırası · üstten alta",
            value="\n".join(
                (f"✅ {r.mention}" if r else f"🆕 {name} · oluştur")
                for name, r in zip(ROLES, roles)
            ),
            inline=False,
        )
        lines = []
        for idx, (name, ch) in enumerate(zip(CHANNELS, channels)):
            status = "＋ oluştur"
            if ch:
                try:
                    status = (
                        "izinleri onar"
                        if not all(roles) or permissions(g, roles, idx, ch) != ch.overwrites
                        else "hazır"
                    )
                except Denied:
                    status = "ek erişimi denetle"
            flag = {"hazır": "✅", "izinleri onar": "🛠️", "ek erişimi denetle": "⚠️"}.get(
                status, "🆕"
            )
            lines.append(f"{flag} {ch.mention if ch else name} · {status}")
        if (
            roles[1]
            and channels[1]
            and not roles[1].mentionable
            and not channels[1].permissions_for(g.me).mention_everyone
        ):
            lines.append(
                "⚠️ Kayıt Yetkilisi etiketi bildirim göndermeyebilir. Botun kayıt-işlemleri kanalındaki rol etiketleme iznini kontrol et."
            )
        if not all(channels):
            lines.append("Kategori · " + (category.name if category else "＋ Kayıt oluştur"))
        self.card.add_field(name="📋 Kayıt kanalları", value="\n".join(lines), inline=False)
        self.card.add_field(
            name="🔐 Uygulanacak izinler",
            value="Kurallar ve başvuru geçmişi @everyone erişimine açılır. Başvuru Üye rolüne gizli. İkisi de üyeler için salt okunur. İnceleme ve sonuçlar moderatöre, kayıt yetkilisine ve bota açık. Yönetici ve denetim kaydı rollerinin mevcut erişimi korunur.",
            inline=False,
        )
        if roles[-1] and roles[-1].name == "Ziyaretçi":
            self.card.add_field(name="Rol adı", value="Ziyaretçi → Kayıtsız")
        if not bot.intents.members:
            self.auto = False
            self.toggle.disabled = True
            self.card.add_field(
                name="Otomatik rol kapalı",
                value="Server Members Intent ve ENABLE_EVENTS=1 gerekli.",
            )
        self.label()
        try:
            self.snapshot = inspect(bot, g, roles, channels), getattr(category, "id", None)
        except Denied as exc:
            self.run.disabled = True
            self.card.color = RED
            self.card.add_field(name="⚠️ Önce düzelt", value=str(exc), inline=False)
        self.card.set_author(name=heading("Kayıt", "/kayıtkur"))
        self.card.set_footer(text="Yalnız sunucu sahibi · Paneli yayımlamak ayrı bir adımdır.")

    # Otomatik kayıtsız rolü düğmesinin yazısını günceller.
    # Çağıran: SetupWizard, SetupWizard.toggle.
    # Kullandığı: SetupWizard.toggle.
    def label(self):
        self.toggle.label = "Yeni gelenlere Kayıtsız · " + ("Açık" if self.auto else "Kapalı")

    # Her düğmede kurucu yetkisini, modülü ve sunucuyu denetler.
    # Çağıran: her tıklamadan önce discord.py.
    # Kullandığı: core.permissions.access, cogs.hub.module.
    async def interaction_check(self, i):
        access(i, True)
        module(i, "registration")
        return i.guild_id == self.gid

    # Takma ad şablonu formunu açar.
    # Çağıran: düğmeye basılması.
    # Kullandığı: core.permissions.access, NickEditor.
    @discord.ui.button(label="Takma adı düzenle", emoji="🏷️", row=1)
    async def edit_nick(self, i, button):
        access(i, True)
        await i.response.send_modal(screen_modal(self, NickEditor(i, self)))

    # Onay özel mesajı formunu açar.
    # Çağıran: düğmeye basılması.
    # Kullandığı: WelcomeDM.
    @discord.ui.button(label="Onay DM’si", emoji="✉️", row=1)
    async def edit_dm(self, i, button):
        await i.response.send_modal(screen_modal(self, WelcomeDM(i)))

    # Başvuru hatırlatma süresi formunu açar.
    # Çağıran: düğmeye basılması.
    # Kullandığı: ReminderForm.
    @discord.ui.button(label="Hatırlatma", emoji="⏰", row=1)
    async def reminder(self, i, button):
        await i.response.send_modal(screen_modal(self, ReminderForm(i)))

    # Giriş ve çıkış kartı kanalını bağlar, yoksa özel kanal oluşturur. Kapatınca kanalı ve eski
    # kayıtları silmez.
    # Çağıran: düğmeye basılması, cogs.profile.ProfileView.select, SetupWizard.
    # Kullandığı: core.permissions.access, database.store.Denied, core.audit.destination,
    # core.audit.usable.
    @discord.ui.button(label="Giriş-çıkış logunu aç", emoji="📸", row=1)
    async def cards(self, i, button):
        await i.response.defer()
        g = i.guild
        bot = i.client
        async with bot.get_cog("Registration").registry.locks[g.id, 0]:
            access(i, True)
            if bot.store.get(g.id, "arrival_cards"):
                bot.store.put(g.id, "arrival_cards", None)
                text = "Kartlar kapatıldı. Mevcut kanal ve kayıtlar korunuyor."
                button.label = "Giriş-çıkış logunu aç"
            else:
                name = "giriş-çıkış-log"
                channels = [ch for ch in g.text_channels if ch.name == name]
                if len(channels) > 1:
                    raise Denied("Aynı isimde birden fazla giriş-çıkış-log kanalı var.")
                if channels:
                    channel = channels[0]
                else:
                    source, _ = destination(bot, g, "member")
                    overwrites = (
                        source.overwrites
                        if source
                        else {
                            g.default_role: discord.PermissionOverwrite(view_channel=False),
                            g.me: discord.PermissionOverwrite(
                                view_channel=True,
                                send_messages=True,
                                attach_files=True,
                                embed_links=True,
                            ),
                        }
                    )
                    channel = await g.create_text_channel(
                        name,
                        category=source.category if source else None,
                        overwrites=overwrites,
                        reason=REASON,
                    )
                if (
                    not usable(channel, g, bot.store)
                    or not channel.permissions_for(g.me).attach_files
                ):
                    raise Denied(
                        "Kanalı yetkililere özel yap ve bota mesaj, bağlantı ve dosya gönderme izinlerini ver."
                    )
                bot.store.put(g.id, "arrival_cards", channel.id)
                button.label = "Giriş-çıkış logunu kapat"
                text = f"Kartlar {channel.mention} kanalına gönderilecek."
            await i.followup.send(text, ephemeral=True)
            await i.edit_original_response(view=self)

    # Video kanalında yalnızca medya paylaşma kuralını message_media.configure ile kurar.
    # Çağıran: düğmeye basılması.
    # Kullandığı: services.message_media.configure.
    @discord.ui.button(label="🤪 editli-videolar · Medya kuralını kur", row=2)
    async def media_rule(self, i, button):
        from services.message_media import configure

        await i.response.defer(ephemeral=True, thinking=True)
        await configure(i)
        await i.followup.send(
            "Üye rolü medya yükleyebilir ve tepki verebilir. Metin ve açıklamalı dosyalar silinir.",
            ephemeral=True,
        )

    # Karşılama ve veda düzenleyicisini açar.
    # Çağıran: düğmeye basılması.
    # Kullandığı: cogs.welcome_editor.Center.
    @discord.ui.button(label="👋 Karşılama merkezi", row=2)
    async def welcome_center(self, i, button):
        from cogs.welcome_editor import Center

        await personal(i, "Karşılama ve Veda Merkezi", view=Center(), seconds=SETTINGS)

    # Yeni gelene kayıtsız rolü verme seçimini değiştirir, kaydı kurma anına bırakır.
    # Çağıran: düğmeye basılması, SetupWizard, SetupWizard.label, SetupWizard.run.
    # Kullandığı: SetupWizard.label.
    @discord.ui.button(emoji="🏷️", label="Otomatik rol")
    async def toggle(self, i, button):
        self.auto = not self.auto
        self.label()
        await i.response.edit_message(view=self)

    # Durumun kart gösterildiğinden beri değişmediğini doğrulayıp kurulumu uygular. Ardından panel
    # yayımlama düğmesini gösterir.
    # Çağıran: düğmeye basılması, SetupWizard.
    # Kullandığı: core.permissions.access, cogs.hub.module, discover, inspect,
    # database.store.Denied ve 4 yer daha.
    @discord.ui.button(emoji="🛠️", label="Kur / Onar", style=discord.ButtonStyle.success)
    async def run(self, i, button):
        await i.response.defer(ephemeral=True)
        g = i.guild
        bot = i.client
        async with bot.get_cog("Registration").registry.locks[g.id, 0]:
            access(i, True)
            module(i, "registration")
            roles, channels, category = discover(bot, g)
            if (inspect(bot, g, roles, channels), getattr(category, "id", None)) != self.snapshot:
                raise Denied("Kurulum değişmiş. /kayıtkur ile yeniden denetle.")
            await apply(bot, g, roles, channels, category, self.auto)
            await personal(
                i,
                mode="original",
                seconds=SETTINGS,
                embed=discord.Embed(
                    title="✅ Kayıt ayarları doğrulandı",
                    description=f"Başvuru {channels[0].mention} · Kurallar {channels[3].mention}\nKuralları ekledikten sonra paneli yayımla.",
                    color=GREEN,
                ),
                view=PublishView(),
            )
        await audit_event(
            bot, g, "Kayıt kurulumu tamamlandı. " + self.toggle.label, "bot", actor_id=i.user.id
        )


# Kurulumdan sonraki ayrı yayımlama adımıdır. Kurucu önce kurallarını yazabilir.
# Kullanan: SetupWizard.run.
# Temel sınıf: View.
class PublishView(View):
    # Kayıt panelini yayımlar ve kanaldaki bağlantısını verir.
    # Çağıran: düğmeye basılması.
    # Kullandığı: core.permissions.access, cogs.hub.module, cogs.registration.publish_panel.
    @discord.ui.button(
        emoji="📣", label="Kayıt panelini yayımla", style=discord.ButtonStyle.primary
    )
    async def publish(self, i, button):
        g, _, _ = access(i, True)
        module(i, "registration")
        await i.response.defer(ephemeral=True)
        async with i.client.get_cog("Registration").registry.locks[g.id, 0]:
            message = await publish_panel(i.client, g)
        await personal(
            i,
            mode="original",
            content=f"✅ [Kayıt paneline git]({message.jump_url})",
            embed=None,
            seconds=INFO,
        )


# Kayıtsız rolünün başka kanalları açmadığını doğrular. Rol herkese kendiliğinden verildiği için bu
# denetim zorunludur. Sorunlu izinleri ve kanalları hata metninde adıyla gösterir.
# Çağıran: cogs.dashboard.Dashboard.perform, apply, assign_guest.
# Kullandığı: core.permissions.safe_role, core.audit_details.PERMISSIONS, database.store.Denied.
def check_guest(g, role, public_ids):
    """Otomatik verilen rol başka özel kanalları açmamalı."""
    safe_role(g, role)

    # Açık izinleri Türkçe adlarıyla virgülle sıralar.
    # Çağıran: check_guest.
    def names(perms):
        return ", ".join(PERMISSIONS.get(key, key) for key, active in perms if active)

    problems = []
    if role.permissions.value:
        problems.append("Rolün kendisi · " + names(role.permissions))
    for ch in g.channels:
        if ch.id in public_ids:
            continue
        allow = ch.overwrites_for(role).pair()[0]
        # @everyone kanalda aynı izne zaten sahipse rol yeni bir erişim açmaz. Karşılama kanalının
        # görünürlük ayarı da Kayıtsız rolüne böyle izin yazar.
        if allow.value:
            extra = discord.Permissions(allow.value & ~ch.permissions_for(g.default_role).value)
            if extra.value:
                # Web paneli kanal etiketlerini çözmediği için kanalın adını yaz.
                kind = "kategorisi" if isinstance(ch, discord.CategoryChannel) else "kanalı"
                problems.append(f"{ch.name} {kind} · {names(extra)}")
    if problems:
        more = len(problems) - 10
        raise Denied(
            f"{role.name} rolü yeni gelenlere otomatik verileceği için ek izin taşımamalı. "
            "Şu izinleri kaldır veya otomatik rol seçeneğini kapat:\n"
            + "\n".join("• " + line for line in problems[:10])
            + (f"\n• ve {more} yer daha" if more > 0 else "")
        )


# Yeni katılan üyeye kayıtsız rolünü verir. Onaylı üyeye ve yetkiliye dokunmaz, sorun olursa loga
# bildirir.
# Çağıran: cogs.welcome.Welcome.welcome_member.
# Kullandığı: cogs.hub.enabled, services.registration.config,
# services.registration.registration_roles, check_guest, database.store.Denied ve 1 yer daha.
async def assign_guest(bot, member):
    from cogs.hub import enabled

    g = member.guild
    rid = bot.store.get(g.id, "registration_guest", "0")
    if (
        rid == "0"
        or member.id == g.owner_id
        or member.bot
        or not enabled(bot.store, g.id, "registration")
    ):
        return
    try:
        cfg = config(bot, g)
        approved, guest, staff = registration_roles(bot, g)
        if str(guest.id) != rid or any(
            member.get_role(role.id) for role in (approved, guest, staff)
        ):
            return
        check_guest(g, guest, {cfg.public, cfg.rules})
        await member.add_roles(guest, reason="Kayıt öncesi Kayıtsız rolü")
    except (Denied, discord.HTTPException):
        await audit_event(
            bot,
            g,
            "Kayıtsız rolü verilemedi. /kayıtkur ile izinleri denetle.",
            "role",
            fields=[("Üye", member.mention)],
        )
