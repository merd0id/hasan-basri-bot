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

**reports** · `id, guild, channel, message, author, reporter, reason, created, state, handler, closed, deleted, room, card`<br>
Yetkiliye bildirilen mesajlardır. state open, acted veya dismissed olur. room ve card log kartını gösterir. Mesaj metni tutulmaz. 90 gün saklanır.

**containments** · `id, guild, user, roles, reason, state, created`<br>
Korumanın aldığı rolleri ve kurucunun kararını tutar. 90 gün saklanır.

**deleted_items** · `guild, item, kind, name, data, actor, restored, created`<br>
Silinen kanal veya rolün adı, izinleri, sırası ve rol üyeleridir. Mesaj içermez. 7 gün saklanır.

**expiry** · `id, until`<br>
id vakaya bağlanır. until süreli yaptırımın bitişidir.

**log_cards** · `case_id, guild, channel, message, created`<br>
Uyarı, susturma ve yasak vakalarının log kartıdır. Ceza kaldırılınca kart buradan bulunur ve satır silinir. 90 gün saklanır.

**log_merged** · `message, guild, original, created`<br>
Tek kartta birleşen silmelerdir. message log kartını, original silinen mesajı gösterir. Metin içermez. 7 gün saklanır.

**content_reviews** · `message, channel, case_id, dm, appealed, reviewer`<br>
case_id vakayı, dm bildirim bilgisini, appealed itirazı, reviewer kararı veren hesabı izler.

**applications** · `id, guild, user, alias, games, created, state, reviewer, reason, message, resolved`<br>
alias ve games başvuru yanıtlarıdır. state ile durumu, reviewer ve resolved ile kararı izle. message inceleme iletisine bağlanır.

Karar sonrasında alias, games, age, gender, birthday ve favorite temizlenir.

**application_events** · `id, application_id, guild, actor, event, created, details`<br>
Başvurunun işlem geçmişidir. details değişen alanların adını, seçilen rengi veya vaka numarasını tutar. Form yanıtı ve not metni yazılmaz. Süreyle silinmez.

**application_archive** · `application_id, guild, claimed_by, claimed_at, nickname, color, color_applied, roles_added, roles_removed, staff_note, correction, card, updated_at`<br>
Sonuç kartının işlem bilgileridir. NULL, bu tablo eklenmeden önce sonuçlanan başvurularda bilginin tutulmadığını gösterir. nickname uygulanan addır ve şablona göre yaş içerebilir. correction açık düzeltme isteğidir, üye yanıt verince veya karar çıkınca temizlenir. card, kartın yeni düzende yayımlandığını belirtir. Süreyle silinmez.

**work_claims** · `guild, kind, ref, user, created`<br>
Mesaj bildirimini veya içerik kaydını üstlenen yetkiliyi gösterir. kind türü, ref mesaj ya da vaka numarasıdır. İş sonuçlanınca silinir, 2 saat sonra geçersiz olur. Talebin sahibi tickets, başvurunun sahibi application_archive tablosundadır.

**staff_leave** · `guild, user, starts, ends, note, released`<br>
Yetkilinin izin tarihleri ve ekibe yazdığı kısa nottur. released, kişinin işlerinin sıraya döndüğünü gösterir. Dönüş zamanı geçince silinir.

**staff_notes** · `id, guild, author, target, body, created`<br>
Yetkililerin birbirine bıraktığı nottur. target boşsa bütün ekip okur. 14 gün saklanır.

**panel_history** · `id, guild, actor, setting, value, created, undo, changes, origin, undone`<br>
Değişen setting, yeni value ve işlem zamanını tutar. changes eski ve yeni değerlerin okunur halidir. undo, eski değeri geri getirecek panel isteğidir ve yalnızca son 30 geri alınabilir ayarda bulunur. origin geri alınan kaydı, undone bu kaydın geri alındığını gösterir. En yeni 300 satır saklanır.

**panel_designs** · `id, guild, name, body, image, updated`<br>
Mesaj tasarımcısının şablonlarıdır. body kart, alan ve düğmeleri JSON olarak, image yeniden kaydedilmiş JPEG görseli base64 olarak tutar. En fazla 25 şablon saklanır.

**audit_index** · `guild, created, kind, actor, channel, message`<br>
kind olay türüdür. Kanal ve mesaj kaydı Discord loguna götürür. Mesaj metni burada tutulmaz.

**member_facts** · `guild, user, gender, age, games, updated`<br>
Onaylanan üyenin cinsiyeti, yaşı ve oyunlarıdır. Kurucu panelindeki toplu rapor ve yalnızca sunucu sahibine açılan üye kartı okur. updated yaşın yazıldığı zamandır, güncel yaş buradan hesaplanır. Üye /profil ile sildiğinde alanlar boşalır, sunucudan ayrıldığında satır silinir.

**module_versions** · `name, version`<br>
name başına uygulanan şema sürümünü version ile kaydeder.


## Ekonomi ve seviye

**boost_gifts** · `guild, user, month, kind, coins`<br>
Takviyecinin o ay aldığı hediyeyi (gift) ve duyurulan teşekkürü (thanks) gösterir. Aynı ay ikinci ödeme yapılmaz.

**time_claims** · `guild, user, kind, step, created`<br>
voice ve text geçilen vakit basamaklarıdır. week-voice ve week-text geçen haftanın birincisidir, step haftanın pazartesi tarihidir.

Takviye ve vakit ayarları preferences tablosunda boost_program ve time_program anahtarlarındadır. vip_role, time_role ve time_star programın rollerini, vip_own üyenin kişisel rolünü, boost_panel yayındaki vitrini tutar. progress_category ve progress_commands panelin açtığı seviye ve vakit kategorisiyle komut kanalıdır. shortcuts_room metin komutlarına eklenmiş son komut kanalıdır. time_seeded ilk ödemenin hangi eşiklerle yapıldığını gösterir.

**wallet** · `guild, user, balance, daily, played, won`<br>
balance harcanabilir tutar, daily son günlük talep, played ve won oyun sayaçlarıdır.

**vault** · `guild, user, amount`<br>
amount bankadaki tutardır. Cüzdanla guild ve user üzerinden eşleşir.

**ledger** · `id, guild, user, delta, total, reason, created`<br>
delta imzalı değişim, total işlem sonrası tutar, reason gerekçedir. Eski hareketler temizlenebilir.

**quest_progress** · `guild, user, day, kind, n`, **quest_claims** · `guild, user, day, quest`<br>
Günlük ilerleme ve ödenen görevlerdir. 14 gün saklanır. **quest_marks**, sayılan ekip ve etkinlik iletisini 90 gün tutar.

**shop_items** · `id, guild, name, kind, price, role, days, stock, ends`<br>
Kurucunun market ürünleridir. stock boşsa sınırsız, ends boşsa süresizdir.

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

**lobby_past** · `guild, message, state, created`<br>
Kapanan ekip ilanının kadrosudur. Aynı ekibi yeniden çağırmak için bir gün saklanır.

**lobby_games** · `guild, game, size, n, last`<br>
Komut önerileri için oyun ve kişi sayısı başına ilan sayısıdır. Üye bilgisi içermez, 90 gün kullanılmayan satır silinir.

**duels** · `id, guild, channel, message, host, rival, stake, expires`<br>
Açık düello teklifidir, host bahsi ayrılmıştır. Kabul, ret veya süre dolunca satır silinir.

**cups** · `id, guild, channel, message, title, teams, capacity, prize, state, rounds, third, rooms`<br>
rounds eşleşmeleri ve kazananları, third üçüncülük maçını JSON olarak tutar.

**cup_entries** · `cup, user, name`, **cup_roster** · `cup, captain, user`<br>
Katılımcılar veya kaptanlar ile takım arkadaşlarıdır.

**cup_rooms** · `cup, a, b, channel, message, claim`<br>
Süren maçın duyurusudur. claim galibiyet bildiren hesaptır. Maç bitince silinir.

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

**timers** · `guild, kind, target, due, data`<br>
Süresi dolunca geri alınacak iştir. kind ban, lock, slow veya poll; target üye, kanal ya da mesajdır. İş yapılınca silinir.

**event_reminders** · `guild, channel, message, title, starts, due, voice`<br>
due hatırlatma zamanıdır. Satır, hatırlatma gönderilmeden önce kaldırılır.

**traffic** · `guild, day, hour, channel, n`<br>
n kanalın ilgili gün ve saatteki etkinlik sayısıdır.

**health** · `guild, stamp, ping, size, members`<br>
stamp ölçüm anı, ping milisaniye cinsinden gecikme, size bayt cinsinden veritabanı boyutu, members üye sayısıdır.

## Kalıcı istatistikler

Yıl özetinin kaynağıdır ve süreyle silinmez. Mesaj metni tutulmaz. `day` ve `hour` Türkiye saatidir. Kurucu kaydı `stats` tercihiyle durdurabilir.

**stat_text** · `guild, user, day, hour, channel, messages, words, chars, replies, files, links, stickers`<br>
Üyenin bir saatte bir kanala yazdıklarının sayılarıdır. Konular ana kanala eklenir.

**stat_voice** · `guild, user, day, hour, channel, seconds, alone, muted, deaf, stream, video, afk`<br>
Saniye cinsinden süredir. seconds AFK odasını içermez, diğer sütunlar o sürenin hangi durumda geçtiğini gösterir.

**stat_session** · `guild, user, started, ended, seconds`<br>
Ses oturumudur. 5 dakikadan kısa kopmalar aynı oturumda kalır.

**stat_pair** · `guild, day, a, b, seconds`<br>
İki üyenin aynı odada geçirdiği süredir. a küçük kimliktir.

**stat_count** · `guild, day, user, kind, item, n`<br>
kind sayaç türüdür: emoji, react, loved, reply, mention, command, game, win, coin_in, coin_out. item emoji, komut, oyun veya karşıdaki üyedir.

**stat_channel** · `guild, channel, name, kind`<br>
Kanal silinse de adı kalır. kind değeri room olan geçici odalar raporda birleşir.

**stat_server** · `guild, day, members, joins, leaves, voice, online`<br>
voice ve online o günün eş zamanlı rekorudur.

## Geçici ses oturumları ve kesinti takibi

`preferences` içinde `voice_session:<üye kimliği>` anahtarı yalnızca devam eden oturum için oda adlarını, kimliklerini, sürelerini, mikrofon, kulaklık, yayın ve kamera sürelerini ve oturumun karşılaştırma özetini tutar. Ses içeriği kaydedilmez. Oturum sonlanınca bu satır kaldırılır. Açılışta artık bağlı olmayan üyelerin eski oturumları temizlenir. `bot_availability` her sunucunun son bağlantı veya kesinti zamanını tutar.

## Oda tercihleri

`preferences` içindeki `roompref:<üye kimliği>` anahtarı üyenin son oda adını, kişi sınırını, erişim seçimini ve en fazla 20 davetli hesabın kimliğini tutar.
