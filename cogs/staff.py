"""/yetkili ekranı. Kuyruktaki işleri Discord içinde üstlenmeyi, sonuçlandırmayı ve devretmeyi sağlar.

Her düğme web panelindeki işlevi çağırır. Yetki sınırları services.staff_panel içinde kalır.
"""

import time

import discord
from discord import app_commands as ac
from discord.ext import commands

from cogs.mod_forms import Form, recheck
from core.errors import error
from core.permissions import access, staff_level
from core.screens import MENU, personal, screen_modal
from core.theme import ACCENT, ORANGE
from core.when import minutes_of, parse_when
from database.store import Denied
from services import staff_panel, staff_team, workload

COMMAND = "yetkili"
EMOJI = {"report": "🚨", "ticket": "🎫", "case": "⚖️", "application": "📋"}
DECISIONS = {
    "doğrula": "İhlali doğrula",
    "iptal": "Kaydı iptal et",
    "itirazı-reddet": "İtirazı reddet",
}
SHOWN = 10


# Ekranı açan kişinin yetkisini her tıklamada yeniden okur.
# Çağıran: Staff.desk, Screen.apply, Screen.home, Desk.pick ve form açan düğmeler.
# Kullandığı: cogs.mod_forms.recheck, core.permissions.access, core.permissions.staff_level.
def level_now(i):
    """Kişinin güncel düzeyi. Yetki kalktıysa Denied yükselir."""
    recheck(i, COMMAND)
    g, _, _ = access(i)
    return staff_level(i.client.store, g, i.user)


# İsteğin karşılık geldiği komutu bulur. /komutayar ile konan kanal sınırı bu ekranda da geçerlidir.
# Çağıran: Screen.apply.
# Kullandığı: services.staff_panel.RIGHTS, services.workload.NEEDS.
def command_of(level, action, data):
    """İşlemle aynı işi yapan slash komutu. Yoksa None."""
    area, op = data.get("view"), data.get("op", "reply")
    if action == "memberAct":
        area = "member"
    elif action == "ticketReply":
        area = "tickets"
    elif action == "workAct":
        area, op = workload.NEEDS[data["kind"]]
    return staff_panel.RIGHTS[level].get(area, {}).get(op)


# Uzun metni kısaltır ve Discord biçim işaretlerini etkisizleştirir.
# Çağıran: line, desk_card, work_card.
def clean(text, limit=60):
    text = " ".join(str(text).split())
    text = text if len(text) <= limit else text[: limit - 1] + "…"
    return discord.utils.escape_markdown(text)


# İşi listede tek satırda gösterir.
# Çağıran: desk_card.
# Kullandığı: clean, services.workload.name_of.
def line(g, work, viewer):
    notes = []
    if work.late:
        notes.append("🔴 gecikti")
    if work.priority:
        notes.append("🚩 öncelikli")
    if work.owner:
        notes.append("🙋 sende" if work.owner == viewer else f"🙋 <@{work.owner}>")
    if work.waiting:
        notes.append("yanıtlandı" if work.kind == "ticket" else "üye bekleniyor")
    head = (
        f"{EMOJI[work.kind]} **{clean(work.title)}** · {clean(workload.name_of(g, work.user), 32)}"
    )
    return " · ".join([head, f"<t:{work.created}:R>", *notes])


# Açılış kartında işleri, izindekileri ve notları gösterir.
# Çağıran: Staff.desk, Screen.home.
# Kullandığı: line, clean, services.staff_team.leaves, services.staff_team.notes.
def desk_card(i, level, rows, note=""):
    """İş listesi kartı."""
    bot, g, uid = i.client, i.guild, i.user.id
    waiting = sum(work.order(uid)[0] == 0 for work in rows)
    late, mine = sum(work.late for work in rows), sum(work.owner == uid for work in rows)
    head = f"**{waiting}** bekleyen iş · **{late}** geciken · **{mine}** sende"
    lines = [line(g, work, uid) for work in rows[:SHOWN]] or ["Bekleyen iş yok."]
    if len(rows) > SHOWN:
        lines.append(f"ve {len(rows) - SHOWN} iş daha")
    card = discord.Embed(
        title="Yetkili ekranı",
        description="\n".join([*([f"{note}\n"] if note else []), head, "", *lines]),
        color=ORANGE if late else ACCENT,
    )
    resting = [x for x in staff_team.leaves(bot, g, uid, level) if x["now"]]
    if resting:
        text = "\n".join(f"<@{x['user']}> · dönüş <t:{x['end']}:f>" for x in resting[:5])
        card.add_field(name="İzindekiler", value=text, inline=False)
    notes = staff_team.notes(bot, g, uid, level)[:3]
    if notes:
        text = "\n".join(f"**{clean(n['author'], 32)}** · {clean(n['body'], 200)}" for n in notes)
        card.add_field(name="Ekip notları", value=text, inline=False)
    return card


# Seçilen işin ayrıntısını gösterir. Başvuruda formdaki bilgileri, bildirimde sebepleri ekler.
# Çağıran: Desk.pick.
# Kullandığı: clean, services.workload.KINDS.
def work_card(i, work):
    """Tek işin kartı."""
    kind, db = workload.KINDS[work.kind], i.client.store.db
    card = discord.Embed(
        title=f"{kind.label} · {clean(work.title)}",
        description=work.detail,
        color=ORANGE if work.late else ACCENT,
    )
    card.add_field(name="Üye", value=f"<@{work.user}>")
    card.add_field(name="Açıldı", value=f"<t:{work.created}:R>")
    card.add_field(name="İlgilenen", value=f"<@{work.owner}>" if work.owner else "Kimse")
    if work.kind == "report":
        found = db.execute(
            "SELECT reporter,reason FROM reports WHERE guild=? AND message=? AND state='open' LIMIT 5",
            (i.guild_id, work.ref),
        )
        text = "\n".join(f"<@{who}> · {clean(why, 180)}" for who, why in found)
        card.add_field(name="Bildirenler", value=text or "—", inline=False)
    if work.kind == "application":
        row = i.client.get_cog("Registration").requests.get(i.guild_id, work.ref)
        rows = (("Yaş", row.age), ("Cinsiyet", row.gender), ("Oyunlar", row.games))
        for name, value in rows:
            if value:
                card.add_field(name=name, value=clean(value, 200))
    return card


# Metin soran kısa form. Yanıtı ekranın işlem yoluna verir.
# Kullanan: Screen.ask.
# Temel sınıf: cogs.mod_forms.Form.
class Ask(Form):
    # Alanları sırayla ekler. run, girilen değerlerden sunucuya gidecek isteği kurar.
    def __init__(self, screen, title, fields, run):
        super().__init__(title=title[:45])
        self.screen, self.run = screen, run
        self.inputs = {key: discord.ui.TextInput(**options) for key, options in fields.items()}
        for item in self.inputs.values():
            self.add_item(item)

    # Değerleri isteğe çevirip uygular. Zaman yazımı hatalıysa kişi uyarıyı görür, ekran kalır.
    # Çağıran: form gönderilince discord.py.
    # Kullandığı: Screen.apply.
    async def on_submit(self, i):
        values = {key: item.value.strip() for key, item in self.inputs.items()}
        action, data = self.run(values)
        await self.screen.apply(i, action, data)


# Bütün /yetkili ekranlarının ortak düğme davranışıdır.
# Kullanan: modül düzeyi.
# Temel sınıf: discord.ui.View.
class Screen(discord.ui.View):
    # Ekranı beş dakikalık süreyle açar.
    def __init__(self):
        super().__init__(timeout=MENU)

    # Düğme hatasını kişisel yanıt olarak gösterir.
    # Çağıran: hata oluşunca discord.py.
    # Kullandığı: core.errors.error.
    async def on_error(self, i, exc, item):
        await error(i, exc)

    # İşlemi web panelindeki yoldan uygular ve listeyi sonuçla yeniler.
    # Çağıran: Ask.on_submit, Item, Target ve Sure düğmeleri.
    # Kullandığı: level_now, command_of, services.staff_panel.act, Screen.home.
    async def apply(self, i, action, data):
        """İsteği uygula. Reddedilen işlemin nedeni listenin üstünde görünür."""
        level = level_now(i)
        if command := command_of(level, action, data):
            recheck(i, command)
        await i.response.defer()
        try:
            data = {"action": action, **data}
            note = "✅ " + await staff_panel.act(i.client, i.guild, i.user.id, level, data)
        except Denied as exc:
            note = f"⚠️ {exc}"
        await self.home(i, note, "original")

    # Güncel iş listesini aynı mesajda açar.
    # Çağıran: Screen.apply, Desk.refresh, Item.back, Target ve Sure geri düğmeleri.
    # Kullandığı: level_now, desk_card, Desk, core.screens.personal.
    async def home(self, i, note="", mode="edit"):
        level = level_now(i)
        rows = workload.rows(i.client, i.guild, i.user.id, level)
        card, view = desk_card(i, level, rows, note), Desk(i, rows)
        await personal(i, embed=card, view=view, mode=mode, command_name=COMMAND, seconds=MENU)

    # Aynı mesajda başka bir adımı açar.
    # Çağıran: Desk ve Item düğmeleri.
    # Kullandığı: core.screens.personal.
    async def turn(self, i, card, view):
        await personal(i, embed=card, view=view, mode="edit", command_name=COMMAND, seconds=MENU)

    # Yetkiyi yenileyip metin formunu açar.
    # Çağıran: Desk, Item ve Target düğmeleri.
    # Kullandığı: level_now, Ask, core.screens.screen_modal.
    async def ask(self, i, title, fields, run):
        level_now(i)
        await i.response.send_modal(screen_modal(self, Ask(self, title, fields, run)))


# İş listesinin seçme menüsünü ve ekip düğmelerini taşır.
# Kullanan: Staff.desk, Screen.home.
# Temel sınıf: Screen.
class Desk(Screen):
    # Menüyü ilk 25 işle doldurur. Kişi izindeyse izin düğmesi bitirme düğmesine döner.
    def __init__(self, i, rows):
        super().__init__()
        self.pick.options = [
            discord.SelectOption(
                label=f"{workload.KINDS[w.kind].label} · {w.title}"[:100],
                description=f"{workload.name_of(i.guild, w.user)} · {w.detail}"[:100],
                value=f"{w.kind}:{w.ref}",
                emoji=EMOJI[w.kind],
            )
            for w in rows[:25]
        ]
        if not rows:
            self.remove_item(self.pick)
        if not any(w.owner == i.user.id for w in rows):
            self.remove_item(self.hand)
        level = staff_level(i.client.store, i.guild, i.user)
        self.leave = next(
            (x for x in staff_team.leaves(i.client, i.guild, i.user.id, level) if x["mine"]), None
        )
        if self.leave:
            self.rest.label = "İzni bitir"

    # Seçilen işin ayrıntısını açar.
    # Çağıran: menüden seçim.
    # Kullandığı: level_now, services.workload.entry, work_card, Item.
    @discord.ui.select(placeholder="İş seç")
    async def pick(self, i, select):
        level = level_now(i)
        kind, ref = select.values[0].split(":")
        try:
            work = workload.entry(i.client, i.guild, i.user.id, level, kind, ref)
        except Denied as exc:
            return await self.home(i, f"⚠️ {exc}")
        await self.turn(i, work_card(i, work), Item(i, work, level))

    # Listeyi yeniden okur.
    # Çağıran: düğmeye basılması.
    # Kullandığı: Screen.home.
    @discord.ui.button(label="Yenile", emoji="🔄", row=1)
    async def refresh(self, i, button):
        await self.home(i)

    # Kişinin bütün işleri için alıcı seçtirir.
    # Çağıran: düğmeye basılması.
    # Kullandığı: level_now, Target.
    @discord.ui.button(label="İşlerimi devret", emoji="🤝", row=1)
    async def hand(self, i, button):
        level_now(i)
        card = discord.Embed(
            title="İşlerimi devret",
            description="Seçtiğin kişinin bakamadığı işler sıraya döner.",
            color=ACCENT,
        )
        await self.turn(i, card, Target(i, "handover", "Sıraya dönsün"))

    # Ekibe veya kişiye bırakılacak not için alıcı seçtirir.
    # Çağıran: düğmeye basılması.
    # Kullandığı: level_now, Target.
    @discord.ui.button(label="Not bırak", emoji="📝", row=1)
    async def note(self, i, button):
        level_now(i)
        card = discord.Embed(
            title="Not bırak", description="Not 14 gün sonra silinir.", color=ACCENT
        )
        await self.turn(i, card, Target(i, "note", "Bütün ekip"))

    # İzin formunu açar, kayıtlı izin varsa bitirir.
    # Çağıran: düğmeye basılması.
    # Kullandığı: Screen.ask, Screen.apply, leave_request.
    @discord.ui.button(label="İzin gir", emoji="🏖️", row=1)
    async def rest(self, i, button):
        if self.leave:
            return await self.apply(i, "teamAct", {"op": "back"})
        fields = {
            "start": {"label": "Başlangıç", "default": "şimdi", "max_length": 40},
            "end": {
                "label": "Dönüş",
                "placeholder": "Örneğin 3 gün, yarın 20:00 veya 25.12 18:00",
                "max_length": 40,
            },
            "note": {"label": "Not · bütün ekip görür", "required": False, "max_length": 120},
        }
        await self.ask(i, "İzin gir", fields, leave_request)


# İzin formundaki zaman yazımını saniyeye çevirir.
# Çağıran: Ask.on_submit.
# Kullandığı: core.when.parse_when.
def leave_request(values):
    now = int(time.time())
    soon = values["start"].casefold() in ("şimdi", "simdi")
    start = now if soon else parse_when(values["start"], now)
    data = {"op": "leave", "start": start, "end": parse_when(values["end"], now)}
    return "teamAct", data | {"note": values["note"]}


# Devir, not veya tek iş için ekipten kişi seçtirir.
# Kullanan: Desk.hand, Desk.note, Item.give.
# Temel sınıf: Screen.
class Target(Screen):
    # Ekip listesini menüye koyar. blank doluysa kişi seçmeden ilerlenebilir.
    # Kullandığı: services.workload.colleagues.
    def __init__(self, i, op, blank=None, work=None):
        super().__init__()
        self.op, self.work = op, work
        rows = workload.colleagues(i.client, i.guild, i.user.id)
        options = [discord.SelectOption(label=blank, value="0")] if blank else []
        options += [discord.SelectOption(label=name[:100], value=uid) for uid, name in rows]
        self.pick.options = options[:25]
        if not options:
            self.remove_item(self.pick)

    # Tek işi hemen devreder. Toplu devir ve notta önce metin sorar.
    # Çağıran: menüden seçim.
    # Kullandığı: Screen.apply, Screen.ask.
    @discord.ui.select(placeholder="Kime?")
    async def pick(self, i, select):
        uid = select.values[0] if select.values[0] != "0" else ""
        if self.work:
            data = {"op": "give", "kind": self.work.kind, "ref": str(self.work.ref), "member": uid}
            return await self.apply(i, "workAct", data)
        field = {
            "label": "Not",
            "style": discord.TextStyle.paragraph,
            "max_length": 500,
            "required": self.op == "note",
        }
        title = "Not bırak" if self.op == "note" else "İşlerimi devret"
        await self.ask(
            i,
            title,
            {"body": field},
            lambda values: ("teamAct", {"op": self.op, "target": uid, **values}),
        )

    # İşlem yapmadan listeye döner.
    # Çağıran: düğmeye basılması.
    # Kullandığı: Screen.home.
    @discord.ui.button(label="Vazgeç", row=1)
    async def back(self, i, button):
        await self.home(i)


# Geri alınamayan işlemden önce onay ister.
# Kullanan: Item.sure.
# Temel sınıf: Screen.
class Sure(Screen):
    # Onaydan sonra gönderilecek isteği saklar.
    def __init__(self, action, data, label):
        super().__init__()
        self.action, self.data = action, data
        self.go.label = label

    # Saklanan isteği uygular.
    # Çağıran: düğmeye basılması.
    # Kullandığı: Screen.apply.
    @discord.ui.button(label="Onayla", style=discord.ButtonStyle.danger)
    async def go(self, i, button):
        await self.apply(i, self.action, self.data)

    # İşlem yapmadan listeye döner.
    # Çağıran: düğmeye basılması.
    # Kullandığı: Screen.home.
    @discord.ui.button(label="Vazgeç")
    async def back(self, i, button):
        await self.home(i)


# Seçilen işin türüne ve kişinin yetkisine uyan düğmeleri taşır.
# Kullanan: Desk.pick.
# Temel sınıf: Screen.
class Item(Screen):
    # Yalnızca kişinin kullanabildiği düğmeleri ekler.
    # Kullandığı: services.staff_panel.rights, Item.report, Item.ticket, Item.case,
    # Item.application, Item.owner.
    def __init__(self, i, work, level):
        super().__init__()
        self.work, self.can = work, staff_panel.rights(i.client, i.guild, i.user.id, level)
        {
            "report": self.report,
            "ticket": self.ticket,
            "case": self.case,
            "application": self.application,
        }[work.kind](i)
        self.owner(i, level)
        if work.url:
            self.add_item(discord.ui.Button(label="Discord’da aç", url=work.url, row=2))
        self.button("Listeye dön", self.home, row=2)

    # Etiketi ve yapacağı işi alıp düğmeyi ekrana koyar.
    # Çağıran: Item.__init__, Item.report, Item.ticket, Item.case, Item.application, Item.owner.
    def button(self, label, run, *, style="secondary", row=0):
        item = discord.ui.Button(label=label, style=discord.ButtonStyle[style], row=row)

        # Düğmeye basılınca verilen işi başlatır.
        # Çağıran: düğmeye basılması.
        async def callback(i):
            await run(i)

        item.callback = callback
        self.add_item(item)

    # Panel isteğini tıklanınca çalışacak işe çevirir.
    # Çağıran: Item.ticket, Item.case, Item.application, Item.owner.
    # Kullandığı: Screen.apply.
    def send(self, action, **data):
        return lambda i: self.apply(i, action, data)

    # Panel isteğini önce onaya sunar.
    # Çağıran: Item.report, Item.ticket, Item.application.
    # Kullandığı: level_now, Screen.turn, Sure.
    def sure(self, title, text, label, action, **data):
        # Onay kartını açar.
        # Çağıran: düğmeye basılması.
        async def run(i):
            level_now(i)
            card = discord.Embed(title=title, description=text, color=ORANGE)
            await self.turn(i, card, Sure(action, data, label))

        return run

    # Panel isteğinden önce metin sorar.
    # Çağıran: Item.report, Item.ticket, Item.application.
    # Kullandığı: Screen.ask.
    def write(self, title, fields, make):
        return lambda i: self.ask(i, title, fields, make)

    # Bildirimde uyarma, susturma, silme ve kapatma düğmelerini ekler.
    # Çağıran: Item.__init__.
    def report(self, i):
        base = {"view": "reports", "id": self.work.number}
        reason = {"label": "Sebep", "style": discord.TextStyle.paragraph, "max_length": 180}
        length = {"label": "Süre · en fazla 1 gün", "default": "1 saat", "max_length": 40}
        can = self.can["reports"]
        if i.guild.get_member(self.work.user):
            if "warn" in can:
                run = self.write(
                    "Uyar", {"reason": reason}, lambda v: ("deskAct", {**base, "op": "warn", **v})
                )
                self.button("Uyar", run, style="primary")
            if "timeout" in can:
                run = self.write(
                    "Sustur",
                    {"minutes": length, "reason": reason},
                    lambda v: (
                        "deskAct",
                        {**base, "op": "timeout", **v, "minutes": minutes_of(v["minutes"])},
                    ),
                )
                self.button("Sustur", run, style="danger")
        if self.work.url:
            text = "Mesaj Discord’dan kalıcı olarak silinir. Bildirim açık kalır."
            run = self.sure(
                "Mesaj silinsin mi?", text, "Mesajı sil", "deskAct", **base, op="delete"
            )
            self.button("Mesajı sil", run)
        self.button("Bildirimi kapat", self.send("deskAct", **base, op="close"))

    # Talepte yanıt, öncelik ve kapatma düğmelerini ekler.
    # Çağıran: Item.__init__.
    def ticket(self, i):
        base = {"channel": str(self.work.ref)}
        if "reply" in self.can["tickets"]:
            body = {"label": "Yanıt", "style": discord.TextStyle.paragraph, "max_length": 1500}
            run = self.write("Yanıtla", {"body": body}, lambda v: ("ticketReply", {**base, **v}))
            self.button("Yanıtla", run, style="primary")
        if "priority" in self.can["tickets"]:
            label = "Önceliği kaldır" if self.work.priority else "Öncelik ver"
            self.button(label, self.send("deskAct", view="tickets", op="priority", **base))
        if "close" in self.can["tickets"]:
            text = "Özel kanal ve mesajları silinir."
            run = self.sure(
                "Talep kapatılsın mı?",
                text,
                "Talebi kapat",
                "deskAct",
                view="tickets",
                op="close",
                **base,
            )
            self.button("Kapat", run, style="danger")

    # İçerik kaydında geçerli kararları ekler.
    # Çağıran: Item.__init__.
    def case(self, i):
        status, appealed = i.client.store.db.execute(
            """SELECT c.status,r.appealed FROM cases c JOIN content_reviews r ON r.case_id=c.id
            WHERE c.guild=? AND c.id=?""",
            (i.guild_id, self.work.ref),
        ).fetchone()
        keep = "itirazı-reddet" if appealed == 1 and status == "completed" else "doğrula"
        for decision, style in ((keep, "primary"), ("iptal", "secondary")):
            data = {"member": str(self.work.user), "case": self.work.ref, "decision": decision}
            run = self.send("memberAct", op="review", **data)
            self.button(DECISIONS[decision], run, style=style)

    # Başvuruda onay ve ret düğmelerini ekler. Karar, ekranda görünen sürüme bağlanır.
    # Çağıran: Item.__init__.
    # Kullandığı: services.live_panel.revision.
    def application(self, i):
        from services.live_panel import revision

        row = i.client.get_cog("Registration").requests.get(i.guild_id, self.work.ref)
        base = {"view": "applications", "id": row.id, "rev": revision(row)}
        if "approve" in self.can["applications"]:
            run = self.sure(
                "Başvuru onaylansın mı?",
                f"<@{row.user}> üye rolünü alır ve bilgilendirilir.",
                "Onayla",
                "deskAct",
                **base,
                op="approve",
            )
            self.button("Onayla", run, style="success")
        if "reject" in self.can["applications"]:
            field = {
                "label": "Üyeye iletilecek açıklama",
                "style": discord.TextStyle.paragraph,
                "min_length": 3,
                "max_length": 240,
            }
            run = self.write(
                "Reddet", {"text": field}, lambda v: ("deskAct", {**base, "op": "reject", **v})
            )
            self.button("Reddet", run, style="danger")

    # Üstlenme, bırakma ve devretme düğmelerini ekler.
    # Çağıran: Item.__init__.
    # Kullandığı: Target.
    def owner(self, i, level):
        work, manage = self.work, level != "mod"
        mine, data = work.owner == i.user.id, {"kind": work.kind, "ref": str(work.ref)}
        if mine:
            self.button("Bırak", self.send("workAct", op="release", **data), row=1)
        elif not work.owner:
            self.button("Üstlen", self.send("workAct", op="claim", **data), style="primary", row=1)
        elif manage:
            self.button("Devral", self.send("workAct", op="claim", take=True, **data), row=1)
        if mine or manage:
            # Tek iş için ekip listesini açar.
            # Çağıran: düğmeye basılması.
            async def choose(i):
                level_now(i)
                card = discord.Embed(
                    title="İşi devret", description=clean(work.title), color=ACCENT
                )
                await self.turn(i, card, Target(i, "give", work=work))

            self.button("Devret", choose, row=1)


# Yetkililerin iş ekranını açan komutu barındırır.
# Kullanan: core.bot.Bot.load_modules.
# Temel sınıf: commands.Cog.
class Staff(commands.Cog):
    # Bekleyen işleri öncelik sırasıyla kişisel bir ekranda açar.
    # Çağıran: Discord'da /yetkili komutu.
    # Kullandığı: level_now, services.workload.rows, desk_card, Desk, core.screens.personal.
    @ac.command(
        name=COMMAND, description="Bekleyen işleri gösterir, üstlenmeni ve bitirmeni sağlar."
    )
    async def desk(self, i):
        """Bekleyen işleri gösterir, üstlenmeni ve bitirmeni sağlar."""
        level = level_now(i)
        rows = workload.rows(i.client, i.guild, i.user.id, level)
        card, view = desk_card(i, level, rows), Desk(i, rows)
        await personal(i, embed=card, view=view, command_name=COMMAND, seconds=MENU)
