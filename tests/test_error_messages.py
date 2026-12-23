"""Hata kartlarının üyeye ve kurucuya ne söylediği."""

import asyncio
from types import SimpleNamespace as Obj
from unittest.mock import AsyncMock, Mock, patch

import discord
import pytest

from core.errors import PermissionHelp, error


# İstenen Discord durum ve hata kodunu taşıyan sahte hata üretir.
# Çağıran: test_permission_error_depends_on_reader, modül düzeyi.
def failure(status, code, kind=discord.HTTPException):
    return kind(Obj(status=status, reason="x"), {"code": code, "message": "Missing Permissions"})


# Hatayı seçilen kişiye gösterip kart metnini ve düğme adlarını döndürür.
# Çağıran: test_permission_error_depends_on_reader, test_known_and_unknown_codes,
# test_unexpected_error_hides_details.
def show(exc, uid=12, guild=True):
    # Sahte etkileşimle hata kartını oluşturup kişisel gittiğini denetler.
    # Çağıran: show.
    # Kullandığı: core.errors.error.
    async def run():
        i = Obj(
            client=Obj(allowed={1}),
            guild=Obj(id=1, owner_id=10) if guild else None,
            guild_id=1 if guild else None,
            user=Obj(id=uid),
            response=AsyncMock(is_done=Mock(return_value=False)),
        )
        await error(i, exc)
        sent = i.response.send_message.await_args.kwargs
        assert sent["ephemeral"]
        labels = [item.label for item in sent["view"].children]
        return sent["embed"].title + "\n" + sent["embed"].description, labels

    return asyncio.run(run())


# Üyenin sade açıklama, kurucunun izin denetleme düğmesi gördüğünü sınar.
# Kullandığı: failure, show.
def test_permission_error_depends_on_reader():
    exc = failure(403, 50013, discord.Forbidden)
    text, labels = show(exc)
    assert "Sunucu sahibine" in text and "50013" not in text and "Yetki denetimi" not in labels
    text, labels = show(exc, uid=10)
    assert "Yetki denetimi" in text and "Yetki denetimi" in labels
    assert "Yetki denetimi" not in show(exc, uid=10, guild=False)[1]


# Bilinen Discord hatalarının Türkçe çözüm önerdiğini, bilinmeyenin kodunu gösterdiğini doğrular.
# Kullandığı: show.
@pytest.mark.parametrize(
    "exc,expected",
    [
        (failure(403, 50007, discord.Forbidden), "özel mesajları kapalı"),
        (failure(404, 10008, discord.NotFound), "Mesaj silinmiş"),
        (failure(503, 0), "yoğun"),
        (failure(429, 0), "yoğun"),
        (failure(400, 99999), "hata kodu · 99999"),
    ],
)
def test_known_and_unknown_codes(exc, expected):
    text, labels = show(exc, uid=10)
    assert expected in text and "Missing" not in text and "Yetki denetimi" not in labels


# Beklenmeyen hatanın iç ayrıntısının üyeye sızmadığını ve loglandığını sınar.
# Kullandığı: show.
def test_unexpected_error_hides_details():
    with patch("core.errors.audit_event", AsyncMock()) as audit:
        text, _ = show(RuntimeError("gizli ayrıntı"))
    audit.assert_awaited_once()
    assert "gizli" not in text and "tekrarlamadan önce" in text


# Yetki denetimi düğmesinin yalnızca kurucuda çalıştığını doğrular.
def test_inspection_button_is_owner_only():
    # Düğmeyi önce üye, sonra kurucu olarak kullanır.
    # Çağıran: test_inspection_button_is_owner_only.
    # Kullandığı: core.errors.PermissionHelp, database.store.Denied.
    async def run():
        view = PermissionHelp()
        i = Obj(user=Obj(id=12), guild=Obj(owner_id=10), client=None)
        from database.store import Denied

        with pytest.raises(Denied):
            await view.inspect.callback(i)
        i.user.id = 10
        card = discord.Embed(title="Denetim")
        with (
            patch("services.inspection.inspection_card", return_value=card),
            patch("core.errors.personal", AsyncMock()) as reply,
        ):
            await view.inspect.callback(i)
        assert reply.await_args.kwargs["embed"] is card

    asyncio.run(run())
