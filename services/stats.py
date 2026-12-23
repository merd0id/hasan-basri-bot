"""Mesaj, ses ve etkileşim olaylarını günlük ve saatlik toplamlara dönüştür.

Mesaj metni kaydedilmez. Yalnızca sayılar, kanal, saat ve hesap kimlikleri tutulur.
"""

import re
import time
from collections import Counter, OrderedDict
from datetime import datetime, timedelta
from itertools import combinations

from services.ranking import LOCAL

# Bu süreden kısa kopmalar ve bot yeniden başlatmaları aynı ses oturumu sayılır.
SESSION_GAP = 300
# Örnekler 20 saniyede bir alınır. Daha uzun boşluk kesinti veya uyku demektir.
SAMPLE_GAP = 60
CUSTOM = re.compile(r"<(a?):(\w{2,32}):(\d{15,20})>")
UNICODE = re.compile(
    "(?:[\U0001f1e6-\U0001f1ff]{2}"
    "|[\U0001f300-\U0001faff\u2600-\u27bf\u2b50\u2b55\u2b1b\u2b1c\u231a\u231b\u23e9-\u23f3]"
    "[\ufe0f\U0001f3fb-\U0001f3ff]*"
    "(?:\u200d[\U0001f300-\U0001faff\u2600-\u27bf][\ufe0f\U0001f3fb-\U0001f3ff]*)*)"
)
LINK = re.compile(r"https?://\S+", re.IGNORECASE)
MENTION = re.compile(r"<[@#][!&]?\d+>")
VOICE_COLUMNS = ("seconds", "alone", "muted", "deaf", "stream", "video", "afk")


# Sunucuda ayrıntılı istatistiğin açık olup olmadığını okur. Kapalıyken hiçbir yeni sayı eklenmez.
# Çağıran: Recorder.message, Recorder.reaction, Recorder.command, Recorder.server ve 1 yer daha.
def recording(store, gid):
    """Kurucu panelden kapatmadıysa kayıt açıktır."""
    return store.get(gid, "stats", "1") == "1"


# Zamanı veritabanında kullanılan gün ve saat anahtarlarına çevirir. Bütün sayaçlar Türkiye
# saatinde aynı dilime düşer.
# Çağıran: Recorder.bump, Recorder.message, Recorder.server, Recorder.credit.
def slot(stamp):
    """Zamanı Türkiye saatindeki gün ve saate çevir."""
    local = datetime.fromtimestamp(stamp, LOCAL)
    return local.date().isoformat(), local.hour


# Mesajdaki standart ve özel emojileri sayar. En çok yirmi türü alarak kalabalık bir mesajın
# tabloyu şişirmesini önler.
# Çağıran: Recorder.message.
def emojis(text):
    """Metindeki emojileri say. Özel emoji <:ad:kimlik> biçiminde kalır."""
    found = Counter(m.group(0) for m in CUSTOM.finditer(text))
    found.update(m.group(0) for m in UNICODE.finditer(CUSTOM.sub(" ", text)))
    return dict(found.most_common(20))


# Mesajın kelime ve karakter sayısını hesaplar. Metni saklamaz, yalnızca iki sayıyı döndürür.
# Çağıran: Recorder.message.
def measure(text):
    """Kelime ve karakter sayısını bağlantı, emoji ve etiketleri çıkararak bul."""
    clean = MENTION.sub(" ", CUSTOM.sub(" ", LINK.sub(" ", text)))
    words = [w for w in clean.split() if any(c.isalnum() for c in w)]
    return len(words), sum(map(len, words))


# Discord olaylarını toplu istatistik satırlarına yazar. Stats bileşeni sahiplik eder, raporlar
# aynı tabloları okur.
# Kullanan: cogs.stats.Stats.
class Recorder:
    # Ses örneklerini, kanal adlarını ve yakın tepkileri bellekte açar. Bu geçici bilgiler gereksiz
    # veritabanı yazımını azaltır.
    def __init__(self, store):
        """Son ses örneklerini bellekte, toplamları SQLite üzerinde tut."""
        self.store = store
        self.db = store.db
        self.active = {}
        self.names = {}
        self.reactions = OrderedDict()

    # Emoji, komut, tepki veya kişi gibi adlandırılmış sayacı artırır. İşlemi çağıran açtığı için
    # birden çok sayaç birlikte kaydedilebilir.
    # Çağıran: Recorder.message, Recorder.reaction, Recorder.command.
    # Kullandığı: slot.
    def bump(self, gid, uid, kind, item="", n=1, now=None):
        """Günlük sayacı artır. Çağıran işlem açmalıdır."""
        day, _ = slot(time.time() if now is None else now)
        self.db.execute(
            """INSERT INTO stat_count VALUES(?,?,?,?,?,?)
            ON CONFLICT(guild,day,user,kind,item) DO UPDATE SET n=n+excluded.n""",
            (gid, day, uid, kind, str(item)[:80], n),
        )

    # Kanalın son adını ve türünü saklar. Ad değişmediyse bellekteki kayda bakıp yazmayı atlar.
    # Çağıran: Recorder.message, Recorder.credit.
    def channel(self, gid, cid, name, kind):
        """Kanal silinse de raporda adı kalsın. Özel odalar türünü korur."""
        if self.names.get((gid, cid)) == (name, kind):
            return
        self.db.execute(
            """INSERT INTO stat_channel VALUES(?,?,?,?) ON CONFLICT(guild,channel) DO UPDATE
            SET name=excluded.name,kind=CASE WHEN kind='room' THEN kind ELSE excluded.kind END""",
            (gid, cid, name, kind),
        )
        self.names[gid, cid] = (name, kind)

    # Kanalın geçici özel oda olup olmadığını bulur. Raporda açılıp kapanan odalar tek başlık
    # altında toplanır.
    # Çağıran: Recorder.message, Recorder.credit.
    def kind_of(self, gid, cid, default):
        """Üyelere açılan geçici odaları ortak bir başlıkta toplamak için ayır."""
        return "room" if self.store.get(gid, f"room:{cid}") else default

    # Mesajın sayı, uzunluk, ek, yanıt ve etiket bilgilerini kaydeder. Filtrelenen, sistem veya
    # webhook mesajları rapora girmez.
    # Kullandığı: recording, slot, measure, Recorder.channel, Recorder.kind_of ve 2 yer daha.
    def message(self, message, now=None):
        """Filtrelerden geçen üye mesajının sayılarını ekle."""
        guild = message.guild
        if message.webhook_id or message.is_system() or not recording(self.store, guild.id):
            return
        now = int(time.time()) if now is None else now
        gid, uid, text = guild.id, message.author.id, message.content or ""
        # Konu ve forum başlıkları ait oldukları kanala yazılır.
        source = getattr(message.channel, "parent", None) or message.channel
        day, hour = slot(now)
        words, chars = measure(text)
        reference = message.reference
        # İletilen mesajlar da reference taşır, yanıt sayılmaz.
        replied = message.type.name == "reply"
        target = getattr(getattr(reference, "resolved", None), "author", None) if replied else None
        with self.db:
            self.channel(gid, source.id, source.name, self.kind_of(gid, source.id, "text"))
            self.db.execute(
                """INSERT INTO stat_text VALUES(?,?,?,?,?,1,?,?,?,?,?,?)
                ON CONFLICT(guild,user,day,hour,channel) DO UPDATE SET messages=messages+1,
                words=words+excluded.words,chars=chars+excluded.chars,replies=replies+excluded.replies,
                files=files+excluded.files,links=links+excluded.links,stickers=stickers+excluded.stickers""",
                (
                    gid,
                    uid,
                    day,
                    hour,
                    source.id,
                    words,
                    chars,
                    int(replied),
                    len(message.attachments),
                    len(LINK.findall(text)),
                    len(message.stickers),
                ),
            )
            for emoji, n in emojis(text).items():
                self.bump(gid, uid, "emoji", emoji, n, now)
            if target and not target.bot and target.id != uid:
                self.bump(gid, uid, "reply", target.id, now=now)
            for member in message.mentions:
                # Yanıtın kendiliğinden eklediği etiketi ikinci kez sayma.
                if member.id in message.raw_mentions and not member.bot and member.id != uid:
                    self.bump(gid, uid, "mention", member.id, now=now)

    # Tepkiyi veren ve alan üyeye sayar. Son tepkileri bellekte tutarak ekleyip kaldırmayla sayının
    # büyütülmesini önler.
    # Çağıran: cogs.stats.Stats.on_raw_reaction_add.
    # Kullandığı: recording, Recorder.bump.
    def reaction(self, gid, uid, mid, emoji, author=None, now=None):
        """Tepkiyi say. Aynı tepkiyi kaldırıp yeniden eklemek sayıyı artırmaz."""
        key = mid, uid, emoji
        if key in self.reactions or not recording(self.store, gid):
            return
        self.reactions[key] = True
        if len(self.reactions) > 20000:
            self.reactions.popitem(last=False)
        with self.db:
            self.bump(gid, uid, "react", emoji, now=now)
            if author and author != uid:
                self.bump(gid, author, "loved", emoji, now=now)

    # Tamamlanan komutu üyenin sayacına ekler. Metin ve slash komutları aynı işlevi kullanır.
    # Kullandığı: recording, Recorder.bump.
    def command(self, gid, uid, name):
        """Başarılı komutu say."""
        if recording(self.store, gid):
            with self.db:
                self.bump(gid, uid, "command", name)

    # Günlük giriş, çıkış, üye ve eş zamanlı ses sayılarını günceller. Ses için gün içindeki en
    # yüksek değer korunur.
    # Kullandığı: recording, slot.
    def server(self, gid, column, members, voice=0):
        """Günlük giriş, çıkış, üye ve eş zamanlı ses rekorunu güncelle."""
        if not recording(self.store, gid):
            return
        day, _ = slot(time.time())
        joins, leaves = int(column == "joins"), int(column == "leaves")
        with self.db:
            self.db.execute(
                """INSERT INTO stat_server(guild,day,members,joins,leaves,voice) VALUES(?,?,?,?,?,?)
                ON CONFLICT(guild,day) DO UPDATE SET members=excluded.members,joins=joins+excluded.joins,
                leaves=leaves+excluded.leaves,voice=max(voice,excluded.voice)""",
                (gid, day, members or 0, joins, leaves, voice),
            )

    # O anda seste bulunanların oda, mikrofon, yayın ve kamera durumunu okur. Bir sonraki örneğe
    # kadar geçen süre buna göre yazılır.
    def snapshot(self, guild):
        """Seste bulunan üyelerin oda ve mikrofon durumunu oku."""
        people = {}
        for channel in [*guild.voice_channels, *guild.stage_channels]:
            humans = [m for m in channel.members if not m.bot and m.voice]
            for member in humans:
                state = member.voice
                people[member.id] = (
                    channel.id,
                    channel.name,
                    channel == guild.afk_channel,
                    len(humans) == 1,
                    bool(state.self_mute or state.mute),
                    bool(state.self_deaf or state.deaf),
                    bool(state.self_stream),
                    bool(state.self_video),
                )
        return people

    # Son iki örnek arasındaki süreyi credit ile kaydeder ve yeni durumu tutar. Uzun kesintide süre
    # eklemez.
    # Kullandığı: recording, Recorder.credit.
    def voice(self, gid, people, now=None):
        """Önceki örnekten bu yana geçen süreyi o andaki odaya ve duruma yaz."""
        now = int(time.time()) if now is None else now
        if not recording(self.store, gid):
            self.active.pop(gid, None)
            return
        since, previous = self.active.get(gid, (now, {}))
        if 0 < now - since <= SAMPLE_GAP and previous:
            with self.db:
                self.credit(gid, previous, since, now)
        self.active[gid] = (now, people)

    # Ses süresini saat dilimlerine, birlikte geçirilen zamana ve oturuma dağıtır. Kısa bağlantı
    # kopması mevcut oturumu sürdürür.
    # Çağıran: Recorder.voice.
    # Kullandığı: Recorder.channel, Recorder.kind_of, slot.
    def credit(self, gid, people, since, now):
        """Süreyi saat sınırlarında bölerek ekle."""
        rooms = {}
        for uid, (cid, name, afk, *_) in people.items():
            self.channel(gid, cid, name, self.kind_of(gid, cid, "voice"))
            if not afk:
                rooms.setdefault(cid, []).append(uid)
        pairs = [pair for ids in rooms.values() for pair in combinations(sorted(ids), 2)]
        start = since
        while start < now:
            local = datetime.fromtimestamp(start, LOCAL)
            edge = local.replace(minute=0, second=0, microsecond=0) + timedelta(hours=1)
            end = min(now, int(edge.timestamp()))
            span = end - start
            day, hour = slot(start)
            self.db.executemany(
                f"""INSERT INTO stat_voice VALUES({",".join("?" * 12)})
                ON CONFLICT(guild,user,day,hour,channel) DO UPDATE SET """
                + ",".join(f"{c}={c}+excluded.{c}" for c in VOICE_COLUMNS),
                [
                    (gid, uid, day, hour, cid)
                    + ((0,) * 6 + (span,) if afk else (span, *(span * f for f in flags), 0))
                    for uid, (cid, _, afk, *flags) in people.items()
                ],
            )
            self.db.executemany(
                """INSERT INTO stat_pair VALUES(?,?,?,?,?)
                ON CONFLICT(guild,day,a,b) DO UPDATE SET seconds=seconds+excluded.seconds""",
                [(gid, day, a, b, span) for a, b in pairs],
            )
            start = end
        for uid in (u for ids in rooms.values() for u in ids):
            if not self.db.execute(
                "UPDATE stat_session SET ended=?,seconds=seconds+? WHERE guild=? AND user=? AND ended>=?",
                (now, now - since, gid, uid, since - SESSION_GAP),
            ).rowcount:
                self.db.execute(
                    "INSERT INTO stat_session VALUES(?,?,?,?,?)",
                    (gid, uid, since, now, now - since),
                )
