"""Log kartları ve kategoriye göre kanal yönlendirme."""

import asyncio
import io
import logging

import discord

from core.config import BOT_NAME, VERSION
from core.presentation import GROUPS, heading, progress
from core.screens import ERROR, SETTINGS, SUCCESS, personal
from core.security import permissions_card, redact
from core.ui import confirm

ROUTES = {
    "support": ("🎫", "Destek", 0x26BD96, "Talep açma, yönetme ve kapatma"),
    "server": ("🔧", "Sunucu", 0xE7B149, "Kanal, emoji, webhook ve yetkili işlemleri"),
    "member": ("👥", "Üyeler", 0x37BF93, "Katılım, ayrılma, yeni hesap ve üye onayı"),
    "moderation": ("🛡️", "Moderasyon", 0xEE705C, "Ceza, koruma ve kanal yönetimi"),
    "message": ("💬", "Mesajlar", 0x569BFF, "Silme, düzenleme ve toplu temizlik"),
    "color": ("🎨", "Renkler", 0xFF90BC, "İsim renkleri, kayıt tercihleri ve palet işlemleri"),
    "role": ("🏷️", "Roller", 0xAD85F5, "Üyelerin aldığı ve bıraktığı roller"),
    "voice": ("🎧", "Ses", 0x2FCAC7, "Odaya katılma, geçiş ve ayrılma"),
    "invite": ("🔗", "Davetler", 0xF6AC4C, "Oluşturma, silme ve katılım tahmini"),
    "bot": ("🤖", "Bot", 0x7284EA, "Bağlantı, kesinti süresi, ayar değişiklikleri ve hatalar"),
}


LOG_NAMES = {
    "message": "mesaj-log",
    "member": "üye-log",
    "voice": "ses-log",
    "moderation": "moderasyon-log",
    "role": "rol-log",
    "color": "renk-log",
    "invite": "davet-log",
    "bot": "bot-log",
    "support": "ticket-log",
    "server": "sunucu-log",
}


def missing_routes(bot, guild):
    """Sadece benzersiz, özel ve henüz ayarlanmamış hedefleri öner."""
    found = {}
    for kind, name in LOG_NAMES.items():
        # Kullanıcının kapattığı türleri ve mevcut ortak kanalı koru.
        value = bot.store.get(guild.id, "log:" + kind)
        if value is None:
            value = bot.store.get(guild.id, "log")
        if value is not None and (value == "0" or guild.get_channel(int(value)) is not None):
            continue
        candidates = [
            ch
            for ch in guild.text_channels
            if ch.category and ch.category.name.lower() == "loglar" and ch.name == name
        ]
        if len(candidates) == 1 and usable(candidates[0], guild, bot.store):
            found[kind] = candidates[0].id
    return found


def usable(channel, guild, store, *, member=None):
    """Kanalın log için kullanılabilirliğini denetle."""
    member = member or guild.me
    if not isinstance(channel, discord.TextChannel) or channel.guild.id != guild.id or not member:
        return False
    perms = channel.permissions_for(member)
    if not (perms.view_channel and perms.send_messages and perms.embed_links):
        return False
    if channel.permissions_for(guild.default_role).view_channel:
        return False
    roles = store.roles(guild.id)
    for subject, overwrite in channel.overwrites.items():
        if (
            not isinstance(subject, discord.Role)
            and overwrite.view_channel
            and subject.id not in (guild.owner_id, member.id)
        ):
            return False
    for role in guild.roles:
        if (role.tags and role.tags.bot_id == member.id) or (roles and role.id == roles[0]):
            continue
        if channel.permissions_for(role).view_channel and not (
            role.permissions.administrator or role.permissions.view_audit_log
        ):
            return False
    return True


def destination(bot, guild, kind):
    """Kayıt türüne göre hedef kanalı seç."""
    value = bot.store.get(guild.id, f"log:{kind}")
    if value is None:
        value = bot.store.get(guild.id, "log")
    if not value or value == "0":
        return None, "Kapalı"
    channel = guild.get_channel(int(value))
    if not channel:
        return None, "Kanal bulunamadı"
    if not usable(channel, guild, bot.store):
        return None, "İzinleri kontrol et"
    return channel, channel.mention


def profile(user_id):
    """Kimlik varsa profil bağlantısı oluştur, yoksa belirsizliği göster."""
    if not user_id:
        return "Belirlenemedi"
    return f"<@{user_id}>\n[Profili aç](https://discord.com/users/{user_id}) · `{user_id}`"


# Alan adları veri kaynağında sade kalır. Görsel vurgular yalnızca Discord çıktısına eklenir.
FIELD_LABELS = {
    "Açan": "👤 Talebi açan",
    "Sorumlu": "🛠️ Sorumlu",
    "Kategori": "📂 Kategori",
    "Kapanış nedeni": "📝 Kapanış nedeni",
    "Açık kaldığı süre": "⏱️ Açık kaldığı süre",
    "Giriş": "📥 Giriş",
    "Çıkış": "📤 Çıkış",
    "Katılan": "👤 Katılan",
    "Olası davet eden": "🔗 Olası davet eden",
    "Davet istatistiği": "📊 Davet istatistiği",
    "Denetim kaydı": "🗂️ Denetim kaydı",
    "İşlem zamanı": "📅 İşlem zamanı",
    "Silinen metin": "💬 Silinen mesajın içeriği",
    "Önce": "↩️ Önce",
    "Sonra": "↪️ Sonra",
    "Gerekçe": "📝 Gerekçe",
    "Süre": "⏱️ Süre",
    "Bitiş": "⏰ Bitiş",
    "Hesap açılışı": "📅 Hesap açılışı",
    "Sunucuya katılım": "📥 Sunucuya katılım",
    "Kayıt durumu": "📋 Kayıt durumu",
    "Katılım kaynağı": "🔗 Katılım kaynağı",
    "Oda süreleri": "🎧 Oda süreleri",
    "Değişiklikler": "🔎 Değişiklikler",
    "Gönderim": "📅 Gönderim",
    "Mesajın yaşı": "⏱️ Mesajın yaşı",
    "Log zamanı": "🕒 Kayıt zamanı",
    "Hedef": "🎯 Hedef",
    "Sonuç": "📋 Sonuç",
    "İşlem numarası": "🗂️ İşlem numarası",
    "İşlem kanalı": "📍 İşlem kanalı",
    "Kaydeden": "🛡️ Kaydeden",
    "Üye": "👤 Üye",
    "Hesap": "👤 Hesap",
}


async def audit_event(
    bot,
    guild,
    text,
    kind="moderation",
    *,
    actor_id=None,
    fields=(),
    title=None,
    color=None,
    url=None,
    thumbnail=None,
    source_id=None,
    counter_id=None,
    message_user=None,
    subject_id=None,
    original_id=None,
    case_id=None,
    bulk_text=None,
    media=(),
    event_time=None,
):
    """Olayı ilgili log kanalına gönder."""
    if guild.id not in bot.allowed:
        return
    from core.log_filters import MuteButton, muted

    options = {}
    if (source_id and kind in ("message", "invite", "server")) or counter_id:
        if source_id and muted(bot.store, guild.id, kind, source_id):
            return
        view = discord.ui.View(timeout=None)
        view.add_item(
            MuteButton("counter", counter_id) if counter_id else MuteButton(kind, source_id)
        )
        options["view"] = view
    channel, _ = destination(bot, guild, kind)
    if not channel:
        return
    versions = []
    if kind == "message" and original_id and source_id:
        from core.log_cache import history

        versions = history(bot, guild, source_id, original_id)
    if subject_id and kind in ("moderation", "message", "member", "role", "voice"):
        from core.log_buttons import add_actions

        if "view" not in options:
            options["view"] = discord.ui.View(timeout=600)
        add_actions(
            options["view"], subject_id, case_id, original_id, source_id, url, bool(versions)
        )
    icon, label, color_default, _ = ROUTES[kind]
    now = event_time or discord.utils.utcnow()
    stamp = int(now.timestamp())
    embed = discord.Embed(
        title=redact(f"{icon}  {title or label}")[:256],
        description=redact(text)[:3000] or None,
        color=color or color_default,
        url=url,
        timestamp=now,
    )
    name = getattr(guild, "name", None) or "Sunucu"
    embed.set_author(
        name=f"{name}  /  {label}"[:256],
        icon_url=str(guild.icon.url) if getattr(guild, "icon", None) else None,
    )
    embed.set_footer(text=f"{BOT_NAME} v{VERSION}  ·  Sunucu {guild.id}")
    rows = []
    if actor_id:
        rows.append(("İşlemi yapan", profile(actor_id)))
        actor = guild.get_member(actor_id) if hasattr(guild, "get_member") else None
        if actor:
            embed.set_author(
                name=f"{actor.display_name}  ·  {label}"[:256],
                icon_url=str(actor.display_avatar.url),
                url=f"https://discord.com/users/{actor_id}",
            )
            if not thumbnail:
                thumbnail = str(actor.display_avatar.url)
    if not thumbnail and getattr(guild, "icon", None):
        thumbnail = str(guild.icon.url)
    if thumbnail:
        embed.set_thumbnail(url=thumbnail)
    compact = kind == "message" and message_user is not None
    if compact:
        rows.clear()
        avatar = getattr(getattr(message_user, "display_avatar", None), "url", None)
        username = getattr(message_user, "display_name", None) or "Kullanıcı"
        embed.set_author(name=redact(f"{username} · {title}")[:256], icon_url=avatar)
        embed.title = None
        if avatar:
            embed.set_thumbnail(url=avatar)
        embed.set_footer(text=f"{BOT_NAME} · Mesaj kaydı")
    if kind == "message" and original_id and source_id and len(versions) > 1:
        embed.set_footer(
            text=f"{BOT_NAME} · Son {len(versions)} sürüm · {len(versions) - 1} gözlenen değişiklik"
        )
    transcript = None
    if bulk_text and kind == "message":
        if channel.permissions_for(guild.me).attach_files:
            transcript = bulk_text.encode()
            rows.append(("Döküm", "mesaj.txt · Erişilebilen mesajlar"))
        else:
            rows.append(("Döküm", "Dosya ekleme izni gerekli."))
    if kind == "message":
        # Kart sınırını aşan düzenlemelerde iki sürümü de koru.
        bodies = [(k, v) for k, v in fields if k in ("Silinen metin", "Önce", "Sonra")]
        escaped = {k: redact(v).replace("`", "`\u200b") for k, v in bodies}
        oversized = sum(map(len, escaped.values())) > 4500
        if oversized:
            if channel.permissions_for(guild.me).attach_files:
                transcript = "\n\n".join(f"{k}\n{redact(v)}" for k, v in bodies).encode()
                rows.append(("Tam metin", "mesaj.txt ekinde"))
            else:
                rows.append(
                    ("Tam metin", "Dosya ekleme izni eksik · yalnızca ilk bölüm gösteriliyor.")
                )
        for k, v in fields:
            if (k, v) in bodies:
                v = escaped[k]
                if oversized:
                    v = v[:990] + "…" if len(v) > 990 else v
                rows.extend((k, v[i : i + 1000]) for i in range(0, len(v), 1000))
            else:
                rows.append((k, v))
    else:
        rows.extend(fields)
    if kind == "message":
        rows.sort(key=lambda pair: pair[0] not in ("Silinen metin", "Önce", "Sonra"))
    if kind == "bot":
        rows.append(("Sürüm", f"v{VERSION}"))
        delay = getattr(bot, "latency", None)
        if isinstance(delay, (float, int)) and 0 <= delay < 3600:
            rows.append(("Gateway gecikmesi", f"{delay * 1000:.0f} ms"))
    if not compact:
        rows.append(("Log zamanı", f"<t:{stamp}:D> · <t:{stamp}:T> · <t:{stamp}:R>"))
    # Uzun dökümler diğer alanların ve zaman bilgisinin kaybolmasına yol açmasın.
    if len(rows) > 25:
        rows = rows[:23] + [("Özet", f"{len(rows) - 24} ek alan sığmadı."), rows[-1]]
    for index, (key, value) in enumerate(rows):
        key = redact(str(key))[:100] or "Detay"
        heading = FIELD_LABELS.get(key, key)
        if kind == "message":
            heading = {"Önce": "↩️ Eski mesaj", "Sonra": "↪️ Yeni mesaj"}.get(key, heading)
        value = redact(str(value)) or "—"
        room = min(
            1024,
            5950
            - len(embed)
            - len(heading)
            - sum(min(len(str(n)), 100) + 48 for n, _ in rows[index + 1 :]),
        )
        if room < 1:
            break
        if kind == "message" and key in ("Silinen metin", "Önce", "Sonra"):
            if room < 9:
                break
            if len(value) > room - 8:
                value = value[: room - 9] + "…"
            value = f"```\n{value}\n```"
        elif len(value) > room:
            value = value[: room - 1] + "…"
        embed.add_field(
            name=heading,
            value=value,
            inline=not compact
            and len(value) < 160
            and key
            not in {
                "Oda geçişi",
                "Silinen metin",
                "İçerik",
                "Log zamanı",
                "Gerekçe",
                "Roller",
                "Önce",
                "Sonra",
                "Değişiklikler",
                "Oda süreleri",
                "Devamı",
                "📍 Konum",
                "Katılım kaynağı",
                "Gönderim",
            },
        )
    if kind == "message" and "Önce" in dict(fields) and "Sonra" in dict(fields):
        old, new = dict(fields)["Önce"], dict(fields)["Sonra"]
        if old != "Önceki metin önbellekte yok." and len(old) + len(new) < 650:
            import difflib

            lines = [
                line
                for line in difflib.ndiff(old.splitlines(), new.splitlines())
                if line.startswith(("- ", "+ "))
            ]
            delta = "\n".join(lines).replace(chr(96), "ˋ")
            if delta and len(delta) < 990 and len(embed) + len(delta) < 5900:
                embed.add_field(
                    name="🔍 Değişen satırlar", value=f"```diff\n{delta}\n```", inline=False
                )
    if media:
        if channel.permissions_for(guild.me).attach_files:
            first = next(
                (
                    name
                    for name, _ in media
                    if name.endswith((".jpg", ".jpeg", ".webp", ".png", ".gif"))
                ),
                None,
            )
            if first:
                embed.set_image(url="attachment://" + first)
        else:
            media = ()
            if len(embed.fields) < 25 and len(embed) < 5800:
                embed.add_field(name="Ekler", value="Dosya ekleme izni gerekli.")
    # 429 kesin ret. Belirsiz ağ hatalarında ikinci bir kart göndermeyelim.
    for attempt in range(2):
        try:
            if media:
                options["files"] = [
                    discord.File(io.BytesIO(raw), filename=name) for name, raw in media
                ]
                if transcript:
                    options["files"].append(
                        discord.File(io.BytesIO(transcript), filename="mesaj.txt")
                    )
            elif transcript:
                options["file"] = discord.File(io.BytesIO(transcript), filename="mesaj.txt")
            sent = await channel.send(
                embed=embed, allowed_mentions=discord.AllowedMentions.none(), **options
            )
            break
        except (discord.HTTPException, OSError) as exc:
            status = getattr(exc, "status", None)
            if media and not attempt and status in (400, 413):
                options.pop("files", None)
                media = ()
                embed.set_image(url=None)
                embed.set_footer(text="Medya Discord tarafından kabul edilmedi.")
                continue
            if status == 429 and not attempt:
                try:
                    delay = float(exc.response.headers.get("Retry-After", "inf"))
                except (ValueError, TypeError):
                    delay = float("inf")
                if 0 < delay <= 30:
                    await asyncio.sleep(delay)
                    continue
            with bot.store.db:
                bot.store.db.execute(
                    "INSERT INTO hb_failures(guild,kind,status) VALUES(?,?,?)",
                    (guild.id, kind, status),
                )
            logging.getLogger(__name__).warning(
                "Kayıt gönderilemedi: sunucu=%s kanal=%s tür=%s hata=%s HTTP=%s kod=%s",
                guild.id,
                channel.id,
                kind,
                type(exc).__name__,
                status,
                getattr(exc, "code", None),
            )
            return
    if isinstance(sent.id, int):
        with bot.store.db:
            bot.store.db.execute(
                "INSERT OR IGNORE INTO audit_index(guild,kind,actor,channel,message) VALUES(?,?,?,?,?)",
                (guild.id, kind, actor_id, channel.id, sent.id),
            )
            bot.store.db.execute(
                "INSERT OR IGNORE INTO log_detail(message,guild,subject,source,original,title) VALUES(?,?,?,?,?,?)",
                (
                    sent.id,
                    guild.id,
                    subject_id,
                    source_id,
                    original_id,
                    redact(title or label)[:100],
                ),
            )
    return sent


def dashboard(bot, guild, kind=None):
    """Log ayarlarını özetleyen kartı hazırla."""
    store = bot.store
    lines = {}
    active = broken = 0
    for key, (icon, label, _, _) in ROUTES.items():
        channel, status = destination(bot, guild, key)
        flag = "✅" if channel else "⚪" if status == "Kapalı" else "⚠️"
        active += int(bool(channel))
        broken += int(not channel and status != "Kapalı")
        lines[key] = f"{icon} **{label}**  {flag} {status}"
    panel = discord.Embed(title="⚙️  Sunucu yönetimi", color=GROUPS["owner"][2])
    panel.set_author(
        name=heading("Yönetim", guild.name),
        icon_url=str(guild.icon.url) if getattr(guild, "icon", None) else None,
    )
    panel.timestamp = discord.utils.utcnow()
    panel.description = "✅ Bağlı   ·   ⚪ Kapalı   ·   ⚠️ Kontrol gerekli"
    roles = store.roles(guild.id)
    lobby = store.get(guild.id, "lobby")
    panel.add_field(
        name="🛠️  Yetkilendirme",
        value=f"<@&{roles[0]}> · <@&{roles[1]}>" if roles else "/kurulum gerekli",
        inline=False,
    )
    panel.add_field(
        name="🛡️  Koruma", value="Açık" if store.get(guild.id, "protect") == "1" else "Kapalı"
    )
    panel.add_field(
        name="🚨  Acil durum", value="Açık" if store.get(guild.id, "emergency") else "Kapalı"
    )
    panel.add_field(name="🎙️  Oda girişi", value=f"<#{lobby}>" if lobby else "Kapalı")
    for section, keys in [
        ("🛡️ Denetim", ("moderation", "server", "message", "bot", "support")),
        ("👥 Topluluk", ("member", "invite", "voice", "role", "color")),
    ]:
        if not kind:
            panel.add_field(name=section, value="\n".join(lines[k] for k in keys))
    enabled = store.get(guild.id, "log_preview") == "1"
    panel.add_field(
        name="💬 Mesaj metni",
        value=("Açık · özel kanallar dahil" if enabled else "Kapalı · Mesajlar menüsünden aç")
        + "\nNSFW içerik göster · "
        + ("Açık" if enabled and store.get(guild.id, "log_preview_nsfw") == "1" else "Kapalı"),
        inline=False,
    )
    if kind:
        icon, label, _, hint = ROUTES[kind]
        panel.title = f"{icon}  {label}  ·  {list(ROUTES).index(kind) + 1}/{len(ROUTES)}"
        panel.description = f"{lines[kind]}\n\n{panel.description}"
        if kind in ("member", "invite"):
            if not getattr(getattr(bot, "intents", None), "members", False):
                hint += "\n⚠️ Üye olayları kapalı. Server Members Intent ve ENABLE_EVENTS ayarlarını kontrol et."
            if store.get(guild.id, "track") == "0" or store.get(guild.id, "module:invites") == "0":
                hint += "\nDavet izleme kapalı. Davet modülünü ve /davetayar ayarını kontrol et."
            elif not getattr(getattr(guild.me, "guild_permissions", None), "manage_guild", False):
                hint += "\n⚠️ Davet sayaçları için Sunucuyu Yönet izni gerekiyor."
        panel.add_field(
            name=f"{icon}  {label} seçildi",
            value=hint + "\nYeni kanal seçildiği anda kaydedilir.",
            inline=False,
        )
    from core.log_filters import COUNTER, rules

    panel.add_field(
        name="🔕 Log filtreleri",
        value=f"{len(rules(store, guild.id))} kanal filtresi · Otomatik sayaç logları "
        + ("açık" if store.get(guild.id, COUNTER) == "1" else "sessiz"),
        inline=False,
    )
    from database.logbook import day_start

    if not kind:
        panel.title = "📋 Log merkezi"
        if broken:
            panel.color = 0xFFB547
        today = store.db.execute(
            "SELECT count(*) FROM audit_index WHERE guild=? AND created>=?",
            (guild.id, int(day_start().timestamp())),
        ).fetchone()[0]
        panel.description = f"`{progress(active, len(lines))}`  **{active}/{len(lines)}** bağlı  ·  ⚪ **{len(lines) - active - broken}** kapalı  ·  ⚠️ **{broken}** kontrol gerekli\n📊 Bugün **{today}** kayıt  ·  🔍 /logara"
    hour = int(store.get(guild.id, "log_hour", -1))
    cache = "Açık" if store.get(guild.id, "log_cache") == "1" else "Kapalı"
    schedule = f"{hour:02}:00 TSİ" if hour >= 0 else "Kapalı"
    panel.add_field(
        name="🗄️ Kalıcı önbellek", value=f"{cache} · 7 gün · 100.000 sürüm\n/log önbellek"
    )
    panel.add_field(name="📅 Günlük rapor", value=f"{schedule} · Bot kanalı\n/log rapor_saati")
    panel.set_footer(text=f"{BOT_NAME}   /   Yalnızca kurucu   •   {SETTINGS // 60} dakika")
    return panel


class SettingsView(discord.ui.View):
    def __init__(self, kind=None):
        """Seçili log türüyle ayar panelini aç."""
        super().__init__(timeout=300)
        self.kind = kind
        menu = discord.ui.Select(
            row=0,
            placeholder="Kayıt türünü seç",
            options=[
                discord.SelectOption(
                    value=key, label=label, emoji=icon, description=hint, default=key == kind
                )
                for key, (icon, label, _, hint) in ROUTES.items()
            ],
        )

        async def select(interaction):
            """Seçilen kayıt türüne geç."""
            await self.redraw(interaction, menu.values[0])

        menu.callback = select
        self.add_item(menu)
        if kind:
            picker = discord.ui.ChannelSelect(
                row=1,
                placeholder="Yeni kayıt kanalını seç",
                channel_types=[discord.ChannelType.text],
            )

            async def assign(interaction):
                """Seçilen kanalı log hedefine ata."""
                channel = interaction.guild.get_channel(picker.values[0].id)
                if not usable(channel, interaction.guild, interaction.client.store):
                    return await personal(
                        interaction,
                        "Kanal yetkililere özel olmalı. Botun görüntüleme, mesaj ve bağlantı yerleştirme izinlerini kontrol et.",
                        seconds=ERROR,
                    )
                await self.save(interaction, channel.id)

            picker.callback = assign
            self.add_item(picker)
        if not kind:
            from cogs.integrations import display

            button = discord.ui.Button(
                label="Entegrasyonlar", emoji="📡", row=1, style=discord.ButtonStyle.primary
            )
            button.callback = display
            self.add_item(button)
        if kind == "message":
            button = discord.ui.Button(label="Mesaj metni · Aç / Kapat", row=3)
            button.callback = self.toggle_preview
            self.add_item(button)
            nsfw = discord.ui.Button(label="NSFW içerik göster · Aç / Kapat", row=3)
            nsfw.callback = self.toggle_nsfw
            self.add_item(nsfw)
        if kind == "color":
            button = discord.ui.Button(label="renk-log oluştur", emoji="🎨", row=3)
            button.callback = self.create_color_log
            self.add_item(button)
        keys = list(ROUTES)
        self.previous.disabled = not kind or kind == keys[0]
        self.forward.disabled = kind == keys[-1]
        self.overview.disabled = not kind
        self.disable_route.disabled = not kind
        self.test_route.disabled = not kind

    async def interaction_check(self, interaction):
        """Etkileşimi işleme almadan önce erişimi denetle."""
        if (
            interaction.guild_id not in interaction.client.allowed
            or interaction.user.id != interaction.guild.owner_id
        ):
            await personal(interaction, "Yalnızca sunucu sahibi kullanabilir.", seconds=ERROR)
            return False
        return True

    @discord.ui.button(label="İstatistikler", emoji="📊", row=4)
    async def stats(self, i, button):
        from core.log_center import report
        from database.logbook import day_start

        await personal(i, embed=report(i.client, i.guild, day_start()), seconds=SETTINGS)

    @discord.ui.button(label="Log filtreleri", emoji="🔎", row=3)
    async def filters(self, i, button):
        from core.log_filters import Filters

        view = Filters(i)
        await personal(i, embed=view.card, view=view, seconds=SETTINGS)

    async def create_color_log(self, i):
        bot, g = i.client, i.guild
        name = LOG_NAMES["color"]

        def exists():
            return any(ch.name == name for ch in g.text_channels)

        if exists():
            return await personal(
                i, "renk-log zaten var. Üstteki menüden kanalı seç.", seconds=ERROR
            )
        source, _ = destination(bot, g, "role")
        if not source:
            return await personal(
                i, "Önce Roller için yetkililere özel bir log kanalı seç.", seconds=ERROR
            )
        if not await confirm(
            i,
            f"{source.mention} kanalının izinleriyle aynı kategoride #renk-log oluşturulsun ve renk kayıtları buraya yönlendirilsin mi?",
        ):
            return
        if (
            g.owner_id != i.user.id
            or g.id not in bot.allowed
            or exists()
            or destination(bot, g, "role")[0] != source
        ):
            return await personal(
                i, "Ayarlar değişti. Paneli yenile.", mode="followup", seconds=ERROR
            )
        try:
            channel = await g.create_text_channel(
                name,
                category=source.category,
                overwrites=source.overwrites,
                reason="Kurucu onayıyla renk kayıtları",
            )
        except discord.HTTPException:
            return await personal(
                i,
                "Kanal oluşturulamadı. Kanal ve rol yönetimi izinlerini kontrol et.",
                mode="followup",
                seconds=ERROR,
            )
        if not usable(channel, g, bot.store):
            return await personal(
                i,
                "Kanal oluşturuldu ancak izin denetimi geçmedi. Log bağlanmadı.",
                mode="followup",
                seconds=ERROR,
            )
        bot.store.put(g.id, "log:color", channel.id)
        await personal(
            i,
            f"Renk kayıtları {channel.mention} kanalına bağlandı.",
            mode="followup",
            seconds=SUCCESS,
        )
        await audit_event(bot, g, "Renk kayıtları etkinleştirildi.", "color", actor_id=i.user.id)

    async def toggle_nsfw(self, i):
        await self.toggle_preview(i, nsfw=True)

    async def toggle_preview(self, i, *, nsfw=False):
        bot, g = i.client, i.guild
        key = "log_preview_nsfw" if nsfw else "log_preview"
        label = "NSFW mesaj metni" if nsfw else "Mesaj metni"
        enabled = bot.store.get(g.id, key) == "1"
        if nsfw and not enabled and bot.store.get(g.id, "log_preview") != "1":
            return await personal(i, "Önce Mesaj metni seçeneğini aç.", seconds=ERROR)
        if not enabled and (
            not bot.intents.message_content or not destination(bot, g, "message")[0]
        ):
            return await personal(
                i,
                "Önce Message Content Intent ve özel mesaj log kanalını kontrol et.",
                seconds=ERROR,
            )
        scope = "Yaş sınırlı kanalların" if nsfw else "Özel kanallar dahil sunucu kanallarının"
        prompt = (
            f"{label} kapatılsın mı? İlgili kalıcı önbellek kayıtları da silinir."
            if enabled
            else f"{scope} önbellekteki silinen ve düzenlenen mesajları tam metin olarak yetkili loguna gönderilir. Hassas bilgi filtresi her şeyi yakalayamaz. Onaylıyor musun?"
        )
        if not await confirm(i, prompt) or g.id not in bot.allowed or i.user.id != g.owner_id:
            return
        bot.store.put(g.id, key, 0 if enabled else 1)
        await personal(
            i,
            embed=dashboard(bot, g, "message"),
            view=SettingsView("message"),
            mode="followup",
            seconds=SETTINGS,
        )
        await audit_event(
            bot,
            g,
            label + " " + ("kapatıldı" if enabled else "açıldı"),
            "bot",
            actor_id=i.user.id,
        )

    @discord.ui.button(label="Önceki", emoji="◀️", row=4)
    async def previous(self, i, button):
        keys = list(ROUTES)
        await self.redraw(i, keys[max(0, keys.index(self.kind) - 1)] if self.kind else None)

    @discord.ui.button(label="Tüm loglar", emoji="📋", row=4)
    async def overview(self, i, button):
        await self.redraw(i, None)

    @discord.ui.button(label="Sonraki", emoji="▶️", row=4)
    async def forward(self, i, button):
        keys = [None, *ROUTES]
        await self.redraw(i, keys[min(len(keys) - 1, keys.index(self.kind) + 1)])

    async def redraw(self, interaction, kind):
        """Güncel yönlendirmeleri panelde göster."""
        await personal(
            interaction,
            embed=dashboard(interaction.client, interaction.guild, kind),
            view=SettingsView(kind),
            mode="edit",
            seconds=SETTINGS,
        )
        self.stop()

    async def save(self, interaction, value):
        """Log hedefini sunucu ayarlarına yaz."""
        interaction.client.store.put(interaction.guild_id, f"log:{self.kind}", value)
        await self.redraw(interaction, self.kind)
        await audit_event(
            interaction.client,
            interaction.guild,
            f"{ROUTES[self.kind][1]} kayıt ayarı değiştirildi.",
            "bot",
            actor_id=interaction.user.id,
        )

    @discord.ui.button(
        label="Bu kaydı kapat", emoji="⏸️", row=2, style=discord.ButtonStyle.secondary
    )
    async def disable_route(self, interaction, button):
        """Seçili yönlendirmeyi kapat."""
        if self.kind:
            await self.save(interaction, 0)

    @discord.ui.button(label="Test gönder", emoji="📨", row=2, style=discord.ButtonStyle.success)
    async def test_route(self, interaction, button):
        """Hedef kanala test kaydı gönder."""
        if not self.kind:
            return
        channel, status = destination(interaction.client, interaction.guild, self.kind)
        if not channel:
            return await personal(interaction, status, seconds=ERROR)
        await interaction.response.defer(ephemeral=True)
        sent = await audit_event(
            interaction.client,
            interaction.guild,
            "Kurucu tarafından başlatılan bağlantı testi.",
            self.kind,
            actor_id=interaction.user.id,
        )
        await personal(
            interaction,
            f"✅ Test gönderildi • {status}"
            if sent
            else "⚠️ Test gönderilemedi. Kanal izinlerini kontrol et.",
            mode="followup",
            seconds=SUCCESS if sent else ERROR,
        )

    @discord.ui.button(label="Eksik logları bağla", row=2, style=discord.ButtonStyle.secondary)
    async def connect_logs(self, interaction, button):
        """Log kanallarını yönlendirmelere bağla."""
        bot, guild = interaction.client, interaction.guild
        proposed = missing_routes(bot, guild)
        if not proposed:
            await personal(
                interaction,
                "Bağlanacak eksik hedef yok. Loglar kategorisindeki özel kanalları kontrol et. Kapattığın türleri menüden elle açabilirsin.",
                seconds=ERROR,
            )
            return
        preview = "\n".join(f"{ROUTES[k][1]} → <#{cid}>" for k, cid in proposed.items())
        if not await confirm(
            interaction, "Bu kayıtlar seçilen kanallara gönderilecek.\n" + preview
        ):
            return
        if (
            guild.id not in bot.allowed
            or guild.owner_id != interaction.user.id
            or proposed != missing_routes(bot, guild)
        ):
            await personal(
                interaction,
                "Ayarlar veya yetkiler değişti. /ayarlar ile yeniden kontrol et.",
                mode="followup",
                seconds=ERROR,
            )
            return
        with bot.store.db:
            bot.store.db.executemany(
                "INSERT OR REPLACE INTO preferences(guild,key,value) VALUES(?,?,?)",
                [(guild.id, "log:" + k, str(cid)) for k, cid in proposed.items()],
            )
        await personal(
            interaction,
            f"{len(proposed)} hedef bağlandı. Yenile → Mesajlar → Test gönder ile kontrol et.",
            mode="followup",
            seconds=SUCCESS,
        )
        await audit_event(
            bot,
            guild,
            "Kurucu kayıt hedeflerini bağladı.\n" + preview,
            "bot",
            actor_id=interaction.user.id,
        )

    @discord.ui.button(
        label="Yetki denetimi", emoji="🛡️", row=2, style=discord.ButtonStyle.secondary
    )
    async def inspect_permissions(
        self, interaction: discord.Interaction, button: discord.ui.Button
    ) -> None:
        """SettingsView.interaction_check yalnızca kurucunun erişimine izin verir."""
        await personal(
            interaction,
            embed=permissions_card(interaction.client, interaction.guild),
            seconds=SETTINGS,
        )

    @discord.ui.button(label="Yenile", emoji="🔄", row=2, style=discord.ButtonStyle.primary)
    async def refresh(self, interaction, button):
        """Log panelinin ana görünümünü yenile."""
        await self.redraw(interaction, None)
