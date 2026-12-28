"""Kişisel Discord yanıtlarının yaşam döngüsü."""

import logging
from functools import wraps

import discord

from core.presentation import themed_card
from database.store import Denied

SUCCESS = 30
ERROR = 60
INFO = 120
# Etkileşim belirteci 15 dakika geçerlidir. Sayaç dolmadan kartı silebilmek için pay bırak.
COUNTDOWN = 840
MENU = 300
SETTINGS = 600

# Onaydan sonraki ilk yanıt yeni mesaj açmaz, onay kartının yerine geçer.
CONFIRMED = "confirmed"

INFO_COMMANDS = {
    "ping",
    "webpanel",
    "sunucubilgi",
    "sıralama",
    "puanbilgi",
    "zenginler",
    "kayıtraporu",
}


# messages mesaj kimliğine, commands (sunucu, üye, komut) üçlüsüne göre açık ekranı tutar. Aynı
# komut yeniden açılınca eskisini kapatabilmek için bu kayıt gerekir.
# Kullanan: Screen, personal.
class Screens:
    """Her botun açık mesajlarını ve son komut ekranlarını ayrı tut."""

    # İki boş sözlük açar. Kayıt yalnızca bellektedir, bot yeniden başlayınca eski ekranlar zaten
    # geçersizdir.
    def __init__(self):
        self.messages = {}
        self.commands = {}

    # Kaydı bot nesnesine ilk istekte ekler ve sonra hep aynısını verir. Testlerde her sahte bot
    # kendi kaydını alır.
    # Çağıran: Screen, personal.
    @classmethod
    def for_interaction(cls, i):
        client = getattr(i, "client", i)
        if not hasattr(client, "_personal_screens"):
            client._personal_screens = cls()
        return client._personal_screens


# Kendi hata yakalayıcısı olmayan görünüm ve formu ortak hata yanıtına bağlar. discord.py'nin
# varsayılanı hatayı yalnızca günlüğe yazar, üye "Etkileşim başarısız" görür ve nedenini öğrenemez.
# Çağıran: Screen, screen_modal.
# Kullandığı: core.errors.error.
def catch(target, base):
    if type(target).on_error is not base.on_error:
        return

    # View hatada düğmeyi de iletir, Modal iletmez. İkisi de aynı yanıtı kullanır.
    # Çağıran: hata oluşunca discord.py.
    async def on_error(i, exc, item=None):
        from core.errors import error

        await error(i, exc)

    target.on_error = on_error


# Tek bir kişisel mesajın süresini, sahibini ve kapanışını yönetir. personal işlevi süreli her
# yanıt için bir tane kurar.
# Kullanan: personal.
class Screen:
    # Görünümün süresini ayarlar, düğmelerin işlevlerini guard ile sarar ve sona "Kapat" düğmesi
    # ekler. Böylece her ekran aynı kuralları kendi kodunda tekrarlamaz.
    # Kullandığı: Screens.for_interaction, Screens, Screen.close, Screen.guard, Screen.dismiss.
    def __init__(self, i, view, seconds):
        self.view = view
        self.seconds = seconds
        self.owner = getattr(getattr(i, "user", None), "id", None)
        self.delete = lambda: i.delete_original_response()
        self.pending = False
        self.busy = 0
        self.closed = False
        self.registry = Screens.for_interaction(i)
        self.key = None
        self.message_id = None
        view.timeout = seconds
        view.on_timeout = self.close
        catch(view, discord.ui.View)
        for item in view.children:
            if item.is_dispatchable():
                item.callback = self.guard(item.callback)
        # ✖️ koyu temada görünmez. ❌ iki temada da kırmızıdır.
        button = discord.ui.Button(label="Kapat", emoji="❌", style=discord.ButtonStyle.secondary)
        button.callback = self.dismiss
        view.add_item(button)

    # Verilen düğme işlevini denetimli bir sürümle değiştirir. Sahiplik, çift tıklama ve kapanmış
    # ekran sınamaları burada toplanır.
    # Çağıran: Screen, screen_modal.
    def guard(self, callback):
        # Ekranı ve kullanıcıyı denetler, işlem sürerken busy sayacını artırır. İşlem sırasında
        # süre dolduysa kapanışı işlem bitene kadar erteler, yanıt yarıda silinmez.
        # Çağıran: Screen.guard.
        # Kullandığı: database.store.Denied, Screen.use_message, Screen.close.
        @wraps(callback)
        async def run(i):
            if self.closed or i.user.id != self.owner:
                raise Denied("Bu ekran kapandı. Komutu yeniden kullan.")
            if self.busy:
                raise Denied("Önceki işlem sürüyor. Tamamlanmasını bekle.")
            # Form gönderiminde Discord yalnızca formun kendi sayacını yeniler.
            if getattr(i, "type", None) == discord.InteractionType.modal_submit:
                self.view.timeout = self.seconds
            # Yeni etkileşim belirteciyle uzun süre açık kalan ekranı da silebiliriz.
            if getattr(i, "message", None):
                self.use_message(i.followup, i.message.id)
            self.busy += 1
            try:
                await callback(i)
            finally:
                self.busy -= 1
                if self.pending or self.view.is_finished():
                    await self.close()

        return run

    # Silme işini yeni etkileşimin webhook'una bağlar. Discord etkileşim belirteci 15 dakika
    # geçerlidir, uzun süre açık ekran eski belirteçle silinemez.
    # Çağıran: Screen.guard.run.
    def use_message(self, webhook, message_id):
        # Mesajı kimliğiyle siler. close bu işlevi self.delete adıyla çağırır.
        # Çağıran: Screen.use_message.
        async def delete():
            await webhook.delete_message(message_id)

        self.delete = delete

    # "Kapat" düğmesinin işlevi. Yalnızca ekranın sahibi basınca mesajı siler.
    # Çağıran: Screen.
    # Kullandığı: Screen.close.
    async def dismiss(self, i):
        if i.user.id == self.owner:
            await i.response.defer()
            self.delete = i.delete_original_response
            await self.close()

    # Ekranı kapanmış sayar, kayıtlardan çıkarır ve görünümü durdurur. Mesajı silmez, çünkü yerine
    # başka bir ekran gelmiş olabilir.
    # Çağıran: Screen.close.
    def detach(self):
        self.closed = True
        if self.registry.commands.get(self.key) is self:
            del self.registry.commands[self.key]
        if self.registry.messages.get(self.message_id) is self:
            del self.registry.messages[self.message_id]
        self.view.stop()

    # Süre dolunca veya kullanıcı kapatınca mesajı siler. İşlem sürüyorsa yalnızca pending işareti
    # koyar. Mesaj zaten silinmişse hata saymaz.
    # Çağıran: Screen, Screen.guard.run, Screen.dismiss.
    # Kullandığı: Screen.detach.
    async def close(self):
        if self.busy:
            self.pending = True
            return
        if self.closed:
            return
        self.detach()
        try:
            await self.delete()
        except discord.NotFound:
            pass
        except (discord.HTTPException, OSError):
            logging.getLogger(__name__).warning("Kişisel ekran silinemedi.", exc_info=True)


# Formun süresini ve gönderim işlevini ait olduğu ekrana bağlar. Ekran kapandıktan sonra gönderilen
# form reddedilir.
# Çağıran: cogs.bank.BankView.deposit, cogs.bank.BankView.withdraw, cogs.bot_profile.Editor.add,
# cogs.bot_profile.Editor.edit ve 15 yer daha.
# Kullandığı: Screen.guard.
def screen_modal(view, modal):
    """Kapanan ekranın formunu geçersiz kıl, gönderim sırasında mesajı koru."""
    screen = getattr(view, "_personal_screen", None)
    if screen:
        catch(modal, discord.ui.Modal)
        modal.timeout = modal.timeout or screen.seconds
        modal.on_submit = screen.guard(modal.on_submit)
    return modal


# Botun bütün kişisel yanıtları buradan geçer. mode değerine göre gönderir veya düzenler, komut
# rengini uygular, süreli ekranı kaydeder ve aynı komutun eski ekranını kapatır. Üyenin sohbetinde
# eski yanıtlar birikmesin diye vardır.
# Çağıran: cogs.admin.Admin.logs, cogs.admin.Admin.search_logs, cogs.admin.Admin.settings,
# cogs.admin.Admin.purge ve 88 yer daha.
# Kullandığı: Screens.for_interaction, Screens, core.presentation.themed_card, Screen.
async def personal(i, *args, seconds=None, mode="send", command_name=None, **kwargs):
    """Yalnızca kişisel yanıtlar için kullan. Etkin oyunlarda süreyi sıfır ver."""
    command = getattr(i, "command", None)
    command_name = command_name or getattr(i, "extras", {}).get("shortcut")
    name = command_name or getattr(command, "qualified_name", None)
    if seconds is None:
        seconds = INFO if name in INFO_COMMANDS else SUCCESS
    registry = Screens.for_interaction(i)
    # Düğme ve menü etkileşimlerinde Discord komut adını iletmeyebilir.
    source = registry.messages.get(getattr(getattr(i, "message", None), "id", None))
    theme = name or (source.key[2] if source and source.key else None)
    if kwargs.get("embed") is not None:
        kwargs["embed"] = themed_card(kwargs["embed"], theme)
    elif kwargs.get("embeds"):
        cards = list(kwargs["embeds"])
        first = themed_card(cards[0], theme)
        if sum(map(len, cards)) - len(cards[0]) + len(first) <= 6000:
            cards[0] = first
            kwargs["embeds"] = cards
    # Metin komutundan gelen sıralamalar kişisel değildir, kanala kalıcı olarak yazılır.
    if post := getattr(i, "extras", {}).get("post"):
        return await post(*args, **kwargs)
    screen = None
    if seconds:
        view = kwargs.get("view") or discord.ui.View(timeout=seconds)
        kwargs["view"] = view
        screen = getattr(view, "_personal_screen", None)
        if screen is None:
            screen = view._personal_screen = Screen(i, view, seconds)
    if getattr(i, "extras", {}).pop(CONFIRMED, None) and mode == "followup":
        card = {"content": args[0] if args else None, "embed": None, "view": None, **kwargs}
        if "file" in card:
            card["attachments"] = [card.pop("file")]
        try:
            result = await i.edit_original_response(**card)
            mode = "original"
        except discord.NotFound:
            # Üye kartı kapatmış olabilir. Sonuç yine de ulaşmalı.
            result = await i.followup.send(*args, ephemeral=True, **kwargs)
    elif mode == "original":
        result = await i.edit_original_response(*args, **kwargs)
    elif mode == "edit":
        result = await i.response.edit_message(*args, **kwargs)
    elif mode == "followup":
        result = await i.followup.send(*args, ephemeral=True, **kwargs)
    else:
        result = await i.response.send_message(*args, ephemeral=True, **kwargs)

    if mode == "edit":
        message_id = getattr(getattr(i, "message", None), "id", None)
    elif mode == "send":
        message_id = getattr(result, "message_id", None)
    else:
        message_id = getattr(result, "id", None)
    previous = registry.messages.get(message_id)
    if previous and previous is not screen:
        previous.detach()
    if not screen:
        return result

    if mode == "followup":
        screen.delete = lambda: result.delete()
    screen.message_id = message_id
    if isinstance(message_id, int):
        registry.messages[message_id] = screen
    if previous and previous.key:
        screen.key = previous.key
    elif command_name or (
        name and getattr(i, "type", None) == discord.InteractionType.application_command
    ):
        screen.key = (i.guild_id, i.user.id, name)
    if screen.key:
        old = registry.commands.get(screen.key)
        if previous and old and old is not previous:
            # İşlem sürerken aynı komutun daha yeni bir ekranı açılmış olabilir.
            await screen.close()
            return result
        registry.commands[screen.key] = screen
        if old and old is not screen:
            await old.close()
    return result
