"""Moderasyon komutlarını yetki ve vaka hizmetlerine bağlar."""

from typing import Literal

import discord
from discord import app_commands as ac
from discord.ext import commands

from cogs.content_guard import review
from core import suggest
from core.audit import audit_event
from core.permissions import access, configure_roles
from core.ui import reply
from database.content_cases import count
from database.store import Denied
from services import warnings
from services.moderation import ACTION_LABELS, STATUS_LABELS, perform

Reason = ac.Range[str, 1, 180]


class Moderation(commands.Cog):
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

    @ac.command(name="onayla", description="Sunucudaki üyeye önceden belirlenmiş Üye rolünü verir.")
    @ac.rename(member="üye")
    @ac.describe(member="Onaylanacak üye")
    async def approve(self, interaction: discord.Interaction, member: discord.Member):
        """Sunucudaki üyeye önceden belirlenmiş Üye rolünü verir."""
        if interaction.guild_id and interaction.client.store.get(
            interaction.guild_id, "registration"
        ):
            access(interaction)
            return await interaction.client.get_cog("Registration").resolve(
                interaction, None, True, manual=member.id
            )
        await perform(interaction, member, "approve", "Üye onayı")

    @ac.command(name="uyar", description="Uyarıyı kaydeder ve üyeye özel mesaj göndermeyi dener.")
    @ac.rename(member="üye", reason="sebep")
    @ac.describe(member="Uyarılacak üye", reason="İşlemin gerekçesi (en fazla 180 karakter)")
    async def warn(self, interaction: discord.Interaction, member: discord.Member, reason: Reason):
        """Uyarıyı kaydeder ve üyeye özel mesaj göndermeyi dener."""
        await perform(interaction, member, "warn", reason)

    @ac.command(
        name="sustur",
        description="Üyeyi kısıtlar. Doğrulanmış tekrarlı içerik ihlalinde 7 gün seçilebilir.",
    )
    @ac.rename(member="üye", minutes="dakika", reason="sebep")
    @ac.describe(
        member="İletişimi kısıtlanacak üye",
        karantina="Kurucu, izinleri boş Karantina rolünü kısıtlama boyunca ekler.",
        minutes="1–1440 dakika veya tekrarlı içerik ihlalinde 10080",
        reason="İşlemin gerekçesi (en fazla 180 karakter)",
    )
    async def timeout(
        self,
        interaction: discord.Interaction,
        member: discord.Member,
        minutes: ac.Range[int, 1, 10080],
        reason: Reason,
        karantina: bool = False,
    ):
        """Üyeyi kısıtlar. Doğrulanmış tekrarlı içerik ihlalinde 7 gün seçilebilir."""
        access(interaction)
        if minutes > 1440 and (
            minutes != 10080
            or count(interaction.client.store.db, interaction.guild_id, member.id) < 2
        ):
            raise Denied(
                "24 saat sınırı var. Yalnız tekrarlı doğrulanmış içerik ihlalinde 10080 dakika seçilebilir."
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

    @ac.command(name="at", description="Üyeyi sunucudan çıkarır.")
    @ac.rename(member="üye", reason="sebep")
    @ac.describe(
        member="Sunucudan çıkarılacak üye", reason="İşlemin gerekçesi (en fazla 180 karakter)"
    )
    async def kick(self, interaction: discord.Interaction, member: discord.Member, reason: Reason):
        """Üyeyi sunucudan çıkarır."""
        await perform(interaction, member, "kick", reason)

    @ac.command(name="yasakla", description="Üyeyi mesajlarını silmeden yasaklar.")
    @ac.rename(member="üye", reason="sebep")
    @ac.describe(member="Yasaklanacak üye", reason="İşlemin gerekçesi (en fazla 180 karakter)")
    async def ban(self, interaction: discord.Interaction, member: discord.Member, reason: Reason):
        """Üyeyi mesajlarını silmeden yasaklar."""
        await perform(interaction, member, "ban", reason)

    @ac.command(name="susturmakaldır", description="Üyenin iletişim kısıtlamasını kaldırır.")
    @ac.rename(member="üye", reason="sebep")
    @ac.describe(member="Kısıtlaması kaldırılacak üye", reason="İşlemin gerekçesi")
    async def untimeout(self, interaction, member: discord.Member, reason: Reason):
        """Üyenin iletişim kısıtlamasını kaldırır."""
        await perform(interaction, member, "untimeout", reason)

    @ac.command(
        name="notekle",
        description="Üyenin siciline sadece yetkililerin görebileceği bir not ekler.",
    )
    @ac.rename(member="üye", reason="not")
    @ac.describe(member="Hakkında not yazılacak üye", reason="Yetkili notu")
    async def note(self, interaction, member: discord.Member, reason: Reason):
        """Üyenin siciline sadece yetkililerin görebileceği bir not ekler."""
        await perform(interaction, member, "note", reason)

    @ac.command(name="yasakkaldır", description="Sunucu sahibi bir kullanıcının yasağını kaldırır.")
    @ac.rename(member_id="üye_kimliği", reason="sebep")
    @ac.describe(member_id="Yasaklanan kişinin sayısal kimliği", reason="İşlemin gerekçesi")
    async def unban(self, interaction, member_id: ac.Range[str, 16, 19], reason: Reason):
        """Sunucu sahibi bir kullanıcının yasağını kaldırır."""
        guild, _, _ = access(interaction, True)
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
        await audit_event(
            interaction.client,
            guild,
            f"#{case} • {member_id} yasağı kaldırıldı.",
            actor_id=interaction.user.id,
        )
        await reply(interaction, "Yasak kaldırıldı", f"#{case} • {member_id}")

    unban.autocomplete("member_id")(suggest.bans)

    @ac.command(
        name="uyarısil", description="Sunucu sahibi bir uyarıyı geçmişi koruyarak iptal eder."
    )
    @ac.rename(case="işlem")
    @ac.describe(case="Uyarının işlem numarası")
    async def revoke(self, interaction, case: ac.Range[int, 1]):
        """Sunucu sahibi bir uyarıyı geçmişi koruyarak iptal eder."""
        guild, _, _ = access(interaction, True)
        interaction.client.store.revoke(guild.id, interaction.user.id, case)
        await audit_event(
            interaction.client,
            guild,
            f"#{case} • Uyarı iptal edildi.",
            actor_id=interaction.user.id,
        )
        await reply(interaction, "Uyarı iptal edildi", f"#{case}")

    revoke.autocomplete("case")(suggest.warnings)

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
        await reply(interaction, "İşlem geçmişi", "\n\n".join(lines) or "Kayıt yok.")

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
