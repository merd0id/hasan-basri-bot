"""Kurucunun yalnızca sabit izleme işlemlerini çağırabildiği kontrol paneli."""

import asyncio
import json
import os
import re
from pathlib import Path

import discord

from core.audit import audit_event
from core.screens import ERROR, SETTINGS, personal, screen_modal
from core.theme import GREEN, ORANGE, RED
from services.backups import find
from services.health_history import GIB, meter, status
from services.webhooks import ROUTES

LABEL = {"cpu": "CPU", "ram": "RAM", "disk": "Disk"}
STATUS = {"on": "🟢 Açık", "off": "⚪ Kapalı", "blocked": "🔴 Hedef reddetti"}


# Makine izleme ekranını yalnızca VPS yöneticisine açar. Çok sunuculu kurulumda yönetici kimliği
# açıkça ayarlanmış olmalıdır.
# Çağıran: Controls.interaction_check, display.
def allowed(i: discord.Interaction) -> bool:
    admin = os.getenv("HOST_ADMIN_ID", "").strip()
    return bool(
        i.guild
        and i.guild_id in i.client.allowed
        and i.guild.owner_id == i.user.id
        and (str(i.user.id) == admin if admin else len(i.client.allowed) == 1)
    )


# Sunucudaki izleyici servise yerel soket üzerinden tek istek gönderir. Bot, yönetici yetkisi
# olmadan izin verilen işlemleri yaptırır.
# Çağıran: cogs.dashboard.Dashboard.perform, display.
async def control(**request) -> dict:
    async with asyncio.timeout(70):
        if not Path("/run/hb-monitor/control.sock").is_socket():
            raise OSError
        reader, writer = await asyncio.open_unix_connection("/run/hb-monitor/control.sock")
        try:
            writer.write(json.dumps(request).encode() + b"\n")
            await writer.drain()
            data = json.loads(await reader.readline())
            if data.get("error"):
                raise ValueError
            return data
        finally:
            writer.close()
            await writer.wait_closed()


# İşlemci, bellek veya disk uyarı yüzdelerini değiştiren formdur.
# Kullanan: Controls.edit.
# Temel sınıf: discord.ui.Modal.
class Threshold(discord.ui.Modal, title="Bildirim eşikleri"):
    warning = discord.ui.TextInput(label="Uyarı yüzdesi", max_length=2)
    critical = discord.ui.TextInput(label="Kritik yüzde", max_length=3)

    # Seçilen ölçümü saklar ve alanları güncel eşiklerle doldurur.
    def __init__(self, key: str, values: list[int]):
        super().__init__(timeout=180)
        self.key = key
        self.warning.default = str(values[0])
        self.critical.default = str(values[1])

    # Uyarı eşiğinin kritik eşikten küçük olduğunu doğrulayıp izleyiciye gönderir.
    # Çağıran: form gönderilince discord.py.
    # Kullandığı: core.screens.personal, display.
    async def on_submit(self, i: discord.Interaction) -> None:
        low, high = self.warning.value, self.critical.value
        if not low.isdecimal() or not high.isdecimal() or not 0 < int(low) < int(high) <= 100:
            return await personal(
                i, "Uyarı ve kritik yüzdeleri 1–100 arasında artan sırada gir.", seconds=ERROR
            )
        await display(i, "threshold", key=self.key, warn=int(low), critical=int(high))


# Eşik, bildirim hedefi ve test düğmelerini taşıyan ekrandır.
# Kullanan: display.
# Temel sınıf: discord.ui.View.
class Controls(discord.ui.View):
    # İzleyicinin bildirdiği ölçüm ve hedeflere göre düğmeleri kurar. Kapalı hedefin test düğmesini
    # kapatır.
    def __init__(self, data: dict):
        super().__init__(timeout=180)
        for key, label in LABEL.items():
            button = discord.ui.Button(label=label + " eşikleri", row=0)

            # Seçilen ölçümün eşik formunu açar. Döngüdeki anahtarı kendi parametresinde tutar.
            # Çağıran: Controls.
            # Kullandığı: core.screens.screen_modal, Threshold.
            async def edit(i, k=key):
                await i.response.send_modal(screen_modal(self, Threshold(k, data["limits"][k])))

            button.callback = edit
            self.add_item(button)
        for row, (key, value) in enumerate(data["targets"].items(), 1):
            for action in ("toggle", "test"):
                label = (
                    ROUTES[key][1]
                    + " · "
                    + ("Test" if action == "test" else "Kapat" if value == "on" else "Aç")
                )
                button = discord.ui.Button(
                    label=label,
                    row=row,
                    disabled=action == "test" and value != "on",
                    style=discord.ButtonStyle.primary
                    if action == "test"
                    else discord.ButtonStyle.secondary,
                )

                # Seçilen bildirim hedefini açar, kapatır veya test eder.
                # Çağıran: Controls.
                # Kullandığı: display.
                async def send(i, k=key, a=action, enabled=value != "on"):
                    await display(i, a, key=k, enabled=enabled)

                button.callback = send
                self.add_item(button)
        repo = os.getenv("HB_GITHUB_REPOSITORY", "")
        if re.fullmatch(r"[\w-]+/[\w.-]+", repo):
            for title, url in (
                ("GitHub ayarları", "settings/variables/actions"),
                ("Bildirim testi", "actions/workflows/notifications.yml"),
            ):
                self.add_item(
                    discord.ui.Button(label=title, url=f"https://github.com/{repo}/{url}", row=4)
                )

    # Her etkileşimde allowed denetimini yineler.
    # Çağıran: her tıklamadan önce discord.py.
    # Kullandığı: allowed.
    async def interaction_check(self, i: discord.Interaction) -> bool:
        return allowed(i)


# Yedek bildirimindeki kalıcı indirme düğmesidir. Mesajı izleme servisi yollar, tıklamayı bot yanıtlar.
# Kullanan: core.bot.Bot.setup_hook.
# Temel sınıf: discord.ui.DynamicItem[discord.ui.Button].
class BackupDownload(discord.ui.DynamicItem[discord.ui.Button], template=r"hb:backup:([0-9]{10})"):
    """Kurucuya kısa ömürlü indirme bağlantısı verir."""

    # Bildirim zamanını düğme kimliğinde taşır.
    def __init__(self, stamp: int):
        self.stamp = stamp
        super().__init__(discord.ui.Button(label="⬇️ Yedeği indir", custom_id=f"hb:backup:{stamp}"))

    # Eski mesajdaki düğme kimliğinden nesneyi yeniden üretir.
    # Çağıran: kalıcı düğmeye basılınca discord.py.
    @classmethod
    async def from_custom_id(cls, interaction, item, match):
        return cls(int(match[1]))

    # Yedek bütün üye verilerini içerir. Log kanalını gören diğer yetkililere bağlantı verilmez ve
    # her istek log kanalına yazılır.
    # Çağıran: düğmeye basılınca discord.py.
    # Kullandığı: allowed, services.backups.find, cogs.dashboard.Dashboard.offer_backup,
    # core.screens.personal, core.audit.audit_event.
    async def callback(self, i: discord.Interaction) -> None:
        if not allowed(i):
            return await personal(i, "Yedeği yalnızca VPS yöneticisi indirebilir.", seconds=ERROR)
        await i.response.defer(ephemeral=True, thinking=True)
        try:
            found = await asyncio.to_thread(find, self.stamp)
            size = found[0].stat().st_size if found else 0
        except OSError:
            found = None
        if not found:
            return await personal(
                i, "Sunucuda indirilebilecek yedek bulunamadı.", mode="followup", seconds=ERROR
            )
        path, when, exact = found
        panel = i.client.get_cog("Dashboard")
        url = panel.offer_backup(i.guild, path) if panel else None
        if not url:
            return await personal(
                i,
                "İndirme web paneli üzerinden yapılır. Dış adresteki panel şu anda kapalı.",
                mode="followup",
                seconds=ERROR,
            )
        text = f"<t:{when}:F> · {size / 1024**2:.1f} MiB\nBağlantı 5 dakika geçerli. Kimseyle paylaşma, dosya bütün üye verilerini içerir."
        if not exact:
            text = (
                "Bu bildirimdeki yedek artık sunucuda yok. Yerine aşağıdaki yedek hazırlandı.\n"
                + text
            )
        await audit_event(
            i.client, i.guild, "Yedek indirme bağlantısı alındı", "bot", actor_id=i.user.id
        )
        view = discord.ui.View(timeout=300)
        view.add_item(discord.ui.Button(label="İndir", emoji="⬇️", url=url))
        await personal(
            i,
            embed=discord.Embed(title="💾 Yedek hazır", description=text, color=GREEN),
            view=view,
            mode="followup",
            seconds=300,
        )


# Ağ denetimlerinin süresini, hatasını ve sertifika ömrünü satırlara çevirir.
# Çağıran: display.
def network_lines(net: dict) -> str:
    rows = [
        ("⚪ " if ok is None else "🟢 " if ok else "🔴 ")
        + name
        + " · "
        + ("DNS bekleniyor" if ok is None else f"{ms} ms" if ok else why)
        + (f" · Sertifika {cert} gün" if cert is not None else "")
        for name, ok, ms, why, cert, _ in net.get("targets", [])
    ]
    if rows and net.get("uptime") is not None:
        rows.append(f"Son 24 saat başarılı kontrol %{net['uptime']:.2f}")
    return "\n".join(rows)[:1024]


# İzleyiciden durum alır veya istenen değişikliği yaptırır, sonucu sağlık kartında gösterir.
# Değişiklikleri log kanalına da yazar.
# Çağıran: Threshold.on_submit, Controls.send, core.audit.SettingsView.
# Kullandığı: allowed, core.screens.personal, control, core.audit.audit_event,
# services.health_history.status ve 3 yer daha.
async def display(i: discord.Interaction, action: str = "status", **kwargs) -> None:
    if not allowed(i):
        return await personal(i, "Bu işlem VPS yöneticisine ayrılmıştır.", seconds=ERROR)
    await i.response.defer(ephemeral=True, thinking=True)
    try:
        data = await control(action=action, **kwargs)
    except (ValueError, OSError):
        return await personal(
            i,
            "İzleyiciye ulaşılamadı veya istek reddedildi. Servisi kontrol et. Testler arasında 60 saniye bekle.",
            mode="followup",
            seconds=ERROR,
        )
    if action != "status":
        await audit_event(
            i.client,
            i.guild,
            f"Entegrasyon • {action} • {kwargs['key']}",
            "bot",
            actor_id=i.user.id,
        )
    if action == "test":
        return await personal(
            i,
            "✅ Test iletildi." if data["result"] == "sent" else "Gönderim doğrulanamadı.",
            mode="followup",
            seconds=ERROR,
        )
    card = discord.Embed(
        title="📡 Sunucu sağlığı",
        color=(GREEN, ORANGE, RED)[
            max(
                (
                    sum(data["metrics"].get(k, 0) >= v for v in pair)
                    for k, pair in data["limits"].items()
                ),
                default=0,
            )
        ],
        description=f"Bot • {status(data['service'])}  ·  Yedek • {status(data['backup'])}  ·  Kuyruk • {data['queue']}",
    )
    for key, label in LABEL.items():
        low, high = data["limits"][key]
        value = data["metrics"].get(key)
        card.add_field(
            name=label,
            value=(f"**%{value:.1f}**  {meter(value, [low, high])}" if value is not None else "—")
            + f" · Uyarı %{low} / Kritik %{high}",
            inline=False,
        )
    if data.get("free") is not None:
        card.add_field(
            name=f"💾 {data['free'] / GIB:.2f} GiB boş  /  {data['total'] / GIB:.2f} GiB toplam",
            value=data["forecast"],
            inline=False,
        )
    # Eski sürümde kalan izleyici ağ ve servis alanlarını göndermez.
    if text := network_lines(data.get("network") or {}):
        card.add_field(name="🌐 Ağ", value=text, inline=False)
    if notes := [
        *(f"🔴 `{name}` başarısız" for name in data.get("failed", [])[:5]),
        *(["🟠 VPS yeniden başlatma bekliyor"] if data.get("reboot") else []),
    ]:
        card.add_field(name="Sistem", value="\n".join(notes), inline=False)
    if (p := data.get("performance")) and p.get("n"):
        card.add_field(
            name=f"Son {p['n']} başarılı komut",
            value=f"Medyan {p['median']} ms  ·  P95 {p['p95']} ms",
            inline=False,
        )
    card.add_field(
        name="Webhook hedefleri",
        value="\n".join(
            f"{label} · {STATUS.get(data['targets'].get(key), 'Yapılandırılmadı')}"
            for key, (_, label) in ROUTES.items()
            if key != "development"
        ),
        inline=False,
    )
    if data.get("success"):
        card.add_field(name="Son başarılı yedek", value=f"<t:{data['success']}:F>", inline=False)
    if data["sampled"]:
        card.add_field(
            name="Ölçüm",
            value=f"<t:{data['sampled']}:R> · Günlük sayaçları "
            + ("aktif" if data["signals"] else "bekleniyor"),
            inline=False,
        )
    card.set_footer(
        text="GitHub bildirimleri Actions üzerinden yönetilir • Test gerçek mesaj gönderir"
    )
    await personal(i, embed=card, view=Controls(data), mode="followup", seconds=SETTINGS)
