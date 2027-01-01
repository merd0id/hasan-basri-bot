"""Sağ tık menüsü, sicil ekranı ve bildirim kartının ortak ceza formları."""

import discord

from cogs.policy import target
from core.errors import error
from core.permissions import access, policy_allows
from core.screens import MENU, personal, screen_modal
from database.store import Denied
from services.moderation import perform

RECORD_KINDS = {
    "all": "Bütün işlemler",
    "warn": "Uyarı",
    "timeout": "Susturma",
    "kick": "Atma",
    "ban": "Yasaklama",
    "unban": "Yasak kaldırma",
    "note": "Yetkili notu",
    "approve": "Üye onayı",
}


# Form ve düğmeden gelen işlemde komutun rol ve kanal sınırını yeniden uygular. Formlar komut
# ağacından geçmediği için bu denetim elle yapılır.
# Çağıran: MemberForm.on_submit, open_form.
# Kullandığı: core.permissions.policy_allows, database.store.Denied.
def recheck(i, *names):
    """Form ve düğmeler komut ağacından geçmez. Komut sınırını yeniden uygula."""
    if not all(policy_allows(i, name) for name in names):
        raise Denied("Bu işlem mevcut rolünle veya bu kanalda kullanılamıyor.")


# Ceza ve bildirim formlarının ortak temelidir. Hata yanıtını tek yerde toplar.
# Kullanan: cogs.context_menus (modül düzeyi), modül düzeyi.
# Temel sınıf: discord.ui.Modal.
class Form(discord.ui.Modal):
    # Form hatasını komutlardaki aynı kişisel yanıtla gösterir.
    # Çağıran: hata oluşunca discord.py.
    # Kullandığı: core.errors.error.
    async def on_error(self, i, exc):
        """Form hatasını komutlarla aynı biçimde göster."""
        await error(i, exc)


# Bütün ceza formlarının sebep alanını aynı sınırlarla üretir.
# Çağıran: cogs.context_menus.ReportForm, MemberForm.
def reason_field(label="Sebep"):
    return discord.ui.TextInput(
        label=label, style=discord.TextStyle.paragraph, min_length=1, max_length=180
    )


# Bir üyeye uygulanacak ceza formlarının ortak akışıdır. Alt sınıflar yalnızca işlemi tanımlar.
# Kullanan: modül düzeyi.
# Temel sınıf: Form.
class MemberForm(Form):
    """Komutun işini formla yapan ortak akış. report doluysa bildirim de kapanır."""

    command = verb = None
    label = "Sebep"

    # Üyeyi ve varsa ilgili bildirimi saklar, sebep alanını ekler.
    # Kullandığı: reason_field.
    def __init__(self, member, report=None):
        super().__init__(title=f"{self.verb} · {member.display_name}"[:45])
        self.member, self.report = member, report
        self.reason = reason_field(self.label)
        self.add_item(self.reason)

    # Komut sınırını ve yetkiyi yeniden denetleyip alt sınıfın run işlevini çağırır.
    # Çağıran: form gönderilince discord.py.
    # Kullandığı: recheck, core.permissions.access.
    async def on_submit(self, i):
        """Yetki ve hedef, form açıkken değişmiş olabilir. perform ikisini de yeniler."""
        i.extras["shortcut"] = self.command
        recheck(i, self.command)
        access(i)
        await i.response.defer(ephemeral=True, thinking=True)
        await self.run(i)


# Sağ tık, sicil ve bildirim ekranlarından uyarı veren formdur.
# Kullanan: cogs.context_menus.warn, RecordView.warn, services.reports.ReportAction.callback.
# Temel sınıf: MemberForm.
class WarnForm(MemberForm):
    command, verb = "uyar", "Uyar"

    # Bildirimden açıldıysa cezayı ve bildirimi birlikte sonuçlandırır, değilse doğrudan perform
    # ile uyarır.
    # Kullandığı: services.reports.punish, services.moderation.perform.
    async def run(self, i):
        from services.reports import punish

        if self.report:
            return await punish(i, self.report, "warn", self.reason.value)
        await perform(i, self.member, "warn", self.reason.value)


# Süre ve sebep alarak susturma uygulayan formdur.
# Kullanan: cogs.context_menus.mute, RecordView.mute, services.reports.ReportAction.callback.
# Temel sınıf: MemberForm.
class TimeoutForm(MemberForm):
    command, verb = "sustur", "Sustur"

    # Süre alanını sebebin üstüne yerleştirir ve bir saati hazır değer yapar.
    def __init__(self, member, report=None):
        super().__init__(member, report)
        self.duration = discord.ui.TextInput(
            label="Süre · en fazla 1 gün",
            placeholder="Örneğin 30 dakika, 2 saat veya 1 gün",
            default="1 saat",
            max_length=40,
        )
        self.clear_items()
        self.add_item(self.duration)
        self.add_item(self.reason)

    # Bildirim varsa punish, yoksa susturma komutunun aynı işlevini kullanır. Süre sınırları iki
    # yolda da korunur.
    # Kullandığı: services.reports.punish.
    async def run(self, i):
        from services.reports import punish

        if self.report:
            return await punish(i, self.report, "timeout", self.reason.value, self.duration.value)
        cog = i.client.get_cog("Moderation")
        await cog.timeout.callback(cog, i, self.member, self.duration.value, self.reason.value)


# Üyenin sicilinde yalnızca yetkililerin gördüğü not oluşturur.
# Kullanan: RecordView.note.
# Temel sınıf: MemberForm.
class NoteForm(MemberForm):
    command, verb, label = "notekle", "Not", "Yalnızca yetkililerin göreceği not"

    # Notu ceza uygulamadan perform ile vaka kaydına yazar.
    # Kullandığı: services.moderation.perform.
    async def run(self, i):
        await perform(i, self.member, "note", self.reason.value)


# Yetkiyi ve hedefi form açılmadan sınar. İşlem yapılamayacaksa yetkiliye boş yere sebep yazdırmaz.
# Çağıran: cogs.context_menus.warn, cogs.context_menus.mute, RecordView.warn, RecordView.mute ve 2
# yer daha.
# Kullandığı: recheck, core.permissions.access, cogs.policy.target, core.screens.screen_modal.
async def open_form(i, form, view=None):
    """Yetkisiz kullanıcıya veya uygun olmayan hedefe form açma."""
    recheck(i, form.command)
    access(i)
    target(i, form.member)
    await i.response.send_modal(screen_modal(view, form) if view else form)


# Sicil kartının altındaki uyarı, susturma ve not düğmelerini taşır.
# Kullanan: cogs.moderation.Moderation.record.
# Temel sınıf: discord.ui.View.
class RecordView(discord.ui.View):
    """Sicili okuyan yetkili, üyeyi yeniden seçmeden işlem yapar."""

    # Sicili açılan üyeyi düğmelerin kullanması için saklar. Üye verilmezse yalnızca sayfa ve tür
    # seçimi kalır.
    # Kullandığı: RecordView.turn.
    def __init__(self, member, draw, action=None, page=0, more=False):
        super().__init__(timeout=MENU)
        self.member, self.draw, self.action, self.page = member, draw, action, page
        if not member:
            for item in (self.warn, self.mute, self.note):
                self.remove_item(item)
        self.newer.disabled = page == 0
        self.older.disabled = not more
        if page == 0 and not more:
            self.remove_item(self.newer)
            self.remove_item(self.older)
        self.kind.options = [
            discord.SelectOption(label=label, value=key, default=key == (action or "all"))
            for key, label in RECORD_KINDS.items()
        ]

    # Seçilen türü veya sayfayı aynı kartta açar. Yetki ekran açıkken değişmiş olabilir, yeniden
    # denetlenir.
    # Çağıran: RecordView.newer, RecordView.older, RecordView.kind.
    # Kullandığı: recheck, core.permissions.access, core.screens.personal.
    async def turn(self, i, action, page):
        recheck(i, "sicil")
        access(i)
        embed, more = self.draw(i, action, page)
        view = RecordView(self.member, self.draw, action, page, more)
        await personal(i, embed=embed, view=view, mode="edit", command_name="sicil", seconds=MENU)

    # Düğme hatasını yetkiliye kişisel yanıt olarak gösterir.
    # Çağıran: hata oluşunca discord.py.
    # Kullandığı: core.errors.error.
    async def on_error(self, i, exc, item):
        await error(i, exc)

    # Sicildeki üye için uyarı formunu açar.
    # Çağıran: düğmeye basılması.
    # Kullandığı: open_form, WarnForm.
    @discord.ui.button(label="Uyar", emoji="⚠️")
    async def warn(self, i, button):
        await open_form(i, WarnForm(self.member), self)

    # Sicildeki üye için susturma formunu açar.
    # Çağıran: düğmeye basılması.
    # Kullandığı: open_form, TimeoutForm.
    @discord.ui.button(label="Sustur", emoji="🔇")
    async def mute(self, i, button):
        await open_form(i, TimeoutForm(self.member), self)

    # Sicildeki üye için yetkili notu formunu açar.
    # Çağıran: düğmeye basılması.
    # Kullandığı: open_form, NoteForm.
    @discord.ui.button(label="Not ekle", emoji="📝")
    async def note(self, i, button):
        await open_form(i, NoteForm(self.member), self)

    # Listeyi seçilen işlem türüyle sınırlar ve ilk sayfaya döner.
    # Çağıran: menüden seçim.
    # Kullandığı: RecordView.turn.
    @discord.ui.select(placeholder="İşlem türü", row=1)
    async def kind(self, i, select):
        value = select.values[0]
        await self.turn(i, None if value == "all" else value, 0)

    # Daha yeni sekiz kayda döner.
    # Çağıran: düğmeye basılması.
    # Kullandığı: RecordView.turn.
    @discord.ui.button(label="Daha yeni", emoji="◀️", row=2)
    async def newer(self, i, button):
        await self.turn(i, self.action, max(0, self.page - 1))

    # Daha eski sekiz kaydı açar.
    # Çağıran: düğmeye basılması.
    # Kullandığı: RecordView.turn.
    @discord.ui.button(label="Daha eski", emoji="▶️", row=2)
    async def older(self, i, button):
        await self.turn(i, self.action, self.page + 1)
