import asyncio
import json
import re
from types import SimpleNamespace as Obj
from unittest.mock import AsyncMock

import discord
import pytest

from core.bot import create_bot
from core.help_content import GUIDE
from database.store import Denied, Store
from services import banter as b
from services import howto, systems_panel


# Sohbet testlerinde rastgeleliği sabitler, beklenen cevap her çalıştırmada aynı kalır.
# Kullanan: setup.
class Dice:
    """Olasılık zarını sabitleyen ve her zaman ilk seçeneği alan sahte rastgelelik."""

    value = 0.0

    # Testin belirlediği olasılık değerini döndürür.
    def random(self):
        return self.value

    # Her zaman ilk seçeneği verir.
    def choice(self, options):
        return options[0]


# Laf atma özelliği açık sahte sunucuyu ve mesaj gönderme yardımcısını hazırlar.
# Çağıran: pytest, adını parametre olarak alan testler.
# Kullandığı: database.store.Store, core.bot.create_bot, services.banter.Banter, Dice,
# services.banter.save ve 2 yer daha.
@pytest.fixture
def setup():
    store = Store(":memory:")
    bot = create_bot(store, {1}, True)
    bot._connection.user = Obj(id=99)
    channel = Obj(id=88, name="genel", permissions_for=lambda _: discord.Permissions.all())
    guild = Obj(id=1, owner_id=5, me=Obj(id=99), self_role=Obj(id=55), text_channels=[channel])
    clock = Obj(now=10_000.0)
    talk = b.Banter(bot, Dice(), lambda: clock.now)
    b.save(bot, guild, form(), systems_panel.rooms(guild))
    ids = iter(range(1000, 2000))

    # Saati ilerletip verilen metni üye mesajı gibi işletir ve sonucunu inceletir.
    # Çağıran: setup.
    def say(text, user=7, wait=100, **kw):
        clock.now += wait
        fields = {
            "content": text,
            "guild": guild,
            "channel": channel,
            "author": Obj(id=user, display_name="De*niz"),
            "raw_mentions": [99] if "<@99>" in text else [],
            "raw_role_mentions": [],
            "reference": None,
            "reply": AsyncMock(side_effect=lambda *a, **k: Obj(id=next(ids))),
            "add_reaction": AsyncMock(),
        }
        message = Obj(**(fields | kw))
        asyncio.run(talk.handle(message))
        return message

    yield Obj(bot=bot, guild=guild, talk=talk, say=say, clock=clock, channel=channel)
    store.db.close()


# Paneldeki geçerli laf atma ayarını üretir, test istediği alanı değiştirir.
# Çağıran: setup, test_chance_and_reaction, test_panel.save.
def form(**kw):
    return {"active": True, "level": "normal", "channels": ["88"], "replies": {}} | kw


# Gerçek sohbet cümlelerinin doğru cevap grubuna ayrıldığını sınar. Üzücü sözlere cevap
# verilmediğini de kapsar.
# Kullandığı: services.banter.classify, services.banter.clean.
@pytest.mark.parametrize(
    ("text", "kind"),
    [
        ("Hasan Basri çöp bot", "sataşma"),
        ("HASAN BASRİ SALAK MISIN", "sataşma"),
        ("hasan basri iyi değil", "sataşma"),
        ("hasan basri'yi sevmiyorum", "sataşma"),
        ("hasan basri hiç çalışmıyor", "sataşma"),
        ("hasan basri kötü değil aslında", "övgü"),
        ("hasan basri kralsın", "övgü"),
        ("hasan basri siktir git", "küfür"),
        ("hepsinin götüne koyim hasan basri ananı gotten sikem", "küfür"),
        ("HASAN BASRİ ANANI SİKEYİM", "küfür"),
        ("canımı sıktı bu, dişini sıkıyor", "diğer"),
        ("ananın sıkıntısı neymiş", "diğer"),
        ("ananas alıp eve götürün", "diğer"),
        ("hasan basri şikayetim var, sıkıntı oldu", "diğer"),
        ("casino komutu çalışmıyor", "yardım"),
        ("sağ ol", "teşekkür"),
        ("selam naber", "hal hatır"),
        ("hasan basri nabıyon lan kamil", "hal hatır"),
        ("napıyosun", "hal hatır"),
        ("ne bileyim ben", "soru"),
        ("nasılsınız", "hal hatır"),
        ("ne yapıyon la", "hal hatır"),
        ("iyi geceler", "veda"),
        ("sa", "selam"),
        ("bugün yağmur yağar mı", "evet hayır"),
        ("kafanı gözünü patlatırım he adam ol", "tehdit"),
        ("iyi bende", "iyiyim"),
        ("tamam mı hasan basri", "onay"),
        ("ne demek ben karışmam", "itiraz"),
        ("kes lan sesini dümbük", "sus"),
        ("aferin adam ol", "uslan"),
        ("tamam uza şimdi", "kov"),
        ("ne haftası olum hadi git bay bay", "kov"),
        ("tamam lan", "tamam"),
        ("noldu lan", "itiraz"),
        ("sana ne", "itiraz"),
        ("hadi oradan", "kov"),
        ("senden adam olmaz", "uslan"),
        ("he he", "gülme"),
        ("he", "tamam"),
        ("git market al", "diğer"),
        ("hahaha", "gülme"),
        ("asdfghjk", "gülme"),
        ("özür dilerim ya", "özür"),
        ("moralim bozuk", "dert"),
        ("sen kimsin", "kimlik"),
        ("saçmalama", "itiraz"),
        ("dalgada kaldık", "diğer"),
        ("uzak diyarlar", "diğer"),
        ("<@99>", "seslenme"),
        ("<@99> ???", "soru"),
        ("dedem vefat etti", None),
        ("ölmek istiyorum", None),
    ],
)
def test_classify(text, kind):
    assert b.classify(b.clean(text)) == kind


# Bot adının eklerle tanındığını, bağlantı, alıntı ve coin sözünde sayılmadığını doğrular.
# Kullandığı: services.banter.clean.
@pytest.mark.parametrize(
    ("text", "found"),
    [
        ("Hasan Basri", True),
        ("hasanbasri’ye sor", True),
        ("HASAN BASRİ'NİN işi", True),
        ("Basri Coin kaç oldu", False),
        ("hasan basri coin ver", False),
        ("basri gelsene", False),
        ("https://hasanbasribot.merd0id.com", False),
        ("> hasan basri çöp\nkatılmıyorum", False),
        ("mehmethasan basri", False),
    ],
)
def test_name(text, found):
    assert bool(b.NAME.search(b.clean(text))) is found


# Cevabın kimseyi etiketlemediğini ve üye adının biçim bozmadığını sınar.
def test_reply_is_quiet_and_escaped(setup):
    m = setup.say("<@99> çöp bot")
    m.reply.assert_awaited_once()
    call = m.reply.await_args
    assert call.args[0] == b.REPLIES["sataşma"][0].replace("{isim}", "De\\*niz")
    assert call.kwargs["mention_author"] is False
    assert call.kwargs["allowed_mentions"].to_dict() == {"parse": []}


# Botun yalnızca kendisine yönelen mesaja cevap verdiğini doğrular.
def test_who_is_addressed(setup):
    say = setup.say
    assert say("selam", raw_role_mentions=[55]).reply.await_count == 1
    # Karta verilen yanıt etiket sayılmaz, sohbet cevabına verilen sayılır.
    assert say("selam", reference=Obj(message_id=5)).reply.await_count == 0
    say("<@99> selam")
    mid = setup.talk.sent[-1][0]
    assert say("naber", reference=Obj(message_id=mid)).reply.await_count == 1
    mid = setup.talk.sent[-1][0]
    late = say("naber", wait=b.CHAT_SECONDS + 1, reference=Obj(message_id=mid))
    assert late.reply.await_count == 0
    assert say("hasan basri çöp <@42>", raw_mentions=[42]).reply.await_count == 0


# Adıyla seslenmenin, bottan söz edilen cümleden ayrıldığını sınar.
@pytest.mark.parametrize(
    ("text", "direct"),
    [
        ("hasan basri nabıyon lan kamil", True),
        ("Hasan Basri, bugün hava güzel", True),
        ("lan hasan basri gel buraya", True),
        ("gel buraya hasan basri", True),
        ("gel buraya hasan basri abi!", True),
        ("hepsinin götüne koyim hasan basri ananı gotten sikem", True),
        ("hasan basri'yi dün gördüm", False),
        ("dün hasan basri buradaydı", False),
        ("hasan basri coin kaç oldu", False),
    ],
)
def test_calling_by_name(setup, text, direct):
    # Zar en kötü değerdeyken yalnızca seslenen mesajlar cevap alır.
    setup.talk.rng.value = 0.99
    assert setup.say(text).reply.await_count == direct
    assert setup.say(text + " <@42>", raw_mentions=[42]).reply.await_count == 0


# Etiketlenmeyen konuşmalara cevap ve emoji olasılıklarını doğrular.
# Kullandığı: services.banter.save, form, services.systems_panel.rooms.
def test_chance_and_reaction(setup):
    dice = setup.talk.rng
    dice.value = 0.5
    assert setup.say("bence hasan basri çöp").reply.await_count == 1
    assert setup.say("dün hasan basri buradaydı").reply.await_count == 0
    dice.value = 0.99
    assert setup.say("bence hasan basri çöp").reply.await_count == 0
    assert setup.say("<@99> dün buradaydı").reply.await_count == 1
    dice.value = 0.1
    assert (
        setup.say("dün hasan basri buradaydı").reply.await_args.args[0] == "Adımı duydum, geldim."
    )
    b.save(setup.bot, setup.guild, form(level="çok"), systems_panel.rooms(setup.guild))
    # İlk zar lafa girmeyi, ikinci zar yazı yerine emojiyi seçer.
    dice.random = iter([0.3, 0.9]).__next__
    m = setup.say("dün hasan basri buradaydı")
    m.add_reaction.assert_awaited_once()
    m.reply.assert_not_awaited()


# Üye ve kanal bekleme sürelerinin cevap yağmurunu önlediğini sınar.
def test_waits(setup):
    say = setup.say
    assert say("<@99> selam").reply.await_count == 1
    assert say("<@99> selam", wait=3).reply.await_count == 0
    assert say("<@99> selam", user=8, wait=0).reply.await_count == 1
    assert say("<@99> selam", user=9, wait=1).reply.await_count == 0
    assert say("bence hasan basri çöp", user=10, wait=10).reply.await_count == 1
    assert say("bence hasan basri çöp", user=11, wait=10).reply.await_count == 0
    assert say("<@99> çöp", user=11, wait=10).reply.await_count == 1


# Botun üst üste sataşmadan sonra sustuğunu ve süre dolunca yeniden cevap verdiğini doğrular.
def test_calms_down(setup):
    say = setup.say
    first = [say("<@99> çöpsün", wait=10).reply for _ in range(b.CALM_AFTER + 1)]
    assert [r.await_count for r in first] == [1] * b.CALM_AFTER + [0]
    assert first[0].await_args.args != first[1].await_args.args
    assert first[-2].await_args.args[0].startswith("Tamam")
    assert say("<@99> teşekkürler", wait=10).reply.await_count == 1
    assert say("<@99> çöpsün", user=8, wait=10).reply.await_count == 1
    again = say("<@99> çöpsün", wait=b.CALM_SECONDS)
    assert again.reply.await_count == 1
    assert not again.reply.await_args.args[0].startswith("Tamam")


# Özür dilenince botun sessizliği bıraktığını sınar.
def test_apology_ends_silence(setup):
    for _ in range(b.CALM_AFTER):
        setup.say("<@99> çöpsün", wait=10)
    assert setup.say("<@99> çöpsün", wait=10).reply.await_count == 0
    assert setup.say("<@99> özür dilerim", wait=10).reply.await_count == 1
    assert setup.say("<@99> çöpsün", wait=10).reply.await_count == 1


# Gerçek konuşmadaki her mesajın kendi konusundan cevap aldığını sınar.
def test_real_conversation(setup):
    """Sunucudaki gerçek yazışma. Her söz kendi grubundan cevap almalı."""
    setup.talk.rng.value = 0.99
    script = (
        ("hasan basri nabıyon lan kamil", "hal hatır", False),
        ("iyi bende", "iyiyim", False),
        ("kafanı gözünü patlatırım he adam ol", "tehdit", False),
        ("tamam mı hasan basri", "onay", False),
        ("ne demek ben karışmam", "itiraz", True),
        ("kes lan sesini dümbük", "sus", True),
        ("aferin adam ol", "uslan", True),
        ("tamam uza şimdi", "kov", True),
        ("ne haftası olum hadi git bay bay", "kov", True),
    )
    for text, kind, answers in script:
        ref = Obj(message_id=setup.talk.sent[-1][0]) if answers else None
        m = setup.say(text, wait=3 if answers else 8, reference=ref)
        assert m.reply.await_count == 1, text
        lines = [line.replace("{isim}", "De\\*niz") for line in b.REPLIES[kind]]
        assert m.reply.await_args.args[0] in lines, text


# Botun kendi konuşmasını sürdürürken üyelerin başka sohbetine karışmadığını doğrular.
def test_follow_up_stays_out_of_other_talk(setup):
    say = setup.say
    say("<@99> selam")
    assert say("akşam maça gidiyoruz", wait=10).reply.await_count == 0
    assert say("saat kaçta", wait=10).reply.await_count == 0
    assert say("kes sesini", wait=10, reference=Obj(message_id=5)).reply.await_count == 0
    assert say("kes sesini", wait=10).reply.await_count == 1
    assert say("ben geldim", user=8, wait=10).reply.await_count == 0
    assert say("kes sesini", wait=10).reply.await_count == 0
    say("<@99> selam")
    assert say("kes sesini", wait=b.FOLLOW_SECONDS + 1).reply.await_count == 0


# Acil durumda ve özel amaçlı kanallarda botun konuşmadığını sınar.
# Kullandığı: core.audit.SettingsView.overview.
def test_closed_places(setup):
    store = setup.bot.store
    for key, value in (
        ("emergency", 1),
        ("log:message", 88),
        ("notes_channel", 88),
        ("registration", "88,2,3,4,5,6"),
        (b.KEY, None),
    ):
        before = store.get(1, key)
        store.put(1, key, value)
        assert setup.say("<@99> selam").reply.await_count == 0, key
        store.put(1, key, before)
    assert setup.say("<@99> selam").reply.await_count == 1
    with store.db:
        store.db.execute("INSERT INTO tickets(guild,channel,user) VALUES(1,88,7)")
    assert setup.say("<@99> selam").reply.await_count == 0
    assert systems_panel.banter.overview(setup.bot, setup.guild, [["88", "genel"]])["rooms"] == []


# Yanıtlanacak mesaj silinmişse hatanın botu durdurmadığını doğrular.
def test_deleted_message(setup):
    gone = discord.HTTPException(Obj(status=400, reason="Bad Request"), {"code": 50035})
    setup.say("<@99> selam", reply=AsyncMock(side_effect=gone))
    assert not setup.talk.sent


# Panel ayarlarının ve özel cevapların doğrulanıp uygulandığını sınar.
# Kullandığı: services.banter.overview, services.systems_panel.rooms, services.banter.settings,
# database.store.Denied.
def test_panel(setup):
    bot, guild = setup.bot, setup.guild

    # Verilen alanlarla panel kaydetme isteğini çalıştırır.
    # Çağıran: test_panel.
    # Kullandığı: services.systems_panel.update, form.
    def save(**kw):
        return asyncio.run(systems_panel.update(bot, guild, {"op": "banter"} | form(**kw)))

    view = b.overview(bot, guild, systems_panel.rooms(guild))
    json.dumps(view)
    assert view["rooms"] == [["88", "genel", True]]
    assert [r[0] for r in view["replies"]] == list(b.REPLIES) == list(b.NOTES)
    sent = {kind: lines for kind, _, lines, _ in view["replies"]}
    save(replies=sent | {"selam": [" Hoş geldin {isim} {x} ", "", "Hoş geldin {isim} {x}"]})
    assert b.settings(bot.store, 1)["replies"] == {"selam": ["Hoş geldin {isim} {x}"]}
    assert setup.say("<@99> selam").reply.await_args.args[0] == "Hoş geldin De\\*niz {x}"
    save(replies=sent | {"selam": []})
    assert b.settings(bot.store, 1)["replies"] == {}
    for bad in (
        {"active": 1},
        {"level": "aşırı"},
        {"channels": []},
        {"channels": ["77"]},
        {"channels": ["88", "88"]},
        {"channels": [88]},
        {"replies": {"bilinmeyen": ["a"]}},
        {"replies": {"selam": "a"}},
        {"replies": {"selam": ["a" * 201]}},
        {"replies": {"selam": [str(n) for n in range(41)]}},
    ):
        with pytest.raises(Denied):
            save(**bad)
    save(active=False, channels=[])
    assert setup.say("<@99> selam").reply.await_count == 0


# Hazır cevapların sayı, uzunluk ve yer tutucu kurallarına uyduğunu denetler.
def test_builtin_replies():
    for kind, lines in b.REPLIES.items():
        assert len(set(lines)) == len(lines) >= 3, kind
        assert all(len(line) <= b.MAX_CHARS and "@" not in line for line in lines)
        assert all("{" not in line.replace("{isim}", "") for line in lines)


# "Nasıl yapılır" sorularının doğru komuta gittiğini, benzeyen sözlerin gitmediğini sınar.
# Kullandığı: services.howto.find, services.banter.clean.
@pytest.mark.parametrize(
    ("text", "name"),
    [
        ("hasan basri birine ban nasıl atarım", "yasakla"),
        ("birini nasıl banlarım", "yasakla"),
        ("ban nasıl açılır", "yasakkaldır"),
        ("mute nasıl atılır", "sustur"),
        ("birinin susturmasını nasıl kaldırırım", "susturmakaldır"),
        ("birini nasıl uyarırım", "uyar"),
        ("uyarılarımı nereden görürüm", "uyarılarım"),
        ("uyarı nasıl silinir", "uyarısil"),
        ("birini sunucudan nasıl atarım", "at"),
        ("birini sesten nasıl atarım", "sesyönet"),
        ("mesajları toplu nasıl silerim", "temizle"),
        ("özel oda nasıl açılır", "odapaneli"),
        ("kanalı nasıl kilitlerim", "kilitle"),
        ("ismimin rengini nasıl değiştiririm", "renk"),
        ("ismimi nasıl değiştiririm", "ismim"),
        ("nasıl kayıt olurum", "kayıt"),
        ("birini nasıl kayıt ederim", "kayıtlar"),
        ("mesajı nasıl şikayet ederim", ""),
        ("ticket nasıl açılır", "destek"),
        ("hasan basri coin nasıl kazanılır", "günlük"),
        ("birine coin nasıl gönderirim", "transfer"),
        ("rulet nasıl oynanır", "casino"),
        ("nasıl level atlarım", "puanbilgi"),
        ("rol nasıl alırım", "rol"),
        ("birine nasıl rol veririm", "rolyönet"),
        ("çekilişe nasıl katılırım", ""),
        ("çekiliş nasıl yapılır", "çekiliş"),
        ("grafik komutu nasıl kullanılır", "grafik"),
        ("ban komutu ne", "yasakla"),
        ("bana nasıl davranıyorsun", None),
        ("nasıl bir oda bu", None),
        ("makarna nasıl yapılır", None),
        ("ban yedim", None),
        ("sen nasılsın", None),
    ],
)
def test_howto_topics(text, name):
    found = howto.find(b.clean(text))
    assert (found and found[0]) == name


# Yönlendirilen her komutun gerçekten var olduğunu ve cevapların kısa kaldığını denetler.
def test_howto_commands_exist():
    for name, _, line in howto.ROWS:
        assert not name or name in GUIDE
        assert set(re.findall(r"`/(\w+)", line)) <= GUIDE.keys()
        assert len(line) <= b.MAX_CHARS and "{" not in line.replace("{isim}", "")


# Aynı soruya yetkilinin tarif, yetkisiz üyenin gidebileceği yolu aldığını sınar.
def test_howto_follows_permission(setup):
    # Zar en kötü değerdeyken bile tarif sorusu cevapsız kalmaz.
    setup.talk.rng.value = 0.99
    ask = "hasan basri birine ban nasıl atarım"
    text = setup.say(ask).reply.await_args.args[0]
    assert "yalnızca yetkililer" in text and "Yetkiliye bildir" in text
    owner = setup.say(ask, user=setup.guild.owner_id)
    assert owner.reply.await_args.args[0].startswith("`/yasakla` yaz De\\*niz")
    assert "yalnızca kurucu" in setup.say("<@99> kanal nasıl kilitlenir").reply.await_args.args[0]
    assert setup.say("hasan basri coin nasıl kazanılır").reply.await_count == 1
    assert setup.say(ask + " <@42>", raw_mentions=[42]).reply.await_count == 1
    # Bota sorulmayan soruya karışmaz.
    assert setup.say("birine ban nasıl atarım", user=8).reply.await_count == 0


# Kurucunun komuta koyduğu kanal sınırının cevaba yansıdığını doğrular.
def test_howto_respects_policy(setup):
    setup.bot.store.put(1, "policy:casino", json.dumps([None, 77]))
    text = setup.say("<@99> casino nasıl oynanır").reply.await_args.args[0]
    assert "bu kanalda" in text


# Botla konuşan üyenin ardından sorduğu tarif sorusunun da cevaplandığını sınar.
def test_howto_in_follow_up(setup):
    setup.say("<@99> selam")
    assert setup.say("ticket nasıl açılır", wait=10).reply.await_count == 1
