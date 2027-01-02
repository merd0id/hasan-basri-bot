"""Sunucuya özel metin kısayolları. Mesaj metni veya parametreleri saklanmaz."""

import json
import re
from collections import Counter
from difflib import get_close_matches
from time import monotonic
from types import SimpleNamespace

import discord

from core.errors import error
from core.permissions import policy_allows
from core.presentation import ICONS, heading
from core.screens import catch
from core.theme import ACCENT
from core.when import fold
from database.store import Denied
from services.delete_actor import mark_own
from services.jobs import JOBS

KEY = "text_commands"
COMMANDS = [
    "yardım",
    "ping",
    "botbilgi",
    "sunucubilgi",
    "profil",
    "kullanıcıbilgi",
    "seviye",
    "sıralama",
    "yılözeti",
    "puanbilgi",
    "grafik",
    "istatistik",
    "renk",
    "bakiye",
    "günlük",
    "zenginler",
    "market",
    "envanter",
    "görev",
    "casino",
    "davetler",
    "takvim",
    "afk",
    "çalış",
    "vakit",
    "takviye",
]
DEFAULTS = {
    "yardım": "y",
    "profil": "p",
    "kullanıcıbilgi": "bilgi i",
    "seviye": "level",
    "sıralama": "top",
    "bakiye": "b",
    "günlük": "daily",
    "casino": "c",
    "renk": "r",
}
# Üyeler birbirini görsün diye sonucu doğrudan kanala yazılan komutlar. Cüzdan ve profil gibi
# kişisel ekranlar bu listeye girmez.
PUBLIC = ("sıralama", "seviye", "zenginler", "afk")
# Metin komutlarında yazılabilen kelimeler. Anahtarlar Türkçe harfsiz karşılaştırılır.
WORDS = {
    "sıralama": {
        "bugun": ("period", "day"),
        "hafta": ("period", "week"),
        "ay": ("period", "month"),
        "yil": ("period", "year"),
        "toplam": ("period", "all"),
        "xp": ("metric", "xp"),
        "mesaj": ("metric", "messages"),
        "ses": ("metric", "seconds"),
        "aktif": ("metric", "days"),
        "hepsi": ("metric", "all"),
    },
    "zenginler": {
        "toplam": ("dönem", "toplam"),
        "hafta": ("dönem", "hafta"),
        "ay": ("dönem", "ay"),
    },
    "grafik": {
        "7": ("gün", 7),
        "30": ("gün", 30),
        "xp": ("ölçüt", "XP"),
        "mesaj": ("ölçüt", "mesaj"),
        "ses": ("ölçüt", "ses"),
        "sunucu": ("sunucu", True),
    },
    "çalış": {fold(name): ("meslek", name) for name in JOBS},
}
# Etiketlenen üyenin yazılacağı parametre.
MEMBERS = {"kullanıcıbilgi": "member", "seviye": "member", "grafik": "üye", "vakit": "üye"}
PREFIXES = ("!", "!.", ".", "?", "!!", "$", "-", "+", "~")


# Ayardaki komutları COMMANDS listesiyle karşılaştırır. Sürüm güncellemesinde adı kalkan komut
# kayıtlı ayarı geçersiz kılmasın diye vardır.
# Çağıran: settings.
def current(cfg):
    """Kaldırılmış komutlara kalan kısayol ayarlarını yok say."""
    cfg["disabled"] = [n for n in cfg["disabled"] if n in COMMANDS]
    # Sonradan eklenen bir komutun adı, sunucunun eski kısayoluyla çakışırsa komut adı geçerlidir.
    taken = {norm(n, cfg) for n in COMMANDS}
    cfg["aliases"] = {
        n: " ".join(word for word in str(words).split() if norm(word, cfg) not in taken)
        for n, words in cfg["aliases"].items()
        if n in COMMANDS
    }
    return cfg


# Kayıtlı ayarı JSON'dan okur, yoksa kapalı bir varsayılan döndürür. Varsayılan DEFAULTS kopyalanır
# ki bir sunucunun değişikliği diğerlerine geçmesin.
# Çağıran: core.help_panel.HelpView.card, panel, Launch.open, handle ve 2 yer daha.
# Kullandığı: current.
def settings(store, gid):
    raw = store.get(gid, KEY)
    return (
        current(json.loads(raw))
        if raw
        else {
            "enabled": False,
            "prefix": "!",
            "alt": "!.",
            "fold": True,
            "delete": False,
            "ttl": 60,
            "wait": 3,
            "channels": [],
            "disabled": [],
            "aliases": DEFAULTS.copy(),
        }
    )


# Panelin açtığı komut kanalını metin komutlarına bir kez ekler. Kurucu kanalı sonradan çıkarırsa
# veya komutları kapatırsa seçimi korunur. Ayar hiç yapılmadıysa komutlar !. ve . ile açılır.
# Çağıran: core.bot.Bot.on_ready, services.setup_panel.progress_create.
# Kullandığı: settings.
def link_room(bot, gid):
    store = bot.store
    cid = store.get(gid, "progress_commands")
    raw = store.get(gid, KEY)
    if not cid or store.get(gid, "shortcuts_room") == cid:
        return
    if not raw and not bot.intents.message_content:
        return
    cfg = settings(store, gid)
    if not raw:
        cfg |= {"enabled": True, "prefix": "!.", "alt": "."}
    if cid not in cfg["channels"]:
        cfg["channels"].append(cid)
    store.put(gid, KEY, json.dumps(cfg, ensure_ascii=False))
    store.put(gid, "shortcuts_room", cid)


# Küçük harfe çevirir, fold açıksa Türkçe harfleri de sadeleştirir. "İ" önce elle çevrilir, çünkü
# Python onu iki karaktere böler.
# Çağıran: mapping, parse.
def norm(text, cfg):
    text = text.replace("İ", "i").casefold()
    return text.translate(str.maketrans("çğıöşü", "cgiosu")) if cfg["fold"] else text


# Komut adlarını ve kısayolları tek sözlükte toplar. Yinelenen veya geçersiz kısayolda Denied
# yükselir, bu yüzden ayar kaydedilirken doğrulama olarak da kullanılır.
# Çağıran: panel, parse.
# Kullandığı: norm, database.store.Denied.
def mapping(cfg):
    names = {norm(n, cfg): n for n in COMMANDS}
    for n, words in cfg["aliases"].items():
        if (
            n not in COMMANDS
            or not isinstance(words, str)
            or len(words) > 48
            or len(words.split()) > 4
        ):
            raise Denied("Komut başına en fazla dört kısayol kullan.")
        for word in words.split():
            token = norm(word, cfg)
            if not re.fullmatch("[a-zçğıöşü0-9]{1,20}", token) or token in names:
                raise Denied("Kısayollar benzersiz olmalı ve yalnızca harf veya rakam içermeli.")
            names[token] = n
    return {k: v for k, v in names.items() if v not in cfg["disabled"]}


# Metin, ses ve sahne kanallarını kimlik ve ad olarak verir. Kimlik metindir, çünkü tarayıcı bu
# büyüklükteki sayıları yuvarlar.
# Çağıran: panel.
def rooms(g):
    return {
        str(c.id): c.name
        for c in [
            *getattr(g, "text_channels", []),
            *getattr(g, "voice_channels", []),
            *getattr(g, "stage_channels", []),
        ]
    }


# Web panelindeki kısayol sayfasının verisini hazırlar, shortcutsSave isteğinde yeni ayarı alan
# alan doğrulayıp kaydeder. Tarayıcıdan gelen veriye güvenilmediği için türler de karşılaştırılır.
# Çağıran: cogs.dashboard.Dashboard.perform.
# Kullandığı: settings, rooms, database.store.Denied, allowed, mapping.
def panel(bot, g, data):
    cfg = settings(bot.store, g.id)
    channels = rooms(g)
    channels.pop(bot.store.get(g.id, "notes_channel"), None)
    intent = bot.intents.message_content
    if data.get("action") == "shortcutsSave":
        new = data.get("config")
        if (
            not isinstance(new, dict)
            or new.keys() != cfg.keys()
            or any(type(new[k]) is not type(v) for k, v in cfg.items())
        ):
            raise Denied("Eksik veya geçersiz ayar.")
        if (
            new["prefix"] not in PREFIXES
            or new["alt"] not in ("", *PREFIXES)
            or new["prefix"] == new["alt"]
        ):
            raise Denied("Farklı ön ekler seç.")
        if not 1 <= new["wait"] <= 60 or not 10 <= new["ttl"] <= 300:
            raise Denied("Bekleme 1–60, yanıt süresi 10–300 saniye olmalı.")
        for k, allowed in (("channels", channels), ("disabled", COMMANDS)):
            if any(not isinstance(v, str) or v not in allowed for v in new[k]) or len(
                set(new[k])
            ) != len(new[k]):
                raise Denied("Kanal veya komut seçimini kontrol et.")
        if new["enabled"] and (not intent or not new["channels"]):
            raise Denied("Mesaj içeriği erişimi ve en az bir kanal gerekli.")
        mapping(new)
        bot.store.put(g.id, KEY, json.dumps(new, ensure_ascii=False))
        cfg = new
    return {
        "config": cfg,
        "rooms": channels,
        "names": COMMANDS,
        "prefixes": PREFIXES,
        "intent": intent,
        "counts": dict(getattr(bot, "shortcut_counts", {}).get(g.id, {})),
    }


# Ön eki ve komutu ayırır, (komut, geri kalan metin, yazım_hatası_mı) döndürür. Ad bulunamazsa
# yakın bir adı önerir. Uzun ön ek önce denenir, yoksa "!." yazımı "!" sanılırdı.
# Çağıran: handle.
# Kullandığı: norm, mapping.
def parse(content, cfg):
    prefix = next(
        (
            p
            for p in sorted([cfg["prefix"], cfg["alt"]], key=len, reverse=True)
            if p and content.startswith(p)
        ),
        None,
    )
    if not prefix or content[len(prefix) :].startswith(" "):
        return None
    parts = content[len(prefix) :].strip().split(maxsplit=1)
    token = norm(parts[0] if parts else "yardım", cfg)
    names = mapping(cfg)
    if token in {norm(n, cfg) for n in cfg["disabled"]}:
        return None
    name = names.get(token)
    if not name:
        near = (
            get_close_matches(token, names, n=1, cutoff=0.76)
            if 4 <= len(token) <= 20 and len(parts) == 1
            else []
        )
        return (names[near[0]], "", True) if near else None
    return name, parts[1] if len(parts) > 1 else "", False


# Komuttan sonra yazılanları parametrelere çevirir. Tanınmayan veya aynı seçeneği iki kez veren
# kelimede Denied yükselir, hangi kelimelerin geçerli olduğu yazılır.
# Çağıran: handle, Launch.open.
# Kullandığı: core.when.fold, database.store.Denied.
def options(guild, name, arg):
    """Metinden komut parametrelerini çıkar."""
    arg = arg.strip()
    if not arg:
        return {}
    if name == "afk":
        if len(arg) > 100:
            raise Denied("Durum en fazla 100 karakter olabilir.")
        return {"reason": arg}
    words, found = WORDS.get(name, {}), {}
    for part in arg.split()[:6]:
        mention = re.fullmatch(r"<@!?(\d{15,20})>", part)
        if mention and name in MEMBERS:
            key, value = MEMBERS[name], guild.get_member(int(mention[1]))
            if not value:
                raise Denied("Üye bulunamadı.")
        elif fold(part) in words:
            key, value = words[fold(part)]
        else:
            known = " ".join(f"`{word}`" for word in words)
            raise Denied(
                f"Yazabileceklerin: {known}" if known else f"Bu seçenekler için `/{name}` kullan."
            )
        if key in found:
            raise Denied("Aynı seçeneği bir kez yaz.")
        found[key] = value
    return found


# Ayarı, kanalı, acil durumu, Discord iznini ve /komutayar sınırını birlikte denetler. Metin
# kısayolu slash komutunun kısıtlarını aşmanın bir yolu olmamalı.
# Çağıran: core.help_panel.HelpView.card, panel, Launch.open, handle.
# Kullandığı: core.permissions.policy_allows.
def allowed(i, cfg, name):
    return (
        cfg["enabled"]
        and str(i.channel_id) in cfg["channels"]
        and name in COMMANDS
        and name not in cfg["disabled"]
        and i.client.store.get(i.guild_id, "notes_channel") != str(i.channel_id)
        and (i.user.id == i.guild.owner_id or not i.client.store.get(i.guild_id, "emergency"))
        and i.channel.permissions_for(i.user).use_application_commands
        and policy_allows(i, name)
    )


# Komutun ön ekli adını ve kısayollarını yazıldığı biçimde verir.
# Çağıran: core.help_panel.HelpView.card, core.start_panel.ShortcutsView.card.
def keys(cfg, name):
    return [cfg["prefix"] + k for k in (name, *cfg["aliases"].get(name, "").split())]


# Üyenin görebildiği izinli kanalları ve oralarda kullanabildiği komutları bulur. /yardım başka
# kanalda açılsa da doğru liste çıksın diye yetki, izinli kanalların her biri için denetlenir.
# Çağıran: core.help_panel.HelpView, core.start_panel.StartView, core.start_panel.ShortcutsView.
# Kullandığı: settings, allowed.
def available(i):
    """Ayarı, kanalları ve komutları döndür. Kısayol yoksa son iki liste boştur."""
    store = i.client.store
    cfg = settings(store, i.guild_id)
    channels, names = [], set()
    if not cfg["enabled"]:
        return cfg, channels, []
    for cid in map(int, cfg["channels"]):
        channel = i.guild.get_channel(cid)
        if not channel or not channel.permissions_for(i.user).view_channel:
            continue
        there = SimpleNamespace(
            client=i.client,
            guild=i.guild,
            guild_id=i.guild_id,
            channel=channel,
            channel_id=cid,
            user=i.user,
        )
        found = [n for n in COMMANDS if allowed(there, cfg, n)]
        if found:
            channels.append(channel)
            names.update(found)
    # /yardım listesi gibi, renk yalnızca onaylı üyeye gösterilir.
    roles = store.roles(i.guild_id)
    if not roles or not i.user.get_role(roles[1]):
        names.discard("renk")
    return cfg, channels, [n for n in COMMANDS if n in names]


# Komut kanalını ve ön ekleri /yardım için tek satırda yazar. Metin komutları kapalıysa panelin
# açtığı komut kanalı yine gösterilir.
# Çağıran: core.help_panel.HelpView, core.start_panel.StartView.
# Kullandığı: available.
def room_line(i):
    """Üye hiçbir komut kanalını görmüyorsa boş metin döner."""
    cfg, channels, names = available(i)
    made = i.client.store.get(i.guild_id, "progress_commands")
    made = i.guild.get_channel(int(made)) if made else None
    if made and made not in channels and made.permissions_for(i.user).view_channel:
        channels = [made, *channels]
    elif made in channels:
        channels = [made, *(c for c in channels if c is not made)]
    if not channels:
        return ""
    line = "🤖  **Komut kanalı** · " + " ".join(c.mention for c in channels[:3])
    if names:
        word = "yardım" if "yardım" in names else names[0]
        line += "\n" + " veya ".join(f"`{p}{word}`" for p in (cfg["prefix"], cfg["alt"]) if p)
        line += " gibi yazabilirsin."
    return line


# Metin mesajını, slash komutlarının beklediği etkileşim gibi gösterir. extras içindeki "post",
# personal işlevine sonucu kişisel yanıt yerine kanala göndermesini söyler.
# Kullanan: handle.
class Public:
    # Mesajın sunucu, kanal ve üye bilgilerini etkileşim adlarıyla saklar.
    # Kullandığı: Public.post.
    def __init__(self, bot, m, name, perms):
        self.client = bot
        self.guild, self.guild_id = m.guild, m.guild.id
        self.channel, self.channel_id = m.channel, m.channel.id
        self.user = m.author
        self.app_permissions = perms
        self.extras = {"shortcut": name, "post": self.post}
        self.response = self

    # Komut yanıtı ertelemek istediğinde çağrılır. Metin mesajında yanıt süresi yoktur.
    # Çağıran: cogs.ranks.Ranks.profile, cogs.ranks.Ranks.leaderboard.
    async def defer(self, **_):
        pass

    # Mesajda bekleyen bir etkileşim yanıtı bulunmaz.
    # Çağıran: core.ui.reply.
    def is_done(self):
        return False

    # Sonucu kanala yazar. Kart kalıcıdır, süre dolunca yalnızca düğmeleri kalkar.
    # Çağıran: core.screens.personal.
    # Kullandığı: core.screens.catch.
    async def post(self, *args, view=None, **kwargs):
        if view is None:
            return await self.channel.send(
                *args, allowed_mentions=discord.AllowedMentions.none(), **kwargs
            )
        catch(view, discord.ui.View)
        message = await self.channel.send(
            *args, view=view, allowed_mentions=discord.AllowedMentions.none(), **kwargs
        )

        # Çalışmayan düğmeleri karttan kaldırır.
        # Çağıran: süre dolunca discord.py.
        async def expire():
            try:
                await message.edit(view=None)
            except discord.HTTPException:
                pass

        view.on_timeout = expire
        return message


# Kısayol kartındaki "/komut aç" düğmesi. Metin mesajına kişisel yanıt verilemediği için komut bu
# düğmenin etkileşimiyle açılır.
# Kullanan: handle.
# Temel sınıf: discord.ui.View.
class Launch(discord.ui.View):
    # Sahibi, komutu, parametreyi ve bitiş anını saklar, düğmenin adını ve simgesini komuta göre
    # yazar.
    # Kullandığı: Launch.open.
    def __init__(self, owner, name, arg, ttl):
        super().__init__(timeout=ttl)
        self.owner, self.name, self.arg = owner, name, arg
        self.open.label = f"/{name} aç"
        self.open.emoji = ICONS[name]
        self.used = False
        self.deadline = monotonic() + ttl

    # Hatayı ortak error işlevine iletir.
    # Çağıran: hata oluşunca discord.py.
    # Kullandığı: core.errors.error.
    async def on_error(self, interaction, exc, item):
        await error(interaction, exc)

    # Yetkiyi tıklama anında yeniden denetler ve komutun kendi işlevini çağırır. Düğme bir kez
    # kullanılır. Ek yetki isteyen komutlar buradan açılmaz.
    # Çağıran: düğmeye basılması, Launch.
    # Kullandığı: settings, allowed, database.store.Denied, core.help_panel.HelpView,
    # core.screens.personal ve 2 yer daha.
    @discord.ui.button(style=discord.ButtonStyle.primary)
    async def open(self, i, button):
        bot = i.client
        cfg = settings(bot.store, i.guild_id)
        if (
            self.used
            or monotonic() >= self.deadline
            or i.user.id != self.owner
            or not allowed(i, cfg, self.name)
        ):
            return await i.response.send_message("Bu kısayolu kullanamazsın.", ephemeral=True)
        cmd = bot.tree.get_command(self.name)
        if not cmd or cmd.checks or cmd.default_permissions is not None:
            return await i.response.send_message("Slash komutunu kullan.", ephemeral=True)
        self.used = True
        i.extras["shortcut"] = self.name
        try:
            if self.arg and self.name == "yardım":
                from core.help_panel import HelpView
                from core.screens import MENU, personal

                view = HelpView(i)
                selected = view.filter(i, self.arg)
                await personal(i, embed=view.card(i, selected), view=view, seconds=MENU)
            else:
                await cmd.callback(cmd.binding, i, **options(i.guild, self.name, self.arg))
            bot.shortcut_counts.setdefault(i.guild_id, Counter())["text"] += 1
        except (Denied, discord.HTTPException, discord.app_commands.AppCommandError) as exc:
            await error(i, exc)
        finally:
            self.stop()
            try:
                mark_own(i.client, i.message.id)
                await i.message.delete()
            except discord.HTTPException:
                pass


# Kısayola benzeyen mesajı işler, koşullar uygunsa kartı gönderir. PUBLIC komutlarının sonucunu
# düğme beklemeden herkese gösterir. True dönmesi mesajın ele
# alındığını anlatır. Üye başına bekleme süresi, kanalın kartlarla dolmasını önler.
# Çağıran: cogs.guard.Guard.on_message.
# Kullandığı: settings, parse, allowed, latency_text, Public, Launch ve 2 yer daha.
async def handle(bot, m):
    if (
        not m.content
        or m.content[0] not in "!.?$-+~"
        or getattr(m, "webhook_id", None)
        or m.author.bot
        or not m.guild
        or m.guild.id not in bot.allowed
    ):
        return False
    gid = m.guild.id
    cfg = settings(bot.store, gid)
    if not cfg["enabled"] or str(m.channel.id) not in cfg["channels"]:
        return False
    parsed = parse(m.content, cfg)
    if not parsed:
        return False
    name, arg, typo = parsed
    i = SimpleNamespace(
        client=bot,
        guild=m.guild,
        guild_id=gid,
        channel=m.channel,
        channel_id=m.channel.id,
        user=m.author,
    )
    if not allowed(i, cfg, name):
        return True
    perms = m.channel.permissions_for(m.guild.me)
    if not perms.send_messages or not perms.embed_links:
        return True
    now = monotonic()
    key = (gid, m.author.id)
    if bot.shortcut_wait.get(key, 0) > now:
        return True
    if len(bot.shortcut_wait) >= 1024:
        bot.shortcut_wait = {k: v for k, v in bot.shortcut_wait.items() if v > now}
    bot.shortcut_wait[key] = now + cfg["wait"]
    ttl = cfg["ttl"]
    view = None
    direct = shown = False
    kwargs, problem = {}, ""
    if name == "yardım":
        problem = "Arama en fazla 60 karakter olabilir." if len(arg) > 60 else ""
    elif not typo:
        try:
            kwargs = options(m.guild, name, arg)
        except Denied as exc:
            problem = str(exc)
    if typo:
        text = f"`{cfg['prefix']}{name}` mi demek istedin?"
    elif problem:
        text = problem
    elif name == "ping":
        text = latency_text(bot)
        direct = True
    elif name in PUBLIC and (cmd := bot.tree.get_command(name)):
        try:
            await cmd.callback(cmd.binding, Public(bot, m, name, perms), **kwargs)
            direct = shown = True
        except Denied as exc:
            text = str(exc)
        except discord.HTTPException:
            text = f"Sonuç şu anda gösterilemedi. `/{name}` ile yeniden dene."
    else:
        view = Launch(m.author.id, name, arg, ttl)
        text = f"{m.author.mention} · Yalnızca sen açabilirsin. Sonuç sana özel."
    try:
        if not shown:
            card = discord.Embed(title=f"{ICONS[name]}  /{name}", description=text, color=ACCENT)
            card.set_author(name=heading("Kısayollar", m.guild.name))
            card.set_footer(text=f"Bu kart {ttl} saniye sonra silinir.")
            await m.channel.send(
                embed=card,
                view=view,
                delete_after=ttl,
                allowed_mentions=discord.AllowedMentions.none(),
            )
        if direct:
            bot.shortcut_counts.setdefault(gid, Counter())["text"] += 1
        if (
            cfg["delete"]
            and perms.manage_messages
            and (direct or view is not None)
            and not getattr(m, "attachments", None)
        ):
            mark_own(bot, m.id)
            await m.delete()
    except discord.HTTPException:
        pass
    return True


# Gecikmeyi milisaniye yazar. discord.py henüz ölçüm yapmadıysa değer sayı olmadığından bekleme
# metni döner.
# Çağıran: cogs.community.Community.ping, handle.
def latency_text(bot):
    ms = bot.latency * 1000
    return f"**{ms:.0f} ms**" if ms >= 0 else "Ölçülüyor…"
