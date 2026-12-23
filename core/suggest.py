"""Komut alanlarında yazarken çıkan öneriler."""

import time
from functools import wraps

from discord import app_commands as ac

from core.permissions import access, policy_allows
from core.when import fold, label, minutes_of, parse_when
from database.store import Denied

QUICK = ("30 dakika", "1 saat", "2 saat", "bugün 21:00", "yarın 09:00", "yarın 20:00", "1 hafta")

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
@suggestions()
def times(i, current):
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


# Ceza süresini minutes_of ile çözer, 7 günü (10080 dakika) aşanı önermez.
# Çağıran: cogs.moderation.Moderation.
# Kullandığı: core.when.minutes_of, database.store.Denied, matching.
@suggestions("mod")
def lengths(i, current):
    """Susturma süresini bitiş saatiyle göster."""
    now = time.time()

    # Süreyi biteceği saatle birlikte (görünen ad, değer) çifti olarak hazırlar.
    # Çağıran: lengths.
    # Kullandığı: core.when.label, core.when.minutes_of.
    def row(text):
        return f"{text} → {label(now + 60 * minutes_of(text))}", text

    text = current.strip()
    if text:
        try:
            if minutes_of(text) <= 10080:
                shown = f"{text} dakika" if text.isdecimal() else text
                return [ac.Choice(name=row(shown)[0][:100], value=text[:100])]
        except Denied:
            pass
    return matching([row(text) for text in LENGTHS], current)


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
