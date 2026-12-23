"""Log kartları ve kategoriye göre kanal yönlendirme."""

import asyncio
import io
import logging

import discord

from core.config import BOT_NAME
from core.log_layout import FIELD_LABELS, footer, set_header, split_title, without_ids
from core.presentation import GROUPS, heading, progress
from core.screens import ERROR, SETTINGS, SUCCESS, personal
from core.security import permissions_card, redact
from core.theme import ACCENT, GOLD, GREEN, ORANGE, PURPLE
from core.ui import confirm

ROUTES = {
    "support": ("🎫", "Destek", GREEN, "Talep açma, yönetme ve kapatma"),
    "server": ("🔧", "Sunucu", ORANGE, "Kanal, emoji, webhook ve yetkili işlemleri"),
    "member": ("👥", "Üyeler", GREEN, "Katılım, ayrılma, yeni hesap ve üye onayı"),
    "moderation": ("🛡️", "Moderasyon", ACCENT, "Ceza, koruma ve kanal yönetimi"),
    "message": ("💬", "Mesajlar", ACCENT, "Silme, düzenleme ve toplu temizlik"),
    "color": ("🎨", "Renkler", PURPLE, "İsim renkleri, kayıt tercihleri ve palet işlemleri"),
    "role": ("🏷️", "Roller", PURPLE, "Üyelerin aldığı ve bıraktığı roller"),
    "voice": ("🎧", "Ses", ACCENT, "Odaya katılma, geçiş ve ayrılma"),
    "invite": ("🔗", "Davetler", GOLD, "Oluşturma, silme ve katılım tahmini"),
    "bot": ("🤖", "Bot", ACCENT, "Bağlantı, kesinti süresi, ayar değişiklikleri ve hatalar"),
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


# LOG_NAMES içindeki adları "Loglar" kategorisindeki kanallarla eşler. Aynı adda iki kanal varsa
# veya kanal güvenli değilse önermez, çünkü yanlış kanala log gitmesi özel bilgiyi açığa çıkarır.
# Çağıran: SettingsView.connect_logs.
# Kullandığı: usable.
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


# Botun yazma izinlerine bakar, sonra kanalı @everyone'ın, tekil üyelerin veya yetkisiz rollerin
# görüp görmediğini denetler. Loglarda silinen mesajlar ve kimlikler bulunduğu için herkese açık
# kanal reddedilir.
# Çağıran: cogs.admin.Admin.settings, cogs.automod.ensure_log,
# cogs.automod.AutoModerator.on_automod_action, cogs.dashboard.Dashboard.perform ve 11 yer daha.
# Kullandığı: core.permissions.admin_role.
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
    from core.permissions import admin_role

    trusted = {(store.roles(guild.id) or (None,))[0], getattr(admin_role(store, guild), "id", None)}
    for subject, overwrite in channel.overwrites.items():
        if (
            not isinstance(subject, discord.Role)
            and overwrite.view_channel
            and subject.id not in (guild.owner_id, member.id)
        ):
            return False
    for role in guild.roles:
        if (role.tags and role.tags.bot_id == member.id) or role.id in trusted:
            continue
        if channel.permissions_for(role).view_channel and not (
            role.permissions.administrator or role.permissions.view_audit_log
        ):
            return False
    return True


# Önce türe özel "log:<tür>" ayarını, yoksa ortak "log" ayarını okur. (kanal, durum metni) döner.
# İzinler her gönderimde yeniden denetlenir, çünkü kanal ayarı sonradan değişmiş olabilir.
# Çağıran: cogs.admin.Admin.logs, cogs.automod.ensure_log, cogs.content_guard.require_log,
# cogs.context_menus.reportable ve 22 yer daha.
# Kullandığı: usable.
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


# Kimliği Discord etiketi ve kopyalanabilir numarayla birlikte yazar. Üye ayrılınca etiket
# çözülmeyebilir, numara bu yüzden de verilir.
# Çağıran: cogs.events.Events.ticket, cogs.events.Events.end_ticket, cogs.registration.color_log,
# cogs.safety.Safety.voice_audit ve 6 yer daha.
def profile(user_id):
    """Kimliği tek satırda göster. Profil, karttaki Profil düğmesinden açılır."""
    if not user_id:
        return "Belirlenemedi"
    return f"<@{user_id}> · `{user_id}`"


# Uzunluğa ve satır sayısına bakar. Sonuç, log kartındaki alanın yan yana mı yoksa tam satır mı
# çizileceğini belirler.
# Çağıran: audit_event.
def short(value):
    """Yan yana dizilecek kadar kısa mı: üç sütunlu düzende okunaklı kalsın."""
    return len(value) <= 90 and value.count("\n") <= 2


# replace verilmişse eski mesajı düzenler, mesaj silinmişse dosyaları başa sarıp yeni kart
# gönderir. Art arda gelen silmeler böylece tek kartta toplanır. Etiketler kapalıdır, log kimseye
# bildirim göndermez.
# Çağıran: audit_event.
async def deliver(channel, replace, embed, options):
    """Kartı güncelle. Kart silinmişse veya hedef kanal değişmişse yenisini gönder."""
    quiet = discord.AllowedMentions.none()
    if replace and replace.channel.id == channel.id:
        changes = dict(options)
        files = changes.pop("files", None) or [changes.pop("file", None)]
        if files[0]:
            changes["attachments"] = files
        try:
            return await replace.edit(embed=embed, allowed_mentions=quiet, **changes)
        except discord.NotFound:
            for file in filter(None, files):
                file.reset(seek=True)
    return await channel.send(embed=embed, allowed_mentions=quiet, **options)


# Bütün log kartlarının tek çıkış noktasıdır. Susturma filtresine ve hedef kanala bakar, gizli
# bilgileri maskeler, Discord sınırlarına göre alanları kısaltır, gönderir ve audit_index ile
# log_detail tablolarına yazar. Tek yerde toplandığı için her modül aynı güvenlik ve düzen
# kurallarına uyar.
# Çağıran: cogs.admin.Admin.logs, cogs.admin.Admin.settings, cogs.admin.Admin.lock,
# cogs.admin.Admin.unlock ve 71 yer daha.
# Kullandığı: core.log_filters.muted, core.log_filters.MuteButton, destination,
# core.log_cache.history, core.log_buttons.add_actions ve 9 yer daha.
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
    source_id=None,
    counter_id=None,
    message_user=None,
    subject_id=None,
    original_id=None,
    case_id=None,
    bulk_text=None,
    media=(),
    event_time=None,
    buttons=(),
    headline=None,
    number=None,
    replace=None,
):
    """Olayı ilgili log kanalına gönder.

    title aramada ve günlük özette kullanılır. Kartta başka bir başlık gerekiyorsa headline ver.
    replace, yeni kart göndermek yerine güncellenecek karttır.
    """
    if guild.id not in bot.allowed:
        return
    from core.log_filters import MuteButton, muted

    mute = None
    if (source_id and kind in ("message", "invite", "server")) or counter_id:
        if source_id and muted(bot.store, guild.id, kind, source_id):
            return
        mute = MuteButton("counter", counter_id) if counter_id else MuteButton(kind, source_id)
    channel, _ = destination(bot, guild, kind)
    if not channel:
        return
    versions = []
    if kind == "message" and original_id and source_id:
        from core.log_cache import history

        versions = history(bot, guild, source_id, original_id)
    from core.log_buttons import add_actions

    # En çok gereken düğme başta, kaydı susturan düğme en sonda durur.
    view = discord.ui.View(timeout=None if mute else 600)
    for item in buttons:
        view.add_item(item)
    add_actions(
        view,
        subject_id if kind in ("moderation", "message", "member", "role", "voice") else None,
        case_id,
        original_id,
        source_id,
        url,
        bool(versions),
    )
    if mute:
        view.add_item(mute)
    options = {"view": view} if view.children else {}
    icon, label, color_default, _ = ROUTES[kind]
    if not title:
        title, text = split_title(text)
    text = redact(without_ids(text, {subject_id, actor_id}))
    embed = discord.Embed(
        description=text[:3000] or None,
        color=color or color_default,
        url=url,
        timestamp=event_time or discord.utils.utcnow(),
    )
    find = getattr(guild, "get_member", lambda _: None)
    person = message_user or (subject_id and find(subject_id)) or (actor_id and find(actor_id))
    set_header(embed, person, icon, redact(headline or title or label))
    embed.set_footer(
        text=footer(
            label,
            number=number,
            subject=subject_id,
            actor=actor_id,
            message=original_id if kind == "message" else None,
            note=f"Son {len(versions)} sürüm" if len(versions) > 1 else None,
        )
    )
    rows = []
    fields = [(key, without_ids(value, {subject_id, actor_id})) for key, value in fields]
    if (
        actor_id
        and not (kind == "message" and actor_id == subject_id)
        and f"<@{actor_id}>" not in text + "".join(value for _, value in fields)
    ):
        rows.append(("İşlemi yapan", f"<@{actor_id}>"))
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
        delay = getattr(bot, "latency", None)
        if isinstance(delay, (float, int)) and 0 <= delay < 3600:
            rows.append(("Gateway gecikmesi", f"{delay * 1000:.0f} ms"))
    # Uzun dökümler diğer alanların ve zaman bilgisinin kaybolmasına yol açmasın.
    if len(rows) > 25:
        rows = rows[:24] + [("Özet", f"{len(rows) - 24} ek alan sığmadı.")]
    for index, (key, value) in enumerate(rows):
        key = redact(str(key))[:100] or "Detay"
        heading = FIELD_LABELS.get(key, key)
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
            inline=short(value)
            and key
            not in {
                "Oda geçişi",
                "Silinen metin",
                "İçerik",
                "Gerekçe",
                "Roller",
                "Önce",
                "Sonra",
                "Değişiklikler",
                "Oda süreleri",
                "Devamı",
                "🎚️ Durum süreleri",
                "Son hareketler",
                "🚪 Çıkış nedeni",
                "🔗 Katılım kaynağı",
                "🎭 Roller",
                "📝 Gerekçe",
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
            sent = await deliver(channel, replace, embed, options)
            break
        except (discord.HTTPException, OSError) as exc:
            status = getattr(exc, "status", None)
            if media and not attempt and status in (400, 413):
                options.pop("files", None)
                media = ()
                embed.set_image(url=None)
                embed.set_footer(
                    text=f"{embed.footer.text} · Medya Discord tarafından kabul edilmedi."
                )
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
        if case_id:
            from core.log_cards import remember

            remember(bot.store.db, guild.id, case_id, channel.id, sent.id)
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


# Her log türünün hedefini destination ile sınar ve bağlı, kapalı veya sorunlu olarak işaretler.
# kind verilirse o türün ayrıntısını, verilmezse bütün log merkezini gösterir.
# Çağıran: cogs.admin.Admin.logs, cogs.admin.Admin.settings, cogs.hub.Panel.logs,
# SettingsView.toggle_preview ve 1 yer daha.
# Kullandığı: destination, core.presentation.heading, core.log_filters.rules,
# database.logbook.day_start, core.presentation.progress.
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
            panel.color = ORANGE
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


# /ayarlar komutunun düğme ve menülerini taşır. Kurucu log kanallarını buradan seçer, sınar ve
# kapatır.
# Kullanan: cogs.admin.Admin.logs, cogs.admin.Admin.settings, cogs.hub.Panel.logs,
# SettingsView.toggle_preview ve 1 yer daha.
# Temel sınıf: discord.ui.View.
class SettingsView(discord.ui.View):
    # Seçili türe göre yalnızca işe yarayan düğmeleri ekler. Örneğin mesaj metni düğmesi sadece
    # "message" türünde görünür, ilk ve son türde ileri veya geri düğmesi kapanır.
    # Kullandığı: cogs.integrations.display, SettingsView.toggle_preview, SettingsView.toggle_nsfw,
    # SettingsView.create_color_log, SettingsView.previous ve 4 yer daha.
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

        # Menüde seçilen değeri redraw işlevine verir. __init__ içinde tanımlıdır, çünkü menü
        # nesnesine buradan erişir.
        # Çağıran: SettingsView.
        # Kullandığı: SettingsView.redraw.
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

            # Seçilen kanalı kaydetmeden önce usable ile denetler. Güvenli olmayan kanal baştan
            # reddedilir ki loglar açık bir kanala bağlanmasın.
            # Çağıran: SettingsView.
            # Kullandığı: usable, core.screens.personal, SettingsView.save.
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

    # Kullanıcı kurucu değilse False döner ve hiçbir düğme çalışmaz. Panel açıldıktan sonra
    # sahiplik değişmiş olabileceği için her tıklamada yinelenir.
    # Çağıran: her tıklamadan önce discord.py.
    # Kullandığı: core.screens.personal.
    async def interaction_check(self, interaction):
        """Etkileşimi işleme almadan önce erişimi denetle."""
        if (
            interaction.guild_id not in interaction.client.allowed
            or interaction.user.id != interaction.guild.owner_id
        ):
            await personal(interaction, "Yalnızca sunucu sahibi kullanabilir.", seconds=ERROR)
            return False
        return True

    # Bugünün başlangıcından itibaren özet kartını digest ile üretip kişisel yanıt olarak gösterir.
    # Çağıran: düğmeye basılması.
    # Kullandığı: core.screens.personal, core.log_center.digest, database.logbook.day_start.
    @discord.ui.button(label="İstatistikler", emoji="📊", row=4)
    async def stats(self, i, button):
        from core.log_center import digest
        from database.logbook import day_start

        await personal(i, **await digest(i.client, i.guild, day_start()), seconds=SETTINGS)

    # Susturulmuş kanalların listesini ayrı bir ekranda açar. Filtreler hedef kanal ayarından
    # bağımsız olduğu için ayrı tutulur.
    # Çağıran: düğmeye basılması.
    # Kullandığı: core.log_filters.Filters, core.screens.personal.
    @discord.ui.button(label="Log filtreleri", emoji="🔎", row=3)
    async def filters(self, i, button):
        from core.log_filters import Filters

        view = Filters(i)
        await personal(i, embed=view.card, view=view, seconds=SETTINGS)

    # Rol logunun izinlerini ve kategorisini kopyalayarak #renk-log açar. Onay beklenirken ayarlar
    # değişmiş olabileceğinden koşullar onaydan sonra yeniden denetlenir.
    # Çağıran: SettingsView.
    # Kullandığı: core.screens.personal, destination, core.ui.confirm, usable, audit_event.
    async def create_color_log(self, i):
        bot, g = i.client, i.guild
        name = LOG_NAMES["color"]

        # Aynı adda kanal olup olmadığını söyler. Onaydan önce ve sonra iki kez çağrılır, böylece
        # ikinci bir kanal açılmaz.
        # Çağıran: SettingsView.create_color_log.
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

    # toggle_preview işlevini nsfw=True ile çağırır. İki düğme aynı denetim ve onay akışını
    # paylaşır.
    # Çağıran: SettingsView.
    # Kullandığı: SettingsView.toggle_preview.
    async def toggle_nsfw(self, i):
        await self.toggle_preview(i, nsfw=True)

    # Silinen mesajların metninin loga yazılmasını açar veya kapatır. Üyelerin yazdıkları
    # saklanacağı için önce koşullara bakar, sonra kurucudan açık onay alır.
    # Çağıran: SettingsView, SettingsView.toggle_nsfw.
    # Kullandığı: core.screens.personal, destination, core.ui.confirm, dashboard, audit_event.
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

    # ROUTES sırasında bir önceki türe geçer. max(0, ...) listenin başından taşmayı önler.
    # Çağıran: düğmeye basılması, SettingsView.
    # Kullandığı: SettingsView.redraw.
    @discord.ui.button(label="Önceki", emoji="◀️", row=4)
    async def previous(self, i, button):
        keys = list(ROUTES)
        await self.redraw(i, keys[max(0, keys.index(self.kind) - 1)] if self.kind else None)

    # Tür seçimini kaldırıp bütün logların göründüğü ana ekrana döner.
    # Çağıran: düğmeye basılması, SettingsView.
    # Kullandığı: SettingsView.redraw.
    @discord.ui.button(label="Tüm loglar", emoji="📋", row=4)
    async def overview(self, i, button):
        await self.redraw(i, None)

    # Sonraki türe geçer. Listenin başındaki None ana ekranı temsil eder, bu yüzden ana ekrandan
    # ilk türe de geçilebilir.
    # Çağıran: düğmeye basılması, SettingsView.
    # Kullandığı: SettingsView.redraw.
    @discord.ui.button(label="Sonraki", emoji="▶️", row=4)
    async def forward(self, i, button):
        keys = [None, *ROUTES]
        await self.redraw(i, keys[min(len(keys) - 1, keys.index(self.kind) + 1)])

    # Kartı ve görünümü yeniden kurup mesajı düzenler, eski görünümü durdurur. Yeni görünüm
    # kurulur, çünkü hangi düğmelerin görüneceği seçilen türe bağlıdır.
    # Çağıran: SettingsView.select, SettingsView.previous, SettingsView.overview,
    # SettingsView.forward ve 2 yer daha.
    # Kullandığı: core.screens.personal, dashboard.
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

    # Seçilen türün hedefini yazar, ekranı yeniler ve değişikliği bot loguna bildirir. Sıfır değeri
    # türün bilerek kapatıldığını anlatır.
    # Çağıran: SettingsView.assign, SettingsView.disable_route.
    # Kullandığı: SettingsView.redraw, audit_event.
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

    # save işlevine 0 verir. Ayarı silmek yerine 0 yazılır, çünkü silinirse ortak "log" kanalı
    # yeniden devreye girer.
    # Çağıran: düğmeye basılması, SettingsView.
    # Kullandığı: SettingsView.save.
    @discord.ui.button(
        label="Bu kaydı kapat", emoji="⏸️", row=2, style=discord.ButtonStyle.secondary
    )
    async def disable_route(self, interaction, button):
        """Seçili yönlendirmeyi kapat."""
        if self.kind:
            await self.save(interaction, 0)

    # Gerçek audit_event akışından bir deneme kartı yollar. Böylece yalnızca ayar değil izinler ve
    # gönderim de sınanmış olur.
    # Çağıran: düğmeye basılması, SettingsView.
    # Kullandığı: destination, core.screens.personal, audit_event.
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

    # missing_routes önerilerini gösterir, onay alır ve hepsini tek veritabanı işlemiyle yazar.
    # Onaydan sonra öneri değişmişse durur, kurucu görmediği bir kanalı bağlamış olmaz.
    # Çağıran: düğmeye basılması.
    # Kullandığı: missing_routes, core.screens.personal, core.ui.confirm, audit_event.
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

    # Botun sunucu genelindeki izinlerini permissions_card ile listeler. Log veya ceza
    # çalışmadığında eksik izni bulmak için vardır.
    # Çağıran: düğmeye basılması.
    # Kullandığı: core.screens.personal, core.security.permissions_card.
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

    # Ana ekranı güncel ayarlarla yeniden çizer. Kanal izinleri Discord tarafında değiştiyse durum
    # işaretleri de güncellenir.
    # Çağıran: düğmeye basılması.
    # Kullandığı: SettingsView.redraw.
    @discord.ui.button(label="Yenile", emoji="🔄", row=2, style=discord.ButtonStyle.primary)
    async def refresh(self, interaction, button):
        """Log panelinin ana görünümünü yenile."""
        await self.redraw(interaction, None)
