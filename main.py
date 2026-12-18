import logging
import os
from datetime import timedelta
from pathlib import Path

import discord
from discord import app_commands as ac
from dotenv import load_dotenv

from storage import Denied, Store

ACTION_LABELS = {
    "approve": "Üye onayı",
    "warn": "Uyarı",
    "timeout": "İletişim kısıtlaması",
    "kick": "Sunucudan çıkarma",
    "ban": "Yasaklama",
}
STATUS_LABELS = {
    "pending": "Bekliyor",
    "completed": "Tamamlandı",
    "rejected": "Reddedildi",
    "unknown": "Sonuç belirsiz",
}

ROOT = Path(__file__).resolve().parent
allowed = set()
db: Store


class Client(discord.Client):
    async def setup_hook(self):
        for guild_id in allowed:
            guild = discord.Object(id=guild_id)
            tree.copy_global_to(guild=guild)
            await tree.sync(guild=guild)

    async def on_ready(self):
        print(f"{self.user} çevrimiçi. İzinli sunucu sayısı {len(allowed)}")


client = Client(
    intents=discord.Intents(guilds=True), allowed_mentions=discord.AllowedMentions.none()
)
tree = ac.CommandTree(client)


@tree.error
async def error(interaction, exc):
    cause = getattr(exc, "original", exc)
    if isinstance(cause, Denied):
        message = str(cause)
    elif isinstance(cause, discord.HTTPException):
        message = (
            f"Discord hatası ({cause.code}). İşlem durumunu, izinleri ve rol sırasını kontrol et."
        )
    else:
        logging.getLogger(__name__).error("Komut hatası", exc_info=cause)
        message = "İşlem doğrulanamadı. Tekrarlamadan önce geçmişi kontrol et."
    if interaction.response.is_done():
        await interaction.followup.send(message, ephemeral=True)
    else:
        await interaction.response.send_message(message, ephemeral=True)


def access(interaction, owner_only=False):
    guild = interaction.guild
    if not guild or guild.id not in allowed:
        raise Denied("Bu sunucu etkin değil.")
    owner = interaction.user.id == guild.owner_id
    if owner_only and not owner:
        raise Denied("Yalnızca sunucu sahibi kullanabilir.")
    roles = db.roles(guild.id)
    if not owner and (
        not roles or not guild.get_role(roles[0]) or not interaction.user.get_role(roles[0])
    ):
        raise Denied("Moderatör yetkin yok.")
    return guild, owner, roles


def safe_role(guild, role):
    if not role or role.is_default() or role.managed:
        raise Denied("Normal bir sunucu rolü seç.")
    # Only ordinary chat, voice and viewing permissions may be granted.
    safe = discord.Permissions.none()
    safe.update(
        view_channel=True,
        send_messages=True,
        read_message_history=True,
        add_reactions=True,
        embed_links=True,
        attach_files=True,
        connect=True,
        speak=True,
        stream=True,
        use_voice_activation=True,
        use_application_commands=True,
        send_messages_in_threads=True,
        external_emojis=True,
        change_nickname=True,
    )
    for permissions in [role.permissions] + [
        channel.overwrites_for(role).pair()[0] for channel in guild.channels
    ]:
        if permissions.value & ~safe.value:
            raise Denied(
                "Rolde izin listesi dışında yetkiler var. Boş bir rol kullan veya kanal izinlerini kontrol et."
            )


@tree.command(
    name="kurulum", description="Sunucu sahibi moderatör ve onaylı üye rollerini belirler."
)
@ac.rename(moderator="moderatör", member="üye")
@ac.describe(
    moderator="Moderasyon komutlarını kullanacak rol", member="Onaylanan kişilere verilecek rol"
)
async def setup(interaction: discord.Interaction, moderator: discord.Role, member: discord.Role):
    guild, _, _ = access(interaction, True)
    safe_role(guild, moderator)
    safe_role(guild, member)
    if not guild.me.top_role > moderator > member:
        raise Denied("Rol sırası yukarıdan aşağıya Bot > Moderatör > Üye olmalı.")
    db.setup(guild.id, moderator.id, member.id)
    await interaction.response.send_message("Roller kaydedildi.", ephemeral=True)


def check_target(guild, actor, target, owner, moderator_id):
    if target.bot or target.id in (guild.owner_id, actor.id):
        raise Denied("Bu üyeye işlem yapılamaz.")
    if target.top_role >= guild.me.top_role:
        raise Denied("Botun rolü hedefin üzerinde olmalı.")
    if not owner and (
        target.get_role(moderator_id)
        or target.top_role >= guild.get_role(moderator_id)
        or target.guild_permissions.administrator
    ):
        raise Denied("Yetkililere veya eşit ve üst rollere işlem yapamazsın.")


async def perform(interaction, member, action, reason, minutes=None):
    guild, owner, roles = access(interaction)
    if not roles:
        raise Denied("Önce /kurulum çalıştır.")
    if not reason.strip():
        raise Denied("Sebep boş olamaz.")
    await interaction.response.defer(ephemeral=True)
    target = await guild.fetch_member(member.id)
    check_target(guild, interaction.user, target, owner, roles[0])
    if action == "approve":
        role = guild.get_role(roles[1])
        safe_role(guild, role)
        moderator_role = guild.get_role(roles[0])
        if (
            not moderator_role
            or not guild.me.top_role > moderator_role > role
            or target.get_role(role.id)
        ):
            raise Denied("Rol sırası değişmiş veya üye zaten onaylı.")
    if minutes:
        reason = f"{minutes} dk • {reason}"
    case = db.reserve(guild.id, interaction.user.id, target.id, action, reason, owner)
    audit = f"#{case} | {interaction.user.id} | {reason}"
    try:
        if action == "ban":
            await guild.ban(target, reason=audit, delete_message_seconds=0)
        elif action == "kick":
            await target.kick(reason=audit)
        elif action == "timeout":
            await target.timeout(timedelta(minutes=minutes), reason=audit)
        elif action == "approve":
            await target.add_roles(role, reason=audit)
        elif action != "warn":
            raise ValueError(action)
    except discord.HTTPException as exc:
        db.finish(case, "rejected" if 400 <= exc.status < 500 else "unknown")
        raise
    db.finish(case, "completed")
    result = f"#{case} • {ACTION_LABELS[action]} • {target.mention} • {reason}"
    if action == "warn":
        try:
            await target.send(f"{guild.name} sunucusunda uyarı aldın. #{case} • {reason}")
        except discord.HTTPException:
            result += " (Uyarı kaydedildi, özel mesaj iletilemedi.)"
    await interaction.followup.send(result, ephemeral=True)


Reason = ac.Range[str, 1, 180]


@tree.command(name="onayla", description="Sunucudaki üyeye önceden belirlenmiş Üye rolünü verir.")
@ac.rename(member="üye")
@ac.describe(member="Onaylanacak üye")
async def approve(interaction: discord.Interaction, member: discord.Member):
    await perform(interaction, member, "approve", "Üye onayı")


@tree.command(name="uyar", description="Uyarıyı kaydeder ve üyeye özel mesaj göndermeyi dener.")
@ac.rename(member="üye", reason="sebep")
@ac.describe(member="Uyarılacak üye", reason="İşlemin gerekçesi (en fazla 180 karakter)")
async def warn(interaction: discord.Interaction, member: discord.Member, reason: Reason):
    await perform(interaction, member, "warn", reason)


@tree.command(name="sustur", description="Üyeye en fazla 24 saat iletişim kısıtlaması uygular.")
@ac.rename(member="üye", minutes="dakika", reason="sebep")
@ac.describe(
    member="İletişimi kısıtlanacak üye",
    minutes="Kısıtlama süresi (1–1440 dakika)",
    reason="İşlemin gerekçesi (en fazla 180 karakter)",
)
async def timeout(
    interaction: discord.Interaction,
    member: discord.Member,
    minutes: ac.Range[int, 1, 1440],
    reason: Reason,
):
    await perform(interaction, member, "timeout", reason, minutes)


@tree.command(name="at", description="Üyeyi sunucudan çıkarır.")
@ac.rename(member="üye", reason="sebep")
@ac.describe(member="Sunucudan çıkarılacak üye", reason="İşlemin gerekçesi (en fazla 180 karakter)")
async def kick(interaction: discord.Interaction, member: discord.Member, reason: Reason):
    await perform(interaction, member, "kick", reason)


@tree.command(name="yasakla", description="Üyeyi mesajlarını silmeden yasaklar.")
@ac.rename(member="üye", reason="sebep")
@ac.describe(member="Yasaklanacak üye", reason="İşlemin gerekçesi (en fazla 180 karakter)")
async def ban(interaction: discord.Interaction, member: discord.Member, reason: Reason):
    await perform(interaction, member, "ban", reason)


@tree.command(
    name="geçmiş",
    description="Son 8 işlemi gösterir. Ayrılan üyeler için kimlik numarası girilebilir.",
)
@ac.rename(member_id="üye_kimliği")
@ac.describe(member_id="Geçmişi gösterilecek kişinin Discord kullanıcı kimliği")
async def history(interaction: discord.Interaction, member_id: str | None = None):
    guild, _, _ = access(interaction)
    if member_id and (not member_id.isdecimal() or len(member_id) > 19 or int(member_id) >= 2**63):
        raise Denied("Geçerli bir kullanıcı kimliği gir.")
    rows = db.history(guild.id, int(member_id) if member_id else None)
    lines = [
        f"#{case_id} <t:{int(created)}:R> {ACTION_LABELS.get(action, 'Bilinmeyen işlem')} • "
        f"{STATUS_LABELS.get(status, 'Sonuç belirsiz')} • <@{actor}> → <@{target}>\n"
        + discord.utils.escape_markdown(reason[:65])
        for case_id, actor, target, action, reason, created, status in rows
    ]
    await interaction.response.send_message("\n".join(lines) or "Kayıt yok.", ephemeral=True)


if __name__ == "__main__":
    load_dotenv(ROOT / ".env")
    token = os.getenv("DISCORD_TOKEN", "").strip()
    ids = os.getenv("GUILD_IDS", "").split(",")
    if not token or not all(x.strip().isdigit() and 16 <= len(x.strip()) <= 20 for x in ids):
        raise SystemExit(".env dosyasına DISCORD_TOKEN ve GUILD_IDS gir.")
    allowed.update(map(int, ids))
    db = Store(Path(os.getenv("BOT_DATA_DIR", ROOT)) / "bot.sqlite3")
    client.run(token)
