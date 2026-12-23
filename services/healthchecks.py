"""healthchecks.io sinyalleri. Sinyal kesilince uyarıyı karşı taraf gönderir."""

import asyncio
import logging
import re

import aiohttp

HOST = "https://hc-ping.com/"
KEYS = ("vps", "bot", "backup", "site")
FRESH = 150
# Bir dakikalık period ve grace ile tek kayıp sinyal alarm üretmesin. Üst sınır dakikada 5.
INTERVAL = 30
log = logging.getLogger(__name__)


# Ortam değişkenlerindeki sinyal adreslerini biçimlerine göre doğrular. Yanlış yazılmış adres
# nedeniyle bilginin başka bir sunucuya gitmesini engeller.
# Çağıran: deploy.monitor.main.
def addresses(env) -> dict[str, str]:
    """HB_PING_* adreslerini oku. Hatalı adres yalnızca kendi kontrolünü kapatır."""
    result = {}
    for key in KEYS:
        name = "HB_PING_" + key.upper()
        url = env.get(name, "").strip()
        if not url:
            continue
        if re.fullmatch(re.escape(HOST) + r"[0-9a-f]{8}(-[0-9a-f]{4}){3}-[0-9a-f]{12}", url):
            result[key] = url
        else:
            # Adres bir sırdır. Hatalı olsa da günlüğe yazma.
            log.error("%s geçersiz. Bu kontrol kapalı.", name)
    return result


# VPS, bot ve site için taze ölçüme dayalı sağlıklı ya da değil sonucu üretir. Pinger yalnızca
# sağlıklı olanlara sinyal yollar, sessizlik alarm anlamına gelir.
# Çağıran: Pinger.beat.
def healthy(state: dict, site: str | None, now: int) -> dict[str, bool]:
    """Eski ölçüm sağlıklı sayılmaz. Takılan bir döngü sinyali de keser."""
    perf = state.get("performance", {})
    net = state.get("net", {})
    row = net.get("targets", {}).get(site, {})
    return {
        "vps": True,
        "bot": now - (state.get("sampled") or 0) < FRESH
        and state.get("unit", {}).get("ActiveState") == "active"
        and now - perf.get("time", 0) < FRESH
        # 12.15.0 öncesindeki bot bu alanı yazmaz. Geri dönüşte yanlış alarm verme.
        and perf.get("online", True) is True,
        "site": now - (net.get("sampled") or 0) < FRESH
        and row.get("ok") is True
        and not row.get("skipped"),
    }


# healthchecks.io'ya sinyal gönderen küçük istemcidir. Hangi kontrolün başarısız olduğunu hatırlar,
# böylece süren bir ağ sorunu günlüğü doldurmaz.
# Kullanan: deploy.monitor.Monitor, deploy.monitor.main.
class Pinger:
    # Ortak HTTP oturumunu ve doğrulanmış adresleri saklar. Başarısız kontroller kümesi boş başlar.
    def __init__(self, session: aiohttp.ClientSession, urls: dict[str, str]):
        self.session = session
        self.urls = urls
        self.failed = set()

    # Tek kontrole başarı veya hata sinyali yollar ve yanıtın gövdesini denetler. Ağ hatasını
    # dışarı atmaz, sonucu doğru ya da yanlış olarak bildirir.
    # Çağıran: Pinger.beat.
    async def send(self, key: str, ok: bool = True) -> bool:
        """Teslim edildiyse True. Günlüğe yalnızca durum değişince yaz."""
        reason = ""
        try:
            async with self.session.post(
                self.urls[key] + ("" if ok else "/fail"),
                allow_redirects=False,
                timeout=aiohttp.ClientTimeout(total=10),
            ) as response:
                # Silinmiş kontrol ve hız sınırı da 200 dönebilir. Gövde tam OK olmalı.
                body = (await response.content.read(64)).decode(errors="replace").strip()
                if response.status != 200 or body != "OK":
                    reason = f"HTTP {response.status}"
        except (aiohttp.ClientError, TimeoutError, OSError) as exc:
            reason = type(exc).__name__
        if reason and key not in self.failed:
            self.failed.add(key)
            log.warning("Healthchecks sinyali iletilemedi • %s • %s", key, reason)
        elif not reason and key in self.failed:
            self.failed.remove(key)
            log.info("Healthchecks sinyali yeniden iletiliyor • %s", key)
        return not reason

    # Sağlıklı kontrollerin sinyallerini ve bekleyen yedek sonucunu aynı anda yollar. Yedek sonucu
    # teslim edilmezse state içinde kalır ve sonraki turda yeniden denenir.
    # Çağıran: deploy.monitor.Monitor.ping.
    # Kullandığı: healthy, Pinger.send.
    async def beat(self, state: dict, site: str | None, now: int) -> bool:
        """Sağlıklı kontrolleri bildir. Yedek sonucu teslim edildiyse True döner."""
        good = healthy(state, site, now)
        jobs = [self.send(key) for key in self.urls if good.get(key)]
        result = state.get("backup_ping") if "backup" in self.urls else None
        if result:
            jobs.append(self.send("backup", result == "success"))
        sent = await asyncio.gather(*jobs)
        # Gönderim sırasında yeni bir yedek bittiyse onun sonucunu silme.
        if result and sent[-1] and state.get("backup_ping") == result:
            del state["backup_ping"]
            return True
        return False
