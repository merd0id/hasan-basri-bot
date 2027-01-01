"""Moderasyon komutlarını yetki ve vaka hizmetlerine bağlar."""

import time
from typing import Literal

import discord
from discord import app_commands as ac
from discord.ext import commands

from cogs.community import public
from cogs.content_guard import review
from cogs.hub import enabled
from cogs.mod_forms import RecordView
from core import log_cards, suggest
from core.audit import audit_event
from core.audit_details import clean
from core.errors import error
from core.permissions import access, configure_roles, policy_allows, staff_level
from core.presentation import command_card
from core.screens import MENU, personal, screen_modal
from core.ui import reply
from core.when import minutes_of
from database.content_cases import count
from database.store import Denied
from services import warnings
from services.moderation import ACTION_LABELS, ERASE, STATUS_LABELS, log_action, perform
from services.registration import staff_access

Reason = ac.Range[str, 1, 180]


# Üyenin geçerli uyarılarını ve tamamlanan cezalarını sayar. Listede yalnızca son sekiz kayıt
# göründüğünden toplamı ayrıca verir.
# Çağıran: Moderation.record.
# Kullandığı: services.warnings.count.
def record_summary(store, gid, uid, member):
    """Sicilin başındaki özet. Son sekiz kaydın dışında kalanları da sayar."""
    counts = dict(
        store.db.execute(
            """SELECT action,count(*) FROM cases WHERE guild=? AND target=?
            AND status='completed' GROUP BY action""",
            (gid, uid),
        )
    )
    parts = [f"Geçerli uyarı **{warnings.count(store, gid, uid)}**"]
    for action, name in (
        ("timeout", "Susturma"),
        ("kick", "Atma"),
        ("ban", "Yasak"),
        ("note", "Not"),
    ):
        if counts.get(action):
            parts.append(f"{name} **{counts[action]}**")
    lines = [f"<@{uid}>", " · ".join(parts)]
    until = getattr(member, "timed_out_until", None)
    if until and until > discord.utils.utcnow():
        lines.append(f"🔇 Susturma <t:{int(until.timestamp())}:R> bitiyor.")
    return "\n".join(lines)


# Üyenin geçerli uyarılarından birini seçip itiraz talebi açmasını sağlar.
# Kullanan: Moderation.own.
# Temel sınıf: discord.ui.View.
class Appeal(discord.ui.View):
    """Seçilen uyarının numarasıyla ceza itirazı talebi açar."""

    TOPIC = "Ceza itirazı"

    # İtiraz menüsünü yalnızca destek sistemi kuruluysa ve konu açıksa üretir. Üyeye çalışmayacak
    # menü gösterilmez.
    # Çağıran: Moderation.own.
    # Kullandığı: cogs.hub.enabled, core.permissions.policy_allows, cogs.ticket_views.topics.
    @classmethod
    def offer(cls, i, rows):
        """Üyenin gerçekten talep açabildiği durumda menüyü döndür."""
        from cogs.ticket_views import TOPICS, topics

        store, gid = i.client.store, i.guild_id
        if (
            not rows
            or not enabled(store, gid, "ticket")
            or not store.get(gid, "support_panel")
            or not policy_allows(i, "destek")
            or cls.TOPIC not in topics(store.get(gid, "topics", ",".join(TOPICS)))
        ):
            return None
        view = cls(timeout=MENU)
        view.choose.options = [
            discord.SelectOption(
                label=f"#{case} numaralı uyarı", value=str(case), description=why[:100]
            )
            for case, why, _ in rows
        ]
        return view

    # Menü hatasını üyeye açıklar.
    # Çağıran: hata oluşunca discord.py.
    # Kullandığı: core.errors.error.
    async def on_error(self, i, exc, item):
        await error(i, exc)

    # Seçilen uyarı numarasıyla doldurulmuş destek formunu açar.
    # Çağıran: menüden seçim.
    # Kullandığı: core.permissions.policy_allows, database.store.Denied, cogs.ticket_views.Request,
    # core.screens.screen_modal.
    @discord.ui.select(placeholder="İtiraz etmek istediğin uyarıyı seç")
    async def choose(self, i, select):
        from cogs.ticket_views import Request

        if not policy_allows(i, "destek"):
            raise Denied("Destek talebi mevcut rolünle veya bu kanalda açılamıyor.")
        form = Request(self.TOPIC, detail=f"#{select.values[0]}")
        await i.response.send_modal(screen_modal(self, form))


# Uyarı, susturma, atma, yasak ve sicil komutlarını toplar. Uygulama ve kayıt kuralları
# services.moderation içindedir.
# Kullanan: core.bot.Bot.load_modules.
# Temel sınıf: commands.Cog.
class Moderation(commands.Cog):
    # Moderatör ve üye rollerini configure_roles denetimiyle kaydeder. Diğer yetki denetimlerinin
    # temelini oluşturur.
    # Çağıran: Discord'da /kurulum komutu.
    # Kullandığı: core.permissions.access, core.permissions.configure_roles, core.ui.reply.
    @ac.command(
        name="kurulum", description="Sunucu sahibi moderatör ve onaylı üye rollerini belirler."
    )
    @ac.rename(moderator="moderatör", member="üye")
    @ac.describe(
        moderator="Moderasyon komutlarını kullanacak rol", member="Onaylanan kişilere verilecek rol"
    )
    async def setup(
        self, interaction: discord.Interaction, moderator: discord.Role, member: discord.Role
    ):
        """Sunucu sahibi moderatör ve onaylı üye rollerini belirler."""
        guild, _, _ = access(interaction, True)
        configure_roles(guild, interaction.client.store, moderator, member)
        await reply(interaction, "Roller kaydedildi", f"{moderator.mention}  ·  {member.mention}")

    # Formu kullanamayan üyeyi elle kaydeder. Kayıt sistemi kuruluysa kayıt ekibine de açıktır,
    # değilse moderatör doğrudan üye rolünü verir.
    # Çağıran: Discord'da /onayla komutu.
    # Kullandığı: services.registration.staff_access, cogs.registration.Registration.resolve,
    # services.moderation.perform.
    @ac.command(
        name="onayla",
        description="Üyeyi formsuz, elle kaydeder. Üye rolünü verir, istersen takma adını ayarlar.",
    )
    @ac.rename(member="üye", alias="isim", age="yaş", note="not")
    @ac.describe(
        member="Kaydedilecek üye",
        alias="Takma ada yazılacak isim. Boş bırakırsan takma ad değişmez.",
        age="Takma ada yazılacak yaş",
        note="Elle kaydın nedeni. Logda görünür, üyeye gönderilmez.",
    )
    async def approve(
        self,
        interaction: discord.Interaction,
        member: discord.Member,
        alias: ac.Range[str, 2, 32] | None = None,
        age: ac.Range[int, 1, 120] | None = None,
        note: Reason | None = None,
    ):
        """Üyeyi formsuz, elle kaydeder. Üye rolünü verir, istersen takma adını ayarlar."""
        if interaction.guild_id and interaction.client.store.get(
            interaction.guild_id, "registration"
        ):
            staff_access(interaction.client, interaction.guild, interaction.user)
            return await interaction.client.get_cog("Registration").resolve(
                interaction,
                None,
                True,
                manual=member.id,
                alias=alias or "",
                age=age,
                note=note or "",
            )
        if alias or age or note:
            raise Denied(
                "isim, yaş ve not için önce /kayıtkur ile kayıt sistemini kur. Şimdilik yalnızca üyeyi seç."
            )
        await perform(interaction, member, "approve", "Üye onayı")

    # Üyeyi perform üzerinden uyarır, vaka ve varsa otomatik ceza kademesi orada işlenir.
    # Çağıran: Discord'da /uyar komutu.
    # Kullandığı: services.moderation.perform.
    @ac.command(name="uyar", description="Uyarıyı kaydeder ve üyeye özel mesaj göndermeyi dener.")
    @ac.rename(member="üye", reason="sebep")
    @ac.describe(member="Uyarılacak üye", reason="İşlemin gerekçesi (en fazla 180 karakter)")
    async def warn(self, interaction: discord.Interaction, member: discord.Member, reason: Reason):
        """Uyarıyı kaydeder ve üyeye özel mesaj göndermeyi dener."""
        await perform(interaction, member, "warn", reason)

    # Yazılan süreyi çözer ve yetki düzeyine göre sınırlar. İstenirse kısıtlama süresince boş
    # Karantina rolünü de ekler.
    # Çağıran: Discord'da /sustur komutu.
    # Kullandığı: core.permissions.access, core.when.minutes_of, core.permissions.staff_level,
    # database.store.Denied, database.content_cases.count ve 2 yer daha.
    @ac.command(
        name="sustur",
        description="Üyeyi kısıtlar. Doğrulanmış tekrarlı içerik ihlalinde 7 gün seçilebilir.",
    )
    @ac.rename(member="üye", duration="süre", reason="sebep")
    @ac.describe(
        member="İletişimi kısıtlanacak üye",
        karantina="Kurucu, izinleri boş Karantina rolünü kısıtlama boyunca ekler.",
        duration="30 dakika, 2 saat veya 1 gün gibi yaz. Yalnızca sayı dakika sayılır.",
        reason="İşlemin gerekçesi (en fazla 180 karakter)",
    )
    async def timeout(
        self,
        interaction: discord.Interaction,
        member: discord.Member,
        duration: ac.Range[str, 1, 40],
        reason: Reason,
        karantina: bool = False,
    ):
        """Üyeyi kısıtlar. Doğrulanmış tekrarlı içerik ihlalinde 7 gün seçilebilir."""
        guild, _, _ = access(interaction)
        minutes = minutes_of(duration)
        senior = staff_level(interaction.client.store, guild, interaction.user) != "mod"
        if senior and minutes > 10080:
            raise Denied("En fazla 7 gün susturabilirsin.")
        if (
            minutes > 1440
            and not senior
            and (
                minutes != 10080
                or count(interaction.client.store.db, interaction.guild_id, member.id) < 2
            )
        ):
            raise Denied(
                "En fazla 1 gün susturabilirsin. 1 hafta yalnızca tekrarlı, doğrulanmış içerik ihlalinde seçilebilir."
            )
        if karantina:
            from cogs.automation import validate

            g, _, _ = access(interaction, True)
            matches = [r for r in g.roles if r.name == "Karantina"]
            if len(matches) != 1 or member.get_role(matches[0].id):
                raise Denied(
                    "Üye rolünün altına tek bir boş Karantina rolü ekle. Üyede zaten varsa tekrar eklenemez."
                )
            role = matches[0]
            validate(interaction.client.store, g, role)
            await perform(interaction, member, "timeout", reason, minutes, quarantine=role)
            return
        await perform(interaction, member, "timeout", reason, minutes)

    timeout.autocomplete("duration")(suggest.lengths)

    # Üyeyi sunucudan çıkarma işlemini perform ile başlatır.
    # Çağıran: Discord'da /at komutu.
    # Kullandığı: services.moderation.perform.
    @ac.command(name="at", description="Üyeyi sunucudan çıkarır.")
    @ac.rename(member="üye", reason="sebep")
    @ac.describe(
        member="Sunucudan çıkarılacak üye", reason="İşlemin gerekçesi (en fazla 180 karakter)"
    )
    async def kick(self, interaction: discord.Interaction, member: discord.Member, reason: Reason):
        """Üyeyi sunucudan çıkarır."""
        await perform(interaction, member, "kick", reason)

    # Yasaklamayı perform ile başlatır. Süre seçilmezse üyenin mesajları kalır.
    # Çağıran: Discord'da /yasakla komutu.
    # Kullandığı: services.moderation.perform.
    @ac.command(name="yasakla", description="Üyeyi yasaklar. İstersen son mesajlarını da siler.")
    @ac.rename(member="üye", reason="sebep", erase="mesajları_sil")
    @ac.describe(
        member="Yasaklanacak üye",
        reason="İşlemin gerekçesi (en fazla 180 karakter)",
        erase="Seçmezsen üyenin mesajları kalır",
    )
    @ac.choices(erase=[ac.Choice(name=name, value=key) for key, name in ERASE.items()])
    async def ban(
        self,
        interaction: discord.Interaction,
        member: discord.Member,
        reason: Reason,
        erase: int | None = None,
    ):
        """Üyeyi yasaklar. İstersen son mesajlarını da siler."""
        await perform(interaction, member, "ban", reason, erase=erase or 0)

    # Üyenin iletişim kısıtlamasını kaldırır ve vakayı kaydeder.
    # Çağıran: Discord'da /susturmakaldır komutu.
    # Kullandığı: services.moderation.perform.
    @ac.command(name="susturmakaldır", description="Üyenin iletişim kısıtlamasını kaldırır.")
    @ac.rename(member="üye", reason="sebep")
    @ac.describe(member="Kısıtlaması kaldırılacak üye", reason="İşlemin gerekçesi")
    async def untimeout(self, interaction, member: discord.Member, reason: Reason):
        """Üyenin iletişim kısıtlamasını kaldırır."""
        await perform(interaction, member, "untimeout", reason)

    # Üyenin siciline cezasız yetkili notu ekler.
    # Çağıran: Discord'da /notekle komutu.
    # Kullandığı: services.moderation.perform.
    @ac.command(
        name="notekle",
        description="Üyenin siciline sadece yetkililerin görebileceği bir not ekler.",
    )
    @ac.rename(member="üye", reason="not")
    @ac.describe(member="Hakkında not yazılacak üye", reason="Yetkili notu")
    async def note(self, interaction, member: discord.Member, reason: Reason):
        """Üyenin siciline sadece yetkililerin görebileceği bir not ekler."""
        await perform(interaction, member, "note", reason)

    # Kimliği verilen kişinin yasağını kaldırır, sonucu vakaya yazar ve eski yasak kartını kapatır.
    # Discord yanıtı belirsizse vaka da belirsiz kalır.
    # Çağıran: Discord'da /yasakkaldır komutu.
    # Kullandığı: core.permissions.access, database.store.Denied, database.store.Store.reserve,
    # services.moderation.log_action, core.audit_details.clean ve 3 yer daha.
    @ac.command(
        name="yasakkaldır", description="Kurucu veya yönetici bir kullanıcının yasağını kaldırır."
    )
    @ac.rename(member_id="üye_kimliği", reason="sebep")
    @ac.describe(member_id="Yasaklanan kişinin sayısal kimliği", reason="İşlemin gerekçesi")
    async def unban(self, interaction, member_id: ac.Range[str, 16, 19], reason: Reason):
        """Kurucu veya yönetici bir kullanıcının yasağını kaldırır."""
        guild, _, _ = access(interaction, True, admin=True)
        if not member_id.isdecimal() or not 0 < int(member_id) < 2**63:
            raise Denied("Geçerli bir kimlik gir.")
        store = interaction.client.store
        target = discord.Object(id=int(member_id))
        await interaction.response.defer(ephemeral=True)
        case = store.reserve(guild.id, interaction.user.id, target.id, "unban", reason, True)
        try:
            await guild.unban(target, reason=f"#{case} • {reason}")
        except discord.HTTPException as exc:
            store.finish(case, "rejected" if exc.status < 500 else "unknown")
            raise
        store.finish(case, "completed")
        await log_action(
            interaction.client,
            guild,
            interaction.user.id,
            target,
            "unban",
            case,
            clean(reason),
        )
        if banned := log_cards.active(store.db, guild.id, target.id, "ban"):
            await log_cards.settle(interaction.client, guild, banned, interaction.user.id)
        await reply(interaction, "Yasak kaldırıldı", f"#{case} • {member_id}")

    unban.autocomplete("member_id")(suggest.bans)

    # Uyarıyı silmeden iptal edildi olarak işaretler. Yetkililerin birbirinin uyarısını silmesini
    # yalnızca kurucuya bırakır.
    # Çağıran: Discord'da /uyarısil komutu.
    # Kullandığı: core.permissions.access, core.permissions.staff_level, database.store.Denied,
    # services.moderation.log_action, core.log_cards.settle ve 1 yer daha.
    @ac.command(
        name="uyarısil",
        description="Kurucu veya yönetici bir uyarıyı geçmişi koruyarak iptal eder.",
    )
    @ac.rename(case="işlem")
    @ac.describe(case="Uyarının işlem numarası")
    async def revoke(self, interaction, case: ac.Range[int, 1]):
        """Kurucu veya yönetici bir uyarıyı geçmişi koruyarak iptal eder."""
        guild, owner, _ = access(interaction, True, admin=True)
        store = interaction.client.store
        target = store.db.execute(
            "SELECT target FROM cases WHERE guild=? AND id=?", (guild.id, case)
        ).fetchone()
        member = guild.get_member(target[0]) if target else None
        if member and not owner and staff_level(store, guild, member):
            raise Denied("Yetkililerin uyarılarını yalnızca sunucu sahibi silebilir.")
        interaction.client.store.revoke(guild.id, interaction.user.id, case)
        await log_action(
            interaction.client,
            guild,
            interaction.user.id,
            member or discord.Object(id=target[0]),
            "revoke",
            case,
            f"İptal edilen uyarı #{case}",
        )
        await log_cards.settle(interaction.client, guild, case, interaction.user.id)
        await reply(interaction, "Uyarı iptal edildi", f"#{case}")

    revoke.autocomplete("case")(suggest.warnings)

    # Son işlemleri gösterir veya içerik incelemesine karar verir. Kimlik alanı sayesinde sunucudan
    # ayrılanlar da aranabilir.
    # Çağıran: Discord'da /sicil komutu.
    # Kullandığı: core.permissions.access, database.store.Denied, cogs.content_guard.review,
    # core.ui.reply, record_summary ve 3 yer daha.
    @ac.command(
        name="sicil",
        description="Üyenin, ayrılan birinin veya sunucunun son sekiz işlemini gösterir.",
    )
    @ac.rename(member="üye", member_id="üye_kimliği")
    @ac.describe(
        member="İşlemleri görüntülenecek üye. Boş bırakırsan sunucunun son işlemleri gelir.",
        member_id="Sunucudan ayrılan kişinin Discord kullanıcı kimliği",
    )
    @ac.describe(vaka="İçerik incelemesi numarası", karar="Sicil kararı, ayrıca ceza uygulamaz")
    async def record(
        self,
        interaction,
        member: discord.Member | None = None,
        vaka: ac.Range[int, 1] | None = None,
        karar: Literal["doğrula", "iptal", "itirazı-reddet"] | None = None,
        member_id: str | None = None,
    ):
        """Üyenin, ayrılan birinin veya bütün sunucunun son sekiz işlemini gösterir."""
        guild, _, _ = access(interaction)
        if member and member_id:
            raise Denied("Üye veya üye_kimliği alanlarından yalnızca birini doldur.")
        if vaka or karar:
            if not member:
                raise Denied("İçerik incelemesi için üyeyi de seç.")
            return await review(interaction, member, vaka, karar)
        if member:
            member_id = str(member.id)
        if member_id and (
            not member_id.isdecimal() or len(member_id) > 19 or int(member_id) >= 2**63
        ):
            raise Denied("Geçerli bir kullanıcı kimliği gir.")
        rows = interaction.client.store.history(guild.id, int(member_id) if member_id else None)
        lines = [
            f"#{case_id} <t:{int(created)}:R> {ACTION_LABELS.get(action, 'Bilinmeyen işlem')} • "
            f"{STATUS_LABELS.get(status, 'Sonuç belirsiz')} • <@{actor}> → <@{target}>\n"
            + discord.utils.escape_markdown(reason[:65])
            for case_id, actor, target, action, reason, created, status in rows
        ]
        appeals = interaction.client.store.db.execute(
            """SELECT id FROM cases JOIN content_reviews ON cases.id=case_id WHERE guild=? AND (? IS NULL OR target=?) AND appealed=1 ORDER BY id DESC LIMIT 10""",
            (guild.id, member_id, member_id),
        ).fetchall()
        if appeals:
            lines.insert(0, "Bekleyen itirazlar • " + ", ".join(f"#{n}" for (n,) in appeals))
        body = "\n\n".join(lines) or "Kayıt yok."
        if not member_id:
            return await reply(interaction, "İşlem geçmişi", body)
        member = member or guild.get_member(int(member_id))
        body = f"{record_summary(interaction.client.store, guild.id, int(member_id), member)}\n\n{body}"
        if not member or member.bot or member.id in (guild.owner_id, interaction.user.id):
            return await reply(interaction, "İşlem geçmişi", body)
        await personal(
            interaction,
            embed=command_card(interaction, "İşlem geçmişi", body),
            view=RecordView(member),
            seconds=MENU,
        )

    # Üyeye kendi uyarılarını ve geçerlilik süresini gösterir. Uyarıyı veren yetkiliyi ve özel
    # notları göstermez.
    # Çağıran: Discord'da /uyarılarım komutu.
    # Kullandığı: cogs.community.public, core.ui.reply, services.warnings.valid_days,
    # services.warnings.count, Appeal.offer ve 3 yer daha.
    @ac.command(
        name="uyarılarım", description="Aldığın uyarıları gösterir, itiraz etmeni kolaylaştırır."
    )
    async def own(self, interaction):
        """Aldığın uyarıları gösterir, itiraz etmeni kolaylaştırır."""
        store, gid, uid = public(interaction), interaction.guild_id, interaction.user.id
        rows = store.db.execute(
            """SELECT id,reason,created FROM cases WHERE guild=? AND target=? AND action='warn'
            AND status='completed' ORDER BY id DESC LIMIT 10""",
            (gid, uid),
        ).fetchall()
        if not rows:
            return await reply(interaction, "Uyarıların", "Uyarın yok. Böyle devam!")
        days = warnings.valid_days(store, gid)
        since = time.time() - days * 86400 if days else 0
        # Uyarıyı veren yetkilinin adı ve yetkili notları üyeye gösterilmez.
        lines = [
            f"**#{case}** · <t:{int(created)}:D>{'' if created > since else ' · Süresi doldu'}\n"
            + discord.utils.escape_markdown(reason)
            for case, reason, created in rows
        ]
        head = f"Geçerli uyarı • **{warnings.count(store, gid, uid)}**"
        if days:
            head += f"\nUyarılar {days} gün sonra sayılmaz."
        view = Appeal.offer(interaction, [r for r in rows if r[2] > since])
        await personal(
            interaction,
            embed=command_card(interaction, "Uyarıların", "\n\n".join([head, *lines])),
            seconds=MENU,
            **({"view": view} if view else {}),
        )

    # Süren cezaları listeler, kurucu için uyarı kademelerini ve geçerlilik süresini kaydeder.
    # Çağıran: Discord'da /cezalar komutu.
    # Kullandığı: core.permissions.access, database.store.Denied, services.warnings.configure,
    # services.warnings.summary, core.ui.reply ve 1 yer daha.
    @ac.command(
        name="cezalar",
        description="Devam eden son 20 cezayı gösterir. Kurucu uyarı kademelerini de ayarlar.",
    )
    @ac.describe(
        uyarı="Kurucu: kaçıncı uyarıda otomatik ceza verilsin?",
        dakika="Otomatik susturma süresi. 0 kademeyi kaldırır.",
        ceza="Kurucu: susturma yerine uygulanacak ceza",
        geçerlilik="Kurucu: uyarılar kaç gün sayılsın? 0 süresizdir.",
    )
    async def penalties(
        self,
        interaction,
        uyarı: ac.Range[int, 2, 20] | None = None,
        dakika: ac.Range[int, 0, 40320] | None = None,
        ceza: Literal["çıkar", "yasakla"] | None = None,
        geçerlilik: ac.Range[int, 0, 365] | None = None,
    ):
        """Devam eden son 20 cezayı gösterir. Kurucu uyarı kademelerini de ayarlar."""
        setting = any(value is not None for value in (uyarı, dakika, ceza, geçerlilik))
        guild, _, _ = access(interaction, setting)
        if setting:
            step = any(value is not None for value in (uyarı, dakika, ceza))
            if step and (uyarı is None or (dakika is None) == (ceza is None)):
                raise Denied(
                    "Kademe için uyarı sayısını ve dakika veya ceza alanından birini doldur."
                )
            store = interaction.client.store
            if step:
                penalty = {"çıkar": "kick", "yasakla": "ban"}.get(ceza, dakika)
                warnings.configure(store, guild.id, uyarı, penalty)
            if geçerlilik is not None:
                store.put(guild.id, warnings.DAYS, geçerlilik or None)
            steps = warnings.summary(interaction.client.store, guild.id) or "Kademe yok."
            await reply(interaction, "Uyarı kademeleri", steps)
            return await audit_event(
                interaction.client,
                guild,
                f"Uyarı kademeleri\n{steps}",
                "server",
                actor_id=interaction.user.id,
            )
        rows = interaction.client.store.penalties(guild.id)
        await reply(
            interaction,
            "Kayıtlardaki cezalar",
            "\n".join(
                f"#{case} • <@{target}> • {ACTION_LABELS[action]}" for case, target, action in rows
            )
            or "Ceza yok.",
        )
