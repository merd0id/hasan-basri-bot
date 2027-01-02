"""YouTube RSS ve Twitch Helix üzerinden yeni yayınları oku."""

import os
import re
import time
from datetime import datetime
from xml.etree import ElementTree

from aiohttp import ClientError, ClientSession, ClientTimeout

from database.store import Denied

CHANNEL = re.compile(r"(?:^|youtube\.com/channel/)(UC[\w-]{22})(?:$|[/?#])", re.ASCII)
LOGIN = re.compile(r"(?:^|twitch\.tv/)([a-z0-9_]{3,25})(?:$|[/?#])", re.ASCII)
ATOM = "{http://www.w3.org/2005/Atom}"
VIDEO = "{http://www.youtube.com/xml/schemas/2015}videoId"
FAILURES = (ClientError, TimeoutError, ValueError, KeyError, ElementTree.ParseError)
_token = ["", 0.0]
LIMIT = 20


# feeds tablosunu yoksa oluşturur. Aynı hesap bir sunucuda yalnızca bir kez takip edilir.
# Çağıran: cogs.streams.Streams.
def install(db):
    """Takip edilen kanalların tablosunu hazırla."""
    db.executescript("""
    CREATE TABLE IF NOT EXISTS feeds(
      id INTEGER PRIMARY KEY,guild INTEGER,platform TEXT,target TEXT,name TEXT,
      channel INTEGER,role INTEGER,seen TEXT,UNIQUE(guild,platform,target));
    CREATE TRIGGER IF NOT EXISTS cleanup_club_feed AFTER DELETE ON feeds
    BEGIN
      DELETE FROM preferences WHERE guild=OLD.guild AND key IN (
        'club_bind:' || OLD.platform || ':' || OLD.target,
        'air:' || OLD.platform || ':' || OLD.target);
    END;
    """)


# Üyenin girdiği bağlantıdan yalnızca kanal kimliğini veya kullanıcı adını çıkarır. Twitch anahtarı
# eksikse sorunu ağ isteğinden önce bildirir.
# Çağıran: follow.
# Kullandığı: database.store.Denied, credentials.
def parse_target(platform, value):
    """Kanal bağlantısını veya kimliğini doğrula."""
    value = value.strip()
    if platform == "kick":
        found = re.fullmatch(
            r"(?:https://(?:www\.)?kick\.com/)?([a-z0-9_-]{3,40})/?", value.lower()
        )
        if not found or not os.getenv("KICK_ACCESS_TOKEN", "").strip():
            raise Denied(
                "Kick kanal adını ve bot.env içindeki KICK_ACCESS_TOKEN ayarını kontrol et."
            )
        return found[1]
    if platform == "youtube":
        found = CHANNEL.search(value)
        if not found:
            raise Denied(
                "UC ile başlayan YouTube kanal kimliğini gir. Kanal sayfası → Paylaş → Kanal kimliğini kopyala."
            )
    else:
        found = LOGIN.search(value.lower())
        if not found:
            raise Denied("Twitch kullanıcı adını veya kanal bağlantısını gir.")
        if not all(credentials()):
            raise Denied(
                "Twitch için sunucudaki bot.env dosyasına TWITCH_CLIENT_ID ve TWITCH_CLIENT_SECRET ekle."
            )
    return found[1]


# Twitch uygulama bilgilerini ortam değişkenlerinden okur. Ayar her seferinde okunduğu için modül
# yüklenirken zorunlu değildir.
# Çağıran: cogs.streams.Streams.poll, parse_target, bearer, helix.
def credentials():
    return (
        os.getenv("TWITCH_CLIENT_ID", "").strip(),
        os.getenv("TWITCH_CLIENT_SECRET", "").strip(),
    )


# On saniye sınırı olan HTTP oturumu açar. Yanıt vermeyen dış servis bot döngüsünü bekletmesin diye
# ortak kullanılır.
# Çağıran: cogs.streams.Streams.poll, resolve.
def session():
    return ClientSession(timeout=ClientTimeout(total=10))


# YouTube RSS kaydını zaman, kimlik ve başlık listesine çevirir. Ağdan ayrı olduğu için örnek
# metinle sınanabilir.
# Çağıran: youtube.
def parse_videos(raw):
    """RSS içeriğinden kanal adını ve en yeniden eskiye videoları çıkar."""
    root = ElementTree.fromstring(raw)
    videos = []
    for entry in root.iter(ATOM + "entry"):
        stamp = int(datetime.fromisoformat(entry.findtext(ATOM + "published")).timestamp())
        vid = entry.findtext(VIDEO)
        videos.append((stamp, vid, entry.findtext(ATOM + "title") or "Yeni video"))
    return root.findtext(ATOM + "title") or "YouTube", sorted(videos, reverse=True)


# Kanalın RSS adresini okur ve parse_videos ile çözer. Yanıt boyutunu sınırlar, API anahtarı
# gerektirmez.
# Çağıran: cogs.streams.Streams.poll, resolve.
# Kullandığı: parse_videos.
async def youtube(http, target):
    """Kanalın son videolarını getir. Kanal yoksa None döndür."""
    async with http.get(
        "https://www.youtube.com/feeds/videos.xml", params={"channel_id": target}
    ) as response:
        if response.status == 404:
            return None
        response.raise_for_status()
        raw = await response.content.read(2_000_000)
    return parse_videos(raw)


# Geçerli Twitch erişim anahtarını döndürür, gerekiyorsa yenisini ister. Bitişten beş dakika önce
# yenileyerek istek ortasında süresinin dolmasını önler.
# Çağıran: helix.
# Kullandığı: credentials.
async def bearer(http):
    """Twitch uygulama anahtarını süresi dolana kadar bellekte tut."""
    if _token[1] > time.time():
        return _token[0]
    client, secret = credentials()
    async with http.post(
        "https://id.twitch.tv/oauth2/token",
        data={"client_id": client, "client_secret": secret, "grant_type": "client_credentials"},
    ) as response:
        response.raise_for_status()
        data = await response.json()
    _token[:] = data["access_token"], time.time() + data["expires_in"] - 300
    return _token[0]


# Twitch Helix adresine anahtar ekleyerek istek yapar ve data alanını verir. Yetki hatasında
# anahtarı yenileyip yalnızca bir kez daha dener.
# Çağıran: twitch, resolve.
# Kullandığı: credentials, bearer.
async def helix(http, path, params):
    """Helix isteği gönder. İptal edilmiş anahtarı bir kez yenile."""
    for attempt in range(2):
        headers = {"Client-Id": credentials()[0], "Authorization": "Bearer " + await bearer(http)}
        async with http.get(
            "https://api.twitch.tv/helix/" + path, params=params, headers=headers
        ) as response:
            if response.status == 401 and not attempt:
                _token[1] = 0
                continue
            response.raise_for_status()
            return (await response.json())["data"]


# Birden çok yayıncının canlı durumunu tek istekte sorar. Sonuçta olmayan ad yayında değildir.
# Çağıran: cogs.streams.Streams.poll, resolve.
# Kullandığı: helix.
async def twitch(http, logins):
    """Canlı kanalları kullanıcı adına göre döndür."""
    streams = await helix(http, "streams", [("user_login", name) for name in logins])
    return {s["user_login"].lower(): s for s in streams}


# Takip edilecek hesabın gerçekten bulunduğunu doğrular ve şu anki son yayını işaretler. Takip
# başlar başlamaz eski video duyurusu gitmez.
# Çağıran: follow.
# Kullandığı: session, youtube, database.store.Denied, helix, twitch.
async def resolve(platform, target):
    """Yeni takipte kanal adını ve mevcut son yayını al. Eski yayınlar duyurulmaz."""
    async with session() as http:
        if platform == "youtube":
            found = await youtube(http, target)
            if not found:
                raise Denied("YouTube kanalı bulunamadı.")
            name, videos = found
            return name, str(videos[0][0] if videos else int(time.time()))
        if platform == "kick":
            current = await kick(http, target)
            return target, current.get(target, {}).get("id", "")
        users = await helix(http, "users", [("login", target)])
        if not users:
            raise Denied("Twitch kanalı bulunamadı.")
        live = (await twitch(http, [target])).get(target)
        return users[0]["display_name"], live["id"] if live else ""


# Komut ve web panelinin ortak takip kaydıdır. Kanal ve rol izinlerini, hesap sınırını denetler;
# varsa kaydın kanalını ve rolünü günceller.
# Çağıran: cogs.streams.Streams.follow, services.systems_panel.update.
# Kullandığı: parse_target, database.store.Denied, resolve.
async def follow(db, guild, platform, account, channel, role=None, *, exclusive=False):
    """Hesabı ve kanal izinlerini doğrulayıp takibi kaydet. Hesap adını döndür."""
    target = parse_target(platform, account)
    perms = channel.permissions_for(guild.me)
    if not (perms.view_channel and perms.send_messages and perms.embed_links):
        raise Denied("Botun bu kanalda mesaj ve bağlantı gönderme izni yok.")
    if role and (role.is_default() or not (role.mentionable or perms.mention_everyone)):
        raise Denied("Bot bu rolü etiketleyemez. Rolü etiketlenebilir yap.")
    try:
        name, seen = await resolve(platform, target)
    except FAILURES:
        raise Denied(f"{platform.title()} yanıt vermedi. Biraz sonra tekrar dene.") from None
    args = (guild.id, platform, target)
    with db:
        known = db.execute(
            "SELECT 1 FROM feeds WHERE guild=? AND platform=? AND target=?", args
        ).fetchone()
        count = db.execute("SELECT count(*) FROM feeds WHERE guild=?", (guild.id,)).fetchone()
        if known and exclusive:
            raise Denied("Bu kanal zaten takip ediliyor.")
        if not known and count[0] >= LIMIT:
            raise Denied(f"En fazla {LIMIT} hesap takip edilebilir.")
        db.execute(
            """INSERT INTO feeds(guild,platform,target,name,channel,role,seen) VALUES(?,?,?,?,?,?,?)
            ON CONFLICT(guild,platform,target) DO UPDATE SET name=excluded.name,
            channel=excluded.channel,role=excluded.role""",
            (*args, name, channel.id, role.id if role else 0, seen),
        )
    return name


async def kick(http, slug):
    """Boş veya hatalı API yanıtını yayın sonu olarak yorumlama."""
    token = os.getenv("KICK_ACCESS_TOKEN", "").strip()
    if not token:
        raise ValueError("Kick erişim anahtarı eksik")
    async with http.get(
        "https://api.kick.com/public/v1/channels",
        params={"slug": slug},
        headers={"Authorization": "Bearer " + token},
    ) as response:
        response.raise_for_status()
        data = (await response.json())["data"]
    channel = next((c for c in data if c["slug"].lower() == slug), None)
    if not channel:
        raise ValueError("Kick kanalı bulunamadı")
    stream = channel["stream"]
    if stream["is_live"] is False:
        return {}
    if stream["is_live"] is not True or not stream["start_time"]:
        raise ValueError("Kick yayın bilgisi eksik")
    return {
        slug: {
            "id": str(stream["start_time"]),
            "title": channel.get("stream_title"),
            "viewer_count": stream.get("viewer_count"),
            "game_name": (channel.get("category") or {}).get("name"),
            "thumbnail_url": stream.get("thumbnail"),
        }
    }
