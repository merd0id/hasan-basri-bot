"""Kurucunun bir üye için elle doldurduğu kart: isim, yaş, cinsiyet, doğum günü, oyun ve renk."""

import re
from datetime import date

import discord

from core.audit import audit_event
from database.store import Denied
from services import club, member_facts
from services.member_colors import PALETTE, apply_color, custom_colors
from services.registration import manual_nick, nick_template

LABELS = {
    "alias": "İsim",
    "age": "Yaş",
    "gender": "Cinsiyet",
    "birthday": "Doğum günü",
    "games": "Oyunlar",
    "color": "Renk",
}
NO_COLOR = "Varsayılan"


# Üyenin taşıdığı palet rengini bulur.
# Çağıran: values.
def color_of(store, g, member):
    names = PALETTE | custom_colors(store, g.id)
    held = (n for n in names if member.get_role(int(store.get(g.id, "palette:" + n, 0))))
    return next(held, NO_COLOR)


# Kartın bugünkü hâlini toplar. Hiç bilgi saklanmamışsa isim ve yaş takma addan okunur. Üyenin
# sildiği bilgi takma addan geri getirilmez.
# Çağıran: apply, services.member_panel.card, cogs.member_card.
# Kullandığı: services.member_facts.read, services.member_facts.nick_parts, color_of.
def values(store, g, member):
    """Formun açılışta göstereceği değerler."""
    saved = member_facts.read(store.db, g.id, member.id)
    alias, age = member_facts.nick_parts(nick_template(store, g.id), member.nick)
    if saved:
        age = member_facts.current_age(saved["age"], saved["updated"])
    played = set(((saved and saved["games"]) or "").split(", "))
    for game in club.GAMES:
        role = club.role_for(store, g, "game_" + game)
        if role and member.get_role(role.id):
            played.add(game)
    day = store.get(g.id, f"birthday:{member.id}")
    return {
        "alias": alias,
        "age": age,
        "gender": (saved and saved["gender"]) or "",
        "birthday": ".".join(reversed(day.split("-"))) if day else "",
        "games": [game for game in club.GAMES if game in played],
        "color": color_of(store, g, member),
    }


# GG.AA veya GG.AA.YYYY yazımını doğum günü takviminin AA-GG anahtarına çevirir. Yıl saklanmaz.
# Çağıran: check.
def day_key(text):
    match = re.fullmatch(r"(\d{1,2})[./](\d{1,2})(?:[./](\d{4}))?", text)
    try:
        # Yıl yazılmadıysa 29 Şubat da geçerli olsun.
        return date(int(match[3] or 2000), int(match[2]), int(match[1])).strftime("%m-%d")
    except (TypeError, ValueError):
        raise Denied("Doğum gününü GG.AA biçiminde yaz. Örneğin 25.12") from None


# Formdan veya tarayıcıdan gelen değerleri doğrular. Kayıt yapılmadan önce çalıştığı için hatalı
# bilgi yarım işlem bırakmaz.
# Çağıran: apply, cogs.member_card.CardForm.on_submit.
# Kullandığı: day_key, database.store.Denied.
def check(store, g, data):
    """Temizlenmiş değerleri döndür. color verilmezse renk değişmez."""
    alias, age, gender = data.get("alias"), data.get("age"), data.get("gender")
    birthday, games, color = data.get("birthday"), data.get("games"), data.get("color")
    if not all(isinstance(x, str) for x in (alias, gender, birthday)) or len(alias) > 32:
        raise Denied("Kart bilgileri eksik. Formu yeniden aç.")
    if age is not None and (type(age) is not int or not 1 <= age <= 120):
        raise Denied("Yaşı 1 ile 120 arasında yaz veya boş bırak.")
    if gender and gender not in member_facts.GENDERS:
        raise Denied("Cinsiyeti listeden seç.")
    if not isinstance(games, list) or any(x not in club.GAMES for x in games):
        raise Denied("Oyunları listeden seç.")
    colors = (NO_COLOR, *PALETTE, *custom_colors(store, g.id))
    if color is not None and color not in colors:
        raise Denied("Rengi listeden seç.")
    birthday = birthday.strip()
    return {
        "alias": " ".join(alias.split()),
        "age": age,
        "gender": gender,
        "birthday": ".".join(reversed(day_key(birthday).split("-"))) if birthday else "",
        "games": [game for game in club.GAMES if game in games],
        "color": color,
    }


# Kartı kaydetmenin üyeyi aynı anda kaydedip kaydetmeyeceğini söyler. Kurucu kaydedilmez.
# Çağıran: apply, cogs.member_card.
def joins(store, g, member):
    ids = store.roles(g.id)
    return bool(ids and not member.get_role(ids[1]) and member.id != g.owner_id)


# Üye rolü olmayan hesabı /onayla ile aynı yoldan kaydeder. Bekleyen başvuru ve rol sınırı
# denetimleri orada yapılır, sorun çıkarsa kartın hiçbir alanı yazılmaz.
# Çağıran: apply.
# Kullandığı: cogs.registration.Registration.resolve, services.moderation.perform.
async def enroll(i, member, new):
    """Kayıt sırasında verilen takma adı döndür."""
    store = i.client.store
    if store.get(i.guild_id, "registration"):
        # Şablonda yeri olmayan yaş isimsiz kabul edilmez, o zaman yalnızca karta yazılır.
        cog = i.client.get_cog("Registration")
        await cog.resolve(
            i,
            None,
            True,
            manual=member.id,
            alias=new["alias"],
            age=new["age"] if new["alias"] else None,
            note="Üye kartından",
        )
        return cog.requests.archive(cog.requests.latest(i.guild_id, member.id)).nickname
    from services.moderation import perform

    await perform(i, member, "approve", "Üye onayı")


# Kartı kaydeder, kayıtsız üyeyi aynı anda kaydeder. Yalnızca değişen alanları uygular. Takma ad,
# oyun rolü veya renk verilemezse bilgiler yine saklanır ve nedeni bildirilir.
# Çağıran: services.member_panel.act, cogs.member_card.
# Kullandığı: values, check, enroll, services.member_facts.save, services.club.change,
# services.member_colors.apply_color, core.audit.audit_event.
async def apply(i, member, data):
    """Sonucu tek metinde döndür."""
    g, store = i.guild, i.client.store
    if i.user.id != g.owner_id:
        raise Denied("Üye kartını yalnızca sunucu sahibi düzenleyebilir.")
    if member.bot:
        raise Denied("Bot hesaplarının kartı düzenlenemez.")
    new = check(store, g, data)
    # Bellekteki üye az önceki rol değişikliğini henüz görmemiş olabilir.
    member = await g.fetch_member(member.id)
    old = values(store, g, member)
    if new["color"] is None:
        new["color"] = old["color"]
    changed = [key for key in LABELS if new[key] != old[key]]
    nick = None
    if new["alias"] and {"alias", "age"} & set(changed):
        nick = manual_nick(store, g.id, new["alias"], new["age"])
    # Boş bırakılan isim takma adı değiştirmez.
    if not new["alias"] and "alias" in changed:
        changed.remove("alias")
    joined = joins(store, g, member)
    had = member_facts.read(store.db, g.id, member.id)
    given = member.nick
    if joined:
        given = await enroll(i, member, new) or given
    else:
        await i.response.defer()
    problems = []
    facts = {"age": new["age"], "gender": new["gender"], "games": ", ".join(new["games"])}
    facts = {key: value or None for key, value in facts.items() if not had or key in changed}
    # Takma addan okunan yaş da ilk kayıtta saklanır. Boş kart için satır açılmaz.
    if facts and (had or any(facts.values())):
        member_facts.save(store.db, g.id, member.id, **facts)
    if "birthday" in changed:
        day = new["birthday"]
        store.put(
            g.id, f"birthday:{member.id}", "-".join(reversed(day.split("."))) if day else None
        )
    for game in set(new["games"]) ^ set(old["games"]):
        code = "game_" + game
        if not club.role_for(store, g, code):
            continue
        try:
            await club.change(
                store, g, member.id, code, remove=game not in new["games"], personal=True
            )
        except (Denied, discord.HTTPException):
            problems.append(f"{game} rolü değiştirilemedi")
    if nick and nick != given:
        try:
            await member.edit(nick=nick, reason=f"{i.user.id} • Üye kartı")
        except discord.HTTPException:
            problems.append("Takma ad uygulanamadı, rol sırasını kontrol et")
            changed = [key for key in changed if key != "alias"]
    if "color" in changed:
        try:
            hidden = await apply_color(i.client.get_cog("Registration"), g, member.id, new["color"])
            if hidden:
                problems.append(
                    f"Renk seçildi ama {hidden.name} rolü üstte kaldığı için görünmüyor"
                )
        except (Denied, discord.HTTPException) as exc:
            why = exc if isinstance(exc, Denied) else "Rol sırasını kontrol et"
            problems.append(f"Renk uygulanamadı. {why}".rstrip("."))
            changed.remove("color")
    if changed:
        # Loga yanıtların kendisi değil, değişen alanların adı yazılır.
        await audit_event(
            i.client,
            g,
            f"<@{member.id}> · " + ", ".join(LABELS[key] for key in changed),
            "member",
            actor_id=i.user.id,
            subject_id=member.id,
            title="Üye kartı düzenlendi",
        )
    parts = ["Üye kaydedildi"] if joined else []
    parts.append(
        "Karta yazılan: " + ", ".join(LABELS[key] for key in changed)
        if changed
        else "Kart bilgileri aynı kaldı"
    )
    return ". ".join(parts + problems) + "."
