"""Kurucunun markete eklediği süreli rol, özel renk ve unvan ürünleri."""

import logging
import time
from dataclasses import dataclass

import discord

from database.community import prices
from database.logbook import fold
from database.release import credit, record
from database.store import Denied
from services.ranking import today

log = logging.getLogger(__name__)
LIMIT = 20
KINDS = {"role": ("🎭", "Rol"), "color": ("🎨", "Özel renk"), "title": ("🏷️", "Unvan")}
RESERVED = ("gece", "orman", "okyanus", "günbatımı", "yok", "-")


# Kurucunun eklediği market ürününün satırını taşır. Boş stok sınırsız, boş ends süresiz satış
# anlamına gelir.
# Kullanan: services.previews.market, listing.
@dataclass
class Product:
    id: int
    name: str
    kind: str
    price: int
    role: int | None
    days: int
    stock: int | None
    ends: int | None


# Süresi geçmemiş ürünleri Product nesneleri olarak getirir. Market kartı, satın alma ve panel aynı
# listeyi kullanır.
# Çağıran: cogs.arcade.Arcade.shop, cogs.arcade.Arcade.products, services.previews.market, find ve
# 1 yer daha.
# Kullandığı: Product.
def listing(db, gid):
    """Satışta olan ürünleri getir. Süresi dolanlar gizlenir."""
    return [
        Product(*row)
        for row in db.execute(
            "SELECT id,name,kind,price,role,days,stock,ends FROM shop_items WHERE guild=? AND (ends IS NULL OR ends>unixepoch()) ORDER BY id",
            (gid,),
        )
    ]


# Ürün adını Türkçe harf ve büyüklük farkını sadeleştirerek arar. Satıştan kalkmış ürünün
# alınmasını önler.
# Çağıran: cogs.arcade.checkout.
# Kullandığı: listing, database.logbook.fold, database.store.Denied.
def find(db, gid, name):
    product = next((p for p in listing(db, gid) if fold(p.name) == fold(name)), None)
    if not product:
        raise Denied("Bu ürün markette yok. /market ile listeyi yenile.")
    return product


# Ürünün tür, kullanım süresi, stok ve satış bilgisini kısa metne çevirir. Market kartında adın
# altında görünür.
# Çağıran: cogs.arcade.market_card, services.systems_panel.plain.
def describe(p):
    """Tür, süre, stok ve satış bitişini tek satırda göster."""
    parts = [KINDS[p.kind][1]]
    if p.kind != "title":
        parts.append(f"{p.days} gün" if p.days else "Süresiz")
    if p.stock is not None:
        parts.append(f"{p.stock} adet kaldı" if p.stock else "Tükendi")
    if p.ends:
        parts.append(f"<t:{p.ends}:R> kalkar")
    return " · ".join(parts)


# Panelden gelen ürün sayısını sınırlarıyla doğrular. Stok ve satış süresi gibi isteğe bağlı
# alanlar boş kalabilir.
# Çağıran: add.
# Kullandığı: database.store.Denied.
def whole(data, key, low, high, optional=False):
    value = data.get(key)
    if value is None and optional:
        return None
    if type(value) is not int or not low <= value <= high:
        raise Denied(f"Ürün bilgilerini kontrol et: {low}–{high} arasında sayı gir.")
    return value


# Ürünü ve satılacak rolü doğrulayıp markete yazar. Özel renkte yeni rolü oluşturur ve görünmesi
# için uygun sıraya taşımayı dener.
# Çağıran: services.systems_panel.update.
# Kullandığı: database.store.Denied, database.logbook.fold, database.community.prices,
# services.ranking.today, whole ve 1 yer daha.
async def add(store, guild, data):
    """Ürünü doğrula ve ekle. Özel renk için rolü bot oluşturur."""
    from cogs.automation import validate

    db = store.db
    name, kind = data.get("name"), data.get("kind")
    if not isinstance(name, str) or not 2 <= len(name.strip()) <= 40 or kind not in KINDS:
        raise Denied("Ürün adını (2–40 karakter) ve türünü kontrol et.")
    name = " ".join(name.split())
    if fold(name) in {fold(n) for n in (*prices(today())[0], *RESERVED)}:
        raise Denied("Bu ad hazır bir üründe kullanılıyor.")
    price = whole(data, "price", 1, 1_000_000)
    days = 0 if kind == "title" else whole(data, "days", 0, 365)
    stock = whole(data, "stock", 1, 10_000, optional=True)
    open_days = whole(data, "sale", 1, 365, optional=True)
    rows = db.execute("SELECT name FROM shop_items WHERE guild=?", (guild.id,)).fetchall()
    if len(rows) >= LIMIT:
        raise Denied(f"Markete en fazla {LIMIT} özel ürün eklenebilir.")
    if fold(name) in {fold(n) for (n,) in rows}:
        raise Denied("Bu adda bir ürün var. Önce onu kaldır.")
    role = None
    if kind == "role":
        raw = data.get("role")
        role = guild.get_role(int(raw)) if isinstance(raw, str) and raw.isdecimal() else None
        if not role:
            raise Denied("Satılacak rolü seç.")
        validate(store, guild, role)
    elif kind == "color":
        from services.role_looks import paint, parse

        first = parse(data.get("color"))
        if not first:
            raise Denied("Geçerli bir HEX rengi seç.")
        fields = paint(guild, first, parse(data.get("color2") or ""))
        ids = store.roles(guild.id)
        member = ids and guild.get_role(ids[1])
        if not member:
            raise Denied("Önce /kurulum ile Üye rolünü tanımla.")
        role = await guild.create_role(
            name="🎨 " + name,
            permissions=discord.Permissions.none(),
            reason="Market ürünü",
            **fields,
        )
        try:
            # Rengin görünmesi için diğer kozmetik rollerin üstüne, Üye rolünün altına taşı.
            if member.position > 2:
                role = await role.edit(position=member.position - 1) or role
        except discord.HTTPException:
            log.warning("Renk rolü taşınamadı • %s", role.id)
    with db:
        db.execute(
            "INSERT INTO shop_items(guild,name,kind,price,role,days,stock,ends) VALUES(?,?,?,?,?,?,?,?)",
            (
                guild.id,
                name,
                kind,
                price,
                role.id if role else None,
                days,
                stock,
                int(time.time()) + open_days * 86400 if open_days else None,
            ),
        )
    return name


# Ürünü listeden siler ve adını döndürür. Daha önce satın alınanları geri almaz.
# Çağıran: services.systems_panel.update.
# Kullandığı: database.store.Denied.
def remove(db, gid, ident):
    """Ürünü satıştan kaldır. Alınmış roller ve unvanlar üyelerde kalır."""
    with db:
        row = db.execute(
            "DELETE FROM shop_items WHERE guild=? AND id=? RETURNING name", (gid, ident)
        ).fetchone()
    if not row:
        raise Denied("Ürün zaten kaldırılmış.")
    return row[0]


# Stok düşümü, ödeme, unvan ve işlem kaydını birlikte yapar. Adımlardan biri başarısızsa üyenin
# parası azalmaz.
# Çağıran: buy.
# Kullandığı: database.store.Denied, database.release.record.
def charge(db, gid, uid, product, target):
    """Stok, bakiye ve unvan teslimini tek işlemde uygula."""
    with db:
        db.execute("BEGIN IMMEDIATE")
        if not db.execute(
            """UPDATE shop_items SET stock=stock-1 WHERE guild=? AND id=? AND price=?
            AND (stock IS NULL OR stock>0) AND (ends IS NULL OR ends>unixepoch())""",
            (gid, product.id, product.price),
        ).rowcount:
            raise Denied("Ürün tükendi, kaldırıldı veya fiyatı değişti. /market ile yenile.")
        if not db.execute(
            "UPDATE wallet SET balance=balance-? WHERE guild=? AND user=? AND balance>=?",
            (product.price, gid, uid, product.price),
        ).rowcount:
            raise Denied("Yeterli Basri Coin yok.")
        if (
            product.kind == "title"
            and not db.execute(
                "INSERT OR IGNORE INTO inventory VALUES(?,?,?)", (gid, target, product.name)
            ).rowcount
        ):
            raise Denied("Bu unvan alıcıda zaten var.")
        record(db, gid, uid, -product.price, "Market • " + product.name)


# Ürünü üyeye teslim eder. Discord rol vermeyi reddederse ücreti, stoğu ve önceki rol süresini geri
# yükler.
# Çağıran: cogs.arcade.checkout.
# Kullandığı: charge, database.store.Denied, cogs.automation.validate, database.release.credit.
async def buy(store, guild, user, target, product):
    """Ödemeyi al ve ürünü ver. Rol verilemezse ücreti, stoğu ve süreyi geri al."""
    from cogs.automation import validate

    db = store.db
    if product.kind == "title":
        charge(db, guild.id, user.id, product, target.id)
        return "/envanter ile etkinleştir."
    role = guild.get_role(product.role)
    if not role:
        raise Denied("Ürünün rolü silinmiş. Sunucu sahibine haber ver.")
    validate(store, guild, role)
    ids = store.roles(guild.id)
    if not user.get_role(ids[1]) and user.id != guild.owner_id:
        raise Denied("Önce üyeliğini tamamla.")
    key = (guild.id, user.id, role.id)
    where = "guild=? AND user=? AND role=?"
    old = db.execute(f"SELECT expires FROM timed_roles WHERE {where}", key).fetchone()
    if user.get_role(role.id) and (not old or not product.days):
        raise Denied("Bu rol sende zaten süresiz." if not old else "Bu rol sende zaten var.")
    charge(db, guild.id, user.id, product, target.id)
    until = max(int(time.time()), old[0] if old else 0) + product.days * 86400
    if product.days:
        # Süre kaydı rolden önce yazılır. Kesintide rol süresiz kalmasın.
        with db:
            db.execute("INSERT OR REPLACE INTO timed_roles VALUES(?,?,?,?)", (*key, until))
    try:
        if not user.get_role(role.id):
            await user.add_roles(role, reason=f"Market • {product.name}")
    except discord.HTTPException:
        with db:
            db.execute(f"DELETE FROM timed_roles WHERE {where}", key)
            if old:
                db.execute("INSERT INTO timed_roles VALUES(?,?,?,?)", (*key, old[0]))
            db.execute("UPDATE shop_items SET stock=stock+1 WHERE id=?", (product.id,))
            credit(db, guild.id, user.id, product.price, "Market iadesi • " + product.name)
        raise Denied("Rol verilemedi. Ücretin iade edildi.") from None
    note = f"<t:{until}:D> tarihine kadar geçerli." if product.days else "Süresiz."
    if product.kind == "color":
        note += " Üye rengin önceliklidir. Görünmüyorsa /renk ile Varsayılan seç."
    return note
