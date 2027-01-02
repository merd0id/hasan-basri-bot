"""Komut alanlarında yazarken çıkan öneriler."""

import re
import time
from collections import Counter
from functools import wraps

from discord import app_commands as ac

from core.permissions import access, policy_allows
from core.when import fold, label, minutes_of, parse_when
from database.store import Denied

QUICK = ("30 dakika", "1 saat", "2 saat", "bugün 21:00", "yarın 09:00", "yarın 20:00", "1 hafta")

ACTIONS = {"uyar": "warn", "sustur": "timeout", "at": "kick", "yasakla": "ban"}
REASONS = (
    "Spam",
    "Reklam",
    "Küfür ve hakaret",
    "Kışkırtma ve tartışma",
    "Uygunsuz içerik",
    "Ses kanalında rahatsızlık",
    "Kurallara uymama",
)
LENGTHS = ("5 dakika", "10 dakika", "30 dakika", "1 saat", "3 saat", "6 saat", "12 saat", "1 gün")


# Yetki düzeyini alan bir süsleyici döndürür. Öneri işlevlerinin her birinde aynı denetimi yazmamak
# için vardır.
# Çağıran: modül düzeyi.
def suggestions(level="member"):
    """Öneri isteği komutun denetiminden geçmez. Erişimi burada denetle."""

    # Asıl öneri işlevini alır ve denetimli sürümüyle değiştirir.
    # Çağıran: suggestions.
    def wrap(callback):
        # Komut sınırını ve istenen yetkiyi denetler, uygun değilse boş liste verir. Hata
        # göstermez, çünkü kullanıcı henüz komutu göndermemiştir.
        # Çağıran: suggestions.wrap.
        # Kullandığı: core.permissions.policy_allows, core.permissions.access,
        # database.store.Denied.
        @wraps(callback)
        async def run(self, i, current):
            try:
                command = i.command
                if not i.guild or not policy_allows(i, command.name):
                    return []
                if level != "member":
                    access(i, level in ("owner", "admin"), admin=level == "admin")
                return callback(i, current)
            except Denied:
                return []

        return run

    return wrap


# Yazılanı fold ile sadeleştirip satırlarda arar. Discord en çok 25 öneri ve 100 karakterlik ad
# kabul eder.
# Çağıran: times, lengths, reminders, draws ve 5 yer daha.
# Kullandığı: core.when.fold.
def matching(rows, current):
    """(görünen ad, değer) satırlarını yazılana göre süz."""
    term = fold(current.strip())
    return [
        ac.Choice(name=name[:100], value=value)
        for name, value in rows
        if term in fold(name) or term == str(value)
    ][:25]


# Kimliği görünen ada çevirir, üye ayrılmışsa numarayı yazar.
# Çağıran: warnings.
def person(i, uid):
    member = i.guild.get_member(uid)
    return member.display_name if member else str(uid)


# Yazılanı parse_when ile çözer ve karşılık gelen tarihi gösterir. Üye komutu göndermeden doğru
# anlaşıldığını görür.
# Çağıran: cogs.welcome.Welcome.
# Kullandığı: core.when.label, core.when.parse_when, database.store.Denied, matching.
def upcoming(i, current):
    """Yazılan zamanın karşılığını göster. Boşken hazır seçenekler sun."""
    now = time.time()
    if current.strip():
        try:
            return [
                ac.Choice(
                    name=f"{current.strip()} → {label(parse_when(current, now))}"[:100],
                    value=current.strip(),
                )
            ]
        except Denied:
            pass
    rows = []
    for text in QUICK:
        try:
            rows.append((f"{text} → {label(parse_when(text, now))}", text))
        except Denied:
            continue
    return matching(rows, current)


# Aynı önerileri üye ve yetkili komutlarına ayrı denetimle verir.
times = suggestions()(upcoming)
staff_times = suggestions("mod")(upcoming)


# Süre alanlarının öneri işlevini üretir. Yazılan süre sınırı aşıyorsa karşılığı gösterilmez, hazır
# seçenekler kalır.
# Çağıran: modül düzeyi.
# Kullandığı: suggestions, core.when.minutes_of, core.when.label, matching.
def spans(level, ready, highest):
    """Süreyi bitiş saatiyle gösteren öneri işlevi."""

    # Süreyi biteceği saatle birlikte listeler.
    # Çağıran: komut yazılırken otomatik tamamlama.
    @suggestions(level)
    def lengths(i, current):
        now = time.time()

        # Süreyi (görünen ad, değer) çiftine çevirir.
        # Çağıran: lengths.
        def row(text):
            return f"{text} → {label(now + 60 * minutes_of(text))}", text

        text = current.strip()
        if text:
            try:
                if minutes_of(text) <= highest:
                    shown = f"{text} dakika" if text.isdecimal() else text
                    return [ac.Choice(name=row(shown)[0][:100], value=text[:100])]
            except (Denied, OverflowError, ValueError):
                pass
        return matching([row(text) for text in ready], current)

    return lengths


lengths = spans("mod", LENGTHS, 10080)
ban_lengths = spans("mod", ("1 gün", "3 gün", "1 hafta", "2 hafta", "1 ay", "3 ay"), 365 * 1440)
channel_lengths = spans("owner", LENGTHS, 7 * 1440)
role_lengths = spans("owner", ("1 saat", "1 gün", "1 hafta", "2 hafta", "1 ay"), 43200)
event_lengths = spans("mod", ("1 saat", "2 saat", "3 saat", "1 gün"), 1440)


# Sunucuda o ceza türünde en çok yazılan sebepleri, yetmezse hazır sebepleri verir. Botun kendi
# yazdığı otomatik sebepler listeye girmez.
# Çağıran: reasons, services.member_panel.card, services.live_panel.report_rows.
def common_reasons(bot, gid, action, limit=8):
    """Sık kullanılan ceza sebepleri."""
    found = []
    for (text,) in bot.store.db.execute(
        """SELECT reason FROM cases WHERE guild=? AND action=? AND actor!=? AND status='completed'
        ORDER BY id DESC LIMIT 300""",
        (gid, action, getattr(getattr(bot, "user", None), "id", 0)),
    ):
        # Süreli cezalarda sebebin başında dakika yazar.
        text = re.sub(r"^\d+ dk • ", "", text).strip()
        if 0 < len(text) <= 100:
            found.append(text)
    often = [text for text, _ in Counter(found).most_common(15)]
    known = {fold(text) for text in often}
    return (often + [text for text in REASONS if fold(text) not in known])[:limit]


# Sebep alanına sunucuda sık yazılan sebepleri önerir.
# Çağıran: cogs.moderation.Moderation.
# Kullandığı: common_reasons, matching.
@suggestions("mod")
def reasons(i, current):
    """Sık kullanılan ceza sebepleri."""
    action = ACTIONS.get(i.command.name, "warn")
    rows = common_reasons(i.client, i.guild_id, action, 25)
    return matching([(text, text) for text in rows], current)


# Sunucuda en çok ekip aranan oyunları önerir.
# Çağıran: cogs.community.Community.
# Kullandığı: matching.
@suggestions()
def games(i, current):
    rows = i.client.store.db.execute(
        "SELECT game FROM lobby_games WHERE guild=? GROUP BY game ORDER BY sum(n) DESC LIMIT 100",
        (i.guild_id,),
    )
    return matching([(game, game) for (game,) in rows], current)


# Seçilen oyunda en çok kullanılan kişi sayılarını öne alır.
# Çağıran: cogs.community.Community.
@suggestions()
def sizes(i, current):
    game = str(getattr(i.namespace, "oyun", None) or "").strip()
    used = [
        n
        for (n,) in i.client.store.db.execute(
            "SELECT size FROM lobby_games WHERE guild=? AND game=? ORDER BY n DESC LIMIT 5",
            (i.guild_id, game),
        )
    ]
    term = str(current or "").strip()
    rows = [*used, *(n for n in range(2, 26) if n not in used)]
    return [
        ac.Choice(name=f"{n} kişi" + (" · sık kullanılan" if n in used else ""), value=n)
        for n in rows
        if str(n).startswith(term)
    ][:25]


# Üyenin yalnızca kendi hatırlatıcılarını listeler. Değer olarak kayıt numarası gider.
# Çağıran: cogs.welcome.Welcome.
# Kullandığı: matching, core.when.label.
@suggestions()
def reminders(i, current):
    rows = i.client.store.db.execute(
        "SELECT id,due,body FROM reminders WHERE guild=? AND user=? ORDER BY due LIMIT 25",
        (i.guild_id, i.user.id),
    )
    return matching([(f"#{n} · {label(due)} · {body}", n) for n, due, body in rows], current)


# Komutta seçilen işleme bakar, çünkü yeniden çekiliş bitmiş kayıt ister. Bitmişler arşivden,
# sürenler giveaways tablosundan gelir.
# Çağıran: cogs.events.Events.
# Kullandığı: matching.
@suggestions("mod")
def draws(i, current):
    """Yeniden seçimde bu kanalın biten, diğer işlemlerde süren çekilişlerini öner."""
    db = i.client.store.db
    if getattr(i.namespace, "işlem", None) == "yeniden":
        rows = db.execute(
            "SELECT message,prize FROM draw_archive WHERE guild=? AND channel=? AND created>=unixepoch()-604800 ORDER BY created DESC LIMIT 25",
            (i.guild_id, i.channel_id),
        )
    else:
        rows = db.execute(
            "SELECT message,prize FROM giveaways WHERE guild=? AND result IS NULL ORDER BY deadline LIMIT 25",
            (i.guild_id,),
        )
    return matching([(f"{prize[:75]} · {mid}", str(mid)) for mid, prize in rows], current)


# Geçerli uyarıları numara, üye ve sebeple listeler. /uyarısil için doğru numarayı ezberlemek
# gerekmez.
# Çağıran: cogs.moderation.Moderation.
# Kullandığı: matching, person.
@suggestions("admin")
def warnings(i, current):
    rows = i.client.store.db.execute(
        "SELECT id,target,reason FROM cases WHERE guild=? AND action='warn' AND status='completed' ORDER BY id DESC LIMIT 200",
        (i.guild_id,),
    )
    return matching([(f"#{n} · {person(i, uid)} · {why}", n) for n, uid, why in rows], current)


# Sonrasında kaldırma kaydı bulunan yasakları NOT EXISTS ile ayıklar. Üye sunucuda olmadığı için
# kimlik değer olarak kullanılır.
# Çağıran: cogs.moderation.Moderation.
# Kullandığı: matching.
@suggestions("admin")
def bans(i, current):
    """Botla verilmiş ve kaldırılmamış yasaklar."""
    rows = i.client.store.db.execute(
        """SELECT target,max(id),reason FROM cases c WHERE guild=? AND action='ban' AND status='completed'
        AND NOT EXISTS(SELECT 1 FROM cases n WHERE n.guild=c.guild AND n.target=c.target
        AND n.id>c.id AND n.action='unban' AND n.status='completed')
        GROUP BY target ORDER BY max(id) DESC LIMIT 200""",
        (i.guild_id,),
    )
    return matching([(f"{uid} · #{n} · {why}", str(uid)) for uid, n, why in rows], current)


# Sunucunun destek konularını (ad, değer) biçimine getirir. Üye ve kurucu önerileri aynı listeyi
# kullanır.
# Çağıran: support_topics, staff_topics.
# Kullandığı: cogs.ticket_views.topics.
def topic_rows(i):
    from cogs.ticket_views import TOPICS, topics

    names = topics(i.client.store.get(i.guild_id, "topics", ",".join(TOPICS)))
    return [(name, name) for name in names]


# Üyelere açık destek konusu önerileri.
# Çağıran: cogs.events.Events.
# Kullandığı: matching, topic_rows.
@suggestions()
def support_topics(i, current):
    return matching(topic_rows(i), current)


# Aynı konuları yalnızca kurucuya önerir, çünkü destek ayar komutunda kullanılır.
# Çağıran: cogs.controls.Controls.
# Kullandığı: matching, topic_rows.
@suggestions("owner")
def staff_topics(i, current):
    return matching(topic_rows(i), current)


# Üyenin satın aldığı unvanları listeler. İlk sıradaki "-" değeri otomatik unvana dönmeyi sağlar.
# Çağıran: cogs.automation.Automation.
# Kullandığı: matching.
@suggestions()
def honors(i, current):
    """Üyenin envanterindeki unvanlar. Kart temaları unvan olarak kullanılamaz."""
    rows = i.client.store.db.execute(
        "SELECT item FROM inventory WHERE guild=? AND user=? AND item NOT IN ('kutup','lav','galaksi') ORDER BY item",
        (i.guild_id, i.user.id),
    )
    return matching([("Otomatik unvan", "-"), *((item, item) for (item,) in rows)], current)
