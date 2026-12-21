# SQLite veri sözlüğü

Bu dizin v3.3.0 için boş bir Store üzerinde Ranking ve Applications başlatılarak doğrulandı. Tablolar arasındaki bağlantılar uygulama düzeyindedir. İlişkiyi silme veya güncelleme sırasında SQLite’ın otomatik yöneteceğini varsayma.

**Ortak alanlar** · `guild` sunucu, `user` hesap, `channel` kanal, `message` ileti kimliğidir. `actor` işlemi yapan, `target` etkilenen hesaptır. `id` çoğunlukla yerel kayıt numarasıdır. `day` takvim günü, `expires` ve `deadline` son geçerlilik zamanıdır. Her sorguyu sunucu kapsamında tut.


## Kurulum ve moderasyon

**settings** · `guild, mod, member`<br>
mod moderatör, member onaylı üye rolüdür. Bunlar hesap kimliği değildir.

**preferences** · `guild, key, value`<br>
key ayar adını, value metin değerini saklar. Aynı anahtar farklı sunucularda farklı olabilir.

**cases** · `id, guild, actor, target, action, reason, created, status`<br>
action ve reason işlemi anlatır. created açılış anı, status sonuçtur.

**expiry** · `id, until`<br>
id vakaya bağlanır. until süreli yaptırımın bitişidir.

**content_reviews** · `message, channel, case_id, dm, appealed, reviewer`<br>
case_id vakayı, dm bildirim bilgisini, appealed itirazı, reviewer kararı veren hesabı izler.

**applications** · `id, guild, user, alias, games, created, state, reviewer, reason, message, resolved`<br>
alias ve games başvuru yanıtlarıdır. state ile durumu, reviewer ve resolved ile kararı izle. message inceleme iletisine bağlanır.

Karar sonrasında alias, games, age, gender, birthday ve favorite temizlenir.

**application_events** · `id, application_id, guild, actor, event, created, details`<br>
Başvurunun işlem geçmişidir. details değişen alanların adını, seçilen rengi veya vaka numarasını tutar. Form yanıtı ve not metni yazılmaz. Süreyle silinmez.

**application_archive** · `application_id, guild, claimed_by, claimed_at, nickname, color, color_applied, roles_added, roles_removed, staff_note, correction, card, updated_at`<br>
Sonuç kartının işlem bilgileridir. NULL, bu tablo eklenmeden önce sonuçlanan başvurularda bilginin tutulmadığını gösterir. nickname uygulanan addır ve şablona göre yaş içerebilir. correction açık düzeltme isteğidir, üye yanıt verince veya karar çıkınca temizlenir. card, kartın yeni düzende yayımlandığını belirtir. Süreyle silinmez.

**panel_history** · `id, guild, actor, setting, value, created`<br>
Değişen setting, yeni value ve işlem zamanını tutar.

**audit_index** · `guild, created, kind, actor, channel, message`<br>
kind olay türüdür. Kanal ve mesaj kaydı Discord loguna götürür. Mesaj metni burada tutulmaz.

**module_versions** · `name, version`<br>
name başına uygulanan şema sürümünü version ile kaydeder.


## Ekonomi ve seviye

**wallet** · `guild, user, balance, daily, played, won`<br>
balance harcanabilir tutar, daily son günlük talep, played ve won oyun sayaçlarıdır.

**vault** · `guild, user, amount`<br>
amount bankadaki tutardır. Cüzdanla guild ve user üzerinden eşleşir.

**ledger** · `id, guild, user, delta, total, reason, created`<br>
delta imzalı değişim, total işlem sonrası tutar, reason gerekçedir. Eski hareketler temizlenebilir.

**inventory** · `guild, user, item`<br>
item bir kozmetik ürün anahtarıdır.

**tag_claims** · `guild, user, kind, coins, xp, created`<br>
kind ödül türü, coins ve xp o gün verilen tutarlardır. guild, user ve kind tekrarı önler.

**rewards** · `guild, user, last, streak, best, opened`<br>
last son talep, streak güncel seri, best rekor ve opened sandık bilgisidir.

**rank_daily** · `guild, user, day, messages, seconds, adjustment, bonus`<br>
messages puanlı mesaj, seconds ses süresi, adjustment puan düzeltmesi ve bonus ek XP’dir.

**rank_last** · `guild, user, stamp, message`<br>
stamp ve message son puanlama denetiminde kullanılır.

**podium** · `guild, month, place, user, xp`<br>
month ve place aylık sırayı, xp kapanış puanını saklar.


## Oyunlar ve etkinlikler

**games** · `guild, user, state, expires`<br>
state devam eden oyunun JSON verisidir. Oyun bitince satır kaldırılır.

**arena** · `guild, season, user, points`<br>
season dönemini, points arena puanını saklar.

**lobby** · `guild, message, channel, host, expires, state`<br>
host ilan sahibidir. state kadro ve hazır olma bilgisini içerir.

**votes** · `guild, channel, message, user, kind, value, created`<br>
kind oylama türünü, value seçimi tutar. message oylama iletisidir.

**giveaways** · `guild, message, channel, prize, deadline, winners, capacity, role, minimum, result`<br>
prize ödül, winners kazanan sayısı, capacity kontenjan, role gerekli rol, minimum XP eşiği ve result sonuçtur.

**entries** · `message, user`<br>
message çekiliş iletisine, user katılımcıya karşılık gelir.

**draw_archive** · `guild, message, channel, prize, winners, participants, created`<br>
winners ve participants yeniden seçim için sonuç ve aday listesini korur.


## Topluluk ve izleme

**announcements** · `id, guild, owner, channel, due, body`<br>
owner planlayan hesap, due yayın zamanı, body duyuru metnidir.

**tickets** · `guild, channel, user, category, handler, deadline, priority`<br>
category destek konusu, handler görevli, priority önceliktir.

**support_history** · `guild, channel, user, handler, category, closed, rating`<br>
closed kapanışı ve rating memnuniyet puanını saklar.

**invitations** · `guild, user, inviter, active`<br>
inviter davet eden hesap, active üyeliğin durumudur.

**timed_roles** · `guild, user, role, expires`<br>
role geçici rolü belirtir. Süre dolunca otomasyon üyeyi ve rolü yeniden denetler.

**traffic** · `guild, day, hour, channel, n`<br>
n kanalın ilgili gün ve saatteki etkinlik sayısıdır.

**health** · `guild, stamp, ping, size, members`<br>
stamp ölçüm anı, ping milisaniye cinsinden gecikme, size bayt cinsinden veritabanı boyutu, members üye sayısıdır.

## Geçici ses oturumları ve kesinti takibi

`preferences` içinde `voice_session:<üye kimliği>` anahtarı yalnızca devam eden oturum için oda adlarını, kimliklerini, sürelerini ve oturumun karşılaştırma özetini tutar. Ses içeriği kaydedilmez. Oturum sonlanınca bu satır kaldırılır. Açılışta artık bağlı olmayan üyelerin eski oturumları temizlenir. `bot_availability` her sunucunun son bağlantı veya kesinti zamanını tutar.
