"""Yeni sunucunun kurulum adımları. Web paneli ve /yardım aynı listeyi gösterir."""

from dataclasses import dataclass

from core.audit import destination
from services import welcome_center as wc


# Kurulum listesindeki tek adımın metnini, komutunu, panel sayfasını ve tamamlanma durumunu taşır.
# Kullanan: steps.
@dataclass(frozen=True)
class Step:
    icon: str
    title: str
    hint: str
    command: str
    # Web panelinde açılacak ayar grubu. Karşılama kendi sayfasındadır.
    target: str
    done: bool


# Kayıtlı ayarlara ve sunucudaki gerçek kanallara bakarak eksik adımları belirler. Kurucuyu
# yalnızca açık modüller için yönlendirir.
# Çağıran: core.start_panel.setup_text, services.live_panel.counts.
# Kullandığı: Step, core.audit.destination, services.welcome_center.settings.
def steps(bot, g):
    """Adımları kurulum sırasıyla getir. Kapatılan modüller listeye girmez."""
    store = bot.store

    # Modülün sunucuda açık olup olmadığını okur. Ayar hiç yazılmamışsa modül açık kabul edilir.
    # Çağıran: steps.
    def active(module):
        return store.get(g.id, "module:" + module, "1") == "1"

    # Kayıtlı kimliğin sunucuda hâlâ bir kanal veya role karşılık geldiğini doğrular. Silinmiş
    # hedef tamamlanmış görünmez.
    # Çağıran: steps.
    def exists(find, value):
        return bool(value and str(value).isdigit() and find(int(value)))

    roles = store.roles(g.id) or ()
    items = [
        Step(
            "👑",
            "Temel roller",
            "Moderatör ve Üye rolünü seç. Diğer adımlar bu rollere dayanır.",
            "kurulum",
            "roles",
            bool(roles) and all(exists(g.get_role, role) for role in roles),
        )
    ]
    if active("registration"):
        saved = (store.get(g.id, "registration") or "").split(",")
        ready = len(saved) == 6 and all(
            exists(g.get_channel if n < 4 else g.get_role, value) for n, value in enumerate(saved)
        )
        items.append(
            Step(
                "📝",
                "Kayıt sistemi",
                "Kanallar hazır. Üyelerin başvurabilmesi için kayıt panelini yayımla."
                if ready
                else "Başvuru kanallarını ve kayıt rollerini oluştur.",
                "kayıtpaneli yayımla:True" if ready else "kayıtkur",
                "registration",
                ready and bool(store.get(g.id, "registration_panel")),
            )
        )
    items.append(
        Step(
            "📜",
            "Log kanalı",
            "Yetkili işlemlerinin yazılacağı, yalnızca yetkililerin gördüğü bir kanal seç.",
            "ayarlar",
            "log",
            bool(destination(bot, g, "moderation")[0]),
        )
    )
    join = wc.settings(store, g.id, "join")
    items.append(
        Step(
            "👋",
            "Karşılama mesajı",
            "Yeni üyelerin karşılanacağı kanalı ve mesajı seç.",
            "karşılama",
            "publish",
            bool(join["enabled"]) and exists(g.get_channel, join["channel"]),
        )
    )
    if active("ticket"):
        items.append(
            Step(
                "🎫",
                "Destek paneli",
                "Üyelerin talep açacağı paneli yayımla.",
                "destekkur",
                "support",
                bool(store.get(g.id, "support_panel")),
            )
        )
    return items


# Tamamlanan adımların yüzdesini hesaplar. Kurulum kartındaki ilerleme çubuğu bunu kullanır.
# Çağıran: core.start_panel.setup_text.
def percent(items):
    return round(100 * sum(step.done for step in items) / len(items))
