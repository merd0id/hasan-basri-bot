"""Düello teklifinin kanal kartı ve düğmeleri."""

import discord

from core.errors import error
from core.permissions import policy_allows
from core.theme import GOLD, GRAY
from database.store import Denied
from services import duels


# Teklif kartındaki kabul ve ret düğmesidir. Kimliği teklif numarasını taşıdığı için bot yeniden
# başlayınca da çalışır.
# Kullanan: challenge, core.bot.Bot.setup_hook.
# Temel sınıf: discord.ui.DynamicItem.
class DuelButton(
    discord.ui.DynamicItem[discord.ui.Button], template=r"hb:duel:([0-9]{1,18}):(kabul|kapat)"
):
    """Rakip kabul eder veya reddeder, meydan okuyan iptal eder."""

    # Teklif numarasını ve işlemi düğmenin kimliğine yazar.
    def __init__(self, key, move):
        self.key, self.move = key, move
        yes = move == "kabul"
        super().__init__(
            discord.ui.Button(
                label="Kabul et" if yes else "Reddet / Vazgeç",
                emoji="⚔️" if yes else "🚪",
                style=discord.ButtonStyle.success if yes else discord.ButtonStyle.secondary,
                custom_id=f"hb:duel:{key}:{move}",
            )
        )

    # Basılan düğmeyi kimliğinden yeniden kurar.
    # Çağıran: kalıcı düğmeye basılınca discord.py.
    @classmethod
    async def from_custom_id(cls, interaction, item, match):
        return cls(int(match[1]), match[2])

    # Teklifi sonuçlandırır veya kapatır. Komut sınırı tıklama anında yeniden denetlenir, para geri
    # alma her zaman açıktır.
    # Çağıran: tıklama gelince discord.py.
    # Kullandığı: services.duels.accept, services.duels.cancel, core.errors.error.
    async def callback(self, i):
        try:
            if not i.guild or i.guild_id not in i.client.allowed:
                raise Denied("Sunucu etkin değil.")
            db = i.client.store.db
            if self.move == "kabul":
                from cogs.hub import module

                module(i, "games")
                if not policy_allows(i, "casino"):
                    raise Denied("Casino mevcut rolünle veya bu kanalda kullanılamıyor.")
                card = result_card(*duels.accept(db, i.guild_id, self.key, i.user.id))
            else:
                host, stake = duels.cancel(db, i.guild_id, self.key, i.user.id)
                word = "vazgeçti" if i.user.id == host else "teklifi reddetti"
                card = closed_card(
                    f"{i.user.mention} {word}. {stake} BC <@{host}> cüzdanına döndü."
                )
            await i.response.edit_message(
                content=None,
                embed=card,
                view=None,
                allowed_mentions=discord.AllowedMentions.none(),
            )
        except (Denied, discord.HTTPException) as exc:
            await error(i, exc)


# Zarları ve kazananı gösteren kartı kurar.
# Çağıran: DuelButton.callback.
def result_card(host, rival, stake, first, second, winner):
    """Düello sonucu kartı."""
    card = discord.Embed(
        title="⚔️  Düello bitti",
        description=f"🏆 <@{winner}> **{stake} Basri Coin** kazandı!",
        color=GOLD,
    )
    for name, uid, dice in (("Meydan okuyan", host, first), ("Rakip", rival, second)):
        card.add_field(name=name, value=f"<@{uid}>\n🎲 {dice[0]} + {dice[1]} = **{sum(dice)}**")
    return card


# Sonuçlanmadan kapanan teklifin kartını kurar.
# Çağıran: DuelButton.callback, refund.
def closed_card(text):
    """Kapanan teklif kartı."""
    return discord.Embed(title="⚔️  Düello kapandı", description=text, color=GRAY)


# Bahsi ayırıp teklifi kanala yazar. Mesaj gönderilemezse bahis hemen geri verilir.
# Çağıran: cogs.casino.Casino.casino.
# Kullandığı: services.duels.propose, services.duels.cancel, database.store.Denied.
async def challenge(i, db, rival, stake):
    """Üyeyi düelloya davet et."""
    if rival.bot or rival.id == i.user.id:
        raise Denied("Başka bir üye seç.")
    if not i.channel.permissions_for(rival).view_channel:
        raise Denied("Rakibin bu kanalı göremiyor.")
    key = duels.propose(db, i.guild_id, i.channel_id, i.user.id, rival.id, stake)
    card = discord.Embed(
        title="⚔️  Düello teklifi",
        description=(
            f"{i.user.mention}, {rival.mention} ile **{stake} Basri Coin** için zar atmak istiyor.\n"
            "İkişer zar atılır, toplamı yüksek olan iki bahsi de alır."
        ),
        color=GOLD,
    )
    card.set_footer(text="5 dakika içinde kabul edilmezse bahis geri verilir.")
    view = discord.ui.View(timeout=None)
    view.add_item(DuelButton(key, "kabul"))
    view.add_item(DuelButton(key, "kapat"))
    try:
        await i.response.send_message(
            rival.mention,
            embed=card,
            view=view,
            allowed_mentions=discord.AllowedMentions(users=[rival]),
        )
    except discord.HTTPException:
        try:
            duels.cancel(db, i.guild_id, key, i.user.id)
        except Denied:
            pass
        raise
    try:
        message = await i.original_response()
    except discord.HTTPException:
        # Teklif açık, düğmeleri çalışır. Yalnızca süre dolunca kartı güncellenemez.
        return
    with db:
        db.execute("UPDATE duels SET message=? WHERE id=?", (message.id, key))


# Süresi dolan tekliflerin bahsini geri verir, kartlarını kapatır. Kart silinmişse para yine döner.
# Çağıran: cogs.automation.Automation.duel_refunds.
# Kullandığı: services.duels.expire, closed_card.
async def refund(bot, g):
    """Kabul edilmeyen teklifleri kapat."""
    for cid, mid, host, stake in duels.expire(bot.store.db, g.id):
        channel = g.get_channel_or_thread(cid) if mid else None
        if not channel:
            continue
        try:
            await channel.get_partial_message(mid).edit(
                content=None,
                embed=closed_card(f"Süre doldu. {stake} BC <@{host}> cüzdanına döndü."),
                view=None,
                allowed_mentions=discord.AllowedMentions.none(),
            )
        except discord.HTTPException:
            continue
