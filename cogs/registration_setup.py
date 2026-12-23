"""Kurucuya değişiklikleri göster, yalnızca onaylanan kayıt kaynaklarını hazırla."""

import asyncio
import re

import discord

from cogs.hub import View, module
from cogs.registration import DEFAULT_DM, Form, publish_panel
from core.audit import audit_event, destination, usable
from core.permissions import access, safe_role
from core.presentation import heading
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


def find(items, name):
    # Emoji ile başlayan kanal adlarını da bul, benzer isimlerde tahmin yürütme.
    def key(text):
        return re.sub(r"^[\W_]+", "", text.lower().replace("̇", ""))

    matches = [obj for obj in items if key(obj.name) == key(name)]
    if len(matches) > 1:
        raise Denied(f"Birden fazla {name} var. Adları ayır veya rol ve kanalları elle seç.")
    return next(iter(matches), None)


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


class NickEditor(Form, title="Kayıt · Sunucu takma adı"):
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


class WelcomeDM(Form, title="Üyelik onayı · Özel mesaj"):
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

    async def on_submit(self, i):
        access(i, True)
        module(i, "registration")
        if i.guild_id != self.gid:
            raise Denied("Sunucu değişti.")
        i.client.store.put(self.gid, "approval_dm", self.body.value.strip() or None)
        await i.response.send_message("Onay mesajı kaydedildi.", ephemeral=True)


class ReminderForm(Form, title="Bekleyen başvuru hatırlatması"):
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


class SetupWizard(View):
    def __init__(self, i):
        super().__init__(timeout=180)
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

    def label(self):
        self.toggle.label = "Yeni gelenlere Kayıtsız · " + ("Açık" if self.auto else "Kapalı")

    async def interaction_check(self, i):
        access(i, True)
        module(i, "registration")
        return i.guild_id == self.gid

    @discord.ui.button(label="Takma adı düzenle", emoji="🏷️", row=1)
    async def edit_nick(self, i, button):
        access(i, True)
        await i.response.send_modal(NickEditor(i, self))

    @discord.ui.button(label="Onay DM’si", emoji="✉️", row=1)
    async def edit_dm(self, i, button):
        await i.response.send_modal(WelcomeDM(i))

    @discord.ui.button(label="Hatırlatma", emoji="⏰", row=1)
    async def reminder(self, i, button):
        await i.response.send_modal(ReminderForm(i))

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

    @discord.ui.button(label="🤪 editli-videolar · Medya kuralını kur", row=2)
    async def media_rule(self, i, button):
        from services.message_media import configure

        await i.response.defer(ephemeral=True, thinking=True)
        await configure(i)
        await i.followup.send(
            "Üye rolü medya yükleyebilir ve tepki verebilir. Metin ve açıklamalı dosyalar silinir.",
            ephemeral=True,
        )

    @discord.ui.button(label="👋 Karşılama merkezi", row=2)
    async def welcome_center(self, i, button):
        from cogs.welcome_editor import Center

        await i.response.send_message(
            "Karşılama ve Veda Merkezi", view=Center(timeout=300), ephemeral=True
        )

    @discord.ui.button(emoji="🏷️", label="Otomatik rol")
    async def toggle(self, i, button):
        self.auto = not self.auto
        self.label()
        await i.response.edit_message(view=self)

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
            self.stop()
            await i.edit_original_response(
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


class PublishView(View):
    @discord.ui.button(
        emoji="📣", label="Kayıt panelini yayımla", style=discord.ButtonStyle.primary
    )
    async def publish(self, i, button):
        g, _, _ = access(i, True)
        module(i, "registration")
        await i.response.defer(ephemeral=True)
        async with i.client.get_cog("Registration").registry.locks[g.id, 0]:
            message = await publish_panel(i.client, g)
        await i.edit_original_response(
            content=f"✅ [Kayıt paneline git]({message.jump_url})", embed=None, view=None
        )


def check_guest(g, role, public_ids):
    """Otomatik verilen rol başka özel kanalları açmamalı."""
    safe_role(g, role)
    if role.permissions.value or any(
        ch.id not in public_ids and ch.overwrites_for(role).pair()[0].value for ch in g.channels
    ):
        raise Denied("Otomatik Kayıtsız için ek izin taşımayan bir rol kullan veya seçeneği kapat.")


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
