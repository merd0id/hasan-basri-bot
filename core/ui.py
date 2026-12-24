"""Etkileşim yanıtları ve onay düğmeleri."""

import asyncio
import logging
import re
import time

import aiohttp
import discord

from core.presentation import command_card
from core.screens import CONFIRMED, COUNTDOWN, ERROR, SUCCESS, personal
from core.theme import ORANGE


# Etiketin yanına numarayı ekler. Aynı adlı üyelerde ceza verilecek hesabın karışmasını önler.
# Çağıran: services.moderation.perform.
def target_label(member):
    """Üye etiketini Discord kimliğiyle birlikte göster."""
    return f"{member.mention} ({member.id})"


# Metni command_card ile karta çevirir. Yanıt daha önce ertelendiyse followup, değilse ilk yanıt
# olarak yollar, komutlar bu farkı düşünmez.
# Çağıran: cogs.admin.Admin.lock, cogs.admin.Admin.unlock, cogs.admin.Admin.slowmode,
# cogs.admin.Admin.emergency ve 74 yer daha.
# Kullandığı: core.screens.personal, core.presentation.command_card.
async def reply(interaction, title, body, *, seconds=None):
    """Etkileşimin durumuna uygun yanıtı gönder."""
    await personal(
        interaction,
        mode="followup" if interaction.response.is_done() else "send",
        embed=command_card(interaction, title, body),
        seconds=seconds,
    )


# Forma yazılan tam sayıyı okur. Bot tutarları 1.000 biçiminde gösterdiği için aynı yazım ve kenar
# boşlukları kabul edilir. Sayı değilse None döner, sınırı çağıran denetler.
# Çağıran: cogs.bank.Amount.on_submit, cogs.casino.Limits.on_submit, cogs.casino.Stake.on_submit,
# cogs.hub.DrawForm.on_submit ve cogs.rooms.EditRoom.on_submit.
def whole(text):
    """Binlik ayırıcılı veya düz tam sayıyı oku."""
    text = text.strip()
    if re.fullmatch(r"[0-9]{1,3}([. ][0-9]{3})+", text):
        text = re.sub(r"[. ]", "", text)
    return int(text) if re.fullmatch(r"[0-9]{1,12}", text) else None


# Çalışan geri sayımların referansını tut, yoksa Python görevi erken silebilir.
COUNTDOWNS = set()


# Saniyeyi saat ve dakikaya böler. precise=False ödül gibi uzun beklemelerde saniyeyi gizler.
# Çağıran: cogs.arcade.Arcade.wallet, countdown.card.
def remaining(seconds, precise=True):
    """Kalan süreyi saat, dakika ve istenirse saniye olarak yaz."""
    minutes, sec = divmod(max(0, int(seconds)), 60)
    hours, minutes = divmod(minutes, 60)
    if not precise:
        return f"{hours} saat {minutes:02} dakika" if hours or minutes else "1 dakikadan az"
    return f"{hours} saat {minutes:02} dakika {sec:02} saniye"


# Bekleme kartını gönderir ve 14 dakika boyunca her saniye yenileyen görevi başlatır. COUNTDOWNS,
# görev sürerken bellekten silinmesini önler.
# Çağıran: cogs.arcade.Arcade.daily, cogs.arcade.Arcade.work.
# Kullandığı: core.screens.personal.
async def countdown(interaction, title, body, until, command):
    """Kart açık kaldığı sürece kalan süreyi canlı göster."""

    # Kalan süreyi o anki saate göre yeniden hesaplayıp kartı üretir.
    # Çağıran: countdown, countdown.tick.
    # Kullandığı: remaining, core.presentation.command_card.
    def card():
        left = until - time.time()
        text = f"⏳ **{remaining(left)}**" if left > 0 else "✅ **Hazır!**"
        return command_card(
            interaction,
            title,
            f"{body}\n{text}\n\n<t:{until}:f> itibarıyla **/{command}** yazabilirsin.",
        )

    view = discord.ui.View(timeout=COUNTDOWN)
    await personal(interaction, embed=card(), view=view, seconds=COUNTDOWN)

    # Ekran kapanana veya süre dolana kadar kartı düzenler. Mesaj silinmişse sessizce biter, geçici
    # hatada sonraki saniye yeniden dener.
    # Çağıran: countdown.
    # Kullandığı: countdown.card.
    async def tick():
        failures = 0
        while not view.is_finished():
            # Tam saniyeye hizala. Sabit bir saniye beklemek isteğin süresi kadar geri kalır.
            await asyncio.sleep((until - time.time()) % 1 or 1)
            if view.is_finished():
                return
            try:
                await interaction.edit_original_response(embed=card())
                failures = 0
            except discord.NotFound:
                return
            except (discord.HTTPException, aiohttp.ClientError, OSError) as exc:
                failures += 1
                if failures < 5 and getattr(exc, "status", 500) >= 500:
                    continue
                # Kesin tarih kartta yazılı. Sayaç dursa da bilgi eksilmez.
                logging.getLogger(__name__).warning("Geri sayım yenilenemedi.", exc_info=True)
                return
            if time.time() >= until:
                return

    task = asyncio.create_task(tick())
    COUNTDOWNS.add(task)
    task.add_done_callback(COUNTDOWNS.discard)


# Geri alınması zor işlemlerden önce gösterilen Onayla ve Vazgeç düğmeleri.
# Kullanan: confirm.
# Temel sınıf: discord.ui.View.
class Confirmation(discord.ui.View):
    # Karar gelene kadar accepted False kalır. Süre dolarsa da işlem yapılmamış olur.
    def __init__(self, actor):
        """Kararı yalnızca actor kimliğine bağla ve 35 saniye bekle."""
        super().__init__(timeout=35)
        self.actor = actor
        self.accepted = False

    # Kimliği karşılaştırır, başkasının onayı sayılmaz.
    # Çağıran: her tıklamadan önce discord.py.
    async def interaction_check(self, interaction):
        """Yalnızca onay istenen hesabın düğmeye basmasına izin ver."""
        return interaction.user.id == self.actor

    # Kartı günceller, accepted değerini True yapar ve bekleyen confirm işlevini uyandırır.
    # Çağıran: düğmeye basılması.
    # Kullandığı: core.screens.personal.
    @discord.ui.button(label="Onayla", emoji="✅", style=discord.ButtonStyle.danger)
    async def accept(self, interaction, button):
        """Onay seçimini kaydet."""
        await personal(
            interaction,
            mode="edit",
            embed=None,
            seconds=SUCCESS,
            content="✅ Onayın alındı.",
        )
        self.accepted = True
        self.stop()

    # Kartı günceller ve beklemeyi bitirir, accepted False kaldığı için işlem yapılmaz.
    # Çağıran: düğmeye basılması.
    # Kullandığı: core.screens.personal.
    @discord.ui.button(label="Vazgeç", emoji="↩️")
    async def cancel(self, interaction, button):
        """İptal seçimini kaydet."""
        await personal(
            interaction, mode="edit", embed=None, content="İşlem iptal edildi.", seconds=SUCCESS
        )
        self.stop()


# Onay kartını gösterir ve düğmeye basılmasını bekler. True dönerse çağıran, koşulları yeniden
# denetleyip işlemi yapar. CONFIRMED işareti sonucun onay kartının yerine yazılmasını sağlar.
# Çağıran: cogs.arcade.checkout, cogs.automation.Automation.manage, cogs.content_guard.review,
# cogs.controls.Controls.shield ve 17 yer daha.
# Kullandığı: core.panel_actor.PanelInteraction, Confirmation, core.screens.personal.
async def confirm(interaction, text):
    """Kullanıcının kararını veya zaman aşımını bekle."""
    from core.panel_actor import PanelInteraction

    if isinstance(interaction, PanelInteraction):
        # Web panelinde onay, istek gönderilmeden önce tarayıcıda alınır.
        return True
    view = Confirmation(interaction.user.id)
    await interaction.response.send_message(
        embed=discord.Embed(
            title="⚠️  İşlemi onaylıyor musun?", description=text, color=ORANGE
        ).set_footer(text="35 saniye içinde onaylamazsan işlem iptal edilir."),
        view=view,
        ephemeral=True,
    )
    if await view.wait():
        await personal(
            interaction, mode="original", embed=None, content="Onay süresi doldu.", seconds=ERROR
        )
    elif view.accepted and hasattr(interaction, "extras"):
        interaction.extras[CONFIRMED] = True
    return view.accepted
