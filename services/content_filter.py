"""Yerel görüntü sınıflandırması. Metindeki bağlantılara ağ isteği yapılmaz."""

import asyncio
import hashlib
import logging
import re
import unicodedata
from functools import lru_cache
from io import BytesIO
from pathlib import Path
from urllib.parse import urlsplit

from PIL import Image, ImageOps

MODEL = Path(__file__).parent / "assets" / "moderation" / "nsfwjs.onnx"
DIGEST = "510dce55edcd1cf8281cbe906dedb3f4963f8814bc1edfbd42d3bf261148df2d"
DOMAINS = frozenset(
    [
        "pornhub.com",
        "xvideos.com",
        "xnxx.com",
        "xhamster.com",
        "redtube.com",
        "youporn.com",
        "pornhub.org",
        "tube8.com",
        "spankbang.com",
        "chaturbate.com",
        "stripchat.com",
        "rule34.xxx",
        "hentaihaven.org",
        "brazzers.com",
        "erome.com",
        "porntrex.com",
        "youjizz.com",
        "sex.com",
    ]
)
URL = re.compile(r"""https?://[^\s<>()]+|(?<![\w@.-])(?:[\w-]+\.)+[a-z]{2,63}\b""", re.IGNORECASE)
MAX_BYTES = 8 * 1024 * 1024
LOG = logging.getLogger(__name__)


def blocked(text, extra=()):
    """Metni normalleştirip engellenen içeriği ara."""
    text = "".join(
        c for c in unicodedata.normalize("NFKC", text) if unicodedata.category(c) != "Cf"
    )
    for token in URL.findall(text):
        try:
            host = urlsplit(token if "://" in token else "//" + token).hostname
            if not host:
                continue
            host = host.rstrip(".").encode("idna").decode("ascii").lower()
        except (ValueError, UnicodeError):
            continue
        if any(host == d or host.endswith("." + d) for d in (*DOMAINS, *extra) if d):
            return True
    return False


def age_restricted(channel):
    # Konu başlıkları üst kanalın yaş kısıtlamasını devralır.
    """Kanalın yaş sınırlamasını denetle."""
    parent = getattr(channel, "parent", None)
    return bool(getattr(parent or channel, "nsfw", False))


@lru_cache(maxsize=1)
def classifier():
    """Görsel sınıflandırma modelini hazırla."""
    import onnxruntime as rt

    rt.disable_telemetry_events()
    data = MODEL.read_bytes()
    if hashlib.sha256(data).hexdigest() != DIGEST:
        raise ValueError("Model doğrulanamadı")
    options = rt.SessionOptions()
    options.intra_op_num_threads = 1
    options.inter_op_num_threads = 1
    return rt.InferenceSession(data, sess_options=options, providers=["CPUExecutionProvider"])


def score(data):
    """Görsel verisini modelle puanla."""
    import numpy as np

    peak = 0.0
    with Image.open(BytesIO(data), formats=["PNG", "JPEG", "WEBP", "GIF", "AVIF"]) as im:
        if im.width * im.height > 12_000_000:
            raise ValueError("Piksel sınırı")
        # Tüm animasyonu belleğe almadan ilk birkaç kareyi örnekle.
        for frame in range(4):
            try:
                im.seek(frame)
            except EOFError:
                break
            rgb = (
                ImageOps.exif_transpose(im)
                .convert("RGB")
                .resize((224, 224), Image.Resampling.NEAREST)
            )
            tensor = np.asarray(rgb, dtype=np.float32)[None, ...] / 255.0
            values = classifier().run(None, {"input_1": tensor})[0][0]
            peak = max(peak, float(values[1] + values[3]))
    return peak


async def inspect_message(message, slots, extra=()):
    """Mesajı ve eklerini sınırlı eşzamanlılıkla incele."""
    if blocked(message.content, extra):
        return "Yetişkin içerik bağlantısı", True
    snapshots = getattr(message, "message_snapshots", ())
    if snapshots:
        ref = getattr(message, "reference", None)
        source = (
            message.guild.get_channel_or_thread(ref.channel_id)
            if ref and ref.guild_id == message.guild.id
            else None
        )
        if source and age_restricted(source):
            return "Yaş kısıtlı kanaldan iletim", True
        if any(blocked(snapshot.content, extra) for snapshot in snapshots):
            return "İletilmiş yetişkin içerik bağlantısı", True
    uncertain = None
    for file in [
        *message.attachments,
        *(file for snapshot in snapshots for file in snapshot.attachments),
    ]:
        mime = file.content_type or ""
        if mime.startswith("video/") or file.filename.lower().endswith(
            (".mp4", ".webm", ".mov", ".mkv")
        ):
            uncertain = "Video manuel inceleme gerektiriyor"
            continue
        if not (
            mime.startswith("image/")
            or file.filename.lower().endswith(
                (".png", ".jpg", ".jpeg", ".gif", ".webp", ".avif", ".bmp", ".heic")
            )
        ):
            continue
        if file.size > MAX_BYTES or slots.locked():
            uncertain = "Görsel denetlenemedi (boyut veya yoğunluk)"
            continue
        try:
            async with slots:
                data = await asyncio.wait_for(file.read(), timeout=8)
                if len(data) > MAX_BYTES:
                    raise ValueError("Boyut sınırı")
                risk = await asyncio.to_thread(score, data)
        except Exception as exc:  # noqa: BLE001 - İzole model ve kod çözücü hataları ceza üretmez.
            # İmzalı dosya URL'lerini veya kullanıcı verisini günlüğe yazma.
            LOG.warning("Görsel denetlenemedi • %s", type(exc).__name__)
            uncertain = "Görsel denetlenemedi"
            continue
        if risk >= 0.92:
            return "Yüksek görsel model skoru", True
        if risk >= 0.65:
            uncertain = "Görsel manuel inceleme gerektiriyor"
    return (uncertain, False) if uncertain else None
