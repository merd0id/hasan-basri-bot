"""Hesap makinesi, QR kod ve döviz kurları."""

import ast
import asyncio
import operator
import re
from datetime import date
from decimal import Decimal, DecimalException, localcontext
from io import BytesIO
from time import monotonic

import aiohttp
import discord
import qrcode
from discord import app_commands as ac
from discord.ext import commands

from cogs.community import public
from core.ui import reply
from database.store import Denied

OPS = {
    ast.Add: operator.add,
    ast.Sub: operator.sub,
    ast.Mult: operator.mul,
    ast.Div: operator.truediv,
    ast.Mod: operator.mod,
    ast.Pow: operator.pow,
}
ENDPOINTS = (
    "https://cdn.jsdelivr.net/npm/@fawazahmed0/currency-api@latest/v1/currencies/try.json",
    "https://latest.currency-api.pages.dev/v1/currencies/try.json",
)


def calculate(text):
    """İfadeyi yalnızca izin verilen işlemlerle hesapla."""
    text = text.strip().replace(",", ".").replace("×", "*").replace("÷", "/")
    if not re.fullmatch(r"[0-9 .+*/%()-]{1,90}", text):
        raise Denied("Yalnızca sayı ve işlem işaretleri kullan.")

    def value(node):
        """İfade ağacındaki bir düğümü değerlendir."""
        if isinstance(node, ast.Constant) and type(node.value) in (int, float):
            return Decimal(ast.get_source_segment(text, node))
        if isinstance(node, ast.UnaryOp) and isinstance(node.op, (ast.USub, ast.UAdd)):
            return -value(node.operand) if isinstance(node.op, ast.USub) else value(node.operand)
        if isinstance(node, ast.BinOp) and type(node.op) in OPS:
            left, right = value(node.left), value(node.right)
            if isinstance(node.op, ast.Pow) and (abs(right) > 12 or right != int(right)):
                raise Denied("Üs -12 ile 12 arasında tam sayı olmalı.")
            return OPS[type(node.op)](left, right)
        raise Denied("Bu işlem desteklenmiyor.")

    try:
        with localcontext() as ctx:
            ctx.prec = 28
            ctx.Emax = 100
            ctx.Emin = -100
            result = value(ast.parse(text, mode="eval").body)
            return format(result.normalize(), "f").replace(".", ",")
    except (DecimalException, SyntaxError, ValueError, OverflowError) as exc:
        raise Denied("İfadeyi ve bölenin sıfır olmadığını kontrol et.") from exc


def qr_image(text):
    """Metinden QR görseli üret."""
    out = BytesIO()
    qrcode.make(text).save(out, format="PNG")
    out.seek(0)
    return out


def rate_text(data):
    """Kurları tarih bilgisiyle biçimlendir."""
    when = date.fromisoformat(data["date"])
    lines = []
    for name, key in (
        ("ABD doları", "usd"),
        ("Euro", "eur"),
        ("Bitcoin", "btc"),
        ("Altın • ons", "xau"),
    ):
        rate = Decimal(str(data["try"][key]))
        if not rate.is_finite() or rate <= 0:
            raise ValueError
        price = f"{1 / rate:,.2f}".translate(str.maketrans(".,", ",."))
        lines.append(f"**{name}**   {price} TL")
    return (
        "\n".join(lines)
        + f"\n\n{when:%d.%m.%Y} • [Exchange API](https://github.com/fawazahmed0/exchange-api) • Günlük referans"
    )


class Utilities(commands.Cog):
    def __init__(self):
        """Eşzamanlı kur isteklerinin tek veri çekimini paylaşması için kilit oluştur."""
        self.lock = asyncio.Lock()
        self.until = 0
        self.rates = None

    @ac.command(name="hesap", description="Ondalık sayılar ve parantezlerle işlem yapar.")
    @ac.describe(ifade="Örnek • (10,5 + 2) * 3")
    async def calculator(self, i, ifade: ac.Range[str, 1, 90]):
        """Ondalık sayılar ve parantezlerle işlem yapar."""
        public(i)
        await reply(i, "Hesap makinesi", f"`{ifade}`\n**{calculate(ifade)}**")

    @ac.command(name="qr", description="Yazdığın metni QR kodlu bir PNG dosyasına dönüştürür.")
    @ac.describe(metin="Kodlanacak metin veya bağlantı")
    @ac.checks.cooldown(2, 15)
    async def qr(self, i, metin: ac.Range[str, 1, 300]):
        """Yazdığın metni QR kodlu bir PNG dosyasına dönüştürür."""
        public(i)
        if not i.app_permissions.attach_files:
            raise Denied("Botun Dosya Ekle izni gerekiyor.")
        await i.response.defer(ephemeral=True)
        image = await asyncio.to_thread(qr_image, metin)
        await i.followup.send(file=discord.File(image, filename="qr.png"), ephemeral=True)

    async def fetch(self):
        """Önbellek süresi dolduğunda kurları kilit altında yenile."""
        async with self.lock:
            if monotonic() >= self.until:
                self.rates = None
                async with aiohttp.ClientSession(timeout=aiohttp.ClientTimeout(total=5)) as client:
                    for url in ENDPOINTS:
                        try:
                            async with client.get(url, allow_redirects=False) as response:
                                response.raise_for_status()
                                self.rates = rate_text(await response.json(content_type=None))
                                break
                        except (
                            aiohttp.ClientError,
                            TimeoutError,
                            KeyError,
                            ValueError,
                            TypeError,
                            DecimalException,
                        ):
                            continue
                self.until = monotonic() + (1800 if self.rates else 60)
            if not self.rates:
                raise Denied("Kur kaynağına erişilemiyor. Bir dakika sonra tekrar dene.")
            return self.rates

    @ac.command(
        name="kur",
        description="Dolar, euro, Bitcoin ve altın onsu için tarihli günlük TL değerleri.",
    )
    async def rates_card(self, i):
        """Dolar, euro, Bitcoin ve altın onsu için tarihli günlük TL değerleri."""
        public(i)
        await i.response.defer(ephemeral=True)
        await reply(i, "Günlük kurlar", await self.fetch())
