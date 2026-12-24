"""Destek talebi formları ve kategoriye göre erişim denetimi."""

import logging
import time

import discord

from cogs.hub import View, module
from core.audit import audit_event, destination
from core.errors import error
from core.permissions import access, admin_role, policy_allows
from core.ui import confirm, reply
from database.store import Denied

log = logging.getLogger(__name__)
TOPICS = ["Başvuru", "Teknik destek", "Şikayet", "Ceza itirazı", "Öneri", "Diğer"]


# Virgüllü destek konularını listeye çevirir, tekrarları kaldırır ve Discord menü sınırını
# denetler.
# Çağıran: cogs.events.Events.setup_support, cogs.events.Events.assign_staff,
# cogs.events.Events.support, cogs.events.Events.ticket ve 8 yer daha.
# Kullandığı: database.store.Denied.
def topics(value):
    """Destek konularını yükle."""
    result = list(dict.fromkeys(p.strip() for p in value.split(",") if p.strip()))
    if not 1 <= len(result) <= 20 or any(len(p) > 40 for p in result):
        raise Denied("Virgülle ayırarak 1–20 kategori gir. Her ad en çok 40 karakter olabilir.")
    return result


# Destek konusunun ek yetkili rolünü bulur. Rol silinmiş veya üye düzeyine inmişse talebi yanlış
# kişilere açmadan durur.
# Çağıran: cogs.events.Events.ticket, cogs.events.Events.on_message, ticket_access,
# Request.on_submit.
# Kullandığı: database.store.Denied.
def staff_role(g, s, category):
    """Talep için yetkili rolünü bul."""
    rid = int(s.get(g.id, "staff:" + category, 0))
    if not rid:
        return None
    role = g.get_role(rid)
    roles = s.roles(g.id)
    if (
        not role
        or role.is_default()
        or role.managed
        or not roles
        or not g.get_role(roles[1])
        or role <= g.get_role(roles[1])
    ):
        raise Denied("Kategori yetkilisi rolünü yeniden ayarla.")
    return role


# Moderatörü veya konunun ek yetkilisini talebe alır. Kanal izni kaldırılmış ekip üyesini reddeder.
# Çağıran: cogs.events.Events.ticket, close_request, core.help_panel.visible_topics,
# services.staff_panel.ticket_channel.
# Kullandığı: core.permissions.access, database.store.Denied, cogs.hub.module, staff_role.
def ticket_access(i):
    """Destek talebine erişimi denetle."""
    try:
        access(i)
    except Denied:
        store = module(i, "ticket")
        row = store.db.execute(
            "SELECT category FROM tickets WHERE guild=? AND channel=?", (i.guild_id, i.channel_id)
        ).fetchone()
        staff = row and staff_role(i.guild, store, row[0])
        if (
            not staff
            or not i.user.get_role(staff.id)
            or store.get(i.guild_id, "emergency")
            or not i.channel.overwrites_for(staff).view_channel
        ):
            raise


# Üyenin talep konusunu ve ek bilgisini yazdığı formdur.
# Kullanan: cogs.events.Events.support, cogs.moderation.Appeal.choose, Open.choose.
# Temel sınıf: discord.ui.Modal.
class Request(discord.ui.Modal, title="Destek talebi"):
    subject = discord.ui.TextInput(
        label="Konuyu kısaca anlat. Parola paylaşma.",
        style=discord.TextStyle.paragraph,
        max_length=1000,
    )

    # Ek bilgi alanının sorusunu seçilen konuya göre belirler ve eski talep bağlantısını saklar.
    def __init__(self, category, previous=None, detail=None):
        """Destek formunu seçilen konuyla ilişkilendir."""
        super().__init__()
        self.category = category
        self.previous = previous
        label = {
            "Başvuru": "Hangi role başvuruyorsun?",
            "Teknik destek": "Hata ve cihaz bilgisi",
            "Şikayet": "İlgili mesaj bağlantısı",
            "Ceza itirazı": "Vaka numarası",
            "Öneri": "Hangi özellik değişsin?",
        }.get(category, "Ek bilgi")
        self.detail = discord.ui.TextInput(
            label=label, required=False, max_length=250, default=detail
        )
        self.add_item(self.detail)

    # Form hatasını üyeye kişisel yanıt olarak gösterir.
    # Çağıran: hata oluşunca discord.py.
    # Kullandığı: core.errors.error.
    async def on_error(self, i, exc):
        """Etkileşim hatasını kullanıcıya bildir."""
        await error(i, exc)

    # Sınırları kilit içinde denetleyip özel kanal açar, talebi kaydeder ve yetkilileri haberdar
    # eder. Kişi başına tek açık talep kuralını uygular.
    # Çağıran: form gönderilince discord.py.
    # Kullandığı: cogs.hub.module, database.store.Denied, topics, staff_role,
    # core.permissions.admin_role ve 4 yer daha.
    async def on_submit(self, i):
        """Form yanıtıyla destek talebi oluştur."""
        store = module(i, "ticket")
        g = i.guild
        roles = store.roles(g.id)
        staff = roles and g.get_role(roles[0])
        if not staff or staff.is_default() or not store.get(g.id, "support_panel"):
            raise Denied("Destek sistemi henüz hazır değil. Sunucu sahibine haber ver.")
        if store.get(g.id, "emergency"):
            raise Denied("Acil durumda yeni talep açılamaz.")
        await i.response.defer(ephemeral=True)
        lock = i.client.get_cog("Events").ticket_lock
        async with lock:
            if self.category not in topics(store.get(g.id, "topics", ",".join(TOPICS))):
                raise Denied("Kategori değişti. Yeni paneli kullan.")
            if store.db.execute(
                "SELECT 1 FROM tickets WHERE guild=? AND user=?", (g.id, i.user.id)
            ).fetchone():
                raise Denied("Zaten açık bir talebin var.")
            if (
                store.db.execute("SELECT count(*) FROM tickets WHERE guild=?", (g.id,)).fetchone()[
                    0
                ]
                >= 50
            ):
                raise Denied("Destek kuyruğu dolu.")
            now = int(time.time())
            if int(store.get(g.id, f"ticket_cooldown:{i.user.id}", 0)) > now:
                raise Denied("Yeni bir talep için beş dakika bekle.")
            allow = discord.PermissionOverwrite(
                view_channel=True, send_messages=True, read_message_history=True
            )
            extra = staff_role(g, store, self.category)
            admin = admin_role(store, g)
            channel = await g.create_text_channel(
                f"destek-{i.user.id}",
                overwrites={
                    g.default_role: discord.PermissionOverwrite(view_channel=False),
                    g.me: discord.PermissionOverwrite(
                        view_channel=True,
                        send_messages=True,
                        manage_channels=True,
                        manage_roles=True,
                    ),
                    i.user: allow,
                    staff: allow,
                    **({extra: allow} if extra else {}),
                    **({admin: allow} if admin else {}),
                },
            )
            deadline = int(time.time()) + 3600 * int(store.get(g.id, "support_hours", "48"))
            with store.db:
                store.db.execute(
                    "INSERT INTO tickets VALUES(?,?,?,?,NULL,?,0)",
                    (g.id, channel.id, i.user.id, self.category, deadline),
                )
                store.db.execute(
                    "INSERT INTO hb_support(guild,channel,opened) VALUES(?,?,?)",
                    (g.id, channel.id, now),
                )
            store.put(g.id, f"ticket_cooldown:{i.user.id}", now + 300)
            await channel.send(
                embed=discord.Embed(
                    title=self.category + (f" · Devam #{self.previous}" if self.previous else ""),
                    description=f"{i.user.mention}\n{self.subject.value}\n{discord.utils.escape_markdown(self.detail.value)}\n\nKapanış <t:{deadline}:R> • /talep\n{notice(i.client, g).strip()}",
                ),
                view=Close(),
            )
            await reply(i, "Talep oluşturuldu", channel.mention)
            await audit_event(
                i.client,
                g,
                f"<#{channel.id}>",
                "support",
                title="Destek talebi açıldı",
                fields=(
                    ("Kategori", self.category),
                    ("Kanal kimliği", f"`{channel.id}`"),
                    ("Ekip", staff.mention),
                    ("Otomatik kapanış", f"<t:{deadline}:F> · <t:{deadline}:R>"),
                ),
                actor_id=i.user.id,
            )


# Eski mesajlardaki düğmeler yeniden başlatmadan sonra da aynı custom_id ile eşleşir.
# Destek panelindeki kalıcı konu menüsüdür.
# Kullanan: cogs.events.Events, cogs.events.Events.setup_support, services.previews.support.
# Temel sınıf: View.
class Open(View):
    # Kurucunun seçtiği konuları menüye koyar, yeniden başlatmada varsayılan menü kimliğini
    # tanıtır.
    # Kullandığı: Open.choose.
    def __init__(self, options=None):
        """Kalıcı konu seçim menüsünü oluştur."""
        super().__init__(timeout=None)
        if options:
            self.choose.options = [discord.SelectOption(label=name) for name in options]

    # Panelin güncel ve konunun geçerli olduğunu denetleyip talep formunu açar.
    # Çağıran: menüden seçim, Open.
    # Kullandığı: cogs.hub.module, database.store.Denied, topics, Request.
    @discord.ui.select(
        custom_id="hb:ticket",
        placeholder="Destek konusu seç",
        options=[
            discord.SelectOption(label=s)
            for s in ["Başvuru", "Teknik destek", "Şikayet", "Ceza itirazı", "Öneri", "Diğer"]
        ],
    )
    async def choose(self, i, select):
        """Seçilen konuda talep formunu aç."""
        store = module(i, "ticket")
        if str(i.message.id) != store.get(i.guild_id, "support_panel"):
            raise Denied("Güncel destek panelini kullan.")
        if select.values[0] not in topics(store.get(i.guild_id, "topics", ",".join(TOPICS))):
            raise Denied("Geçersiz kategori.")
        await i.response.send_modal(Request(select.values[0]))


# Talep kanalındaki üstlenme, öncelik, uzatma ve kapatma düğmelerini taşır.
# Kullanan: cogs.events.Events, Request.on_submit.
# Temel sınıf: View.
class Close(View):
    # Düğmeleri süresiz kurar, eski talepler yeniden başlatmadan sonra yönetilebilir.
    def __init__(self):
        """Destek kanalına kalıcı yönetim düğmeleri ekle."""
        super().__init__(timeout=None)

    # Düğmeyi talep komutuna çevirir. Yetki, kayıt ve kapalı işlem denetimleri komutla aynı kalır.
    # Çağıran: Close.claim, Close.priority, Close.extend.
    # Kullandığı: core.permissions.policy_allows, database.store.Denied, cogs.events.Events.ticket.
    async def run(self, i, operation):
        """/talep komutunun yetki ve kayıt denetimlerini kullan."""
        if not policy_allows(i, "talep"):
            raise Denied("Bu işlem mevcut rolünle veya bu kanalda kullanılamıyor.")
        cog = i.client.get_cog("Events")
        i.extras["shortcut"] = "talep"
        await cog.ticket.callback(cog, i, operation)

    # Talebi basan yetkiliye üstlendirir.
    # Çağıran: düğmeye basılması.
    # Kullandığı: Close.run.
    @discord.ui.button(
        emoji="🙋", label="Üstlen", custom_id="hb:claim", style=discord.ButtonStyle.primary
    )
    async def claim(self, i, button):
        await self.run(i, "üstlen")

    # Talebin öncelik işaretini değiştirir.
    # Çağıran: düğmeye basılması.
    # Kullandığı: Close.run.
    @discord.ui.button(emoji="🚩", label="Öncelik", custom_id="hb:priority")
    async def priority(self, i, button):
        await self.run(i, "öncelik")

    # Talebin kapanışını bir gün uzatır.
    # Çağıran: düğmeye basılması.
    # Kullandığı: Close.run.
    @discord.ui.button(emoji="⏳", label="1 gün uzat", custom_id="hb:extend")
    async def extend(self, i, button):
        await self.run(i, "uzat")

    # Kapatma onayını close_request ile başlatır.
    # Çağıran: düğmeye basılması.
    # Kullandığı: close_request.
    @discord.ui.button(
        emoji="🔒", label="Talebi kapat", custom_id="hb:close", style=discord.ButtonStyle.danger
    )
    async def close_ticket(self, i, button):
        """Kapatma akışını başlat."""
        await close_request(i)


# Konuşma dökümü yetkili kaydına gidecekse üyeyi önceden bilgilendiren metni verir.
# Çağıran: Request.on_submit, close_request.
# Kullandığı: core.audit.destination.
def notice(bot, guild):
    """Döküm yetkili loguna gidecekse üyeye önceden bildir."""
    if (
        bot.store.get(guild.id, "ticket_transcript") == "0"
        or not bot.intents.message_content
        or not destination(bot, guild, "support")[0]
    ):
        return ""
    return " Görüşmenin dökümü yetkililerin özel destek kaydına eklenir."


# Talebi kapatma yetkisini onaydan önce ve sonra denetler, ardından Events.end_ticket ile kapatır.
# Kanalın silineceğini ve dökümü önceden bildirir.
# Çağıran: cogs.events.Events.ticket, Close.close_ticket, services.live_panel.ticket_act.
# Kullandığı: database.store.Denied, ticket_access, core.ui.confirm, notice,
# cogs.events.Events.end_ticket.
async def close_request(i):
    """Destek talebinin kapanışını işle."""
    row = i.client.store.db.execute(
        "SELECT user FROM tickets WHERE guild=? AND channel=?", (i.guild_id, i.channel_id)
    ).fetchone()
    if not row:
        raise Denied("Açık talep bulunamadı.")
    if row[0] != i.user.id:
        ticket_access(i)
    if await confirm(i, "Özel kanal ve mesajları silinecek." + notice(i.client, i.guild)):
        # Onay beklenirken görevlinin rolü kaldırılmış olabilir.
        if row[0] != i.user.id:
            ticket_access(i)
        await i.client.get_cog("Events").end_ticket(i.guild, i.channel_id, i.user.id)
