"""Oyun düğmeleri, sonuç animasyonları ve Basri Coin komutları."""

import asyncio
from contextlib import closing
from typing import Literal

import discord
from discord import app_commands as ac
from discord.ext import commands

from cogs.bank import BankView
from cogs.hub import View, module
from core.permissions import policy_allows
from core.presentation import command_card
from core.screens import ERROR, INFO, personal
from core.ui import confirm, reply
from database.community import funds, gift, prices
from database.modules import DailyCooldown, balance, daily_deadline, transfer
from database.release import credit, purchase
from database.rewards import badges, series, weekly
from database.store import Denied
from services.cards import wallet_card
from services.games import GAMES
from services.ranking import today

FREE = ("gece", "orman", "okyanus", "günbatımı")
PAID = ("kutup", "lav", "galaksi")


def wardrobe_items(db, gid, uid):
    items = [
        item
        for (item,) in db.execute(
            "SELECT item FROM inventory WHERE guild=? AND user=? ORDER BY item", (gid, uid)
        )
    ]
    return {
        "theme": [*FREE, *(v for v in items if v in PAID)],
        "honor": ["-", *(v for v in items if v not in PAID)],
    }


class Wardrobe(View):
    """Yalnızca menüyü açan üyenin hâlâ sahip olduğu öğeleri uygula."""

    def __init__(self, i):
        super().__init__(timeout=180)
        self.actor = i.user.id
        for key, values in wardrobe_items(i.client.store.db, i.guild_id, self.actor).items():
            menu = discord.ui.Select(
                custom_id=key,
                placeholder="Tema seç" if key == "theme" else "Unvan seç",
                options=[
                    discord.SelectOption(label="Unvanı kaldır" if v == "-" else v, value=v)
                    for v in values[:25]
                ],
            )
            menu.callback = self.apply
            self.add_item(menu)

    async def apply(self, i):
        if i.user.id != self.actor or not all(policy_allows(i, n) for n in ("kart", "envanter")):
            raise Denied("Kendi /envanter menünü aç ve komut izinlerini kontrol et.")
        store = module(i, "rank")
        key = i.data["custom_id"]
        value = i.data["values"][0]
        if value not in wardrobe_items(module(i, "games").db, i.guild_id, self.actor).get(key, ()):
            raise Denied("Envanterini yenile.")
        store.put(i.guild_id, f"{key}:{self.actor}", None if value == "-" else value)
        await reply(
            i,
            "Profil güncellendi",
            "Unvan kaldırıldı." if value == "-" else f"Seçimin • **{value}** · /kullanıcıbilgi",
        )


class Arcade(commands.Cog):
    @ac.command(
        name="bakiye",
        description="Basri Coin bakiyeni ve oyun istatistiğini gösterir. Gerçek para değeri yoktur.",
    )
    async def wallet(self, i):
        """Basri Coin bakiyeni ve oyun istatistiğini gösterir. Gerçek para değeri yoktur."""
        db = module(i, "games").db
        coins, total, wins = balance(db, i.guild_id, i.user.id)
        deadline = daily_deadline(db, i.guild_id, i.user.id)
        rate = f"%{100 * wins / total:.0f}" if total else "—"
        amount = f"{coins:,}".replace(",", ".")
        summary = f"{amount} Basri Coin • {total} oyun • {wins} galibiyet • Kazanma oranı {rate}"
        card = discord.Embed(color=0xF3B64A)
        card.set_author(name=i.user.display_name, icon_url=str(i.user.display_avatar))
        card.add_field(
            name="Günlük ödül · 50 Basri Coin",
            value=(
                f"<t:{deadline}:R> · <t:{deadline}:f> itibarıyla **/günlük** yaz."
                if deadline
                else "Ödülün hazır! Almak için **/günlük** yaz."
            ),
            inline=False,
        )
        saved = funds(db, i.guild_id, i.user.id)[1]
        card.add_field(name="Banka", value=f"{saved:,} BC".replace(",", "."))
        card.add_field(name="Toplam varlık", value=f"{saved + coins:,} BC".replace(",", "."))
        card.set_footer(text="Oyun ve alışveriş için cüzdan kullanılır. Banka faiz vermez.")
        view = BankView(i.user.id)
        await i.response.defer(ephemeral=True, thinking=True)
        if i.app_permissions.attach_files:
            try:
                buf = await asyncio.to_thread(wallet_card, coins, total, wins)
                with closing(
                    discord.File(buf, filename="basri-coin.png", description=summary)
                ) as file:
                    card.set_image(url="attachment://basri-coin.png")
                    await personal(
                        i, embed=card, view=view, attachments=[file], mode="original", seconds=INFO
                    )
                return
            except (OSError, discord.HTTPException):
                card.set_image(url=None)
        card.title = "🪙  Basri Coin"
        card.description = summary
        await personal(i, embed=card, view=view, attachments=[], mode="original", seconds=INFO)

    @ac.command(name="günlük", description="Her 24 saatte bir 50 Basri Coin al.")
    async def daily(self, i):
        """Her 24 saatte bir 50 Basri Coin al."""
        try:
            coins, *_ = balance(module(i, "games").db, i.guild_id, i.user.id, True)
        except DailyCooldown as wait:
            return await reply(
                i,
                "Günlük ödülünü zaten aldın",
                f"**Sonraki 50 Basri Coin**  •  <t:{wait.available_at}:R>\n"
                f"<t:{wait.available_at}:f> itibarıyla yeniden **/günlük** yazabilirsin.",
                seconds=ERROR,
            )
        streak, _ = series(i.client.store.db, i.guild_id, i.user.id)
        bonus = " + 50 seri bonusu" if streak % 7 == 0 else ""
        await reply(
            i,
            {
                "Samimi": "Günlük ödülün hazır",
                "Eğlenceli": "Bugünkü harçlığın benden, evladım!",
            }.get(i.client.store.get(i.guild_id, "tone"), "Günlük ödül"),
            f"+50 Basri Coin{bonus} • Bakiye {coins} Basri Coin\nSeri • {streak} gün · Her 7. ödülde bonus",
        )

    @ac.command(name="transfer", description="Sunucudaki başka bir üyeye Basri Coin gönderir.")
    @ac.describe(üye="İşlem yapılacak sunucu üyesi", miktar="Gönderilecek Basri Coin miktarı")
    async def send(self, i, üye: discord.Member, miktar: ac.Range[int, 1, 100000]):
        """Sunucudaki başka bir üyeye Basri Coin gönderir."""
        if üye.bot:
            raise Denied("Bir kullanıcı seç.")
        transfer(module(i, "games").db, i.guild_id, i.user.id, üye.id, miktar)
        await reply(i, "Transfer", f"{üye.mention} • {miktar} Basri Coin")

    @ac.command(name="zenginler", description="Sunucunun en yüksek on bakiyesini gösterir.")
    @ac.describe(dönem="Toplam varlık veya son 7 ve 30 günün brüt kazancı")
    async def top(self, i, dönem: Literal["toplam", "hafta", "ay"] = "toplam"):
        """Sunucunun en yüksek on bakiyesini gösterir."""
        db = module(i, "games").db
        if dönem == "toplam":
            rows = db.execute(
                "SELECT user,balance+coalesce(amount,0) AS wealth FROM wallet LEFT JOIN vault USING(guild,user) WHERE guild=? ORDER BY wealth DESC,user LIMIT 10",
                (i.guild_id,),
            )
            label = "Toplam varlık"
        else:
            days = 7 if dönem == "hafta" else 30
            rows = db.execute(
                """SELECT user,sum(delta) FROM ledger WHERE guild=? AND created>=unixepoch()-? AND delta>0 AND reason NOT LIKE 'Transfer%' AND reason!='Bankadan çekme' GROUP BY user ORDER BY sum(delta) DESC,user LIMIT 10""",
                (i.guild_id, days * 86400),
            )
            label = f"Son {days} gün · Brüt kazanç"
        await reply(
            i,
            label,
            "\n".join(
                f"{['🥇', '🥈', '🥉'][rank - 1] if rank <= 3 else str(rank) + '.'} <@{u}>  ·  **{n} BC**"
                for rank, (u, n) in enumerate(rows, 1)
            )
            or "Henüz kayıt yok.",
        )

    @ac.command(name="çalış", description="Saatte bir 15 Basri Coin kazan.")
    async def work(self, i):
        """Saatte bir 15 Basri Coin kazan."""
        store = module(i, "games")
        key = f"work:{i.user.id}"
        with store.db:
            if not store.db.execute(
                """INSERT INTO preferences VALUES(?,?,unixepoch())
              ON CONFLICT(guild,key) DO UPDATE SET value=unixepoch()
              WHERE CAST(value AS INTEGER)<=unixepoch()-3600""",
                (i.guild_id, key),
            ).rowcount:
                raise Denied("Saatte bir çalışabilirsin.")
            credit(store.db, i.guild_id, i.user.id, 15, "Çalışma")
        await reply(i, "Çalışma tamamlandı", "+15 Basri Coin")

    @ac.command(
        name="market", description="Kart temalarını, unvanları ve günün indirimini gösterir."
    )
    async def shop(self, i):
        """Kart temalarını ve fiyatlarını gösterir."""
        db = module(i, "games").db
        catalog, sale = prices(today())
        owned = {
            row[0]
            for row in db.execute(
                "SELECT item FROM inventory WHERE guild=? AND user=?", (i.guild_id, i.user.id)
            )
        }
        card = discord.Embed(
            title="Kozmetik market",
            description=f"Bugünün fırsatı  ·  **{sale.capitalize()} %20 indirimli**\nHer gece Türkiye saatiyle 00.00’da yenilenir.",
            color=0xAD8BFF,
        )
        for (name, price), icon in zip(catalog.items(), ["❄️", "🌋", "🌌", "⭐", "🦉", "🏆"]):
            card.add_field(
                name=icon + "  " + name.capitalize(),
                value=f"**{price} BC**\n"
                + ("✓ Koleksiyonda" if name in owned else "Satın alınabilir"),
            )
        card.set_footer(text="/satınal ile al veya hediye et   ·   /envanter ile kullan")
        await personal(i, embed=card, seconds=INFO)

    @ac.command(name="satınal", description="Kendine veya başka bir üyeye tema veya unvan al.")
    @ac.describe(
        tema="Satın alınacak tema veya unvan", alıcı="Hediye edilecek üye, boşsa kendine alırsın"
    )
    async def buy(
        self,
        i,
        tema: Literal["kutup", "lav", "galaksi", "Kutup Yıldızı", "Gece Kuşu", "Masa Ustası"],
        alıcı: discord.Member | None = None,
    ):
        """Kendine veya başka bir üyeye marketten kart teması al."""
        db = module(i, "games").db
        price = prices(today())[0][tema]
        target = alıcı or i.user
        if target.bot:
            raise Denied("Botlara tema gönderilemez.")
        if not await confirm(
            i, f"{target.mention} için {tema} ürününe {price} Basri Coin harcanacak."
        ):
            return
        db = module(i, "games").db
        if price != prices(today())[0][tema]:
            raise Denied("Fiyat değişti. /market ile yeniden kontrol et.")
        if target.id == i.user.id:
            purchase(db, i.guild_id, i.user.id, tema, price)
        else:
            gift(db, i.guild_id, i.user.id, target.id, tema, price)
        await reply(
            i, "Ürün teslim edildi", f"{target.mention} • {tema} • /envanter ile etkinleştir."
        )

    @ac.command(
        name="envanter", description="Sahip olduğun temaları ve son on bakiye işlemini görüntüler."
    )
    async def inventory(self, i):
        """Sahip olduğun temaları ve son on bakiye işlemini görüntüler."""
        db = module(i, "games").db
        args = (i.guild_id, i.user.id)
        items = ", ".join(
            item
            for (item,) in db.execute("SELECT item FROM inventory WHERE guild=? AND user=?", args)
        )
        history = "\n".join(
            f"<t:{ts}:R> • {why} • {n:+} → {total}"
            for ts, why, n, total in db.execute(
                "SELECT created,reason,delta,total FROM ledger WHERE guild=? AND user=? ORDER BY id DESC LIMIT 10",
                args,
            )
        )
        store = i.client.store
        theme = store.get(i.guild_id, f"theme:{i.user.id}") or "gece"
        honor = store.get(i.guild_id, f"honor:{i.user.id}") or "Yok"
        card = command_card(
            i,
            "Envanter",
            f"**Tema** · {theme}   **Unvan** · {honor}\n{items or 'Henüz ek öğe yok'}\n\n{history}",
        )
        await personal(
            i,
            mode="followup" if i.response.is_done() else "send",
            embed=card,
            view=Wardrobe(i),
            seconds=INFO,
        )

    @ac.command(
        name="görev", description="Bugünkü üç galibiyet görevini kontrol et ve 25 Basri Coin al."
    )
    async def quest(self, i):
        """Bugünkü üç galibiyet görevini kontrol et ve 25 Basri Coin al."""
        db = module(i, "games").db
        gid, uid = i.guild_id, i.user.id
        with db:
            start = db.execute(
                "SELECT unixepoch('now','+3 hours','start of day','-3 hours')"
            ).fetchone()[0]
            rows = db.execute(
                "SELECT reason FROM ledger WHERE guild=? AND user=? AND created>=? AND delta>0",
                (gid, uid, start),
            )
            wins = sum(r in GAMES for (r,) in rows)
            paid = db.execute(
                "SELECT 1 FROM ledger WHERE guild=? AND user=? AND reason='Günlük görev' AND created>=?",
                (gid, uid, start),
            ).fetchone()
            result = "Üç oyun kazanıp tekrar /görev yaz."
            if paid:
                result = "Bugünkü ödülü aldın."
            elif wins >= 3:
                credit(db, gid, uid, 25, "Günlük görev")
                result = "Ödülün • +25 Basri Coin"
        challenge = ""
        if db.execute("SELECT 1 FROM sqlite_master WHERE name='rank_daily'").fetchone():
            day = today()
            metric, goal, label = [
                ("messages", 10, "puanlı mesaj"),
                ("seconds", 900, "saniye ses"),
                ("messages", 20, "puanlı mesaj"),
            ][day.toordinal() % 3]
            row = db.execute(
                "SELECT messages,seconds FROM rank_daily WHERE guild=? AND user=? AND day=?",
                (gid, uid, str(day)),
            ).fetchone() or (0, 0)
            current = row[metric == "seconds"]
            challenge = f"**Günün bonusu** · {min(goal, current)}/{goal} {label} · 15 BC"
            with db:
                if (
                    current >= goal
                    and not db.execute(
                        "SELECT 1 FROM ledger WHERE guild=? AND user=? AND created>=? AND reason='Aktivite bonusu'",
                        (gid, uid, start),
                    ).fetchone()
                ):
                    credit(db, gid, uid, 15, "Aktivite bonusu")
                if current >= goal:
                    challenge += " ✓ Alındı"
        loot = weekly(db, gid, uid, GAMES)
        total = (
            db.execute("SELECT won FROM wallet WHERE guild=? AND user=?", (gid, uid)).fetchone()
            or (0,)
        )[0]
        goal = next(
            (
                f"{total}/{target} · {label}"
                for target, label in [
                    (1, "İlk zafer"),
                    (10, "Seri galip"),
                    (50, "Usta"),
                    (100, "Oyuncu"),
                ]
                if total < target
            ),
            "Tüm zafer rozetleri tamamlandı",
        )
        medals = ", ".join(badges(db, gid, uid)) or "İlk zaferini kazan"
        await reply(
            i,
            "Görevler ve başarımlar",
            f"**{min(wins, 3)} / 3 galibiyet** • {result}\nYenilenme <t:{start + 86400}:R>\n\n{challenge}\n\n{loot}\n\nRozetler • {medals}\nZafer hedefi • {goal}",
        )
