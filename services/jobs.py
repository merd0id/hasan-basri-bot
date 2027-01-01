"""/çalış meslekleri. Kazanç aralıkları farklı, ortalamaları 15 Basri Coin'dir."""

import secrets

RANDOM = secrets.SystemRandom()
# Simge, ad, (ağırlık, en az, en çok) aralıkları ve vardiya cümleleri.
JOBS = {
    "garson": (
        "🍽️",
        "Garson",
        ((1, 13, 17),),
        ("Öğle yoğunluğunu tek tabak kırmadan atlattın.", "Akşam servisini kusursuz bitirdin."),
    ),
    "kurye": (
        "🛵",
        "Kurye",
        ((1, 10, 20),),
        ("Bütün paketleri zamanında dağıttın.", "Kestirme yolları iyi biliyorsun."),
    ),
    "balıkçı": (
        "🎣",
        "Balıkçı",
        ((1, 5, 25),),
        ("Sabah ağları topladın.", "Deniz bugün dalgalıydı ama eli boş dönmedin."),
    ),
    "müzisyen": (
        "🎸",
        "Sokak müzisyeni",
        ((7, 6, 11), (3, 27, 33)),
        ("Meydanda iki saat çaldın.", "Son şarkıda küçük bir kalabalık toplandı."),
    ),
}
# Vardiyaların sekizde birinde gelir. Artı ve eksi olaylar eşit sayıdadır, ortalama değişmez.
EVENTS = (
    (4, "Cömert biri fazladan bahşiş bıraktı."),
    (4, "Yerde sahibini bulamadığın birkaç coin vardı."),
    (-4, "Yolda lastik patladı, tamire para gitti."),
    (-4, "Küçük bir kazanın masrafını sen karşıladın."),
)


# Mesleğin simgeli adını verir. Kayıtlı meslek tanınmıyorsa garson kabul edilir.
# Çağıran: cogs.arcade.Arcade.work, modül düzeyi.
def title(key):
    """Komut seçeneğinde ve kartta görünen meslek adı."""
    icon, name, *_ = JOBS.get(key) or JOBS["garson"]
    return f"{icon} {name}"


# Bir vardiyanın kazancını ve hikâyesini üretir. Para yazmaz, ödemeyi komut yapar.
# Çağıran: cogs.arcade.Arcade.work.
def shift(key):
    """Kazanç ve kısa vardiya metni."""
    _, _, ranges, stories = JOBS.get(key) or JOBS["garson"]
    _, low, high = RANDOM.choices(ranges, [weight for weight, _, _ in ranges])[0]
    amount, story = RANDOM.randint(low, high), RANDOM.choice(stories)
    if RANDOM.randrange(8) == 0:
        extra, event = RANDOM.choice(EVENTS)
        amount += extra
        story += f"\n{'🍀' if extra > 0 else '💥'} {event} **{extra:+}**"
    return amount, story
