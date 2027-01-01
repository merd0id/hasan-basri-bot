"""Komut sınırları ve hedef üye kontrolleri."""

import json
from typing import Literal

import discord
from discord import app_commands as ac
from discord.ext import commands

from core.audit import audit_event
from core.permissions import ChatChannel, access, check_target
from core.presentation import CATEGORY
from core.ui import confirm, reply
from database.store import Denied


# Yalnızca üye ve moderatör komutlarına ek sınır konmasına izin verir. Kurucu komutları ve yardım
# kilitlenemez.
# Çağıran: Policy.policy, Policy.names, services.setup_panel.policy_fields.
def editable(name):
    """Değiştirilebilir komutları belirle."""
    return name in CATEGORY and CATEGORY[name] != "owner" and name != "yardım"


# Hedef üyenin rolünü işlem yapan yetkiliyle karşılaştırır. Üst rütbeye işlem yapılmasını önler.
# Çağıran: cogs.mod_forms.open_form, Policy.nickname, Policy.voice.verify,
# services.member_panel.act.
# Kullandığı: core.permissions.access, database.store.Denied, core.permissions.check_target.
def target(i, member):
    """Hedef üyeye işlem yapılabileceğini denetle."""
    guild, owner, roles = access(i)
    if not roles:
        raise Denied("Önce /kurulum gerekli.")
    check_target(guild, i.user, member, owner, roles[0])


# Komut sınırı, baskın ayarı, takma ad ve ses yönetimi komutlarını toplar.
# Kullanan: core.bot.Bot.load_modules.
# Temel sınıf: commands.Cog.
class Policy(commands.Cog):
    # Seçilen komuta gerekli rol veya kanal kaydeder. policy_allows bu kaydı komut ve düğmelerde
    # uygular.
    # Çağıran: Discord'da /komutayar komutu.
    # Kullandığı: core.permissions.access, editable, database.store.Denied, core.ui.reply,
    # core.audit.audit_event.
    @ac.command(
        name="komutayar", description="Slash komutuna ek rol veya kanal sınırı koy. Kurucu muaftır."
    )
    @ac.describe(
        komut="Komut adı",
        işlem="Göster, değiştir veya kaldır",
        rol="Gerekli ek rol",
        kanal="İzin verilen metin, ses veya sahne kanalı",
    )
    async def policy(
        self,
        i,
        komut: ac.Range[str, 1, 40],
        işlem: Literal["göster", "ayarla", "sıfırla"],
        rol: discord.Role | None = None,
        kanal: ChatChannel | None = None,
    ):
        """Slash komutuna ek rol veya kanal sınırı koy. Kurucu muaftır."""
        g, _, _ = access(i, True)
        name = komut.strip().lstrip("/")
        if not editable(name):
            raise Denied(
                "Geçerli bir üye veya moderatör komutu seç. Yardım ve kurucu komutları kapsam dışıdır."
            )
        store = i.client.store
        key = "policy:" + name
        if işlem == "ayarla":
            if not rol and not kanal:
                raise Denied("Rol veya kanal seç.")
            store.put(g.id, key, json.dumps([rol.id if rol else 0, kanal.id if kanal else 0]))
        elif işlem == "sıfırla":
            store.put(g.id, key, None)
        rid, cid = json.loads(store.get(g.id, key, "[0,0]"))
        info = (
            " • ".join(x for x in [f"<@&{rid}>" if rid else "", f"<#{cid}>" if cid else ""] if x)
            or "Ek kısıt yok"
        )
        await reply(i, "Komut erişimi", f"/{name} • {info}")
        if işlem != "göster":
            await audit_event(i.client, g, f"/{name} • {info}", "server", actor_id=i.user.id)

    # Sınırlandırılabilecek komut adlarını yazılan harflere göre önerir.
    # Çağıran: komut yazılırken otomatik tamamlama.
    # Kullandığı: editable.
    @policy.autocomplete("komut")
    async def names(self, i, current):
        """Seçenek adlarını hazırla."""
        return [
            ac.Choice(name="/" + n, value=n)
            for n in sorted(CATEGORY)
            if editable(n) and current.strip("/").casefold() in n
        ][:25]

    # Toplu giriş eşiğini ve verilecek tepkiyi kaydeder. Eski katılım sayacını silerek yeni ayarı
    # temiz başlatır.
    # Çağıran: Discord'da /baskın komutu.
    # Kullandığı: core.permissions.access, database.store.Denied, core.ui.reply.
    @ac.command(
        name="baskın",
        description="Toplu giriş eşiğini, acil durumu ve yeni hesap susturmasını ayarla.",
    )
    @ac.describe(
        eşik="Katılan hesap sayısı",
        saniye="İzlenen süre",
        acil="Eşikte botun acil durumunu aç",
        sustur="Eşikte 7 günden yeni hesapları kaç dakika sustur? 0 kapatır.",
    )
    async def raid(
        self,
        i,
        eşik: ac.Range[int, 2, 100],
        saniye: ac.Range[int, 5, 300] = 30,
        acil: bool = False,
        sustur: ac.Range[int, 0, 1440] = 0,
    ):
        """Toplu giriş eşiğini, acil durumu ve yeni hesap susturmasını ayarla."""
        g, _, _ = access(i, True)
        if not i.client.intents.members:
            raise Denied("Önce üye olaylarını etkinleştir.")
        i.client.store.put(g.id, "raid", json.dumps([eşik, saniye, acil]))
        i.client.store.put(g.id, "raid_timeout", sustur or None)
        i.client.get_cog("Guard").joins.pop(g.id, None)
        await reply(
            i,
            "Toplu giriş",
            f"{saniye} saniyede {eşik} katılım • {'Acil durum ve uyarı' if acil else 'Yalnızca uyarı'}"
            + (f" • Yeni hesaplar {sustur} dk susturulur" if sustur else ""),
        )

    # Yetkilinin üyenin takma adını onayla değiştirmesini sağlar. Onay beklerken rol sırası
    # değişebileceği için hedefi yeniden denetler.
    # Çağıran: Discord'da /isimdeğiştir komutu.
    # Kullandığı: target, database.store.Denied, core.ui.confirm, core.ui.reply.
    @ac.command(
        name="isimdeğiştir", description="Üyenin bu sunucudaki takma adını onayla değiştir."
    )
    @ac.describe(üye="Hedef üye", isim="Yeni takma ad", sebep="Denetim kaydı gerekçesi")
    async def nickname(
        self, i, üye: discord.Member, isim: ac.Range[str, 1, 32], sebep: ac.Range[str, 1, 150]
    ):
        """Üyenin bu sunucudaki takma adını onayla değiştir."""
        target(i, üye)
        if not isim.strip():
            raise Denied("Bir takma ad yaz.")
        if await confirm(i, f"{üye.mention} → {discord.utils.escape_markdown(isim)}"):
            target(i, üye)
            await üye.edit(nick=isim.strip(), reason=f"{i.user.id} • {sebep}")
            await reply(i, "Takma ad güncellendi", üye.mention)

    # Üyeyi başka ses kanalına taşır veya bağlantısını keser. Onaydan önceki kanal değiştiyse
    # işlemi durdurur.
    # Çağıran: Discord'da /sesyönet komutu.
    # Kullandığı: database.store.Denied, core.ui.confirm, core.ui.reply.
    @ac.command(
        name="sesyönet", description="Üyeyi veya bir kanaldaki herkesi taşı, bağlantısını kes."
    )
    @ac.describe(
        işlem="Ses işlemi",
        sebep="Gerekçe",
        üye="Ses kanalında bulunan üye",
        kanal="Taşıma hedefi",
        kaynak="Herkes taşınacaksa şu anki kanal. Boş bırakırsan bulunduğun kanal kullanılır.",
    )
    async def voice(
        self,
        i,
        işlem: Literal["taşı", "kes", "herkesi taşı"],
        sebep: ac.Range[str, 1, 150],
        üye: discord.Member | None = None,
        kanal: discord.VoiceChannel | None = None,
        kaynak: discord.VoiceChannel | None = None,
    ):
        """Üyeyi veya bir kanaldaki herkesi taşı, bağlantısını kes."""
        if (işlem != "kes") != bool(kanal):
            raise Denied("Taşımak için hedef kanalı seç. Bağlantı kesmede kanal seçme.")
        if işlem == "herkesi taşı":
            return await self.move_all(i, sebep, kaynak, kanal)
        if kaynak:
            raise Denied("Kaynak kanal yalnızca herkesi taşırken kullanılır.")
        if not üye:
            raise Denied("Bir üye seç.")

        # Hedefi, bulunduğu kanalı ve iki kişinin yeni kanala girebildiğini denetler. Onaydan önce
        # ve sonra çağrılır.
        # Çağıran: Policy.voice.
        # Kullandığı: target, database.store.Denied.
        def verify():
            """Taşıma öncesi hedefi ve kaynak kanalı tekrar doğrula."""
            target(i, üye)
            source = üye.voice and üye.voice.channel
            if not source or not source.permissions_for(i.user).view_channel:
                raise Denied("Üye görünür bir ses kanalında olmalı.")
            if kanal:
                for who in (üye, i.user):
                    perms = kanal.permissions_for(who)
                    if not perms.view_channel or not perms.connect:
                        raise Denied("Hedef kanala erişim yok.")
            return source.id

        before = verify()
        if await confirm(i, f"{üye.mention} • {kanal.mention if kanal else 'Bağlantıyı kes'}"):
            if verify() != before:
                raise Denied("Üyenin ses kanalı değişti.")
            await üye.move_to(kanal, reason=f"{i.user.id} • {sebep}")
            await reply(i, "Ses işlemi tamamlandı", üye.mention)

    # Kaynak kanaldaki üyeleri tek onayla hedefe taşır. Yetkilinin işlem yapamadığı veya hedefe
    # giremeyen üyeler atlanır ve sayısı bildirilir.
    # Çağıran: Policy.voice.
    # Kullandığı: core.permissions.access, target, database.store.Denied, core.ui.confirm,
    # core.audit.audit_event, core.ui.reply.
    async def move_all(self, i, reason, source, goal):
        """Ses kanalındaki herkesi taşı."""
        access(i)
        source = source or (i.user.voice and i.user.voice.channel)
        if not source or not source.permissions_for(i.user).view_channel:
            raise Denied("Kaynak kanalı seç veya önce bir ses kanalına bağlan.")
        if source.id == goal.id:
            raise Denied("Kaynak ve hedef aynı kanal olamaz.")

        # Kanala girebilen veya işlem yapılabilen üyeleri ayıklar. Onaydan sonra yeniden çağrılır.
        # Çağıran: Policy.move_all.
        # Kullandığı: target.
        def movable():
            perms = goal.permissions_for(i.user)
            if not perms.view_channel or not perms.connect:
                raise Denied("Hedef kanala erişimin yok.")
            found = []
            for member in source.members:
                rights = goal.permissions_for(member)
                if not rights.view_channel or not rights.connect:
                    continue
                if member.id != i.user.id:
                    try:
                        target(i, member)
                    except Denied:
                        continue
                found.append(member)
            return found

        people = movable()
        if not people:
            raise Denied("Bu kanalda taşıyabileceğin üye yok.")
        if not await confirm(
            i, f"{source.mention} → {goal.mention}\n**{len(people)}** üye taşınacak."
        ):
            return
        access(i)
        people, total = movable(), len(source.members)
        if not i.response.is_done():
            await i.response.defer(ephemeral=True)
        moved = 0
        for member in people:
            try:
                await member.move_to(goal, reason=f"{i.user.id} • {reason}")
                moved += 1
            except discord.Forbidden:
                raise
            except discord.HTTPException:
                continue
        await audit_event(
            i.client,
            i.guild,
            f"{source.mention} → {goal.mention} · {moved} üye\n> {reason}",
            "voice",
            title="Toplu ses taşıma",
            actor_id=i.user.id,
        )
        rest = total - moved
        await reply(
            i,
            "Ses işlemi tamamlandı",
            f"{moved} üye {goal.mention} kanalına taşındı."
            + (f"\n{rest} üye taşınamadı." if rest else ""),
        )
