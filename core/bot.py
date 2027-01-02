"""Discord bağlantısı, modül yükleme ve süreç kilidi."""

import asyncio
import json
import logging
import os
import statistics
import time
from collections import Counter, deque
from logging.handlers import RotatingFileHandler
from pathlib import Path
from time import monotonic

import discord
from discord.ext import commands, tasks

from cogs.admin import Admin
from cogs.arcade import Arcade
from cogs.automation import Automation
from cogs.automod import AutoModerator
from cogs.board import Board
from cogs.casino import Casino
from cogs.community import Community
from cogs.context_menus import ContextMenus
from cogs.controls import Controls
from cogs.dashboard import Dashboard
from cogs.events import Events
from cogs.guard import Guard
from cogs.hub import Hub
from cogs.lobby import Lobbies
from cogs.member_card import MemberCard
from cogs.moderation import Moderation
from cogs.nickname import Nicknames
from cogs.policy import Policy
from cogs.ranks import Ranks
from cogs.registration import Registration
from cogs.safety import Safety
from cogs.staff import Staff
from cogs.starboard import Starboard
from cogs.stats import Stats
from cogs.streams import Streams
from cogs.tournament import Tournaments
from cogs.welcome import Welcome
from core import outage
from core.availability import Availability
from core.config import VERSION, settings
from core.errors import error
from core.loops import resilient
from core.permissions import PolicyTree, initial_setup
from core.presentation import decorate
from core.security import SafeFormatter
from core.shortcuts import link_room
from database.store import Denied, Store
from services import presence


# discord.py botunu bu projeye özgü olaylar ve görevlerle genişletir. store, allowed ve
# availability gibi ortak alanlar create_bot içinde eklenir, bütün modüller bunlara bot üzerinden
# ulaşır.
# Kullanan: create_bot.
# Temel sınıf: commands.Bot.
class Bot(commands.Bot):
    # PolicyTree'nin koyduğu başlangıç zamanından süreyi hesaplar ve son 100 ölçüme ekler. Panel ve
    # izleme servisi komutların yavaşlayıp yavaşlamadığını buradan görür.
    # Çağıran: Discord olayı on_app_command_completion.
    async def on_app_command_completion(self, interaction, command):
        """Yalnızca başarılı komutların süresini tut, kimlik ve içerik kaydetme."""
        start = interaction.extras.get("hb_start")
        if start is not None:
            elapsed = (monotonic() - start) * 1000
            self.shortcut_counts.setdefault(interaction.guild_id, Counter())["slash"] += 1
            self.timings.append(elapsed)
            self.panel_stats.append((interaction.guild_id, command.qualified_name, round(elapsed)))
            self.command_stats.append((command.qualified_name, round(elapsed)))

    # Durdurma dosyasını arar, bulursa siler ve botu düzgün kapatır. durdur.bat gibi betikler
    # sürece sinyal gönderemediği ortamlarda bu dosyayı kullanır.
    # Çağıran: zamanlayıcı (seconds=2), Bot.setup_hook.
    # Kullandığı: Bot.close.
    @tasks.loop(seconds=2)
    async def local_stop(self):
        """Yerel durdurma dosyası oluşturulduğunda botu kapat."""
        if self.stop_file.exists():
            self.stop_file.unlink(missing_ok=True)
            logging.getLogger(__name__).info("Yerel durdurma isteği alındı.")
            self.local_stop.stop()
            await self.close()

    # Her modülü add_cog ile bağlar, sonra decorate ile komut açıklamalarına simge ekler. preflight
    # da bunu çağırdığı için bozuk bir modül yayından önce yakalanır.
    # Çağıran: Bot.setup_hook, deploy.preflight.check, tools.render_guide.main.
    # Kullandığı: cogs.moderation.Moderation, cogs.admin.Admin, cogs.community.Community,
    # cogs.ranks.Ranks, cogs.guard.Guard ve 21 yer daha.
    async def load_modules(self):
        """Komut ve olay modüllerini bota ekle."""
        for module in (
            Moderation(),
            Admin(),
            Community(),
            Ranks(self),
            Guard(self),
            Lobbies(self),
            Registration(self),
            Hub(),
            Events(self),
            Arcade(),
            Casino(),
            Board(self),
            Safety(self),
            Automation(self),
            AutoModerator(self),
            Controls(),
            Welcome(self),
            Policy(),
            Nicknames(),
            ContextMenus(self),
            Starboard(self),
            Stats(self),
            Streams(self),
            Tournaments(self),
            Dashboard(self),
            Staff(),
            MemberCard(),
        ):
            await self.add_cog(module)
        decorate(self.tree)

    # Kalıcı düğmeleri kaydeder, modülleri yükler, komutları Discord'a gönderip sayılarını
    # karşılaştırır. Düğmeler burada kaydedilmezse yeniden başlatmadan önceki mesajların düğmeleri
    # çalışmaz.
    # Çağıran: bağlantı öncesinde discord.py.
    # Kullandığı: Bot.local_stop, services.notebook.Panel, core.log_filters.MuteButton,
    # core.log_buttons.Action, services.containment.Verdict ve 3 yer daha.
    async def setup_hook(self):
        """Bağlantı hazırlığında modülleri yükleyip komutları eşitle."""
        if hasattr(self, "stop_file"):
            self.local_stop.start()
        from core.log_buttons import Action
        from core.log_filters import MuteButton
        from services.notebook import Panel

        self.add_view(Panel())
        from services.vip import Showcase

        self.add_view(Showcase())
        from cogs.duel import DuelButton
        from cogs.events import Rating
        from cogs.integrations import BackupDownload
        from cogs.welcome import Snooze
        from services.containment import Verdict
        from services.reports import ReportAction

        self.add_dynamic_items(
            MuteButton,
            Action,
            Verdict,
            Rating,
            ReportAction,
            BackupDownload,
            Snooze,
            DuelButton,
        )
        await self.load_modules()
        # Global eşitleme doğrulanmadan eski sunucu kopyalarını kaldırma.
        for command in self.tree.get_commands():
            discord.app_commands.guild_only(command)
        synced = await self.tree.sync(guild=None)
        if not synced or {c.name for c in synced} != {c.name for c in self.tree.get_commands()}:
            raise RuntimeError("Global Discord komutları uyuşmuyor.")
        for guild_id in self.allowed:
            guild = discord.Object(id=guild_id)
            try:
                synced = await self.tree.sync(guild=guild)
                if len(synced) != len(self.tree.get_commands(guild=guild)):
                    raise RuntimeError("Discord komut sayısı uyuşmuyor.")
                self.synced.add(guild_id)
            except discord.Forbidden:
                logging.getLogger(__name__).error("Sunucuya erişilemiyor: %s", guild_id)

    # Bilerek boştur. discord.py'nin varsayılanı mesajı komut olarak da işler, bu projede mesajları
    # yalnızca Guard ele alır.
    # Çağıran: Discord olayı on_message.
    async def on_message(self, message):
        """Metin kısayollarını filtrelerden sonra Guard işler."""
        return

    # INITIAL_ROLES_<sunucu> ortam değişkeni varsa rolleri initial_setup ile kaydeder. Roller henüz
    # uygun sırada değilse uyarı yazar ve sonraki rol değişikliğinde yeniden denenir.
    # Çağıran: Bot.on_guild_role_update, Bot.on_ready.
    # Kullandığı: core.permissions.initial_setup, database.store.Denied.
    def check_setup(self, guild):
        """Sunucu rollerinin kurulumla uyumunu denetle."""
        if guild.id not in self.allowed:
            return
        value = os.getenv(f"INITIAL_ROLES_{guild.id}", "")
        if not value:
            return
        try:
            ids = tuple(map(int, value.split(",")))
            if initial_setup(guild, self.store, ids):
                logging.getLogger(__name__).info("İlk rol kurulumu tamamlandı: %s", guild.id)
        except (Denied, ValueError) as exc:
            logging.getLogger(__name__).warning("Rol kurulumu bekliyor: %s", exc)

    # Kurucu rol sırasını düzelttiğinde bekleyen ilk kurulum yeniden başlatma gerekmeden
    # tamamlanır.
    # Çağıran: Discord olayı on_guild_role_update.
    # Kullandığı: Bot.check_setup.
    async def on_guild_role_update(self, before, after):
        """Rol değişikliğinden sonra kurulumu yeniden doğrula."""
        self.check_setup(after.guild)

    # Bağlantı zamanını tazeler, canlı sunucuda komut hızını performance.json dosyasına yazar.
    # Dosya önce geçici adla yazılıp taşınır, okuyan izleme servisi yarım dosya görmez.
    # Çağıran: zamanlayıcı (seconds=30), Bot.on_resumed, Bot.close.
    @tasks.loop(seconds=30)
    @resilient
    async def heartbeat(self):
        """Ani kesinti halinde kullanılacak son bağlantı zamanını kaydet."""
        self.availability.heartbeat()
        if os.getenv("RUNTIME_DIRECTORY") == "/run/hb-ready":
            try:
                values = sorted(self.timings)
                perf = {
                    "time": int(time.time()),
                    "n": len(values),
                    # is_ready kopmada değişmez. Bağlantı kaydı Gateway durumunu izler.
                    "online": bool(self.availability.connected),
                }
                if values:
                    perf.update(
                        median=round(statistics.median(values)),
                        p95=round(values[(95 * len(values) - 1) // 100]),
                    )
                tmp = Path("/run/hb-ready/performance.tmp")
                tmp.write_text(json.dumps(perf))
                tmp.chmod(0o640)
                tmp.replace(tmp.with_suffix(".json"))
            except OSError:
                logging.getLogger(__name__).warning("Komut ölçümü yazılamadı.")

    # Kalp atışını başlatır ve erişilen sunucuları çevrimiçi sayar. on_ready de bunu çağırır,
    # böylece iki bağlantı yolu aynı kaydı üretir.
    # Çağıran: Discord olayı on_resumed, Bot.on_ready.
    # Kullandığı: Bot.heartbeat.
    async def on_resumed(self):
        """Yeni oturum ve devam ettirilen oturum aynı bağlantı kaydını kullanır."""
        if not self.heartbeat.is_running():
            self.heartbeat.start()
        await self.availability.change(True, [g for g in self.guilds if not g.unavailable])

    # Discord bir sunucuyu geç açarsa yalnızca o sunucunun durumunu günceller. Bot hazır olmadan
    # gelen olaylar atlanır, çünkü on_ready hepsini zaten işler.
    # Çağıran: Discord olayı on_guild_available.
    async def on_guild_available(self, guild):
        """READY sırasında henüz erişilemeyen sunucunun dönüş kartını tamamla."""
        if self.is_ready():
            await self.availability.change(True, [guild])

    # gateway=True ile çağırır, bu yüzden alarm hemen gitmez. Kısa kopmaları ayıklama işi
    # Availability içindedir.
    # Çağıran: Discord olayı on_disconnect.
    async def on_disconnect(self):
        """İlk kopma anını, yeniden bağlanma denemeleri başlamadan kaydet."""
        await self.availability.change(False, self.guilds, gateway=True)

    # Görevleri durdurur, systemd altında değilse kesintiyi kendisi kaydeder. Canlı sunucuda bu işi
    # deploy/offline.py yapar, çünkü kapanışın başarılı olup olmadığını yalnızca systemd bilir.
    # Çağıran: Bot.local_stop.
    # Kullandığı: Bot.heartbeat, Bot.rotate_profile.
    async def close(self):
        """systemd kapanış sonucunu ExecStopPost içinde bildirir."""
        self.heartbeat.cancel()
        self.rotate_profile.cancel()
        try:
            if not outage.MANAGED:
                await self.availability.change(False, self.guilds)
        finally:
            await super().close()

    # Sıradaki durum metnini hesaplar ve farklıysa Discord'a yollar. Profil bütün sunucularda ortak
    # olduğundan yalnızca tek sunuculu kurulumda çalışır.
    # Çağıran: zamanlayıcı (minutes=1), Bot.close, Bot.on_ready.
    # Kullandığı: services.presence.load, services.presence.activity, services.presence.current,
    # services.presence.send.
    @tasks.loop(minutes=1)
    @resilient
    async def rotate_profile(self):
        if len(self.allowed) != 1 or not self.is_ready():
            return
        guild = self.get_guild(next(iter(self.allowed)))
        if not guild or guild.unavailable:
            return
        async with self.profile_lock:
            show = presence.load(self.store, self.allowed)
            value = presence.activity(presence.current(show), guild)
            # Değişmeyen durumu her dakika yeniden gönderme.
            if (value and value.to_dict()) != self.shown:
                await presence.send(self, guild, show)

    # Rolleri denetler, görevleri başlatır, AutoMod kurallarını kurar. Bütün sunucular hazırsa
    # systemd oturumuna ait makbuzu yazar, yayın betikleri yeni sürümün gerçekten açıldığını
    # buradan anlar.
    # Çağıran: Discord olayı on_ready.
    # Kullandığı: Bot.check_setup, Bot.on_resumed, Bot.rotate_profile, services.automod.setup.
    async def on_ready(self):
        """Bağlantı hazır olduğunda yayın doğrulamasını bildir."""
        for guild in self.guilds:
            if not guild.unavailable:
                self.check_setup(guild)
                link_room(self, guild.id)
        await self.on_resumed()
        if not self.rotate_profile.is_running():
            self.rotate_profile.start()
        if len(self.allowed) == 1 and os.getenv("RUNTIME_DIRECTORY") == "/run/hb-ready":
            from services import automod

            guild = self.get_guild(next(iter(self.allowed)))
            if guild and not guild.unavailable and guild.me:
                try:
                    async with self.automod_lock:
                        await asyncio.wait_for(automod.setup(guild, self.store), timeout=8)
                except (discord.HTTPException, TimeoutError):
                    logging.getLogger(__name__).warning("AutoMod kurulamadı. Panelden kontrol et.")
        # Kurulum betiği tüm sunucular hazır olduğunda bu günlük satırını arar.
        if self.synced == self.allowed and all(
            self.get_guild(g) and not self.get_guild(g).unavailable for g in self.allowed
        ):
            # Yalnızca bu systemd oturumu ve hazır Discord sunucuları için makbuz yaz.
            if os.getenv("RUNTIME_DIRECTORY") == "/run/hb-ready" and os.getenv("INVOCATION_ID"):
                marker = Path("/run/hb-ready/invocation")
                marker.write_text(os.environ["INVOCATION_ID"])
                marker.chmod(0o644)
            logging.getLogger(__name__).info(
                "Yayın doğrulandı v%s • %s komut",
                VERSION,
                len(self.tree.get_commands(type=discord.AppCommandType.chat_input)),
            )
        logging.getLogger(__name__).info("%s çevrimiçi", self.user)


# Discord'dan istenecek olayları (intents) seçer, Bot nesnesini kurar ve ortak alanları ekler. Ayrı
# bir işlevdir, çünkü preflight ve görsel üretimi botu Discord'a bağlanmadan da kurar.
# Çağıran: run_locked, deploy.preflight.check, tools.render_guide.main.
# Kullandığı: services.presence.load, Bot, services.presence.activity, services.presence.current,
# core.permissions.PolicyTree ve 2 yer daha.
def create_bot(store, allowed, events=False):
    """Yapılandırmadan bot nesnesini oluştur."""
    intents = discord.Intents(
        guilds=True,
        voice_states=True,
        # Silme bildirimleri içerik izni gerektirmez. XP ve filtreler Guard içinde ayrıca denetlenir.
        guild_messages=True,
        # Yıldız panosu için. Ayrıcalıklı erişim değildir.
        guild_reactions=True,
        invites=True,
        moderation=True,
        auto_moderation_execution=True,
        members=events,
        presences=events and os.getenv("ENABLE_PRESENCES") == "1",
        message_content=events,
    )
    show = presence.load(store, allowed)
    bot = Bot(
        command_prefix=(),
        activity=presence.activity(presence.current(show)),
        status=discord.Status(show["status"]),
        tree_cls=PolicyTree,
        help_command=None,
        intents=intents,
        max_messages=10_000 if events else 1_000,
        allowed_mentions=discord.AllowedMentions.none(),
    )
    bot.availability = Availability(bot)
    bot.synced = set()
    bot.notes_lock = asyncio.Lock()
    bot.automod_lock = asyncio.Lock()
    bot.profile_lock = asyncio.Lock()
    bot.shown = None
    bot.allowed = allowed
    bot.command_stats = deque(maxlen=100)
    bot.shortcut_counts = {}
    bot.shortcut_wait = {}
    bot.panel_stats = deque(maxlen=100)
    bot.panel_errors = deque(maxlen=100)
    bot.timings = deque(maxlen=100)
    bot.store = store
    bot.started = monotonic()
    bot.tree.error(error)
    return bot


# Ayarları okur ve veri dizinindeki dosyayı kilitler. Aynı veritabanıyla iki bot çalışırsa ödemeler
# ve cezalar iki kez işlenebilir, kilit bunu engeller.
# Çağıran: main (modül düzeyi).
# Kullandığı: core.config.settings, run_locked.
def run():
    """Botu veri dizini kilidiyle başlat."""
    token, allowed, folder = settings()
    with (folder / ".bot.lock").open("a+b") as lock:
        lock.seek(0)
        try:
            if os.name == "nt":
                import msvcrt

                msvcrt.locking(lock.fileno(), msvcrt.LK_NBLCK, 1)
            else:
                import fcntl

                fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
        except OSError as exc:
            raise SystemExit("Bot zaten çalışıyor veya kilit dosyasına erişilemiyor.") from exc
        run_locked(token, allowed, folder)


# Günlüğü SafeFormatter ile kurar, veritabanını açar ve botu çalıştırır. finally bloğu, hata olsa
# bile veritabanını düzgün kapatır.
# Çağıran: run.
# Kullandığı: core.security.SafeFormatter, database.store.Store, create_bot.
def run_locked(token, allowed, folder):
    """Kilit alınmışken botun çalışma döngüsünü yönet."""
    logging.basicConfig(
        level=logging.INFO,
        handlers=[
            logging.StreamHandler(),
            RotatingFileHandler(
                folder / "bot.log", maxBytes=1000000, backupCount=3, encoding="utf8"
            ),
        ],
        format="%(asctime)s %(levelname)s %(message)s",
    )
    for handler in logging.getLogger().handlers:
        handler.setFormatter(SafeFormatter("%(asctime)s %(levelname)s %(message)s"))
    store = Store(folder / "bot.sqlite3")
    try:
        bot = create_bot(store, allowed, os.getenv("ENABLE_EVENTS") == "1")
        bot.stop_file = folder / ".bot.stop"
        bot.stop_file.unlink(missing_ok=True)
        bot.run(token, log_handler=None)
    finally:
        store.db.close()
