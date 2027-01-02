"""Yetkiye göre filtrelenen yardım ekranı."""

import unicodedata

import discord

from core.errors import error
from core.help_content import GUIDE, TOPICS
from core.permissions import access, policy_allows
from core.presentation import CATEGORY, GROUPS, ICONS, TOPIC_ICONS, heading, website_button
from core.screens import ERROR, personal, screen_modal
from database.store import Denied
from services.registration import staff_access


# Üyenin yetkisini, kayıt ekibi üyeliğini, rolünü, ses odasını ve destek kanalını sırayla dener.
# Denied yükselirse o grubu eklemez. Kullanılamayacak komutu göstermemek için vardır, asıl yetki
# denetimi yine komutun içindedir.
# Çağıran: HelpView, HelpView.show, core.start_panel.goals, core.start_panel.ensure.
# Kullandığı: core.permissions.access, database.store.Denied, services.registration.staff_access,
# cogs.dashboard.Dashboard.reader, cogs.ticket_views.ticket_access ve 1 yer daha.
def visible_topics(i):
    """Kullanıcının görebileceği konuları seç."""
    store, gid, user = i.client.store, i.guild_id, i.user
    groups = {"community", "rank", "info"}
    if user.id == i.guild.owner_id:
        groups.add("owner")
    try:
        access(i)
        groups.add("mod")
    except Denied:
        pass
    try:
        staff_access(i.client, i.guild, user)
        groups.add("registration")
    except Denied:
        pass
    names = {name for name, group in CATEGORY.items() if group in groups}
    if "registration" in groups:
        names.add("onayla")
    if "mod" in groups and "owner" not in groups and store.get(gid, "reader") == "1":
        panel = i.client.get_cog("Dashboard")
        if panel and panel.reader(i.guild, user.id):
            names.add("webpanel")
    roles = store.roles(gid)
    if not roles or not user.get_role(roles[1]):
        names.difference_update({"rol", "renk"})
    room = getattr(getattr(user, "voice", None), "channel", None)
    if not room or store.get(gid, f"room:{room.id}") != str(user.id):
        names.difference_update({"odapaneli"})
    if "mod" not in groups:
        ticket = store.db.execute(
            "SELECT user FROM tickets WHERE guild=? AND channel=?", (gid, i.channel_id)
        ).fetchone()
        if ticket:
            if ticket[0] == user.id:
                names.add("talep")
            else:
                from cogs.ticket_views import ticket_access

                try:
                    ticket_access(i)
                    names.add("talep")
                except Denied:
                    pass
    names = {n for n in names if policy_allows(i, n)}
    return {
        topic: [n for n in entries if n in names]
        for topic, entries in TOPICS.items()
        if names.intersection(entries)
    }


# decorate işlevinin açıklama başına eklediği simgeyi atar. Yardım ekranı simgeyi ayrıca gösterdiği
# için iki kez görünmesin.
# Çağıran: cogs.dashboard.Dashboard.commands_of, cogs.hub.Panel.card, search, HelpView.card ve 1
# yer daha.
def summary(command):
    """Komut açıklamasından menü simgesini çıkar."""
    return command.description.removeprefix(ICONS[command.name]).strip()


# Discord'un sayısal seçenek türünü Türkçe ada çevirir, varsa alt ve üst sınırı ekler. Hazır
# seçenekler varsa yalnızca onları listeler.
# Çağıran: option_lines.
def parameter_text(option):
    """Komut seçeneklerini okunabilir metne çevir."""
    choices = option.get("choices")
    if choices:
        return ", ".join(str(c["name"]) for c in choices)
    label = {
        3: "Metin",
        4: "Tam sayı",
        5: "Evet (True) veya hayır (False)",
        10: "Sayı",
        11: "Dosya",
        6: "Üye",
        7: "Kanal",
        8: "Rol",
    }.get(option["type"], "Değer")
    for unit in ("value", "length"):
        if "min_" + unit in option:
            lo = option["min_" + unit]
            hi = option.get("max_" + unit)
            label += f" • {lo}–{hi}" if hi is not None else f" • en az {lo}"
            if unit == "length":
                label += " karakter"
    return label


# Seçeneğin simgesini, zorunluluğunu, açıklamasını ve türünü üç satır olarak döndürür. Arama da
# aynı satırları taradığı için üye gördüğü sözcükle arayabilir.
# Çağıran: search, HelpView.card, tools.render_guide.main.
# Kullandığı: parameter_text.
def option_lines(option):
    """Discord ve web rehberinde aynı seçenek bilgisini kullan."""
    icon = {3: "✏️", 4: "🔢", 5: "🔘", 6: "👤", 7: "#️⃣", 8: "🏷️", 10: "🔢", 11: "📎"}.get(
        option["type"], "🔹"
    )
    if option.get("choices"):
        icon = "📋"
    kind = "Zorunlu" if option.get("required") else "İsteğe bağlı"
    return [f"{icon} {option['name']} • {kind}", option["description"], parameter_text(option)]


# Büyük harfi, Türkçe işaretleri, boşluğu ve noktalamayı atar. "Oyuncu Ara" ile "oyuncuara" böylece
# eşleşir.
# Çağıran: search.
def normalize(text):
    """Aramada karşılaştırılacak yazımı sadeleştir."""
    text = unicodedata.normalize("NFKD", text.casefold().replace("ı", "i"))
    return "".join(c for c in text if c.isalnum())


# Ad tam eşleşirse yalnızca o komutu döndürür, eşleşmezse açıklama, örnek ve seçeneklerde arar.
# Yetkisi olmayan bir komutu tam adıyla arayana boş sonuç verir.
# Çağıran: HelpView.filter, HelpView.show.
# Kullandığı: normalize, summary, option_lines.
def search(topics, tree, query):
    """Arama ifadesine uyan komutları bul."""
    term = normalize(query)
    if not term:
        return {}
    matches = {}
    for topic, entries in topics.items():
        found = []
        for name in entries:
            if term == normalize(name) or (
                name == "renk" and term in {"renk", "renkal", "isimrengi", "renkdegistir"}
            ):
                return {topic: [name]}
            command = tree.get_command(name)
            texts = [name, topic, summary(command), *GUIDE[name]]
            for option in command.to_dict(tree)["options"]:
                texts.extend(option_lines(option))
            if any(term in normalize(t) for t in texts):
                found.append(name)
        if found:
            matches[topic] = found
    # Tam komut adı gizliyse benzer parametrelerle ilgisiz sonuç açma.
    if any(term == normalize(name) for name in GUIDE):
        return {}
    return matches


# Yardım ekranındaki "Ara" düğmesinin açtığı form. Hem HelpView hem StartView ile çalışır, ikisi de
# show(..., query=) işlevini sağlar.
# Kullanan: HelpView.find, core.start_panel.StartView.find.
# Temel sınıf: discord.ui.Modal.
class SearchForm(discord.ui.Modal, title="Komut ara"):
    query = discord.ui.Label(
        text="Komut, konu veya açıklama",
        component=discord.ui.TextInput(
            placeholder="Örneğin sayaç, ses veya çekiliş", max_length=50
        ),
    )

    # Sonucun gösterileceği paneli saklar. Form ayrı bir pencere olduğu için panele başka yoldan
    # ulaşamaz.
    def __init__(self, panel):
        """Arama sonucunun döneceği yardım panelini sakla."""
        super().__init__(timeout=180)
        self.panel = panel

    # Panelin süresi dolmuşsa uyarır, dolmamışsa aramayı panelin show işlevine bırakır.
    # Çağıran: form gönderilince discord.py.
    # Kullandığı: core.screens.personal.
    async def on_submit(self, i):
        """Formdaki sorguyla yardım ekranını aç."""
        if self.panel.is_finished():
            return await personal(i, "Panelin süresi doldu. /yardım ile yeniden aç.", seconds=ERROR)
        await self.panel.show(i, None, query=self.query.component.value)

    # Hatayı ortak error işlevine iletir ki form sessizce kapanmasın.
    # Çağıran: hata oluşunca discord.py.
    # Kullandığı: core.errors.error.
    async def on_error(self, i, exc):
        """Etkileşim hatasını kullanıcıya bildir."""
        await error(i, exc)


# /yardım komut rehberinin menüleri ve düğmeleri. Konu, seçili komut ve arama ifadesi bu nesnede
# tutulur, bu yüzden her üyenin ekranı ayrıdır.
# Kullanan: core.shortcuts.Launch.open, core.start_panel.StartView.everything,
# core.start_panel.StartView.show, core.start_panel.GoalView.moderation.
# Temel sınıf: discord.ui.View.
class HelpView(discord.ui.View):
    # Görülebilir konuları hesaplar ve iki seçim menüsünü ekler. Üye renk seçemiyorsa renk
    # düğmesini çıkarır.
    # Kullandığı: visible_topics, HelpView.palette, HelpView.select_group, HelpView.select_command,
    # core.presentation.website_button.
    def __init__(self, i):
        """Yardım menüsünü komutu açan kullanıcının erişimine göre kur."""
        super().__init__(timeout=300)
        self.actor = i.user.id
        self.query = ""
        self.topics = visible_topics(i)
        if not any("renk" in entries for entries in self.topics.values()):
            self.remove_item(self.palette)
        from core.shortcuts import available, room_line

        self.room = room_line(i)

        if not available(i)[2]:
            self.remove_item(self.shortcuts)
        self.topic = next(iter(self.topics))
        self.menu = discord.ui.Select(placeholder="Konu seç", row=0)
        self.commands = discord.ui.Select(placeholder="Kullanım örneği için komut seç", row=1)
        self.menu.callback = self.select_group
        self.commands.callback = self.select_command
        self.add_item(self.menu)
        self.add_item(self.commands)
        self.add_item(website_button())

    # Menü seçeneklerini ve ileri-geri düğmelerini güncelleyip kartı kurar. name verilmezse konu
    # listesi, verilirse komutun örneği, seçenekleri ve kanaldaki kısayolları gösterilir.
    # Çağıran: HelpView.show.
    # Kullandığı: summary, option_lines, core.shortcuts.settings, core.shortcuts.allowed,
    # HelpView.previous ve 3 yer daha.
    def card(self, i, name=None):
        """Geçerli yardım görünümünün kartını oluştur."""
        entries = self.topics[self.topic]
        tree = i.client.tree
        self.menu.options = [
            discord.SelectOption(
                label=t,
                description=" · ".join("/" + n for n in ns)[:100],
                emoji=TOPIC_ICONS.get(t, ICONS[ns[0]]),
                default=t == self.topic,
            )
            for t, ns in self.topics.items()
        ]
        self.commands.options = [
            discord.SelectOption(
                label="/" + n,
                value=n,
                emoji=ICONS[n],
                description=summary(tree.get_command(n))[:100],
                default=n == name,
            )
            for n in entries
        ]
        color = GROUPS[CATEGORY[name or entries[0]]][2]
        if not name:
            lines = [f"{ICONS[n]}  **`/{n}`**\n{summary(tree.get_command(n))}" for n in entries]
            embed = discord.Embed(
                title=f"{TOPIC_ICONS.get(self.topic, ICONS[entries[0]])}  {self.topic}",
                description="Örnekler için bir komut seç veya **Ara** ile bul.\n\n"
                + "\n\n".join(filter(None, [self.room, *lines])),
                color=color,
            )
        else:
            cmd = tree.get_command(name)
            embed = discord.Embed(
                title=f"{ICONS[name]}  /{name}", description=summary(cmd), color=color
            )
            args, tip = GUIDE[name]
            embed.add_field(
                name="⚡ Örnek kullanım",
                value=f"```\n/{name} {args}".rstrip() + "\n```",
                inline=False,
            )
            options = cmd.to_dict(tree).get("options", [])
            for opt in options:
                label, hint, detail = option_lines(opt)
                label = label.replace(" • ", "  ·  ")
                embed.add_field(name=label, value=f"{hint}\n› {detail}", inline=False)
            if not options:
                embed.add_field(
                    name="⚡ Hızlı kullanım", value="Ek bilgi girmeden çalıştır.", inline=False
                )
            embed.add_field(name="💡 İpucu", value=tip, inline=False)
            from core.shortcuts import allowed, keys, settings

            cfg = settings(i.client.store, i.guild_id)
            if allowed(i, cfg, name):
                words = keys(cfg, name)
                if cfg["alt"]:
                    words.insert(1, cfg["alt"] + name)
                embed.add_field(
                    name="⌨️ Bu kanaldaki kısayollar",
                    value="  ·  ".join(f"`{k}`" for k in words),
                    inline=False,
                )
        self.current = name
        pages = entries if name else list(self.topics)
        index = pages.index(name or self.topic)
        self.previous.disabled = index == 0
        self.forward.disabled = index == len(pages) - 1
        self.back.disabled = not name
        count = sum(map(len, self.topics.values()))
        trail = (
            f"{count} komut  ›  {self.topic}"
            if name
            else f"{count} komut  •  {len(self.topics)} konu"
        )
        if self.query:
            trail = f"Arama • {self.query}  /  {trail}"
        unit = "Komut" if name else "Konu"
        embed.set_author(name=heading("Komut rehberi", f"{unit} {index + 1}/{len(pages)}"))
        return embed.set_footer(text=f"{trail}  ·  5 dakika işlem yapmazsan bu mesaj silinir.")

    # Menüden gelen konu adını show işlevine verir. Yetki orada yeniden hesaplanır.
    # Çağıran: HelpView.
    # Kullandığı: HelpView.show.
    async def select_group(self, i):
        """Seçilen konuya geç."""
        await self.show(i, self.menu.values[0])

    # Aynı konu içinde seçilen komutun ayrıntısını açar.
    # Çağıran: HelpView.
    # Kullandığı: HelpView.show.
    async def select_command(self, i):
        """Komutun ayrıntılarını göster."""
        await self.show(i, self.topic, self.commands.values[0])

    # Renk paletini doğrudan açar. İçe aktarma burada yapılır, çünkü cogs.registration da core
    # modüllerini yükler.
    # Çağıran: düğmeye basılması, HelpView.
    # Kullandığı: cogs.registration.show_palette.
    @discord.ui.button(label="İsim rengi", emoji="🎨", row=3)
    async def palette(self, i, button):
        from cogs.registration import show_palette

        await show_palette(i)

    # Bütün metin kısayollarını tek kartta açar. İçe aktarma karşılıklı yüklemeyi önlemek için
    # işlevin içindedir.
    # Çağıran: düğmeye basılması, HelpView.
    # Kullandığı: core.start_panel.open_shortcuts.
    @discord.ui.button(label="Kısayollar", emoji="⌨️", row=3)
    async def shortcuts(self, i, button):
        from core.start_panel import open_shortcuts

        await open_shortcuts(i)

    # Arama formunu screen_modal ile açar. Panel form açıkken kapanırsa gönderim geçersiz sayılır.
    # Çağıran: düğmeye basılması.
    # Kullandığı: core.screens.screen_modal, SearchForm.
    @discord.ui.button(label="Ara", emoji="🔎", style=discord.ButtonStyle.primary, row=2)
    async def find(self, i, button):
        """Arama formunu aç."""
        await i.response.send_modal(screen_modal(self, SearchForm(self)))

    # Komut seçiliyse komutlar arasında, değilse konular arasında ilerler. Sınır dışına çıkılırsa
    # aynı sayfayı yeniden çizer.
    # Çağıran: HelpView.previous, HelpView.forward.
    # Kullandığı: HelpView.show.
    async def move(self, i, step):
        pages = self.topics[self.topic] if self.current else list(self.topics)
        index = pages.index(self.current or self.topic) + step
        if not 0 <= index < len(pages):
            return await self.show(i, self.topic, self.current)
        if self.current:
            return await self.show(i, self.topic, pages[index])
        await self.show(i, pages[index])

    # move işlevine -1 vererek önceki sayfayı açar.
    # Çağıran: düğmeye basılması, HelpView.card.
    # Kullandığı: HelpView.move.
    @discord.ui.button(label="Önceki", emoji="◀️", row=2)
    async def previous(self, i, button):
        await self.move(i, -1)

    # move işlevine 1 vererek sonraki sayfayı açar.
    # Çağıran: düğmeye basılması, HelpView.card.
    # Kullandığı: HelpView.move.
    @discord.ui.button(label="Sonraki", emoji="▶️", row=2)
    async def forward(self, i, button):
        await self.move(i, 1)

    # Komut ayrıntısından aynı konunun listesine döner.
    # Çağıran: düğmeye basılması, HelpView.card.
    # Kullandığı: HelpView.show.
    @discord.ui.button(label="Liste", emoji="↩️", row=2)
    async def back(self, i, button):
        """Konu listesine geri dön."""
        await self.show(i, self.topic)

    # Komut adı bilmeyenler için hazırlanan başlangıç ekranını açar. Karşılıklı yüklemeyi önlemek
    # için içe aktarma işlevin içindedir.
    # Çağıran: düğmeye basılması.
    # Kullandığı: core.start_panel.open_start.
    @discord.ui.button(label="Başlangıç", emoji="🏠", row=2)
    async def home(self, i, button):
        """Yapmak istediğini soran açılış ekranına dön."""
        from core.start_panel import open_start

        await open_start(i)

    # Aramayı doğrudan nesnenin konularına uygular, sonuç yoksa Denied yükseltir. /yardım aramayla
    # açıldığında ve metin kısayollarında kullanılır.
    # Kullandığı: search, database.store.Denied.
    def filter(self, i, query):
        """Listeyi aramaya göre daralt. Tek sonuç varsa komutun adını döndür."""
        self.topics = search(self.topics, i.client.tree, query)
        if not self.topics:
            raise Denied(
                "Eşleşme bulunamadı. Daha kısa bir sözcükle ara. Örneğin “ses” veya “rol”."
            )
        self.topic = next(iter(self.topics))
        self.query = query.strip()
        entries = self.topics[self.topic]
        return entries[0] if sum(map(len, self.topics.values())) == 1 else None

    # Menü veya düğme hatasını ortak error işlevine iletir.
    # Çağıran: hata oluşunca discord.py.
    # Kullandığı: core.errors.error.
    async def on_error(self, i, exc, item):
        """Etkileşim hatasını kullanıcıya bildir."""
        await error(i, exc)

    # Ekranı açan kişiyi doğrular ve erişimi baştan hesaplar. Üyenin rolü bu arada değiştiyse eski
    # komutlar listede kalmaz ve kart bunu yazar.
    # Çağıran: HelpView.select_group, HelpView.select_command, HelpView.move, HelpView.back.
    # Kullandığı: core.screens.personal, visible_topics, search, HelpView.card.
    async def show(self, i, topic, name=None, *, query=None):
        """Seçimle uyumlu kart ve denetimleri göster."""
        if i.user.id != self.actor or i.guild_id not in i.client.allowed:
            return await personal(i, "Kendi panelini /yardım ile aç.", seconds=ERROR)
        visible = visible_topics(i)
        term = self.query if query is None else query
        results = search(visible, i.client.tree, term) if term else visible
        if query and not results:
            return await personal(
                i,
                "Eşleşme bulunamadı. Daha kısa bir sözcükle tekrar ara. Örneğin “ses” veya “rol”.",
                seconds=ERROR,
            )
        self.query = term.strip() if results else ""
        self.topics = results or visible
        if topic is None:
            topic = next(iter(self.topics))
            if sum(map(len, self.topics.values())) == 1:
                name = self.topics[topic][0]
        if topic not in self.topics or (name and name not in self.topics[topic]):
            self.topic = next(iter(self.topics))
            embed = self.card(i)
            embed.title = "Erişim değişti • " + self.topic
        else:
            self.topic = topic
            embed = self.card(i, name)
        await i.response.edit_message(embed=embed, view=self)
