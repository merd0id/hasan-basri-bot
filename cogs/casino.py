"""Kişisel Casino masası. Her seçim en fazla bir kez harcama yapar."""

import asyncio
from contextlib import closing
from io import BytesIO
from pathlib import Path
from typing import Literal

import discord
from discord import app_commands as ac
from discord.ext import commands

from cogs.duel import challenge
from cogs.hub import View, module
from core.errors import error
from core.presentation import GROUPS, heading
from core.screens import MENU, personal, screen_modal
from core.theme import GOLD, GREEN, ORANGE, RED
from core.ui import whole
from database.modules import balance
from database.store import Denied
from services.casino_art import animation
from services.games import COLORS, GAMES, OUTSIDE, RANGES, limits, play
from services.wheel_render import render_spin

DICE = Path(__file__).resolve().parents[1] / "services" / "assets"


CHIPS = (5, 10, 25, 50, 100)


# Üyenin kendi bahis, günlük kayıp ve mola sınırlarını girdiği formdur. Sorumlu oyun sınırları masa
# menüsünden açılır.
# Kullanan: Table.open_limits.
# Temel sınıf: discord.ui.Modal.
class Limits(discord.ui.Modal, title="Oyun sınırların · Basri Coin"):
    stake = discord.ui.TextInput(label="En yüksek bahis · 1–100.000", max_length=7)
    loss = discord.ui.TextInput(label="Günlük toplam kayıp · 0 oyunu durdurur", max_length=10)

    pause = discord.ui.TextInput(
        label="Mola süresi (saat) · Kısaltılamaz, 1–168", required=False, max_length=3
    )

    # Sınırları doğrulayıp kaydeder. Molayı yalnızca uzatır, üye daha kısa süre girerek mevcut
    # molayı bitiremez.
    # Çağıran: form gönderilince discord.py.
    # Kullandığı: database.store.Denied, cogs.hub.module, core.screens.personal.
    async def on_submit(self, i):
        hours = whole(self.pause.value) if self.pause.value.strip() else 0
        if hours is None or (self.pause.value.strip() and not 1 <= hours <= 168):
            raise Denied("Mola için 1–168 saat gir.")
        db = module(i, "games").db
        stake, loss = whole(self.stake.value), whole(self.loss.value)
        if stake is None or loss is None or not 1 <= stake <= 100000:
            raise Denied("Geçerli bahis ve kayıp sınırları gir.")
        with db:
            if hours:
                db.execute(
                    "INSERT INTO hb_pause VALUES(?,?,unixepoch()+?) ON CONFLICT(guild,user) DO UPDATE SET until=max(until,excluded.until)",
                    (i.guild_id, i.user.id, hours * 3600),
                )
            db.execute(
                "INSERT OR REPLACE INTO hb_limits VALUES(?,?,?,?)",
                (i.guild_id, i.user.id, stake, loss),
            )
        await personal(i, "Sınırların kaydedildi. Kazançlar kayıp sınırını artırmaz.")

    # Form hatasını ortak kişisel hata yanıtına çevirir.
    # Çağıran: hata oluşunca discord.py.
    # Kullandığı: core.errors.error.
    async def on_error(self, i, exc):
        await error(i, exc)


# Rulette tek sayı tahmini alan formdur.
# Kullanan: Table.add.click.
# Temel sınıf: discord.ui.Modal.
class Number(discord.ui.Modal, title="Sayı seç · 36 kat ödeme"):
    number = discord.ui.TextInput(label="Sayı (0–36)", max_length=2)

    # Formu açan masayı saklar, seçim aynı bahis ve kullanım durumuyla sürer.
    def __init__(self, table):
        super().__init__()
        self.table = table

    # Yazılan sayıyı masanın choose işlevine verir. Sayının geçerliliğini oyun servisi denetler.
    # Çağıran: form gönderilince discord.py.
    async def on_submit(self, i):
        await self.table.choose(i, "rulet", self.number.value.strip())

    # Geçersiz sayı veya bakiye hatasını üyeye gösterir.
    # Çağıran: hata oluşunca discord.py.
    # Kullandığı: core.errors.error.
    async def on_error(self, i, exc):
        await error(i, exc)


# Özel bahis tutarı girilen formdur.
# Kullanan: Table.change_stake.
# Temel sınıf: discord.ui.Modal.
class Stake(discord.ui.Modal, title="Bahsi değiştir"):
    amount = discord.ui.TextInput(label="Basri Coin · 1–100.000", max_length=7)

    # Masayı ve oyun türünü saklar, şimdiki bahsi hazır değer yapar.
    def __init__(self, table, kind):
        super().__init__()
        self.table, self.kind = table, kind
        self.amount.default = str(table.stake)

    # Tutarı doğrulayıp masayı yeni bahisle açar. Bu adım coin harcamaz.
    # Çağıran: form gönderilince discord.py.
    # Kullandığı: database.store.Denied, Table.navigate.
    async def on_submit(self, i):
        value = whole(self.amount.value)
        if value is None or not 1 <= value <= 100000:
            raise Denied("1–100.000 arasında tam sayı gir.")
        # Tutarı kaydetmek tek başına para harcamaz.
        await self.table.navigate(i, self.kind, value)

    # Bahis formundaki hatayı üyeye iletir.
    # Çağıran: hata oluşunca discord.py.
    # Kullandığı: core.errors.error.
    async def on_error(self, i, exc):
        await error(i, exc)


# Casino lobisi, masa seçimleri ve süren elin düğmelerini aynı görünümde kurar. used işareti bir
# ekrandan iki kez harcama yapılmasını önler.
# Kullanan: menu, show.
# Temel sınıf: View.
class Table(View):
    # Oyun türüne, süren ele ve bakiyeye göre gereken düğmeleri yerleştirir. Yetersiz bakiyede
    # oynama düğmesini kapatır.
    # Kullandığı: Table.history.
    def __init__(self, stake, kind=None, token=None, *, replay=None, funds=None):
        super().__init__(timeout=900)
        self.stake, self.token, self.used = stake, token, False

        # Oyun ve tahmin bilgisini taşıyan düğme oluşturup masaya ekler. Farklı masaların düğmeleri
        # aynı davranışı paylaşır.
        # Çağıran: Table.
        def add(label, game, pick="", style=discord.ButtonStyle.secondary, row=0):
            b = discord.ui.Button(label=label, style=style, row=row)
            if kind and game and not token and replay is None and funds is not None:
                b.disabled = funds < stake

            # Düğmeye göre masayı açar, sayı formunu gösterir veya oyunu başlatır.
            # Çağıran: Table.add.
            # Kullandığı: Table.navigate, core.screens.screen_modal, Number, Table.choose.
            async def click(i):
                if kind is None:
                    await self.navigate(i, game, self.stake)
                elif pick == "sayı":
                    await i.response.send_modal(screen_modal(self, Number(self)))
                else:
                    await self.choose(i, game, pick)

            b.callback = click
            self.add_item(b)

        if not token:
            change = discord.ui.Button(label="Bahsi değiştir", row=2)

            # Özel bahis formunu açar.
            # Çağıran: Table.
            # Kullandığı: core.screens.screen_modal, Stake.
            async def change_stake(i):
                await i.response.send_modal(screen_modal(self, Stake(self, kind)))

            change.callback = change_stake
            self.add_item(change)

        if kind is None or replay is not None:
            limit = discord.ui.Button(label="Sınırlarım", emoji="⚖️", row=2)

            # Kayıtlı kişisel sınırları doldurarak sınır formunu açar.
            # Çağıran: Table.
            # Kullandığı: cogs.hub.module, services.games.limits, Limits,
            # core.screens.screen_modal.
            async def open_limits(i):
                db = module(i, "games").db
                cap, budget, *_ = limits(db, i.guild_id, i.user.id)
                modal = Limits()
                modal.stake.default = str(cap)
                modal.loss.default = str(budget) if budget is not None else None
                await i.response.send_modal(screen_modal(self, modal))

            limit.callback = open_limits
            self.add_item(limit)
            history = discord.ui.Button(label="🕘 Son 10 oyun", row=2)
            history.callback = self.history
            self.add_item(history)

        if replay is not None:
            label = f"Tekrar oyna · {stake} BC"
            # Diğer oyunların hamle adı üyeye bir şey anlatmaz, "oyna" gibi iç değerdir.
            if replay and kind in ("zar", "para", "rulet"):
                label += f" · {replay}"
            add(label, kind, replay, discord.ButtonStyle.primary)
            self.children[-1].disabled = funds < stake
            if kind in ("zar", "para", "rulet"):
                add("Tahmini değiştir", kind)
            add("↩ Masalara dön", None, row=2)
            return

        if kind == "rulet":
            for pick, style in zip(
                COLORS,
                [
                    discord.ButtonStyle.danger,
                    discord.ButtonStyle.secondary,
                    discord.ButtonStyle.success,
                ],
            ):
                add(pick.capitalize(), kind, pick, style)
            add("Sayı gir", kind, "sayı", discord.ButtonStyle.primary)
            for pick in OUTSIDE:
                add(pick, kind, pick, row=3)
            for pick in RANGES:
                add(pick, kind, pick, row=1)
        elif kind == "poker" and token:
            select = discord.ui.Select(
                placeholder="Soldan sağa · değiştirilecek kartları seç",
                options=[
                    discord.SelectOption(label=f"{n}. kart", value=str(n)) for n in range(1, 6)
                ],
                max_values=5,
                row=1,
            )

            # Pokerde seçilen kartları tek hamlede değiştirmek için choose işlevine verir.
            # Çağıran: Table.
            # Kullandığı: Table.choose.
            async def swap(i):
                await self.choose(i, "poker", ",".join(select.values))

            select.callback = swap
            self.add_item(select)
            add("Eli koru", kind, "kal", discord.ButtonStyle.primary)
        elif kind == "poker":
            add("Kartları dağıt", kind, "dağıt", discord.ButtonStyle.primary)
        elif kind in ("slot", "çark"):
            add("Oyna", kind, "oyna", discord.ButtonStyle.primary)
        elif kind == "blackjack" and not token:
            add("El başlat", kind, style=discord.ButtonStyle.primary)
        elif kind:
            for pick in {
                "zar": ["tek", "çift"],
                "para": ["yazı", "tura"],
                "blackjack": ["kart", "dur"],
            }[kind]:
                add(pick.capitalize(), kind, pick)
        else:
            for key, label in GAMES.items():
                add(
                    label,
                    key,
                    style=discord.ButtonStyle.primary,
                    row=3 if key in ("slot", "çark", "poker") else 0,
                )
            for amount in CHIPS:
                chip = discord.ui.Button(
                    label=f"{amount} BC",
                    style=discord.ButtonStyle.success
                    if amount == stake
                    else discord.ButtonStyle.secondary,
                    disabled=amount == stake or (funds is not None and amount > funds),
                    row=1,
                )

                # Hazır bahis düğmesindeki tutarla lobiyi yeniler. Döngüdeki değeri kendi
                # parametresinde tutar.
                # Çağıran: Table.
                # Kullandığı: Table.navigate.
                async def select_stake(i, value=amount):
                    await self.navigate(i, None, value)

                chip.callback = select_stake
                self.add_item(chip)

        if kind and not token:
            add("↩ Masalara dön", None, row=2)

    # Coin harcamadan başka masa veya bahis ekranına geçer. Discord isteği başarısızsa düğmeleri
    # yeniden kullanılabilir yapar.
    # Çağıran: Stake.on_submit, Table.add.click, Table.select_stake, Table.choose.
    # Kullandığı: database.store.Denied, cogs.hub.module, database.modules.balance, open_table.
    async def navigate(self, i, kind, stake):
        if self.used:
            raise Denied("Bu masa yenilendi.")
        db = module(i, "games").db
        funds = balance(db, i.guild_id, i.user.id)[0]
        self.used = True
        try:
            await open_table(i, stake, kind, funds, edit=True)
        except Exception:
            # Geçiş başarısızsa mevcut menüden tekrar denenebilir.
            self.used = False
            raise

    # Süresi dolan eli kapatıp son on oyunun sonucunu ve net toplamını gösterir.
    # Çağıran: Table.
    # Kullandığı: cogs.hub.module, services.games.play, database.modules.balance,
    # core.presentation.heading, core.screens.personal.
    async def history(self, i):
        db = module(i, "games").db
        gid, uid = i.guild_id, i.user.id
        play(db, gid, uid)
        rows = db.execute(
            "SELECT kind,stake,net,stamp,expired FROM casino_history WHERE guild=? AND user=? ORDER BY id DESC LIMIT 10",
            (gid, uid),
        ).fetchall()
        lines = [
            f"{GAMES.get(k, '⚔️ Düello')} · {stake} BC → **{net:+} BC** · <t:{stamp}:R>"
            + (" · Süre doldu" if expired else "")
            for k, stake, net, stamp, expired in rows
        ]
        card = discord.Embed(
            title="🕘 Son oyunlar",
            description="\n".join(lines) or "Henüz tamamlanan oyun yok.",
            color=GREEN,
        )
        card.set_footer(
            text=f"Net {sum(r[2] for r in rows):+} BC  •  Bakiye {balance(db, gid, uid)[0]} BC"
        )
        card.set_author(name=heading("Casino", "Geçmiş"))
        await personal(i, embed=card, seconds=MENU)

    # Tahmini play ile sonuçlandırır ve show ile ekrana getirir. Hata olursa ekran yeniden
    # denenebilir, başarıda düğmeler kapanır.
    # Çağıran: Table.add.click, Table.swap.
    # Kullandığı: database.store.Denied, cogs.hub.module, Table.navigate, services.games.play,
    # show.
    async def choose(self, i, kind, pick):
        if self.used:
            raise Denied("Bu seçim işlendi. /casino ile tekrar aç.")
        db = module(i, "games").db
        if not pick and kind != "blackjack":
            await self.navigate(i, kind, self.stake)
            return
        self.used = True
        try:
            await i.response.defer(ephemeral=True)
            turn = play(
                db,
                i.guild_id,
                i.user.id,
                kind if not self.token else None,
                pick,
                stake=self.stake,
                token=self.token,
            )
        except Exception:
            self.used = False
            raise
        await show(i, turn, db, pick)


# Lobiyi veya seçilen masayı gönderir ya da düzenler. Rulette bahis alanlarının resmini de ekler.
# Çağıran: Table.navigate, Casino.casino.
# Kullandığı: menu, core.screens.personal.
async def open_table(i, stake, kind, funds, *, edit=False):
    data = menu(stake, kind, funds)
    mode = "edit" if edit else "send"
    if kind == "rulet" and i.app_permissions.attach_files:
        with closing(discord.File(DICE / "rulet.png")) as file:
            data["embed"].set_image(url="attachment://rulet.png")
            await personal(
                i,
                **data,
                **({"attachments": [file]} if edit else {"file": file}),
                mode=mode,
                seconds=MENU,
            )
    else:
        await personal(i, **data, **({"attachments": []} if edit else {}), mode=mode, seconds=MENU)


# Lobi veya masa kuralları kartını ve uygun Table görünümünü üretir. Kazanılacak tutarları seçilen
# bahse göre yazar.
# Çağıran: open_table.
# Kullandığı: core.presentation.heading, Table.
def menu(stake, kind, funds):
    if kind is None:
        ready = funds >= stake
        card = discord.Embed(
            title="🎰  Casino lobisi",
            description="Bahsini seç, ardından bir masaya geç. Masa seçimi ücretsiz."
            if ready
            else f"⚠️ **{stake - funds} BC eksik.** Bahsi azalt veya `/günlük` ile ödül al.",
            color=GROUPS["community"][2] if ready else ORANGE,
        ).set_author(name=heading("Casino", "Masalar"))
        card.add_field(name="💰 Bakiye", value=f"**{funds}** Basri Coin")
        card.add_field(name="🎟️ Bahis", value=f"**{stake}** BC")
        card.add_field(
            name="🏦 Bahis sonrası", value=f"**{funds - stake}** BC" if ready else "Yetersiz bakiye"
        )
        card.add_field(
            name="Masalar  ·  Kazanırsan alacağın tutar",
            value=(
                "🎰 **Slot**  ·  🎯 **Çark**  ·  ♠️ **Poker**\nÖdeme tablosu için masayı seç.\n\n"
                f"🎲 **Zar**  ·  Üç yüzün toplamı tek mi çift mi?  **{2 * stake} BC**\n"
                f"🪙 **Yazı tura**  ·  1 TL mi, ay yıldız mı?  **{2 * stake} BC**\n"
                f"🃏 **Blackjack**  ·  21’i aşmadan masayı yen.  **{2 * stake} BC**\n"
                "🎡 **Rulet**  ·  Renk, aralık veya sayı seç.\n"
                f"› Kırmızı, siyah veya 18 sayı  **{2 * stake} BC**\n"
                f"› 12 sayı  **{3 * stake} BC**  ·  Tek numara (0 dahil)  **{36 * stake} BC**"
            ),
            inline=False,
        )
        card.set_footer(
            text="Ödemeler bahsi içerir • Yeşil düğme seçili tutarı gösterir."
            if stake in CHIPS
            else "Ödemeler bahsi içerir • Özel bahis seçili."
        )
        return {"embed": card, "view": Table(stake, funds=funds)}
    text = {
        "slot": "Beş simge · Üçü aynıysa 10×, ikisi aynıysa iade.",
        "çark": "Sekiz eşit dilim · Dört boş, iki iade, bir 2× ve bir 4×.",
        "poker": "Beş kart · Bir kez kart değiştir veya elini koru. 15 dk işlem yapılmazsa bahis kaybedilir. Çift iade, iki çift 3×, üçlü 4×, kent 6×, renk 8×, ful 12×, kare 25×, sıralı renk 50×.",
        "blackjack": "21’i geçmeden masayı yen. El başlatınca bahis düşer. Beraberlikte bahis iade edilir.",
        "zar": "Görünen üç yüzün toplamı tek mi çift mi? · 2×",
        "para": "Yazı (1 TL) veya tura (ay yıldız) · 2×",
        "rulet": "Renk (kırmızı / siyah), tek / çift veya 18 sayı · 2×\nDüzine veya yatay sıra (2:1) · 3×  •  Yeşil (0) veya belirli sayı · 36×\nSıfır tek ve çift bahislerine dahil değildir.",
    }
    card = discord.Embed(
        title=GAMES[kind],
        description=text[kind],
        color=GROUPS["community"][2] if funds >= stake else ORANGE,
    ).set_author(name=heading("Casino", "Masa kuralları"))
    card.add_field(name="💰 Bakiye", value=f"**{funds}** BC")
    card.add_field(name="🎟️ Bahis", value=f"**{stake}** BC")
    card.set_footer(
        text="Ödemeye bahis dahil • Blackjack’te 15 dk hareketsizlik bahsi kaybettirir."
        if kind == "blackjack"
        else "Ödemeye bahis dahil."
    )
    if funds < stake:
        card.set_footer(text=f"⚠️ {stake - funds} BC eksik. Bahsi azalt veya masalara dön.")
    return {"embed": card, "view": Table(stake, kind, funds=funds)}


# Oyun sonucunu, güncel bakiyeyi ve sonraki düğmeleri gösterir. Animasyon gönderilemese de ödeme
# tamamlandığı için metin sonucu mutlaka iletir.
# Çağıran: Table.choose, Casino.casino.
# Kullandığı: core.presentation.heading, database.modules.balance, services.games.limits, Table,
# services.wheel_render.render_spin ve 2 yer daha.
async def show(i, turn, db, pick):
    net = turn.payout - turn.stake if turn.payout is not None else None
    card = discord.Embed(
        title=GAMES[turn.kind],
        description=turn.message,
        color=GOLD if not net else GREEN if net > 0 else RED,
    )
    state = (
        "El devam ediyor"
        if net is None
        else "Kazandın"
        if net > 0
        else "Kaybettin"
        if net < 0
        else "Bahis iade edildi"
    )
    card.set_author(name=heading("Casino", state))
    card.add_field(name="🎟️ Bahis", value=f"{turn.stake} Basri Coin")
    card.add_field(
        name="📊 Net sonuç" if net is not None else "Sıradaki hamle",
        value=f"{net:+} Basri Coin"
        if net is not None
        else ("Kart seç veya kor" if turn.kind == "poker" else "Kart al veya dur"),
    )
    funds = balance(db, i.guild_id, i.user.id)[0]
    cap, budget, n, delta, lost = limits(db, i.guild_id, i.user.id)
    card.add_field(name="💰 Bakiye", value=f"{funds} Basri Coin")
    card.add_field(
        name="Bugün · TSİ",
        value=f"{n} el  ·  **{delta:+} BC**  ·  Kayıp {lost}"
        + (f" / {budget}" if budget is not None else "")
        + f" BC  ·  Bahis tavanı {cap} BC",
        inline=False,
    )
    if net is None:
        view = Table(turn.stake, turn.kind, turn.token)
        end = db.execute(
            "SELECT expires FROM games WHERE guild=? AND user=?", (i.guild_id, i.user.id)
        ).fetchone()[0]
        card.add_field(name="Elin bitişi", value=f"<t:{end}:T> · <t:{end}:R>", inline=False)
        card.set_footer(text="Süre dolarsa bahsi kaybedersin. Devam etmek için /casino")

    else:
        replay = "" if turn.kind == "blackjack" else "dağıt" if turn.kind == "poker" else pick
        view = Table(turn.stake, turn.kind, replay=replay, funds=funds)
        if funds < turn.stake:
            card.set_footer(text="Bakiye yetersiz. Bahsi azalt veya /günlük ile ödül al.")

    # Animasyon veya son resmi aynı mesaja yükler. Animasyon sırasında düğme göstermez, sonuçla
    # birlikte ekler.
    # Çağıran: show.
    # Kullandığı: core.screens.personal.
    async def send(embed, source, name, controls=None):
        with closing(discord.File(source, filename=name)) as file:
            embed.set_image(url="attachment://" + name)
            if controls is None:
                return await i.edit_original_response(embed=embed, attachments=[file], view=None)
            await personal(
                i,
                embed=embed,
                attachments=[file],
                view=controls,
                mode="original",
                command_name="casino",
                seconds=MENU if turn.payout is not None else 0,
            )

    if i.app_permissions.attach_files:
        try:
            if turn.kind == "rulet":
                spin, still, seconds = await asyncio.to_thread(
                    render_spin, int(turn.asset.split("-")[1])
                )
                await send(
                    discord.Embed(title=GAMES["rulet"], description="Top dönüyor…"),
                    BytesIO(spin),
                    "spin.gif",
                )
                await asyncio.sleep(seconds)
                await send(card, BytesIO(still), "result.png", view)
            elif turn.kind in ("zar", "para"):
                await send(
                    discord.Embed(title=GAMES[turn.kind]),
                    DICE / (turn.asset + ".gif"),
                    "spin.gif",
                )
                # Discord sonuç kartı düzenlenince aynı GIF'i baştan oynatabiliyor.
                coin = turn.kind == "para"
                await asyncio.sleep(1.9 if coin else 2.8)
                suffix = "-final.png" if coin else ".png"
                await send(card, DICE / (turn.asset + suffix), "result.png", view)
            else:
                await send(card, await asyncio.to_thread(animation, turn), "table.gif", view)
            return
        except (discord.HTTPException, OSError, ValueError):
            card.set_image(url=None)
    await personal(
        i,
        embed=card,
        view=view,
        attachments=[],
        mode="original",
        command_name="casino",
        seconds=MENU if turn.payout is not None else 0,
    )


PICKS = {"zar": ("tek", "çift"), "yazı-tura": ("yazı", "tura")}


# Casino komutunu ve tahmin önerilerini sağlar. Oyun kuralları services.games içinde kalır.
# Kullanan: core.bot.Bot.load_modules.
# Temel sınıf: commands.Cog.
class Casino(commands.Cog):
    # Süren el varsa onu açar, tahmin verildiyse hemen oynar, diğer durumda masayı gösterir.
    # Çağıran: Discord'da /casino komutu.
    # Kullandığı: cogs.hub.module, database.store.Denied, services.games.play, show, open_table ve
    # 1 yer daha.
    @ac.command(
        name="casino",
        description="Yedi masadan birini seç veya bir üyeyle düello yap. Sınırlarını da ayarla.",
    )
    @ac.describe(
        oyun="Masa seç veya menüyü aç",
        bahis="Basri Coin miktarı (varsayılan 5)",
        tahmin="Önce oyunu seç, ardından masanın önerilerinden birini seç.",
        rakip="Bahis için zar düellosuna çağıracağın üye",
    )
    @ac.guild_only()
    async def casino(
        self,
        i: discord.Interaction,
        oyun: Literal["zar", "yazı-tura", "blackjack", "rulet", "slot", "çark", "poker"]
        | None = None,
        bahis: ac.Range[int, 1, 100000] | None = None,
        tahmin: str | None = None,
        rakip: discord.Member | None = None,
    ):
        db = module(i, "games").db
        if bahis is None:
            bahis = 5
        if rakip:
            if oyun or tahmin:
                raise Denied("Düelloda yalnızca rakip ve bahis seçilir.")
            return await challenge(i, db, rakip, bahis)
        kind = "para" if oyun == "yazı-tura" else oyun
        if tahmin and kind not in ("zar", "para"):
            raise Denied("Tahmin için zar veya yazı-tura seç.")
        if tahmin and tahmin not in PICKS[oyun]:
            raise Denied("Geçerli tahminler • " + " veya ".join(PICKS[oyun]))
        turn = play(db, i.guild_id, i.user.id)
        if turn and kind not in (None, turn.kind):
            raise Denied("Açık oyun elini önce /casino ile tamamla.")
        if turn or tahmin:
            await i.response.defer(ephemeral=True, thinking=True)
        if not turn and tahmin:
            turn = play(db, i.guild_id, i.user.id, kind, tahmin or "", stake=bahis)
        if turn:
            await show(i, turn, db, tahmin or "")
        else:
            await open_table(i, bahis, kind, balance(db, i.guild_id, i.user.id)[0])

    # Seçilen oyuna uygun yazı, tura, tek veya çift tahminlerini önerir.
    # Çağıran: komut yazılırken otomatik tamamlama.
    @casino.autocomplete("tahmin")
    async def predictions(self, i: discord.Interaction, current: str):
        return [
            ac.Choice(name=v, value=v)
            for v in PICKS.get(i.namespace.oyun, ())
            if v.startswith(current.lower())
        ]
