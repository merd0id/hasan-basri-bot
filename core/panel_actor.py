"""Web panelinden gelen işlemi mevcut komutların beklediği etkileşime uyarlar.

Komutların yetki, hedef ve kayıt denetimleri tek yerde kalsın diye panel aynı işlevleri çağırır.
"""

import re

import discord

from database.store import Denied


# Etiketleri ada, zaman işaretlerini tarihe çevirir, kalın yazı ve bağlantı biçimini atar. Tarayıcı
# Discord işaretlerini çözemediği için vardır.
# Çağıran: PanelInteraction.note, services.live_panel.conversation, services.member_panel.card,
# services.staff_panel.case_rows.
# Kullandığı: moment.
def plain(guild, text):
    """Discord biçimini ve etiketlerini tarayıcıda okunur metne çevir."""

    # Kimliği üyenin görünen adıyla değiştirir. Üye ayrılmışsa numarayı bırakır.
    # Çağıran: plain.
    def member(match):
        user = guild.get_member(int(match[1]))
        return "@" + (user.display_name if user else match[1])

    # Rol kimliğini rolün adına çevirir, rol silinmişse numarayı bırakır.
    # Çağıran: plain.
    def role(match):
        found = guild.get_role(int(match[1]))
        return "@" + (found.name if found else match[1])

    # Kanal kimliğini kanalın adına çevirir, kanal silinmişse numarayı bırakır.
    # Çağıran: plain.
    def channel(match):
        found = guild.get_channel(int(match[1]))
        return "#" + (found.name if found else match[1])

    text = re.sub(r"<@!?(\d+)>", member, text or "")
    text = re.sub(r"<@&(\d+)>", role, text)
    text = re.sub(r"<#(\d+)>", channel, text)
    text = re.sub(r"\[([^\]]+)\]\(https?://[^)]+\)", r"\1", text)
    text = re.sub(r"<t:(\d+)(?::\w)?>", moment, text)
    return re.sub(r"\*\*|`|\\(?=[*_~|>`\\])", "", text).strip()


# <t:...> işaretindeki saniyeyi Türkiye saatiyle yazar. Discord bunu kendi gösterir, tarayıcıda
# bizim çevirmemiz gerekir.
# Çağıran: plain.
def moment(match):
    from datetime import datetime

    from services.ranking import LOCAL

    return f"{datetime.fromtimestamp(int(match[1]), LOCAL):%d.%m.%Y %H:%M}"


# Discord mesajı yerine geçen boş nesne. Komut kodu yanıtın kimliğini okuduğunda veya silmek
# istediğinde hata çıkmasını önler.
# Kullanan: PanelInteraction.original_response, PanelInteraction.collect.
class Reply:
    """Kişisel yanıtın kimliği yoktur. Ekran kaydı bu alanları okur."""

    id = message_id = None

    # Bilerek bir şey yapmaz. Komutlar yanıtı silmeyi deneyebildiği için işlevin var olması
    # yeterlidir.
    async def delete(self):
        """Tarayıcıya giden yanıtta silinecek Discord mesajı bulunmaz."""


# discord.Interaction gibi davranır, böylece paneldeki düğme slash komutunun işlevini değiştirmeden
# çalıştırır. Aynı kuralın iki kez yazılıp zamanla ayrışması önlenir.
# Kullanan: core.ui.confirm, services.live_panel.application_act, services.live_panel.draw_act,
# services.live_panel.ticket_act ve 8 yer daha.
class PanelInteraction:
    """Komut işlevlerinin kullandığı etkileşim alanlarını sağlar.

    Kişisel yanıtlar toplanır ve tarayıcıya döner. Herkese açık yanıtlar seçilen kanala gider.
    """

    # İşlemi yapanı sunucudan bulur, response ve followup alanlarını kendisine bağlar. Üye
    # bulunamazsa durur, yetki denetimi eksik bir kullanıcıyla yapılamaz.
    # Kullandığı: database.store.Denied.
    def __init__(self, bot, guild, actor, channel=None):
        self.client, self.guild, self.guild_id = bot, guild, guild.id
        self.user = guild.get_member(actor) or getattr(guild, "owner", None)
        if not self.user or self.user.id != actor:
            raise Denied("Kurucu üye listesinde bulunamadı. Bot hazır olunca yeniden dene.")
        self.channel = channel
        self.channel_id = channel.id if channel else None
        self.extras, self.command, self.message, self.type = {}, None, None, None
        self.response = self.followup = self
        self.answers, self.published, self.done = [], None, False

    # Kanal seçilmişse kanal izinlerini, seçilmemişse sunucu izinlerini verir. Komutlar botun
    # izinlerini bu alandan okur.
    @property
    def app_permissions(self):
        """Botun hedef kanaldaki izinleri."""
        if self.channel:
            return self.channel.permissions_for(self.guild.me)
        return self.guild.me.guild_permissions

    # Daha önce yanıt verilip verilmediğini söyler. Komutlar ilk yanıt mı ek yanıt mı göndereceğine
    # buna göre karar verir.
    def is_done(self):
        return self.done

    # Discord'a "bekle" demek yerine yalnızca yanıt verildi işareti koyar. Tarayıcı zaten isteğin
    # sonucunu bekler.
    async def defer(self, **_):
        self.done = True

    # ephemeral yanıtları answers listesinde biriktirir, diğerlerini seçilen kanala gerçekten
    # gönderir. Kanal seçilmemişse Denied yükselir.
    # Çağıran: PanelInteraction.send.
    # Kullandığı: PanelInteraction.collect, database.store.Denied.
    async def send_message(self, content=None, *, ephemeral=False, **kwargs):
        """Kişisel yanıtı topla, herkese açık olanı kanala gönder."""
        self.done = True
        if ephemeral:
            return self.collect(content, **kwargs)
        if not self.channel:
            raise Denied("Mesajın gideceği kanalı seç.")
        self.published = await self.channel.send(content, **kwargs)
        return self.published

    # followup.send çağrılarını send_message işlevine yönlendirir, çünkü burada ikisi aynı
    # nesnedir.
    # Kullandığı: PanelInteraction.send_message.
    async def send(self, content=None, *, ephemeral=False, **kwargs):
        return await self.send_message(content, ephemeral=ephemeral, **kwargs)

    # Discord mesajını düzenlemek yerine yeni metni toplar. Düğme akışları bu işlevi çağırır.
    # Kullandığı: PanelInteraction.collect.
    async def edit_message(self, content=None, **kwargs):
        return self.collect(content, **kwargs)

    # İlk yanıtın düzenlenmesini de toplanan yanıtlara ekler.
    # Kullandığı: PanelInteraction.collect.
    async def edit_original_response(self, content=None, **kwargs):
        return self.collect(content, **kwargs)

    # Kanala gönderilen mesaj varsa onu, yoksa boş Reply nesnesini verir. Çekiliş gibi komutlar
    # mesaj kimliğini buradan alır.
    # Kullandığı: Reply.
    async def original_response(self):
        return self.published or Reply()

    # Bilerek boştur, komutun kapanış akışı hata vermesin diye vardır.
    async def delete_original_response(self):
        """Toplanan yanıt Discord’a gönderilmediği için silinecek bir şey yok."""

    # Metni ve kartı listeye ekler, Reply döndürür. note alanı bunları sonradan birleştirir.
    # Çağıran: PanelInteraction.send_message, PanelInteraction.edit_message,
    # PanelInteraction.edit_original_response.
    # Kullandığı: Reply.
    def collect(self, content=None, *, embed=None, **_):
        self.answers.append((content, embed))
        return Reply()

    # Toplanan metin ve kartları plain ile sadeleştirip en çok 1500 karakter döndürür. Panelde
    # işlemin sonucu olarak bu metin görünür.
    # Kullandığı: plain.
    @property
    def note(self):
        """Komut yanıtlarını tek bir düz metinde birleştir."""
        parts = []
        for content, embed in self.answers:
            parts.append(content)
            if isinstance(embed, discord.Embed):
                parts += [embed.title, embed.description]
                parts += [f"{f.name}: {f.value}" for f in embed.fields]
        return "\n".join(plain(self.guild, p) for p in parts if p)[:1500]
