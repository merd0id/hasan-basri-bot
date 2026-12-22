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


def editable(name):
    """Değiştirilebilir komutları belirle."""
    return name in CATEGORY and CATEGORY[name] != "owner" and name != "yardım"


def target(i, member):
    """Hedef üyeye işlem yapılabileceğini denetle."""
    guild, owner, roles = access(i)
    if not roles:
        raise Denied("Önce /kurulum gerekli.")
    check_target(guild, i.user, member, owner, roles[0])


class Policy(commands.Cog):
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

    @policy.autocomplete("komut")
    async def names(self, i, current):
        """Seçenek adlarını hazırla."""
        return [
            ac.Choice(name="/" + n, value=n)
            for n in sorted(CATEGORY)
            if editable(n) and current.strip("/").casefold() in n
        ][:25]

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

    @ac.command(name="sesyönet", description="Ses kanalındaki üyeyi taşı veya bağlantısını kes.")
    @ac.describe(
        üye="Ses kanalında bulunan üye", işlem="Ses işlemi", sebep="Gerekçe", kanal="Taşıma hedefi"
    )
    async def voice(
        self,
        i,
        üye: discord.Member,
        işlem: Literal["taşı", "kes"],
        sebep: ac.Range[str, 1, 150],
        kanal: discord.VoiceChannel | None = None,
    ):
        """Ses kanalındaki üyeyi taşı veya bağlantısını kes."""
        if (işlem == "taşı") != bool(kanal):
            raise Denied("Sadece taşıma işleminde hedef kanal seç.")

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
