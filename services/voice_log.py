"""Sadece açık ses oturumlarını sakla. Son çıkışta oda sürelerini tek karta dönüştür."""

import hashlib
import json
import time

import discord

from core.audit import profile
from core.theme import ACCENT

PREFIX = "voice_session:"


# Discord ses oturum numarasının özetini üretir. Yeniden başlatmada aynı oturumun sürdüğü, ham
# değer saklanmadan anlaşılır.
# Çağıran: restore, activity, transition.
def session_key(state):
    """Yeniden bağlantıyı karşılaştırabilmek için Discord oturum değerinin özetini tut."""
    value = getattr(state, "session_id", None)
    return hashlib.sha256(value.encode()).hexdigest() if value else None


# Yeni ses oturumunun başlangıç sözlüğünü kurar. partial, gerçek giriş anının görülmediğini
# belirtir.
# Çağıran: restore, activity, transition.
def start(channel, stamp, identity, partial=False):
    """İlk giriş ve mevcut odanın başlangıcı ayrı tutulur."""
    return {
        "joined": stamp,
        "since": stamp,
        "channel": channel.id,
        "room_name": channel.name,
        "rooms": {},
        "partial": partial,
        "identity": identity,
    }


# Bot açılırken kayıtlı oturumları şu an seste olanlarla karşılaştırır. Süreni sürdürür, biteni
# siler, görülmeyen aralığı toplamdan ayırır.
# Çağıran: cogs.guard.Guard.on_ready.
# Kullandığı: session_key, record, start.
def restore(store, guild):
    """Bot açıldığında devam eden oturumu koru, çevrimdışıyken bitenleri temizle."""
    active = {}
    for channel in [*guild.voice_channels, *guild.stage_channels]:
        for uid, state in channel.voice_states.items():
            member = guild.get_member(uid)
            if member and not member.bot:
                active[uid] = (channel, session_key(state))
    rows = store.db.execute(
        "SELECT key,value FROM preferences WHERE guild=? AND key GLOB 'voice_session:[0-9]*'",
        (guild.id,),
    ).fetchall()
    now = int(time.time())
    for key, raw in rows:
        uid = int(key.removeprefix(PREFIX))
        if uid not in active:
            store.put(guild.id, key, None)
            continue
        channel, identity = active[uid]
        saved = json.loads(raw)
        if identity and saved.get("identity") == identity:
            if saved["channel"] != channel.id:
                # Farklı oda görüldüyse gözlenmeyen aralığı hiçbir odaya yazma.
                last = max(
                    saved["since"], min(now, int(store.get(guild.id, "voice_checkpoint", 0)))
                )
                old = str(saved["channel"])
                rooms = saved["rooms"]
                name, elapsed = rooms.get(old, [saved.get("room_name", "Önceki oda"), 0])
                rooms[old] = [name, elapsed + last - saved["since"]]
                record(store, guild.id, uid, saved["channel"], saved["since"], last)
                saved["gap"] = saved.get("gap", 0) + now - last
                saved.update(channel=channel.id, since=now, room_name=channel.name)
            saved.pop("estimated", None)
            store.put(guild.id, key, json.dumps(saved))
            active.pop(uid)
    for uid, (channel, identity) in active.items():
        store.put(guild.id, PREFIX + str(uid), json.dumps(start(channel, now, identity, True)))


# Mikrofon, kulaklık, yayın ve kamera değişikliklerini oturuma ekler. Çıkış kartı son beş hareketi
# buradan gösterir.
# Çağıran: cogs.guard.Guard.on_voice_state_update.
# Kullandığı: start, session_key.
def activity(store, uid, gid, before, after):
    changes = []
    for attr, label in [
        ("self_mute", "Mikrofon sessiz"),
        ("self_deaf", "Kulaklık sessiz"),
        ("self_stream", "Yayın"),
        ("self_video", "Kamera"),
        ("mute", "Sunucu susturması"),
        ("deaf", "Sunucu sağırlaştırması"),
    ]:
        if getattr(before, attr, None) != getattr(after, attr, None):
            changes.append(f"{label} · {'açık' if getattr(after, attr, False) else 'kapalı'}")
    if changes:
        key = PREFIX + str(uid)
        now = int(time.time())
        state = json.loads(store.get(gid, key, "null")) or start(
            after.channel, now, session_key(after), True
        )
        state["moves"] = (state.get("moves", []) + [f"<t:{now}:T> · {', '.join(changes)}"])[-5:]
        store.put(gid, key, json.dumps(state))


# Odada geçen süreyi kanalın ve üyenin günlük toplamına yazar. Üye için gece yarısından önceki
# bölümü bugünün toplamına katmaz.
# Çağıran: restore, transition.
# Kullandığı: database.logbook.day_start.
def record(store, gid, uid, cid, since, now):
    elapsed = max(0, now - since)
    from datetime import datetime

    from database.logbook import TR, day_start

    day = day_start(datetime.fromtimestamp(now, TR))
    with store.db:
        if elapsed:
            store.db.execute(
                "INSERT INTO hb_room VALUES(?,?,?,?) ON CONFLICT(guild,day,channel) DO UPDATE SET seconds=seconds+excluded.seconds",
                (gid, (now + 10800) // 86400, cid, elapsed),
            )
        store.db.execute(
            "INSERT INTO log_voice VALUES(?,?,?,?) ON CONFLICT(guild,user,day) DO UPDATE SET seconds=seconds+excluded.seconds",
            (
                gid,
                uid,
                str(day.date()),
                max(0, now - max(int(day.timestamp()), since)),
            ),
        )
    return day


# Oda değişince eski odanın süresini kapatır ve oturumu yeni odayla sürdürür. Üye tamamen çıkınca
# özet kart verisini döndürür.
# Çağıran: cogs.guard.Guard.on_voice_state_update.
# Kullandığı: start, session_key, record, summary, clock.
def transition(store, uid, gid, before, after):
    """Oda değişiminde süreyi biriktir. Yalnızca sesten tamamen çıkıldığında özet döndür."""
    old, new = before.channel, after.channel
    if old == new:
        return None
    key = PREFIX + str(uid)
    now = int(time.time())
    state = json.loads(store.get(gid, key, "null"))
    if old is None:
        state = start(new, now, session_key(after))
    else:
        if not state or state["channel"] != old.id:
            state = start(old, now, session_key(before), True)
        elapsed = max(0, now - state["since"])
        rooms = state["rooms"]
        previous = rooms.get(str(old.id), [None, 0])[1]
        rooms[str(old.id)] = [old.name, previous + elapsed]
        day = record(store, gid, uid, old.id, state["since"], now)
        if new is None:
            store.put(gid, key, None)
            report = summary(uid, state, now)
            daily = store.db.execute(
                "SELECT seconds FROM log_voice WHERE guild=? AND user=? AND day=?",
                (gid, uid, str(day.date())),
            ).fetchone()[0]
            if state.get("moves"):
                report["fields"].append(("Son hareketler", "\n".join(state["moves"])[-1000:]))
            report["fields"].append(("Bugün · TSİ", clock(daily)))
            return report
        state["moves"] = (state.get("moves", []) + [f"<t:{now}:T> · <#{old.id}> → <#{new.id}>"])[
            -5:
        ]
        state.update(channel=new.id, room_name=new.name, since=now, identity=session_key(after))
    store.put(gid, key, json.dumps(state))
    return None


# Saniyeyi saat, dakika ve saniye olarak yazar. Çıkış kartı ve günlük toplam aynı biçimi kullanır.
# Çağıran: transition, summary.
def clock(seconds):
    """Uzun oturumları da 24 saatte sıfırlamadan göster."""
    hours, rest = divmod(seconds, 3600)
    minutes, seconds = divmod(rest, 60)
    return f"{hours:02}:{minutes:02}:{seconds:02}"


# Oda sürelerini uzunluğa göre sıralayıp çıkış kartının metnini ve alanlarını kurar. Eksik izlenen
# süreyi açıkça belirtir.
# Çağıran: transition.
# Kullandığı: core.audit.profile, clock.
def summary(uid, state, end):
    """Silinmiş geçici kanallar için oda adını koru. Discord kart boyutunu aşma."""
    rooms = state["rooms"]
    total = sum(seconds for _, seconds in rooms.values())
    partial = state["partial"]
    unknown = partial and state["joined"] == end
    fields = [
        ("Üye", profile(uid)),
        (
            "İlk gözlem" if partial else "Giriş",
            f"<t:{state['joined']}:D> · <t:{state['joined']}:T>",
        ),
        ("Çıkış", f"<t:{end}:D> · <t:{end}:T>"),
    ]
    lines = []
    for cid, (name, seconds) in sorted(rooms.items(), key=lambda item: -item[1][1]):
        safe = discord.utils.escape_markdown(
            discord.utils.escape_mentions(name), ignore_links=False
        )
        lines.append(
            f"`{clock(seconds) if not unknown else '—'}`  {safe}  ·  <#{cid}>"
            + (f" · %{seconds * 100 / total:.1f}" if total and not unknown else "")
        )
    block = ""
    for index, line in enumerate(lines):
        if len(block) + len(line) > 900:
            fields.append(("Oda süreleri" if len(fields) == 3 else "Devamı", block))
            block = ""
            if len(fields) == 7:
                block = f"{len(lines) - index} oda daha toplam süreye dahil."
                break
        block += line + "\n"
    fields.append(("Oda süreleri" if len(fields) == 3 else "Devamı", block))
    text = f"**{clock(total)}**  ·  {len(rooms)} oda  ·  Saat / dakika / saniye"
    if unknown:
        text = "Giriş kaydı bulunamadı. Süre hesaplanamadı."
    elif partial:
        text += "\nGiriş gözlemlenemedi. Yalnızca izlenen süre gösteriliyor."
    if state.get("gap"):
        text += f"\nOda değişimi sırasında izlenemeyen {clock(state['gap'])} toplamın dışında."
    return {"title": "Ses oturumu sona erdi", "text": text, "fields": fields, "color": ACCENT}
