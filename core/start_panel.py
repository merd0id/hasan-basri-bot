"""/yardım açılışı. Komut adı bilmeyen üyeyi yapmak istediği işe götürür."""

from dataclasses import dataclass

import discord

from core.errors import error
from core.help_panel import HelpView, SearchForm, visible_topics
from core.presentation import heading, progress, website_button
from core.screens import ERROR, MENU, personal, screen_modal
from core.theme import ACCENT
from database.store import Denied
from services import warnings

# Düğmeyle seçeneksiz çalışan komutlar.
BUTTONS = {
    "kayıt": ("Kayıt ekranını aç", "📝"),
    "odapaneli": ("Odamı yönet", "🎧"),
    "renk": ("İsim rengi", "🎨"),
    "profil": ("Profilimi aç", "🪪"),
    "envanter": ("Envanterim", "🎒"),
    "günlük": ("Günlük ödül", "🎁"),
    "çalış": ("Çalış", "💼"),
    "görev": ("Görevlerim", "🎯"),
    "seviye": ("Seviyem", "🏆"),
    "sıralama": ("Sıralama", "📊"),
    "uyarılarım": ("Uyarılarım", "📃"),
    "kayıtlar": ("Başvuruları aç", "📥"),
    "kayıtkur": ("Kayıt kurulumu", "📝"),
    "karşılama": ("Karşılama", "👋"),
    "ayarlar": ("Log ve ayarlar", "📜"),
    "panel": ("Yönetim merkezi", "⚙️"),
    "webpanel": ("Web paneli", "🌐"),
}
MODERATION = "Uyarı ve kısıtlama"


@dataclass(frozen=True)
class Goal:
    icon: str
    title: str
    short: str
    text: str
    commands: tuple = ()
    # party, support ve moderation özel düğme ekler. setup kurulum listesini gösterir.
    extra: str = ""


def goals(i):
    """Üyenin şu anda gerçekten yapabileceği işler."""
    store, gid, guild = i.client.store, i.guild_id, i.guild
    names = {name for entries in visible_topics(i).values() for name in entries}

    def active(module):
        return store.get(gid, "module:" + module, "1") == "1"

    def allowed(*commands):
        return tuple(name for name in commands if name in names)

    found = {}
    roles = store.roles(gid)
    member = bool(roles and i.user.get_role(roles[1]))
    if (
        not member
        and i.user.id != guild.owner_id
        and "kayıt" in names
        and active("registration")
        and store.get(gid, "registration")
    ):
        found["join"] = Goal(
            "📝",
            "Sunucuya kayıt ol",
            "Başvur veya başvurunun durumunu gör",
            "Kuralları oku, kısa formu doldur. Kayıt ekibi onaylayınca üye kanalları açılır.",
            ("kayıt",),
        )
    if "oyuncuara" in names:
        found["party"] = Goal(
            "🎮",
            "Oyun arkadaşı bul",
            "Bu kanalda ekip ilanı aç",
            "Oyunu ve kişi sayısını yaz. İlan **bu kanalda** 30 dakika açık kalır, isteyenler düğmeyle katılır.",
            extra="party",
        )
    lobby = store.get(gid, "lobby")
    lobby = guild.get_channel(int(lobby)) if lobby else None
    if active("room") and (lobby or "odapaneli" in names):
        start = (
            f"{lobby.mention} kanalına gir. Bot sana özel bir oda açar ve seni içine taşır.\n"
            if lobby
            else ""
        )
        found["room"] = Goal(
            "🎧",
            "Kendi ses odamı aç",
            "Özel oda oluştur ve yönet",
            start + "Odandayken adını, kişi sınırını ve davetlerini buradan yönetirsin.",
            allowed("odapaneli"),
        )
    if looks := allowed("renk", "profil", "envanter"):
        found["profile"] = Goal(
            "🎨",
            "Profilimi kişiselleştir",
            "İsim rengi, profil kartı ve unvan",
            "Aşağıdan başla. Kart teması ve çerçeve için **/kart**, açıklaman için **/profil** kullan.",
            looks,
        )
    if active("games") and (coins := allowed("günlük", "çalış", "görev")):
        found["coins"] = Goal(
            "🪙",
            "Basri Coin kazan",
            "Günlük ödül, çalışma ve görevler",
            "Her gün ödülünü al, saatte bir çalış ve günün üç görevini bitir.\nKazandıklarını **/market** ile harcarsın.",
            coins,
        )
    if active("rank") and (ranks := allowed("seviye", "sıralama")):
        found["rank"] = Goal(
            "🏆",
            "Seviyemi ve sıramı gör",
            "XP ilerlemen ve haftanın liderleri",
            "Mesaj yazdıkça ve seste kaldıkça XP kazanırsın. Kurallar için **/puanbilgi** kullan.",
            ranks,
        )
    if active("ticket") and "destek" in names and store.get(gid, "support_panel"):
        found["support"] = Goal(
            "🎫",
            "Yetkililerden destek al",
            "Özel bir talep kanalı aç",
            "Konuyu seç ve sorununu yaz. Talebini yalnızca sen ve ilgili yetkililer görür.",
            extra="support",
        )
    if "uyarılarım" in names and warnings.count(store, gid, i.user.id):
        found["warnings"] = Goal(
            "📃",
            "Uyarılarımı gör",
            "Sebepleri oku veya itiraz et",
            "Geçerli uyarılarını ve sebeplerini gör. Haksız bulduğun uyarı için itiraz talebi açabilirsin.",
            ("uyarılarım",),
        )
    if active("registration") and store.get(gid, "registration") and "kayıtlar" in names:
        found["queue"] = Goal(
            "📥",
            "Başvuruları incele",
            "Bekleyen üyelik başvuruları",
            "En eski başvuru üsttedir. Birini seçip formu incele, ardından karar ver.",
            ("kayıtlar",),
        )
    if "uyar" in names:
        found["moderation"] = Goal(
            "🛡️",
            "Bir üyeye işlem yap",
            "Uyarı, susturma ve sicil",
            "**/sicil** üyenin geçmişini açar, altındaki düğmelerle uyarır veya susturursun.\nÜyeye sağ tıklayıp **Uygulamalar** menüsünü de kullanabilirsin.",
            extra="moderation",
        )
    if i.user.id == guild.owner_id:
        found["setup"] = Goal(
            "⚙️",
            "Sunucuyu kur ve yönet",
            "Kurulum listesi ve ayarlar",
            "",
            allowed("kayıtkur", "karşılama", "ayarlar", "panel", "webpanel"),
            "setup",
        )
    return found


def setup_text(i):
    """Kurucuya kalan adımları komutlarıyla göster."""
    from services.setup_guide import percent, steps

    items = steps(i.client, i.guild)
    lines = [f"`{progress(sum(s.done for s in items), len(items))}`  **%{percent(items)} tamam**"]
    for step in items:
        lines.append(
            f"✅ {step.title}"
            if step.done
            else f"{step.icon} **{step.title}** · `/{step.command}`\n{step.hint}"
        )
    return "\n\n".join(lines)


def ensure(i, name):
    """Rol veya kanal sınırı ekran açıldıktan sonra değişmiş olabilir."""
    if not any(name in entries for entries in visible_topics(i).values()):
        raise Denied("Bu komut mevcut rolünle veya bu kanalda kullanılamıyor.")


class Screen(discord.ui.View):
    """Başlangıç ekranlarının ortak düğmeleri."""

    def __init__(self, i):
        super().__init__(timeout=MENU)
        self.actor = i.user.id

    async def interaction_check(self, i):
        if i.user.id != self.actor or i.guild_id not in i.client.allowed:
            await personal(i, "Kendi panelini /yardım ile aç.", seconds=ERROR)
            return False
        return True

    async def on_error(self, i, exc, item):
        """Etkileşim hatasını kullanıcıya bildir."""
        await error(i, exc)


class StartView(Screen):
    def __init__(self, i):
        super().__init__(i)
        self.goals = goals(i)
        if self.goals:
            self.pick.options = [
                discord.SelectOption(
                    label=goal.title, value=key, emoji=goal.icon, description=goal.short
                )
                for key, goal in self.goals.items()
            ]
        else:
            self.remove_item(self.pick)
        self.add_item(website_button())

    def card(self):
        lines = [f"{goal.icon}  **{goal.title}**\n{goal.short}" for goal in self.goals.values()]
        return (
            discord.Embed(
                title="👋  Ne yapmak istiyorsun?",
                description="\n\n".join(["Menüden seç, gerisini bot göstersin.", *lines]),
                color=ACCENT,
            )
            .set_author(name=heading("Yardım", "Başlangıç"))
            .set_footer(text="5 dakika işlem yapmazsan bu mesaj silinir.")
        )

    @discord.ui.select(placeholder="Yapmak istediğini seç", row=0)
    async def pick(self, i, select):
        await open_goal(i, select.values[0])

    @discord.ui.button(label="Tüm komutlar", emoji="📖", row=1)
    async def everything(self, i, button):
        view = HelpView(i)
        await personal(i, embed=view.card(i), view=view, mode="edit", seconds=MENU)

    @discord.ui.button(label="Ara", emoji="🔎", style=discord.ButtonStyle.primary, row=1)
    async def find(self, i, button):
        await i.response.send_modal(screen_modal(self, SearchForm(self)))

    async def show(self, i, topic, *, query):
        """Arama formunun sonucu komut rehberinde açılır."""
        view = HelpView(i)
        selected = view.filter(i, query)
        await personal(i, embed=view.card(i, selected), view=view, mode="edit", seconds=MENU)


async def open_start(i):
    view = StartView(i)
    await personal(i, embed=view.card(), view=view, mode="edit", seconds=MENU)


async def open_goal(i, key):
    goal = goals(i).get(key)
    if not goal:
        raise Denied("Bu işlem artık kullanılamıyor. /yardım ile yenile.")
    view = GoalView(i, goal)
    await personal(i, embed=view.card(i), view=view, mode="edit", seconds=MENU)


class GoalView(Screen):
    def __init__(self, i, goal):
        super().__init__(i)
        self.goal = goal
        self.remove_item(self.back)
        if goal.extra == "party":
            self.button("İlan aç", "🎮", self.party, primary=True)
        elif goal.extra == "support":
            self.button("Talep aç", "🎫", self.support, primary=True)
        elif goal.extra == "moderation":
            self.button("Komutları gör", "🛡️", self.moderation, primary=True)
        for name in goal.commands:
            self.button(*BUTTONS[name], self.runner(name), primary=len(goal.commands) == 1)
        self.add_item(self.back)

    def button(self, label, emoji, callback, primary=False):
        style = discord.ButtonStyle.primary if primary else discord.ButtonStyle.secondary
        item = discord.ui.Button(label=label, emoji=emoji, style=style)
        item.callback = callback
        self.add_item(item)

    def card(self, i):
        text = setup_text(i) if self.goal.extra == "setup" else self.goal.text
        return discord.Embed(
            title=f"{self.goal.icon}  {self.goal.title}", description=text, color=ACCENT
        ).set_author(name=heading("Yardım", self.goal.title))

    def runner(self, name):
        async def run(i):
            ensure(i, name)
            command = i.client.tree.get_command(name)
            i.extras["shortcut"] = name
            await command.callback(command.binding, i)

        return run

    async def party(self, i):
        from cogs.registration import PartyForm

        await i.response.send_modal(screen_modal(self, PartyForm()))

    async def support(self, i):
        ensure(i, "destek")
        view = TopicPicker(i)
        await personal(i, "🎫 Talebinin konusunu seç.", view=view, seconds=MENU)

    async def moderation(self, i):
        view = HelpView(i)
        if MODERATION in view.topics:
            view.topic = MODERATION
        await personal(i, embed=view.card(i), view=view, mode="edit", seconds=MENU)

    @discord.ui.button(label="Geri", emoji="↩️")
    async def back(self, i, button):
        await open_start(i)


class TopicPicker(Screen):
    def __init__(self, i):
        from cogs.ticket_views import TOPICS, topics

        super().__init__(i)
        names = topics(i.client.store.get(i.guild_id, "topics", ",".join(TOPICS)))
        self.choose.options = [discord.SelectOption(label=name) for name in names]

    @discord.ui.select(placeholder="Destek konusu seç")
    async def choose(self, i, select):
        ensure(i, "destek")
        command = i.client.tree.get_command("destek")
        await command.callback(command.binding, i, konu=select.values[0])
