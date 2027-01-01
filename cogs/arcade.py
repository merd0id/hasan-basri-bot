"""Oyun düğmeleri, sonuç animasyonları ve Basri Coin komutları."""

import asyncio
import time
from contextlib import closing
from typing import Literal

import discord
from discord import app_commands as ac
from discord.ext import commands

from cogs.bank import BankView
from cogs.hub import View, enabled, module
from core.permissions import policy_allows
from core.presentation import command_card
from core.screens import INFO, personal
from core.theme import ACCENT
from core.ui import confirm, countdown, remaining, reply
from database.community import funds, gift, prices
from database.logbook import fold
from database.modules import DailyCooldown, balance, daily_deadline, transfer
from database.release import credit, purchase
from database.rewards import badges, series, weekly
from database.store import Denied
from services import jobs, notices, quests, shop
from services.cards import wallet_card
from services.games import GAMES
from services.ranking import today

FREE = ("gece", "orman", "okyanus", "günbatımı")
PAID = ("kutup", "lav", "galaksi")


# Üyenin kullanabileceği temaları ve unvanları envanterden ayırır. Menü çizilirken ve seçim
# uygulanırken ayrı ayrı çağrılarak sahiplik doğrulanır.
# Çağıran: Wardrobe, Wardrobe.apply.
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


# Günün indirimli ürünlerini ve sunucunun özel ürünlerini tek karta dizer. Market komutu ve panel
# önizlemesi aynı kartı paylaşır.
# Çağıran: Arcade.shop, services.previews.market.
# Kullandığı: database.community.prices, services.ranking.today, services.shop.describe.
def market_card(db, gid, uid, special):
    """/market kartı, hazır ürünler ve üyenin sahip oldukları."""
    catalog, sale = prices(today())
    owned = {
        row[0]
        for row in db.execute("SELECT item FROM inventory WHERE guild=? AND user=?", (gid, uid))
    }
    card = discord.Embed(
        title="Kozmetik market",
        description=f"Bugünün fırsatı  ·  **{sale.capitalize()} %20 indirimli**\nHer gece Türkiye saatiyle 00.00’da yenilenir.",
        color=ACCENT,
    )
    for (name, price), icon in zip(catalog.items(), ["❄️", "🌋", "🌌", "⭐", "🦉", "🏆"]):
        card.add_field(
            name=icon + "  " + name.capitalize(),
            value=f"**{price} BC**\n" + ("✓ Koleksiyonda" if name in owned else "Satın alınabilir"),
        )
    for product in special[:12]:
        card.add_field(
            name=f"{shop.KINDS[product.kind][0]}  {product.name}",
            value=f"**{product.price} BC** · {shop.describe(product)}",
            inline=False,
        )
    card.set_footer(text="Menüden al veya /satınal ile hediye et   ·   /envanter ile kullan")
    return card, catalog, owned


# Envanter komutundaki tema ve unvan menülerini taşır. Üye satın aldığı ürünü buradan
# etkinleştirir.
# Kullanan: Arcade.inventory.
# Temel sınıf: View.
class Wardrobe(View):
    """Yalnızca menüyü açan üyenin hâlâ sahip olduğu öğeleri uygula."""

    # Üyenin sahip olduğu öğelerden iki seçim menüsü kurar ve hesabı menüye bağlar.
    # Kullandığı: wardrobe_items, Wardrobe.apply.
    def __init__(self, i):
        super().__init__(timeout=180)
        self.actor = i.user.id
        store = i.client.store
        current = {
            "theme": store.get(i.guild_id, f"theme:{self.actor}") or "gece",
            "honor": store.get(i.guild_id, f"honor:{self.actor}") or "-",
        }
        for key, values in wardrobe_items(store.db, i.guild_id, self.actor).items():
            menu = discord.ui.Select(
                custom_id=key,
                placeholder="Tema seç" if key == "theme" else "Unvan seç",
                options=[
                    discord.SelectOption(
                        label="Unvan yok" if v == "-" else v, value=v, default=v == current[key]
                    )
                    for v in values[:25]
                ],
            )
            menu.callback = self.apply
            self.add_item(menu)

    # Seçilen tema veya unvanı kaydeder. Menü açıldıktan sonra değişmiş olabilecek sahipliği ve
    # komut iznini yeniden sınar.
    # Çağıran: Wardrobe.
    # Kullandığı: core.permissions.policy_allows, database.store.Denied, cogs.hub.module,
    # wardrobe_items, inventory_card, core.screens.personal.
    async def apply(self, i):
        if i.user.id != self.actor or not all(policy_allows(i, n) for n in ("kart", "envanter")):
            raise Denied("Kendi /envanter menünü aç ve komut izinlerini kontrol et.")
        store = module(i, "rank")
        key = i.data["custom_id"]
        value = i.data["values"][0]
        if value not in wardrobe_items(module(i, "games").db, i.guild_id, self.actor).get(key, ()):
            raise Denied("Envanterini yenile.")
        store.put(i.guild_id, f"{key}:{self.actor}", None if value == "-" else value)
        await personal(
            i,
            mode="edit",
            embed=inventory_card(i, "✅ Envanter güncellendi"),
            view=Wardrobe(i),
            seconds=INFO,
        )


# Üyenin temasını, unvanını, öğelerini ve son on bakiye işlemini karta dizer. Komut ve seçim sonrası
# yenileme aynı kartı kullanır.
# Çağıran: Wardrobe.apply, Arcade.inventory.
# Kullandığı: cogs.hub.module, core.presentation.command_card.
def inventory_card(i, title="Envanter"):
    db = module(i, "games").db
    args = (i.guild_id, i.user.id)
    items = ", ".join(
        item for (item,) in db.execute("SELECT item FROM inventory WHERE guild=? AND user=?", args)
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
    return command_card(
        i,
        title,
        f"**Tema** · {theme}   **Unvan** · {honor}\n{items or 'Henüz ek öğe yok'}\n\n{history}",
    )


# Hazır ve özel ürünlerin ortak satın alma yoludur. Onaydan sonra fiyatı yeniden okur, böylece gün
# değişince üye eski fiyattan ödeme yapmaz.
# Çağıran: Counter.pick, Arcade.buy.
# Kullandığı: cogs.hub.module, database.store.Denied, database.logbook.fold,
# database.community.prices, services.ranking.today ve 6 yer daha.
async def checkout(i, name, target):
    """Onay al, fiyatı yeniden doğrula ve ürünü teslim et."""
    db = module(i, "games").db
    if target.bot:
        raise Denied("Botlara ürün gönderilemez.")
    catalog = {fold(n): n for n in prices(today())[0]}
    own = catalog.get(fold(name.strip()))
    if own:
        price = prices(today())[0][own]
    else:
        product = shop.find(db, i.guild_id, name.strip())
        own, price = product.name, product.price
        if product.kind != "title" and target.id != i.user.id:
            raise Denied("Rol ve renk ürünleri hediye edilemez.")
    if not await confirm(i, f"{target.mention} için {own} ürününe {price} Basri Coin harcanacak."):
        return
    db = module(i, "games").db
    if fold(own) not in catalog:
        text = await shop.buy(i.client.store, i.guild, i.user, target, product)
    else:
        if price != prices(today())[0][own]:
            raise Denied("Fiyat değişti. /market ile yeniden kontrol et.")
        if target.id == i.user.id:
            purchase(db, i.guild_id, i.user.id, own, price)
        else:
            gift(db, i.guild_id, i.user.id, target.id, own, price)
        text = "/envanter ile etkinleştir."
    await reply(i, "Ürün teslim edildi", f"{target.mention} • {own} • {text}")


# Market kartındaki ürün seçme menüsüdür. Üyenin ürün adını komutla yazmasına gerek bırakmaz.
# Kullanan: Arcade.shop.
# Temel sınıf: View.
class Counter(View):
    # Satın alınabilir ürün adlarından menüyü kurar ve seçimi pick işlevine bağlar.
    def __init__(self, names):
        """Market kartındaki satın alma menüsü."""
        super().__init__(timeout=INFO)
        menu = discord.ui.Select(
            placeholder="Satın alınacak ürünü seç",
            options=[discord.SelectOption(label=n) for n in names],
        )

        # Satın alma komutunun kanal ve rol iznini denetleyip checkout işlemini başlatır. Menü,
        # komut sınırını aşmak için kullanılamaz.
        # Çağıran: Counter.
        # Kullandığı: core.permissions.policy_allows, database.store.Denied, checkout.
        async def pick(i):
            if not policy_allows(i, "satınal"):
                raise Denied("Bu kanalda satın alma kapalı.")
            await checkout(i, i.data["values"][0], i.user)

        menu.callback = pick
        self.add_item(menu)


# Cüzdan, günlük ödül, market, envanter ve görev komutlarını toplar. Para işlemleri database
# katmanında kalır.
# Kullanan: core.bot.Bot.load_modules.
# Temel sınıf: commands.Cog.
class Arcade(commands.Cog):
    # Bakiye, banka ve günlük ödül zamanını kartta gösterir. Görsel çizilemez veya gönderilemezse
    # aynı bilgiler metin olarak iletilir.
    # Çağıran: Discord'da /bakiye komutu.
    # Kullandığı: cogs.hub.module, database.modules.balance, database.modules.daily_deadline,
    # core.ui.remaining, database.community.funds ve 3 yer daha.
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
        card = discord.Embed(title="🪙  Basri Coin", color=ACCENT)
        card.set_author(name=i.user.display_name, icon_url=str(i.user.display_avatar))
        card.add_field(
            name="Günlük ödül · 50 Basri Coin",
            value=(
                f"⏳ {remaining(deadline - time.time(), False)} kaldı\n<t:{deadline}:f> itibarıyla **/günlük** yaz."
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
        card.description = summary
        await personal(i, embed=card, view=view, attachments=[], mode="original", seconds=INFO)

    # Günlük ödülü balance ile alır ve seriyi gösterir. Erken istekte hata yerine kalan süreyi
    # gösteren geri sayım açar.
    # Çağıran: Discord'da /günlük komutu.
    # Kullandığı: database.modules.balance, cogs.hub.module, database.modules.DailyCooldown,
    # core.ui.countdown, database.rewards.series ve 1 yer daha.
    @ac.command(name="günlük", description="Her 24 saatte bir 50 Basri Coin al.")
    async def daily(self, i):
        """Her 24 saatte bir 50 Basri Coin al."""
        try:
            coins, *_ = balance(module(i, "games").db, i.guild_id, i.user.id, True)
        except DailyCooldown as wait:
            return await countdown(
                i,
                "Günlük ödülünü zaten aldın",
                "Sonraki 50 Basri Coin",
                wait.available_at,
                "günlük",
            )
        streak, _ = series(i.client.store.db, i.guild_id, i.user.id)
        bonus = " + 50 seri bonusu" if streak % 7 == 0 else ""
        await countdown(
            i,
            {
                "Samimi": "Günlük ödülün hazır",
                "Eğlenceli": "Bugünkü harçlığın benden, evladım!",
            }.get(i.client.store.get(i.guild_id, "tone"), "Günlük ödül"),
            f"+50 Basri Coin{bonus} • Bakiye {coins} Basri Coin\nSeri • {streak} gün · Her 7. ödülde bonus\n\nSonraki ödül",
            daily_deadline(i.client.store.db, i.guild_id, i.user.id),
            "günlük",
        )

    # Başka üyeye coin gönderir. Bot hesaplarını reddeder, bakiye denetimini transfer işlevine
    # bırakır.
    # Çağıran: Discord'da /transfer komutu.
    # Kullandığı: database.store.Denied, database.modules.transfer, cogs.hub.module, core.ui.reply.
    @ac.command(name="transfer", description="Sunucudaki başka bir üyeye Basri Coin gönderir.")
    @ac.describe(
        üye="İşlem yapılacak sunucu üyesi",
        miktar="Gönderilecek Basri Coin miktarı",
        not_metni="Alıcının göreceği kısa not",
    )
    @ac.rename(not_metni="not")
    async def send(
        self,
        i,
        üye: discord.Member,
        miktar: ac.Range[int, 1, 100000],
        not_metni: ac.Range[str, 1, 100] | None = None,
    ):
        """Sunucudaki başka bir üyeye Basri Coin gönderir."""
        if üye.bot:
            raise Denied("Bir kullanıcı seç.")
        notices.clean_note(not_metni)
        transfer(module(i, "games").db, i.guild_id, i.user.id, üye.id, miktar)
        if not i.response.is_done():
            await i.response.defer(ephemeral=True, thinking=True)
        told = await notices.transfer(i, üye, miktar, not_metni)
        await reply(
            i,
            "Transfer",
            f"{üye.mention} • {miktar} Basri Coin"
            + (f"\n> {discord.utils.escape_markdown(not_metni)}" if not_metni else "")
            + ("" if told else "\nÜyeye özel mesaj gönderilmedi."),
        )

    # Toplam varlık veya dönem kazancına göre ilk on üyeyi listeler. Kazanç hesabından transfer,
    # iade ve banka hareketlerini çıkarır.
    # Çağıran: Discord'da /zenginler komutu.
    # Kullandığı: cogs.hub.module, core.ui.reply.
    @ac.command(
        name="zenginler",
        description="En zengin on üyeyi veya haftanın ve ayın en çok kazananlarını gösterir.",
    )
    @ac.describe(dönem="Toplam varlık veya son 7 ve 30 günün brüt kazancı")
    async def top(self, i, dönem: Literal["toplam", "hafta", "ay"] = "toplam"):
        """En zengin on üyeyi veya haftanın ve ayın en çok kazananlarını gösterir."""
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
                """SELECT user,sum(delta) FROM ledger WHERE guild=? AND created>=unixepoch()-? AND delta>0 AND reason NOT LIKE 'Transfer%' AND reason NOT LIKE 'Market iadesi%' AND reason NOT LIKE 'Düello%' AND reason!='Bankadan çekme' GROUP BY user ORDER BY sum(delta) DESC,user LIMIT 10""",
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

    # Saatte bir meslek kazancını verir. Kazanç aralıkları farklı, ortalamaları aynıdır. Bekleme ve ödeme aynı işlemde olduğu için art arda komut fazladan
    # ödül üretmez.
    # Çağıran: Discord'da /çalış komutu.
    # Kullandığı: cogs.hub.module, database.release.credit, core.ui.countdown, core.ui.reply.
    @ac.command(name="çalış", description="Saatte bir çalış, mesleğine göre Basri Coin kazan.")
    @ac.describe(meslek="Seçimin hatırlanır. Ortalama kazanç aynı, risk farklıdır.")
    @ac.choices(meslek=[ac.Choice(name=jobs.title(key), value=key) for key in jobs.JOBS])
    async def work(self, i, meslek: str | None = None):
        """Saatte bir çalış, mesleğine göre Basri Coin kazan."""
        store = module(i, "games")
        if meslek:
            store.put(i.guild_id, f"job:{i.user.id}", meslek)
        job = store.get(i.guild_id, f"job:{i.user.id}")
        amount, story = jobs.shift(job)
        key = f"work:{i.user.id}"
        ready = None
        with store.db:
            if not store.db.execute(
                """INSERT INTO preferences VALUES(?,?,unixepoch())
              ON CONFLICT(guild,key) DO UPDATE SET value=unixepoch()
              WHERE CAST(value AS INTEGER)<=unixepoch()-3600""",
                (i.guild_id, key),
            ).rowcount:
                ready = int(store.get(i.guild_id, key)) + 3600
            else:
                credit(store.db, i.guild_id, i.user.id, amount, "Çalışma")
        if ready:
            return await countdown(
                i, "Saatte bir çalışabilirsin", "Sonraki vardiya", ready, "çalış"
            )
        await reply(i, f"{jobs.title(job)} vardiyası bitti", f"{story}\n\n**+{amount} Basri Coin**")

    # Market kartını ve henüz alınmamış ürünlerin menüsünü gösterir.
    # Çağıran: Discord'da /market komutu.
    # Kullandığı: cogs.hub.module, services.shop.listing, market_card, core.screens.personal,
    # Counter.
    @ac.command(
        name="market",
        description="Kart temalarını, unvanları, sunucuya özel ürünleri ve günün indirimini gösterir.",
    )
    async def shop(self, i):
        """Kart temalarını ve fiyatlarını gösterir."""
        db = module(i, "games").db
        special = shop.listing(db, i.guild_id)
        card, catalog, owned = market_card(db, i.guild_id, i.user.id, special)
        names = [n for n in catalog if n not in owned] + [
            p.name for p in special if p.name not in owned and p.stock != 0
        ]
        await personal(i, embed=card, view=Counter(names[:25]) if names else None, seconds=INFO)

    # Yazılan ürünü üyeye veya seçilen alıcıya satın almak için checkout işlevini çağırır.
    # Çağıran: Discord'da /satınal komutu.
    # Kullandığı: checkout.
    @ac.command(name="satınal", description="Marketten kendine ürün al veya bir üyeye hediye et.")
    @ac.describe(tema="Marketteki ürünün adı", alıcı="Hediye edilecek üye, boşsa kendine alırsın")
    async def buy(self, i, tema: ac.Range[str, 1, 40], alıcı: discord.Member | None = None):
        """Marketten kendine ürün al veya bir üyeye hediye et."""
        await checkout(i, tema, alıcı or i.user)

    # Satın alma komutunda yazılan harflere uyan ürün adlarını önerir. Tükenen özel ürünler
    # önerilmez.
    # Çağıran: komut yazılırken otomatik tamamlama.
    # Kullandığı: database.community.prices, services.ranking.today, services.shop.listing,
    # database.logbook.fold.
    @buy.autocomplete("tema")
    async def products(self, i, current):
        """Hazır temaları ve sunucunun kendi ürünlerini öner."""
        if i.guild_id not in i.client.allowed:
            return []
        names = [
            *prices(today())[0],
            *(p.name for p in shop.listing(i.client.store.db, i.guild_id) if p.stock != 0),
        ]
        return [ac.Choice(name=n, value=n) for n in names if fold(current.strip()) in fold(n)][:25]

    # Sahip olunan öğeleri, etkin görünümü ve son hareketleri gösterir. Yanına Wardrobe menüsünü
    # ekler.
    # Çağıran: Discord'da /envanter komutu.
    # Kullandığı: cogs.hub.module, core.presentation.command_card, core.screens.personal, Wardrobe.
    @ac.command(
        name="envanter", description="Temalarını ve unvanlarını, son on bakiye işlemini görüntüler."
    )
    async def inventory(self, i):
        """Temalarını ve unvanlarını, son on bakiye işlemini görüntüler."""
        card = inventory_card(i)
        await personal(
            i,
            mode="followup" if i.response.is_done() else "send",
            embed=card,
            view=Wardrobe(i),
            seconds=INFO,
        )

    # Günlük görevleri ve haftalık sandığı sonuçlandırıp ilerlemeyi gösterir. Biten görevlerin
    # ödülü komut açıldığında otomatik verilir.
    # Çağıran: Discord'da /görev komutu.
    # Kullandığı: cogs.hub.module, services.quests.settle, cogs.hub.enabled,
    # database.rewards.weekly, database.rewards.badges ve 2 yer daha.
    @ac.command(
        name="görev", description="Günün üç görevini, haftalık sandığı ve rozetlerini gösterir."
    )
    async def quest(self, i):
        """Günün üç görevini, haftalık sandığı ve rozetlerini gösterir."""
        store = module(i, "games")
        db, gid, uid = store.db, i.guild_id, i.user.id
        rows, paid = quests.settle(db, gid, uid, ranked=enabled(store, gid, "rank"))
        lines = [
            f"{'✅' if n >= goal else '▫️'} {text} · **{min(n, goal)}/{goal}** · {coins} BC"
            for text, n, goal, coins in rows
        ]
        finished = all(n >= goal for _, n, goal, _ in rows)
        lines.append(
            f"{'🎁' if finished else '🔒'} Üçünü de bitir · {quests.BONUS} BC"
            + (" · Alındı" if finished else "")
        )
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
            (f"**+{paid} Basri Coin kazandın!**\n\n" if paid else "")
            + "\n".join(lines)
            + f"\nYenilenme <t:{quests.tomorrow()}:R>\n\n{loot}\n\nRozetler • {medals}\nZafer hedefi • {goal}",
        )
