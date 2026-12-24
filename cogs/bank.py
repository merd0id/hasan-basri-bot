"""Banka formu ve cüzdan geçmişi."""

import discord

from cogs.hub import View, module
from core.errors import error
from core.screens import INFO, personal, screen_modal
from core.theme import ACCENT, GREEN
from core.ui import whole
from database.community import bank
from database.store import Denied


# Yatırma ve çekme tutarının yazıldığı penceredir. BankView içindeki iki düğme aynı formu kullanır.
# Kullanan: BankView.deposit, BankView.withdraw.
# Temel sınıf: discord.ui.Modal.
class Amount(discord.ui.Modal, title="Basri Coin"):
    amount = discord.ui.TextInput(label="Miktar", placeholder="1 – 1.000.000", max_length=9)

    # İşlem yönüne göre başlığı ve formu açan hesabı saklar.
    def __init__(self, owner, deposit):
        """İşlem yönüne göre yatırma veya çekme formunu hazırla."""
        super().__init__(title="Bankaya yatır" if deposit else "Cüzdana çek")
        self.owner = owner
        self.deposit = deposit

    # Formdaki hatayı ortak error işlevine verir. Üye Discord'un genel hata yazısı yerine anlaşılır
    # yanıt görür.
    # Çağıran: hata oluşunca discord.py.
    # Kullandığı: core.errors.error.
    async def on_error(self, i, exc):
        """Etkileşim hatasını kullanıcıya bildir."""
        await error(i, exc)

    # Tutarı doğrular, bank ile cüzdan ve banka arasında taşır, yeni bakiyeleri aynı kartta
    # gösterir.
    # Çağıran: form gönderilince discord.py.
    # Kullandığı: cogs.hub.module, database.store.Denied, database.community.bank,
    # BankView.deposit, core.screens.personal ve 1 yer daha.
    async def on_submit(self, i):
        """Girilen tutarı doğrulayıp banka işlemini uygula."""
        db = module(i, "games").db
        amount = whole(self.amount.value)
        if i.user.id != self.owner or amount is None:
            raise Denied("Miktarı tam sayı olarak yaz. Örnek • 1.000")
        cash, saved = bank(db, i.guild_id, i.user.id, amount, self.deposit)
        card = discord.Embed(
            title="✓  " + self.title,
            description=f"**{amount:,} Basri Coin** aktarıldı.".replace(",", "."),
            color=GREEN,
        )
        for name, n in (("Cüzdan", cash), ("Banka", saved), ("Toplam", cash + saved)):
            card.add_field(name=name, value=f"{n:,}".replace(",", "."))
        await personal(
            i, embed=card, attachments=[], view=BankView(self.owner), mode="edit", seconds=INFO
        )


# Bakiye kartının yatırma, çekme ve hareket düğmelerini taşır. Yalnızca hesabın sahibi
# kullanabilir.
# Kullanan: cogs.arcade.Arcade.wallet, Amount.on_submit.
# Temel sınıf: View.
class BankView(View):
    # Görünümü hesap sahibine bağlar ve üç dakika sonra kapanacak biçimde kurar.
    def __init__(self, uid):
        """Banka düğmelerini hesap sahibine bağla."""
        super().__init__(timeout=180)
        self.uid = uid

    # Her düğmeden önce oyun modülünün açık ve basan kişinin hesap sahibi olduğunu denetler.
    # Çağıran: her tıklamadan önce discord.py.
    # Kullandığı: cogs.hub.module.
    async def interaction_check(self, i):
        """Etkileşimi işleme almadan önce erişimi denetle."""
        module(i, "games")
        return i.user.id == self.uid

    # Cüzdandan bankaya para yatırma formunu açar.
    # Çağıran: düğmeye basılması, Amount.on_submit.
    # Kullandığı: core.screens.screen_modal, Amount.
    @discord.ui.button(label="Yatır", emoji="↗️", style=discord.ButtonStyle.primary)
    async def deposit(self, i, b):
        """Para yatırma formunu aç."""
        await i.response.send_modal(screen_modal(self, Amount(self.uid, True)))

    # Bankadan cüzdana para çekme formunu açar.
    # Çağıran: düğmeye basılması.
    # Kullandığı: core.screens.screen_modal, Amount.
    @discord.ui.button(label="Çek", emoji="↙️")
    async def withdraw(self, i, b):
        """Para çekme formunu aç."""
        await i.response.send_modal(screen_modal(self, Amount(self.uid, False)))

    # Son otuz günün hareketlerini CSV olarak gönderir. Formül gibi başlayan metinleri
    # etkisizleştirir, tablo programı onları çalıştırmaz.
    # Çağıran: düğmeye basılması.
    # Kullandığı: cogs.hub.module, core.screens.personal.
    @discord.ui.button(label="30 günlük döküm", emoji="📥")
    async def statement(self, i, b):
        import csv
        import io
        from datetime import datetime

        from database.logbook import TR

        db = module(i, "games").db
        out = io.StringIO()
        writer = csv.writer(out, delimiter=";")
        writer.writerow(["Türkiye saati", "İşlem", "Değişim", "Cüzdan"])
        for ts, name, delta, total in db.execute(
            "SELECT created,reason,delta,total FROM ledger WHERE guild=? AND user=? AND created>=unixepoch()-2592000 ORDER BY id DESC",
            (i.guild_id, self.uid),
        ):
            writer.writerow(
                [
                    datetime.fromtimestamp(ts, TR).isoformat(),
                    "'" + name if name.startswith(("=", "+", "-", "@")) else name,
                    delta,
                    total,
                ]
            )
        await personal(
            i,
            file=discord.File(io.BytesIO(out.getvalue().encode("utf-8-sig")), filename="hesap.csv"),
            seconds=INFO,
        )

    # Son on cüzdan hareketini tutar ve sonraki bakiye ile gösterir.
    # Çağıran: düğmeye basılması.
    # Kullandığı: cogs.hub.module, core.screens.personal.
    @discord.ui.button(label="Hesap hareketleri", emoji="🧾")
    async def history(self, i, b):
        """Hesap hareketlerini göster."""
        rows = module(i, "games").db.execute(
            "SELECT created,reason,delta,total FROM ledger WHERE guild=? AND user=? ORDER BY id DESC LIMIT 10",
            (i.guild_id, self.uid),
        )
        card = discord.Embed(
            title="🧾  Cüzdan  ·  Son 10 işlem",
            color=ACCENT,
            description="\n".join(
                f"<t:{ts}:d>  ·  {name}  **{diff:+}**  →  {total}" for ts, name, diff, total in rows
            )
            or "Henüz işlem yok.",
        )
        await personal(i, embed=card, seconds=INFO)
