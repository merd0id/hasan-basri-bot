"""/yardım açılışı. Komut adı bilmeyen üyeyi yapmak istediği işe götürür."""

from dataclasses import dataclass

import discord

from core.errors import error
from core.help_panel import HelpView, SearchForm, visible_topics
from core.presentation import ICONS, heading, progress, website_button
from core.screens import ERROR, MENU, personal, screen_modal
from core.shortcuts import PUBLIC, available, keys, room_line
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
    "vakit": ("Vaktim", "🕰️"),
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


# Başlangıç ekranındaki tek bir işin simgesini, metinlerini ve açacağı komutları tutar. frozen
# olduğu için oluşturulduktan sonra değişmez.
# Kullanan: goals.
@dataclass(frozen=True)
class Goal:
    icon: str
    title: str
    short: str
    text: str
    commands: tuple = ()
    # party, support ve moderation özel düğme ekler. setup kurulum listesini gösterir.
    extra: str = ""


# Üyenin görebildiği komutlara, açık modüllere ve kendi durumuna bakarak yapabileceği işleri
# sıralar. Kapalı bir özelliği önermemek için her açılışta yeniden hesaplanır.
# Çağıran: StartView, open_goal.
# Kullandığı: core.help_panel.visible_topics, Goal, services.warnings.count.
def goals(i):
    """Üyenin şu anda gerçekten yapabileceği işler."""
    store, gid, guild = i.client.store, i.guild_id, i.guild
    names = {name for entries in visible_topics(i).values() for name in entries}

    # Modülün panelden kapatılıp kapatılmadığına bakar. Ayar yoksa modül açık sayılır.
    # Çağıran: goals.
    def active(module):
        return store.get(gid, "module:" + module, "1") == "1"

    # Verilen komutlardan yalnızca üyenin görebildiklerini bırakır, sırayı korur.
    # Çağıran: goals.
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
    if active("rank") and (ranks := allowed("seviye", "vakit", "sıralama")):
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


# setup_guide.steps sonucunu ilerleme çubuğu ve kalan komutlarla yazar. Kurucu sıradaki adımı
# buradan görür.
# Çağıran: GoalView.card.
# Kullandığı: services.setup_guide.steps, core.presentation.progress, services.setup_guide.percent.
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


# Komutun hâlâ görünür olduğunu doğrular, değilse Denied yükseltir. Düğmeler slash komutu
# denetiminden geçmediği için çalıştırmadan önce çağrılır.
# Çağıran: GoalView.runner.run, GoalView.support, TopicPicker.choose.
# Kullandığı: core.help_panel.visible_topics, database.store.Denied.
def ensure(i, name):
    """Rol veya kanal sınırı ekran açıldıktan sonra değişmiş olabilir."""
    if not any(name in entries for entries in visible_topics(i).values()):
        raise Denied("Bu komut mevcut rolünle veya bu kanalda kullanılamıyor.")


# StartView, GoalView ve TopicPicker için sahip denetimini ve hata yanıtını sağlar.
# core.screens.Screen ile karıştırma, bu bir Discord görünümüdür.
# Kullanan: modül düzeyi.
# Temel sınıf: discord.ui.View.
class Screen(discord.ui.View):
    """Başlangıç ekranlarının ortak düğmeleri."""

    # Ekranı açan üyeyi saklar.
    def __init__(self, i):
        super().__init__(timeout=MENU)
        self.actor = i.user.id

    # Başkasının tıklamasını kişisel bir uyarıyla geri çevirir.
    # Çağıran: her tıklamadan önce discord.py.
    # Kullandığı: core.screens.personal.
    async def interaction_check(self, i):
        if i.user.id != self.actor or i.guild_id not in i.client.allowed:
            await personal(i, "Kendi panelini /yardım ile aç.", seconds=ERROR)
            return False
        return True

    # Hatayı ortak error işlevine bırakır.
    # Çağıran: hata oluşunca discord.py.
    # Kullandığı: core.errors.error.
    async def on_error(self, i, exc, item):
        """Etkileşim hatasını kullanıcıya bildir."""
        await error(i, exc)


# /yardım yazıldığında açılan ilk ekran. Komut listesi yerine "Ne yapmak istiyorsun?" diye sorar.
# Kullanan: cogs.community.Community.help_menu, open_start.
# Temel sınıf: Screen.
class StartView(Screen):
    # goals sonucundan menüyü doldurur. Hiç iş yoksa menüyü çıkarır, çünkü Discord seçeneksiz
    # menüyü kabul etmez.
    # Kullandığı: goals, StartView.pick, core.presentation.website_button.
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
        self.room = room_line(i)
        if not available(i)[2]:
            self.remove_item(self.shortcuts)
        self.add_item(website_button())

    # Menüdeki işleri kısa açıklamalarıyla listeler.
    # Kullandığı: core.presentation.heading.
    def card(self):
        lines = [f"{goal.icon}  **{goal.title}**\n{goal.short}" for goal in self.goals.values()]
        return (
            discord.Embed(
                title="👋  Ne yapmak istiyorsun?",
                description="\n\n".join(
                    filter(None, ["Menüden seç, gerisini bot göstersin.", self.room, *lines])
                ),
                color=ACCENT,
            )
            .set_author(name=heading("Yardım", "Başlangıç"))
            .set_footer(text="5 dakika işlem yapmazsan bu mesaj silinir.")
        )

    # Seçilen işin anahtarını open_goal işlevine verir.
    # Çağıran: menüden seçim, StartView.
    # Kullandığı: open_goal.
    @discord.ui.select(placeholder="Yapmak istediğini seç", row=0)
    async def pick(self, i, select):
        await open_goal(i, select.values[0])

    # Aynı mesajı bütün komutların bulunduğu HelpView ekranına çevirir.
    # Çağıran: düğmeye basılması.
    # Kullandığı: core.help_panel.HelpView, core.screens.personal.
    @discord.ui.button(label="Tüm komutlar", emoji="📖", row=1)
    async def everything(self, i, button):
        view = HelpView(i)
        await personal(i, embed=view.card(i), view=view, mode="edit", seconds=MENU)

    # Metin kısayollarının listesini açar. Üyenin kullanabileceği kısayol yoksa düğme görünmez.
    # Çağıran: düğmeye basılması, StartView.
    # Kullandığı: open_shortcuts.
    @discord.ui.button(label="Kısayollar", emoji="⌨️", row=1)
    async def shortcuts(self, i, button):
        await open_shortcuts(i)

    # Arama formunu açar. Sonuç bu sınıfın show işlevine döner.
    # Çağıran: düğmeye basılması.
    # Kullandığı: core.screens.screen_modal, core.help_panel.SearchForm.
    @discord.ui.button(label="Ara", emoji="🔎", style=discord.ButtonStyle.primary, row=1)
    async def find(self, i, button):
        await i.response.send_modal(screen_modal(self, SearchForm(self)))

    # SearchForm hem HelpView hem bu ekranla çalıştığı için aynı adla bulunur. Sonucu HelpView
    # içinde gösterir.
    # Kullandığı: core.help_panel.HelpView, core.screens.personal.
    async def show(self, i, topic, *, query):
        """Arama formunun sonucu komut rehberinde açılır."""
        view = HelpView(i)
        selected = view.filter(i, query)
        await personal(i, embed=view.card(i, selected), view=view, mode="edit", seconds=MENU)


# Üyenin yazabileceği metin komutlarını, çalıştıkları kanalları ve sonucu kimin gördüğünü tek
# kartta toplar.
# Kullanan: open_shortcuts.
# Temel sınıf: Screen.
class ShortcutsView(Screen):
    # Kısayolları üyenin yetkisine göre hesaplar. Ekran açıkken kapatıldılarsa Denied yükseltir.
    # Kullandığı: core.shortcuts.available, database.store.Denied.
    def __init__(self, i):
        super().__init__(i)
        self.config, self.channels, self.names = available(i)
        if not self.names:
            raise Denied("Kullanabileceğin bir metin kısayolu yok.")

    # Komutları sonucu herkese görünenler ve kişisel olanlar diye ikiye ayırır.
    # Çağıran: open_shortcuts.
    # Kullandığı: core.shortcuts.keys, core.presentation.heading.
    def card(self):
        cfg = self.config
        where = " ".join(c.mention for c in self.channels[:10])
        if len(self.channels) > 10:
            where += f" ve {len(self.channels) - 10} kanal"
        parts = [f"Şu kanallarda yazabilirsin: {where}"]
        if cfg["alt"]:
            parts[0] += f"\nİstersen `{cfg['prefix']}` yerine `{cfg['alt']}` kullan."
        # !ping kart açmaz, gecikmeyi doğrudan kanala yazar.
        shown = [n for n in self.names if n in (*PUBLIC, "ping")]
        private = [n for n in self.names if n not in shown]
        for title, names in (
            ("📣 Sonucu herkes görür", shown),
            ("🔒 Sonucu yalnızca sen görürsün", private),
        ):
            if names:
                lines = [
                    f"{ICONS[n]} " + " · ".join(f"`{word}`" for word in keys(cfg, n)) for n in names
                ]
                parts.append(f"**{title}**\n" + "\n".join(lines))
        tagged = [
            f"`{cfg['prefix']}{n} @üye`" for n in ("seviye", "kullanıcıbilgi") if n in self.names
        ]
        typed = [
            f"`{cfg['prefix']}{line}`"
            for line in ("sıralama ses ay", "zenginler hafta", "grafik 30 ses", "afk yemekteyim")
            if line.split()[0] in self.names
        ]
        if typed:
            parts.append("Seçenekleri de yazabilirsin: " + " · ".join(typed))
        if tagged:
            parts.append("Başka bir üyeye bakmak için: " + " · ".join(tagged))
        return (
            discord.Embed(title="⌨️  Kısayollar", description="\n\n".join(parts), color=ACCENT)
            .set_author(name=heading("Yardım", "Kısayollar"))
            .set_footer(text="5 dakika işlem yapmazsan bu mesaj silinir.")
        )

    # Başlangıç ekranına döner.
    # Çağıran: düğmeye basılması.
    # Kullandığı: open_start.
    @discord.ui.button(label="Başlangıç", emoji="🏠")
    async def back(self, i, button):
        await open_start(i)


# Kısayol listesini var olan yardım mesajının yerine çizer.
# Çağıran: StartView.shortcuts, core.help_panel.HelpView.shortcuts.
# Kullandığı: ShortcutsView, core.screens.personal.
async def open_shortcuts(i):
    view = ShortcutsView(i)
    await personal(i, embed=view.card(), view=view, mode="edit", seconds=MENU)


# Başlangıç ekranını var olan mesajın yerine çizer. "Geri" ve "Başlangıç" düğmeleri kullanır.
# Çağıran: core.help_panel.HelpView.home, GoalView.back.
# Kullandığı: StartView, core.screens.personal.
async def open_start(i):
    view = StartView(i)
    await personal(i, embed=view.card(), view=view, mode="edit", seconds=MENU)


# İşleri yeniden hesaplar ve seçileni açar. Menü açıkken yetki veya modül değiştiyse kullanıcıyı
# uyarır.
# Çağıran: StartView.pick.
# Kullandığı: goals, database.store.Denied, GoalView, core.screens.personal.
async def open_goal(i, key):
    goal = goals(i).get(key)
    if not goal:
        raise Denied("Bu işlem artık kullanılamıyor. /yardım ile yenile.")
    view = GoalView(i, goal)
    await personal(i, embed=view.card(i), view=view, mode="edit", seconds=MENU)


# Seçilen işi anlatan ve ilgili komutları düğme olarak sunan ekran.
# Kullanan: open_goal.
# Temel sınıf: Screen.
class GoalView(Screen):
    # goal.extra değerine göre özel düğmeyi, sonra komut düğmelerini ekler. Geri düğmesi en sonda
    # dursun diye çıkarılıp yeniden eklenir.
    # Kullandığı: GoalView.back, GoalView.button, GoalView.party, GoalView.support,
    # GoalView.moderation ve 1 yer daha.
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

    # Düğmeyi kurup işlevini bağlar. Aynı üç satır her düğme için yinelenmesin diye ayrıdır.
    # Çağıran: GoalView.
    def button(self, label, emoji, callback, primary=False):
        style = discord.ButtonStyle.primary if primary else discord.ButtonStyle.secondary
        item = discord.ui.Button(label=label, emoji=emoji, style=style)
        item.callback = callback
        self.add_item(item)

    # Kurulum işinde kalan adımları, diğerlerinde işin kendi metnini gösterir.
    # Kullandığı: setup_text, core.presentation.heading.
    def card(self, i):
        text = setup_text(i) if self.goal.extra == "setup" else self.goal.text
        return discord.Embed(
            title=f"{self.goal.icon}  {self.goal.title}", description=text, color=ACCENT
        ).set_author(name=heading("Yardım", self.goal.title))

    # Komut adına bağlı bir düğme işlevi üretir. Ad parametreyle alındığı için döngüdeki her düğme
    # kendi komutunu çalıştırır.
    # Çağıran: cogs.dashboard.Dashboard.start, cogs.dashboard.Dashboard.cog_unload, GoalView.
    def runner(self, name):
        # Yetkiyi ensure ile yeniler ve slash komutunun işlevini doğrudan çağırır. shortcut
        # bilgisi, kart renginin ve ekran süresinin doğru komuta göre seçilmesini sağlar.
        # Çağıran: GoalView.runner.
        # Kullandığı: ensure.
        async def run(i):
            ensure(i, name)
            command = i.client.tree.get_command(name)
            i.extras["shortcut"] = name
            await command.callback(command.binding, i)

        return run

    # Oyuncu arama formunu açar. Oyun ve kişi sayısı gerektiği için komut doğrudan çalıştırılamaz.
    # Çağıran: GoalView.
    # Kullandığı: core.screens.screen_modal, cogs.registration.PartyForm.
    async def party(self, i):
        from cogs.registration import PartyForm

        await i.response.send_modal(screen_modal(self, PartyForm()))

    # Önce konu seçimini gösterir, çünkü /destek komutu konu ister.
    # Çağıran: GoalView.
    # Kullandığı: ensure, TopicPicker, core.screens.personal.
    async def support(self, i):
        ensure(i, "destek")
        view = TopicPicker(i)
        await personal(i, "🎫 Talebinin konusunu seç.", view=view, seconds=MENU)

    # Komut rehberini moderasyon konusunda açar.
    # Çağıran: GoalView.
    # Kullandığı: core.help_panel.HelpView, core.screens.personal.
    async def moderation(self, i):
        view = HelpView(i)
        if MODERATION in view.topics:
            view.topic = MODERATION
        await personal(i, embed=view.card(i), view=view, mode="edit", seconds=MENU)

    # Başlangıç ekranına döner.
    # Çağıran: düğmeye basılması, GoalView.
    # Kullandığı: open_start.
    @discord.ui.button(label="Geri", emoji="↩️")
    async def back(self, i, button):
        await open_start(i)


# Destek talebinin konusunu seçtiren menü.
# Kullanan: GoalView.support.
# Temel sınıf: Screen.
class TopicPicker(Screen):
    # Kurucunun belirlediği konuları okur, ayar yoksa varsayılan konuları kullanır.
    # Kullandığı: cogs.ticket_views.topics, TopicPicker.choose.
    def __init__(self, i):
        from cogs.ticket_views import TOPICS, topics

        super().__init__(i)
        names = topics(i.client.store.get(i.guild_id, "topics", ",".join(TOPICS)))
        self.choose.options = [discord.SelectOption(label=name) for name in names]

    # Yetkiyi yeniler ve /destek komutunu seçilen konuyla çalıştırır.
    # Çağıran: menüden seçim, TopicPicker.
    # Kullandığı: ensure.
    @discord.ui.select(placeholder="Destek konusu seç")
    async def choose(self, i, select):
        ensure(i, "destek")
        command = i.client.tree.get_command("destek")
        await command.callback(command.binding, i, konu=select.values[0])
