"use strict";
// Oyun kuralları services/games.py ile aynıdır. tests/test_site.py iki tarafı karşılaştırır.
const rules = (() => {
  const CORNERS = [[1,4,5],[1,4,2],[1,3,5],[6,4,5],[1,3,2],[6,3,5],[6,3,2],[6,4,2]];
  const WHEEL = [0,32,15,19,4,21,2,25,17,34,6,27,13,36,11,30,8,23,10,5,24,16,33,1,20,14,31,9,22,18,29,7,28,12,35,3,26];
  const PRIZES = [0,1,0,2,0,1,0,4];
  const SLOT = {1:10, 2:1, 3:0};
  const RED = new Set(WHEEL.filter((n, i) => i % 2));
  // Sayının verilen aralıkta olup olmadığını bakan denetim üretir. Rulet grupları bunu kullanır.
  // Çağıran: sayfa açılışı.
  const between = (a, b) => n => n >= a && n <= b;
  // Tahmin → [kapsadığı sayı adedi, sayı kazanıyor mu?]
  const GROUPS = {
    "1–18": [18, between(1, 18)], "19–36": [18, between(19, 36)],
    "1–12": [12, between(1, 12)], "13–24": [12, between(13, 24)], "25–36": [12, between(25, 36)],
    "Tek": [18, n => n % 2 === 1], "Çift": [18, n => n > 0 && n % 2 === 0],
    "Üst sıra": [12, n => n > 0 && n % 3 === 0], "Orta sıra": [12, n => n % 3 === 2], "Alt sıra": [12, n => n % 3 === 1],
  };
  // Rulet sayısının rengini bulur.
  // Çağıran: roulette, sayfa açılışı.
  const color = n => n === 0 ? "yeşil" : RED.has(n) ? "kırmızı" : "siyah";

  // Rulet tahmininin kaç kat ödeyeceğini hesaplar. Kural, bottaki Python karşılığıyla testte
  // karşılaştırılır.
  // Çağıran: sayfa açılışı.
  // Kullandığı: color.
  function roulette(pick, n) {
    if (["kırmızı", "siyah", "yeşil"].includes(pick)) return pick === color(n) ? (n === 0 ? 36 : 2) : 0;
    if (Object.hasOwn(GROUPS, pick)) return GROUPS[pick][1](n) ? 36 / GROUPS[pick][0] : 0;
    return Number(pick) === n ? 36 : 0;
  }

  // Beş kartlık elin adını ve ödeme katını bulur. A, 2, 3, 4, 5 dizisi de kent sayılır.
  // Çağıran: sayfa açılışı.
  function poker(cards) {
    const ranks = cards.map(c => "23456789TJQKA".indexOf(c[0]));
    const unique = [...new Set(ranks)];
    const counts = unique.map(r => ranks.filter(x => x === r).length).sort((a, b) => b - a);
    const flush = new Set(cards.map(c => c[1])).size === 1;
    const wheel = [12, 0, 1, 2, 3].every(r => unique.includes(r));
    const straight = unique.length === 5 && (Math.max(...ranks) - Math.min(...ranks) === 4 || wheel);
    if (flush && straight) return ["Sıralı renk", 50];
    if (counts[0] === 4) return ["Kare", 25];
    if (counts[0] === 3 && counts[1] === 2) return ["Ful", 12];
    if (flush) return ["Renk", 8];
    if (straight) return ["Kent", 6];
    if (counts[0] === 3) return ["Üçlü", 4];
    if (counts[0] === 2 && counts[1] === 2) return ["İki çift", 3];
    if (counts[0] === 2) return ["Çift", 1];
    return ["Yüksek kart", 0];
  }

  // Blackjack elinin puanını hesaplar. Toplam 21'i aşarsa asları 11 yerine 1 sayar.
  // Çağıran: hand, sayfa açılışı.
  function score(cards) {
    let total = 0, aces = 0;
    for (const card of cards) {
      const rank = card.slice(0, -1);
      if (rank === "A") aces++;
      total += rank === "A" ? 11 : "JQK".includes(rank) ? 10 : Number(rank);
    }
    while (total > 21 && aces--) total -= 10;
    return total;
  }

  // Blackjack elini ilerlet. payout null iken el sürüyor.
  // Blackjack elini seçilen hamleyle ilerletir. El sürüyorsa null, bittiyse ödenecek coin miktarını
  // verir.
  // Çağıran: sayfa açılışı.
  // Kullandığı: score.
  function hand(state, action) {
    const {player, dealer, deck, stake} = state;
    if (action === "kart") player.push(deck.pop());
    const p = score(player), first = score(dealer);
    if (action === "başla") {
      if (p !== 21 && first !== 21) return null;
      return p === first ? stake : p === 21 ? 2 * stake : 0;
    }
    if (action !== "dur" && p < 21 && first !== 21) return null;
    while (p <= 21 && score(dealer) < 17) dealer.push(deck.pop());
    const d = score(dealer);
    return p > 21 ? 0 : d > 21 || p > d ? 2 * stake : p === d ? stake : 0;
  }

  // Üç semboldeki farklı sembol sayısından slot ödeme katını bulur.
  // Çağıran: sayfa açılışı.
  const slot = result => SLOT[new Set(result).size];
  return {CORNERS, WHEEL, PRIZES, color, roulette, poker, score, hand, slot};
})();
if (typeof module !== "undefined") module.exports = rules;

if (typeof document !== "undefined") (() => {
  const KEY = "hasan-basri-salon", START = 500, CHIPS = [5, 10, 25, 50, 100];
  // Sayfadaki ilk uygun öğeyi seçen kısa yoldur.
  // Çağıran: sayfa açılışı, wallet, round, playing ve 3 yer daha.
  const $ = s => document.querySelector(s);
  const still = matchMedia("(prefers-reduced-motion:reduce)");
  // Animasyonlar arasında bekler. Hareketi azaltmayı seçen ziyaretçiyi bekletmez.
  const wait = ms => new Promise(done => setTimeout(done, still.matches ? 0 : ms));
  // Coin miktarını Türkçe binlik ayracıyla yazar.
  // Çağıran: wallet, take, announce, round.
  const money = n => n.toLocaleString("tr-TR");

  // HTML veya SVG öğesini özellikleri, olayları ve çocuklarıyla kurar.
  // Çağıran: makeCoin, wallet, guess, single ve 7 yer daha.
  function h(tag, props = {}, ...children) {
    const node = tag.startsWith("svg:") ? document.createElementNS("http://www.w3.org/2000/svg", tag.slice(4)) : document.createElement(tag);
    for (const [key, value] of Object.entries(props)) {
      if (key.startsWith("on")) node.addEventListener(key.slice(2), value);
      else if (value !== false && value != null) node.setAttribute(key, value === true ? "" : value);
    }
    node.append(...children.filter(c => c != null));
    return node;
  }

  // ---- Rastgelelik. Artık sayılar atıldığı için her sonuç eşit olasılıklı.
  // Sıfırdan başlayan eşit olasılıklı rastgele sayı üretir. Dengesizlik yaratacak sayıları eler.
  // Çağıran: pickOne, deck, onclick, show ve 1 yer daha.
  function below(n) {
    const box = new Uint32Array(1), limit = 2 ** 32 - 2 ** 32 % n;
    do crypto.getRandomValues(box); while (box[0] >= limit);
    return box[0] % n;
  }
  // Listeden rastgele bir öğe seçer.
  // Çağıran: announce, open, show.
  // Kullandığı: below.
  const pickOne = list => list[below(list.length)];
  // Verilen kart değerlerinden dört renkli deste kurar ve karıştırır.
  // Çağıran: idle.
  // Kullandığı: below.
  function deck(ranks) {
    const cards = ranks.flatMap(r => [..."♠♥♦♣"].map(s => r + s));
    for (let i = cards.length - 1; i > 0; i--) {
      const j = below(i + 1);
      [cards[i], cards[j]] = [cards[j], cards[i]];
    }
    return cards;
  }

  // ---- Deneme cüzdanı yalnızca bu tarayıcıda durur.
  // Yeni deneme cüzdanının başlangıç hâlini verir. Buradaki coinler Discord hesabıyla bağlantılı
  // değildir.
  // Çağıran: sayfa açılışı.
  const fresh = () => ({coin: START, played: 0, won: 0, stake: 10, sound: false, log: [], hands: {}});
  let state = fresh();
  try {
    const saved = JSON.parse(localStorage.getItem(KEY));
    if (saved && Number.isSafeInteger(saved.coin) && saved.coin >= 0 && Array.isArray(saved.log)) state = {...state, ...saved};
  } catch { /* Depolama kapalıysa cüzdan sayfa açık kaldıkça yaşar. */ }
  if (!Number.isSafeInteger(state.stake) || state.stake < 1) state.stake = 10;
  // Deneme cüzdanını tarayıcıda saklar. Depolama kapalıysa oyun yine çalışır.
  // Çağıran: settle, act, idle, setStake ve 1 yer daha.
  const save = () => { try { localStorage.setItem(KEY, JSON.stringify(state)); } catch { /* Aynı neden. */ } };

  let audio;
  // Ses açıksa kısa nota çalar. Ses aygıtını ilk kullanımda açar.
  // Çağıran: ticks, cheer, thud, flip ve 4 yer daha.
  function tone(freq, length = .08, delay = 0, type = "triangle") {
    if (!state.sound) return;
    audio ??= new AudioContext();
    const at = audio.currentTime + delay, osc = audio.createOscillator(), gain = audio.createGain();
    osc.type = type; osc.frequency.value = freq;
    gain.gain.setValueAtTime(.12, at); gain.gain.exponentialRampToValueAtTime(.001, at + length);
    osc.connect(gain).connect(audio.destination); osc.start(at); osc.stop(at + length);
  }
  // Dönüş boyunca giderek yavaşlayan tıkırtıları sıralar.
  // Çağıran: flip, show.
  // Kullandığı: tone.
  const ticks = (count, span) => { for (let i = 0; i < count; i++) tone(900 - i * 12, .03, span * (1 - (1 - i / count) ** .5) / 1000, "square"); };
  // Kazanınca üç notalı ses çalar.
  // Çağıran: announce.
  // Kullandığı: tone.
  const cheer = () => [523, 659, 784].forEach((f, i) => tone(f, .18, i * .09));
  // Kaybedince kısa ve kalın ses çalar.
  // Çağıran: announce.
  // Kullandığı: tone.
  const thud = () => tone(150, .2);

  // Öğeyi hareket ettirir ve son konumunda bırakır. Arka plandaki sekme animasyonu durdursa bile
  // oyunu bekletmez.
  // Çağıran: flip, show.
  async function move(node, frames, options) {
    const animation = node.animate(frames, {fill: "forwards", easing: "cubic-bezier(.15,.7,.2,1)", ...options, duration: still.matches ? 1 : options.duration});
    // Arka plandaki sekmede animasyon durabilir. Tur yine de sonuçlanmalı.
    await Promise.race([animation.finished, new Promise(done => setTimeout(done, (still.matches ? 1 : options.duration) + 400))]);
    // Son kareyi elle yaz. Safari commitStyles ile yazılan stili uygulamaz, para hep yazıya dönerdi.
    node.style.transform = frames.at(-1).transform;
    animation.cancel();
  }

  // Kalınlığı ve iki yüzü olan madeni parayı kurar, onu döndüren işlevle birlikte verir.
  // Çağıran: open.
  // Kullandığı: tone, ticks, move.
  function makeCoin() {
    const coin = h("div", {class: "coin"});
    for (let i = 0; i < 7; i++) coin.append(h("i", {class: "coin-edge e" + i}));
    for (const [side, alt] of [["yazi", "Yazı yüzü, 1 LİRA"], ["tura", "Tura yüzü, ay yıldız"]])
      coin.append(h("img", {class: "coin-" + side, src: `gallery/coin-${side}.webp`, width: 400, height: 400, alt}));
    let turn = 0;
    return {
      node: h("div", {class: "coin-box"}, coin),
      // Parayı havaya atıp istenen yüzde durdurur.
      // Kullandığı: tone, ticks, move.
      async flip(side) {
        const from = turn;
        turn = Math.ceil(turn / 360) * 360 + 1800 + (side === "tura" ? 180 : 0);
        ticks(14, 1500);
        await move(coin, [
          {transform: `translateY(0) rotateX(${from}deg)`},
          {transform: `translateY(-62px) rotateX(${from + (turn - from) * .55}deg)`, offset: .4, easing: "ease-in"},
          {transform: `translateY(0) rotateX(${turn}deg)`},
        ], {duration: 1500, easing: "linear"});
        tone(1250, .25);
      },
    };
  }

  const salon = $("#salon");
  if (!salon) return;
  const stage = $("#stage"), choices = $("#choices"), result = $("#result"), command = $("#asCommand");
  const HAPPY = ["Helal, bu el senin!", "Gördün mü, masa sevdi seni.", "Çaylar senden artık."];
  const SAD = ["Olsun, coin sahte zaten.", "Bir el daha mı?", "Masa bugün nazlı."];
  let current, busy = false, pick = null;

  // Bakiyeyi, kazanma oranını, bahsi ve son elleri ekrana yazar.
  // Çağıran: announce, act, idle, open ve 1 yer daha.
  // Kullandığı: money.
  function wallet() {
    $("#coins").textContent = money(state.coin);
    $("#played").textContent = money(state.played);
    $("#rate").textContent = state.played ? "%" + Math.round(100 * state.won / state.played) : "–";
    $("#stake").value = state.stake;
    for (const chip of document.querySelectorAll("[data-chip]")) chip.setAttribute("aria-pressed", String(Number(chip.dataset.chip) === state.stake));
    $("#log").replaceChildren(...(state.log.length ? state.log.map(([name, label, net]) =>
      h("li", {}, h("span", {}, `${name} · ${label}`), h("b", {class: net > 0 ? "up" : net < 0 ? "down" : ""}, (net > 0 ? "+" : "") + money(net)))) : [h("li", {}, "Henüz oyun yok.")]));
  }

  // Tur dönerken düğmeleri kapatır. Aynı anda ikinci bahis yapılmasını önler.
  // Çağıran: round.
  function lock(on) {
    busy = on;
    salon.classList.toggle("busy", on);
    for (const node of salon.querySelectorAll("#tables button,#choices button,#choices input,#stage button,.wallet button,.wallet input")) node.disabled = on;
  }

  // Sonuç mesajını ve görünümünü değiştirir.
  // Çağıran: take, announce, round, idle ve 3 yer daha.
  function tell(text, kind = "") { result.textContent = text; result.className = "result " + kind; }

  // Yeterli coin varsa bahsi düşer, yoksa eksik miktarı anlatır.
  // Çağıran: round, idle.
  // Kullandığı: money, tell.
  function take() {
    if (state.coin < state.stake) {
      tell(`Bu bahis için ${money(state.stake - state.coin)} coin eksik. Bahsi düşür veya cüzdanı sıfırla.`, "warn");
      return false;
    }
    state.coin -= state.stake;
    return true;
  }

  // Sonucu animasyondan önce kaydet. Sayfa kapanırsa bakiye doğru kalır.
  // Turun ödemesini ve geçmişini animasyondan önce kaydeder. Sayfa kapanırsa sonuç kaybolmaz.
  // Çağıran: round, finish.
  // Kullandığı: save.
  function settle(stake, payout, label) {
    state.coin += payout; state.played++;
    if (payout > stake) state.won++;
    state.log = [[games[current].title, label, payout - stake], ...state.log].slice(0, 8);
    save();
  }

  // Tur bittikten sonra net sonucu yazar ve uygun sesi çalar.
  // Çağıran: round, finish.
  // Kullandığı: money, pickOne, cheer, thud, wallet, tell.
  function announce(stake, payout, label) {
    const net = payout - stake;
    wallet();
    if (net > 0) { tell(`${label}. +${money(net)} coin. ${pickOne(HAPPY)}`, "win"); cheer(); }
    else if (net === 0) tell(`${label}. Bahsin geri geldi.`);
    else { tell(`${label}. ${money(net)} coin. ${pickOne(SAD)}`, "lose"); thud(); }
  }

  // Tek hamlede biten masaların ortak akışı.
  // Zar, para, rulet, slot ve çarkın ortak turunu yürütür. Bahis, kayıt, gösteri ve sonucu sıraya
  // koyar.
  // Çağıran: open, onclick.
  // Kullandığı: money, lock, tell, take, settle, announce.
  async function round(draw) {
    if (busy || !take()) return;
    const focus = document.activeElement?.id;
    const {mult, label, show} = draw(), stake = state.stake;
    settle(stake, stake * mult, label);
    lock(true);
    $("#coins").textContent = money(state.coin - stake * mult);
    tell("");
    await show();
    lock(false);
    announce(stake, stake * mult, label);
    if (focus) document.getElementById(focus)?.focus({preventScroll: true});
  }

  // Tahmin düğmelerini kurar.
  // Çağıran: open.
  // Kullandığı: asCommand.
  function guess(options, label, play) {
    pick = null;
    // Seçilen tahmini saklar ve oyunu başlatır.
    // Kullandığı: asCommand.
    const buttons = options.map(value => h("button", {type: "button", class: "play", id: "pick-" + value, onclick: () => { pick = value; asCommand(); play(value); }}, value[0].toLocaleUpperCase("tr") + value.slice(1)));
    choices.replaceChildren(h("p", {}, label), h("div", {class: "row"}, ...buttons));
  }
  // Tek düğmeyle oynanan masanın başlatma düğmesini kurar.
  // Çağıran: idle, open, playing.
  const single = (text, play) => choices.replaceChildren(h("div", {class: "row"}, h("button", {type: "button", class: "play", id: "go", onclick: play}, text)));

  // Seçili oyun ve bahsin Discord komutunu yazar.
  // Çağıran: onclick, open, setStake.
  function asCommand() {
    const game = games[current], parts = ["/casino oyun:" + game.name, "bahis:" + state.stake];
    // Discord'da tahmin alanı yalnızca zar ve yazı turada kullanılabilir.
    if (pick && ["zar", "para"].includes(current)) parts.push("tahmin:" + pick);
    command.textContent = parts.join(" ");
  }

  // Oyun kartını açık veya kapalı hâliyle ve ekran okuyucu adıyla çizer.
  // Çağıran: draw, open.
  function card(value, index = 0, hidden = false) {
    const red = /[♥♦]/.test(value), suit = value.slice(-1), rank = value.slice(0, -1).replace("T", "10");
    const node = hidden ? h("div", {class: "card back", role: "img", "aria-label": "Kapalı kart"})
      : h("div", {class: "card" + (red ? " red" : ""), role: "img", "aria-label": rank + " " + {"♠": "maça", "♥": "kupa", "♦": "karo", "♣": "sinek"}[suit]}, h("b", {}, rank), h("span", {}, suit));
    node.style.setProperty("--i", index);
    return node;
  }

  // Açıdan daire üzerindeki noktanın yerini hesaplar.
  // Çağıran: slice.
  const point = (r, deg) => [r * Math.sin(deg * Math.PI / 180), -r * Math.cos(deg * Math.PI / 180)].map(v => v.toFixed(2)).join(" ");
  // Çark dilimi için SVG yolunu üretir.
  // Çağıran: open.
  // Kullandığı: point.
  const slice = (r, a, b) => `M0 0L${point(r, a)}A${r} ${r} 0 0 1 ${point(r, b)}Z`;

  const games = {
    zar: {
      name: "zar", title: "Zar",
      info: "Zarın görünen üç yüzünü topla. Tek mi, çift mi? Doğru tahmin bahsi ikiye katlar.",
      // Zar masasını, küpü ve tahmin düğmelerini kurar.
      // Kullandığı: pickOne, ticks, move, round, guess.
      open() {
        const cube = h("div", {class: "cube"});
        const dots = {1: [5], 2: [1, 9], 3: [1, 5, 9], 4: [1, 3, 7, 9], 5: [1, 3, 5, 7, 9], 6: [1, 4, 7, 3, 6, 9]};
        for (const face of [1, 2, 3, 4, 5, 6]) cube.append(h("div", {class: "face f" + face}, ...dots[face].map(p => h("i", {class: "p" + p}))));
        stage.replaceChildren(h("div", {class: "cube-box"}, cube));
        // Köşeyi izleyiciye çevir: 1 üstte, 6 altta. 4 önde, 3 arkada. 5 sağda, 2 solda.
        // Görünecek üç yüze göre küpün son açısını bulur.
        // Çağıran: open, show.
        const angle = ([a, b, c]) => [a === 1 ? -32 : 32, b === 4 ? (c === 5 ? -42 : 42) : (c === 5 ? -138 : 138)];
        let last = angle(rules.CORNERS[0]);
        // Açıyı CSS dönüşüne çevirir.
        // Çağıran: open, show.
        const turn = ([x, y]) => `rotateX(${x}deg) rotateY(${y}deg)`;
        cube.style.transform = turn(last);
        guess(["tek", "çift"], "Üç yüzün toplamı", value => round(() => {
          const faces = pickOne(rules.CORNERS), total = faces[0] + faces[1] + faces[2], kind = total % 2 ? "tek" : "çift";
          return {
            mult: kind === value ? 2 : 0, label: `${faces.join(" + ")} = ${total}, ${kind}`,
            // Zarı birkaç tam dönüşten sonra seçilen köşede durdurur.
            // Kullandığı: ticks, move, angle, turn.
            async show() {
              const next = angle(faces);
              ticks(10, 1300);
              await move(cube, [{transform: turn(last)}, {transform: turn([next[0] + 720, next[1] + 1080])}], {duration: 1400});
              cube.style.transform = turn(last = next);
            },
          };
        }));
      },
    },
    para: {
      name: "yazı-tura", title: "Yazı tura",
      info: "1 LİRA yazan yüz yazı, ay yıldızlı yüz tura. Doğru tahmin bahsi ikiye katlar.",
      // Yazı tura masasını ve seçimlerini kurar.
      // Kullandığı: pickOne, makeCoin, round, guess.
      open() {
        const coin = makeCoin();
        stage.replaceChildren(coin.node);
        guess(["yazı", "tura"], "Hangi yüz gelecek?", value => round(() => {
          const side = pickOne(["yazı", "tura"]);
          // Parayı turun sonucuna göre döndürür.
          return {mult: side === value ? 2 : 0, label: side === "yazı" ? "Yazı geldi" : "Tura geldi", show: () => coin.flip(side === "yazı" ? "yazi" : "tura")};
        }));
      },
    },
    rulet: {
      name: "rulet", title: "Rulet",
      info: "Bir sayı, renk veya grup seç. Tek sayı 36, sıralar ve düzineler 3, diğerleri 2 kat öder.",
      // Rulet çarkını, topunu ve bahis alanını kurar.
      // Kullandığı: below, ticks, move, round, asCommand, slice.
      open() {
        const step = 360 / 37, fill = {"kırmızı": "#d61f4e", "siyah": "#141a29", "yeşil": "#00a86b"};
        const disc = h("svg:g", {class: "disc"}, ...rules.WHEEL.flatMap((n, i) => {
          const mid = i * step;
          return [h("svg:path", {d: slice(94, mid - step / 2, mid + step / 2), fill: fill[rules.color(n)]}),
            h("svg:text", {transform: `rotate(${mid}) translate(0 -82)`}, String(n))];
        }), h("svg:circle", {r: 62, class: "bowl"}), h("svg:path", {class: "spokes", d: "M-40 0H40M0-40V40"}), h("svg:circle", {r: 12, class: "hub"}));
        const ball = h("svg:g", {class: "disc"}, h("svg:circle", {cy: -69, r: 4.5, class: "ball"}));
        const svg = h("svg:svg", {viewBox: "-104 -104 208 208", class: "wheel", role: "img", "aria-label": "Rulet çarkı"}, h("svg:circle", {r: 100, class: "rim"}), h("svg:circle", {r: 100, class: "bulbs", pathLength: 80}), disc, ball);
        const board = h("div", {class: "board", role: "group", "aria-label": "Rulet masası"});
        const buttons = [], numbers = [];
        // Bahis alanındaki tek seçeneği kurar.
        // Çağıran: open.
        // Kullandığı: asCommand.
        const cell = (value, label, cls) => {
          // Seçilen bahsi ve kapsadığı sayıları işaretler, bahsi çevirme düğmesine yazar.
          // Kullandığı: asCommand.
          const node = h("button", {type: "button", class: cls, "aria-pressed": "false", onclick: () => {
            pick = value; buttons.forEach(b => b.setAttribute("aria-pressed", String(b === node)));
            numbers.forEach((b, n) => b.classList.toggle("covered", rules.roulette(value, n) > 0));
            go.textContent = `Çevir · ${label}`; asCommand();
          }}, label);
          buttons.push(node);
          return node;
        };
        board.append(numbers[0] = cell("0", "0", "n0 yeşil"));
        for (const [row, name] of [[3, "Üst sıra"], [2, "Orta sıra"], [1, "Alt sıra"]]) {
          for (let c = 0; c < 12; c++) { const n = c * 3 + row; board.append(numbers[n] = cell(String(n), String(n), rules.color(n))); }
          board.append(cell(name, name, "side"));
        }
        for (const name of ["1–12", "13–24", "25–36"]) board.append(cell(name, name, "dozen"));
        for (const [name, label] of [["1–18"], ["Çift"], ["kırmızı", "Kırmızı"], ["siyah", "Siyah"], ["Tek"], ["19–36"]]) board.append(cell(name, label || name, "half " + name));
        stage.replaceChildren(svg);
        let a = 0, b = 0;
        // Rastgele sayıyı seçip rulet turunu başlatır.
        // Kullandığı: below, ticks, move, round.
        const go = h("button", {type: "button", class: "play", id: "go", onclick: () => round(() => {
          const n = below(37), index = rules.WHEEL.indexOf(n), value = pick;
          return {
            mult: rules.roulette(value, n), label: `${n} ${rules.color(n)}`,
            // Çarkı ve topu, seçilen sayıda buluşacak biçimde döndürür.
            // Kullandığı: below, ticks, move.
            async show() {
              const rest = below(360), from = [a, b];
              a = Math.floor(a / 360) * 360 - 1080 - rest;
              b = Math.ceil(b / 360) * 360 + 2160 + ((index * step - rest) % 360 + 360) % 360;
              ticks(24, 3400);
              await Promise.all([
                move(disc, [{transform: `rotate(${from[0]}deg)`}, {transform: `rotate(${a}deg)`}], {duration: 3600}),
                move(ball, [{transform: `rotate(${from[1]}deg)`}, {transform: `rotate(${b}deg)`}], {duration: 3600}),
              ]);
            },
          };
        })}, "");
        choices.replaceChildren(h("div", {class: "scroll", tabindex: "0", role: "region", "aria-label": "Bahis alanı"}, board), h("div", {class: "row"}, go));
        buttons.find(node => node.textContent === "Kırmızı").click();
      },
    },
    blackjack: {
      name: "blackjack", title: "Blackjack",
      info: "21’e yaklaş ama geçme. Masa 17’ye kadar kart çeker. Kazanırsan bahis ikiye katlanır, eşitlikte geri gelir.",
      // Blackjack masasını kurar ve yarım kalan eli geri getirir.
      // Kullandığı: deck, save, tone, wallet, tell, take ve 4 yer daha.
      open() {
        // İki eli çizer. El bitene kadar masanın ikinci kartını kapalı tutar.
        // Çağıran: finish, act, open.
        // Kullandığı: card.
        const draw = (hand, done) => {
          const shown = done ? hand.dealer : hand.dealer.slice(0, 1);
          stage.replaceChildren(h("div", {class: "hands"},
            h("p", {}, "Masa ", h("b", {}, rules.score(shown) + (done ? "" : " + ?"))),
            h("div", {class: "hand"}, ...shown.map((c, i) => card(c, i)), done ? null : card("?♠", 1, true)),
            h("p", {}, "Sen ", h("b", {}, String(rules.score(hand.player)))),
            h("div", {class: "hand"}, ...hand.player.map((c, i) => card(c, i)))));
        };
        // Biten eli kaydeder, kartları açar ve sonucu yazar.
        // Çağıran: act.
        // Kullandığı: settle, announce, draw, idle.
        const finish = (hand, payout) => {
          const p = rules.score(hand.player), d = rules.score(hand.dealer);
          const label = p > 21 ? `${p} ile battın` : d > 21 ? `Masa ${d} ile battı` : `Sen ${p}, masa ${d}`;
          delete state.hands.blackjack;
          settle(hand.stake, payout, label); draw(hand, true); idle(); announce(hand.stake, payout, label);
        };
        // Oyuncunun hamlesini uygular, el bittiyse sonuca geçer.
        // Çağıran: onclick, idle.
        // Kullandığı: save, tone, wallet, draw, finish, playing.
        const act = action => {
          const hand = state.hands.blackjack, payout = rules.hand(hand, action);
          tone(420, .05);
          if (payout !== null) return finish(hand, payout);
          save(); wallet(); draw(hand, false); playing();
        };
        // Süren el için kart çekme ve durma düğmelerini gösterir.
        // Çağıran: act, open.
        // Kullandığı: act.
        const playing = () => {
          choices.replaceChildren(h("div", {class: "row"},
            // Oyuncuya bir kart daha verir.
            // Kullandığı: act.
            h("button", {type: "button", class: "play", id: "hit", onclick: () => act("kart")}, "Kart çek"),
            // Oyuncunun kart çekmesini bitirir ve sırayı masaya verir.
            // Kullandığı: act.
            h("button", {type: "button", class: "play alt", onclick: () => act("dur")}, "Dur")));
          $("#hit").focus({preventScroll: true});
        };
        // Yeni el düğmesini kurar ve ilk kartları dağıtır.
        // Çağıran: finish, open.
        // Kullandığı: deck, tell, take, single, act.
        const idle = () => {
          single("Kartları dağıt", () => {
            if (busy || !take()) return;
            const cards = deck(["A", "2", "3", "4", "5", "6", "7", "8", "9", "10", "J", "Q", "K"]);
            state.hands.blackjack = {stake: state.stake, player: cards.splice(0, 2), dealer: cards.splice(0, 2), deck: cards};
            tell(""); act("başla");
          });
        };
        const saved = state.hands.blackjack;
        if (saved) { draw(saved, false); playing(); tell("Yarım kalan elin masada duruyor."); }
        else { stage.replaceChildren(h("div", {class: "hands"}, h("p", {}, "Masa"), h("div", {class: "hand"}, card("K♠"), card("?♠", 1, true)), h("p", {}, "Sen"), h("div", {class: "hand"}, card("A♥"), card("9♣", 1)))); idle(); }
      },
    },
    slot: {
      name: "slot", title: "Slot",
      info: "Üç aynı sembol 10 kat öder. İki aynı sembol bahsini geri verir.",
      // Slot makarasını kurar ve üç sembolü birbirinden bağımsız seçer.
      // Kullandığı: pickOne, tone, ticks, move, round, single.
      open() {
        const names = {A: "çay", B: "simit", C: "nazar", D: "coin", E: "zar"};
        // Verilen harfin slot sembolünü çizer.
        // Çağıran: open, show.
        const symbol = key => h("svg:svg", {viewBox: "0 0 64 64", "aria-hidden": "true"}, h("svg:use", {href: "#s-" + key}));
        const reels = [..."ACD"].map(key => h("div", {class: "reel"}, h("div", {class: "strip"}, symbol(key))));
        let last = [..."ACD"];
        const box = h("div", {class: "slot", role: "img", "aria-label": "Üç makara"}, ...reels);
        stage.replaceChildren(box);
        single("Kolu çek", () => round(() => {
          const keys = [0, 1, 2].map(() => pickOne([..."ABCDE"])), mult = rules.slot(keys);
          return {
            mult, label: keys.map(k => names[k]).join(", "),
            // Makaraları sırayla durdurur ve seçilen sembolleri gösterir.
            // Kullandığı: pickOne, tone, ticks, move, symbol.
            async show() {
              ticks(16, 1700);
              await Promise.all(reels.map(async (reel, i) => {
                const strip = reel.firstChild, run = 14 + i * 5;
                strip.replaceChildren(...[keys[i], ...Array.from({length: run - 1}, () => pickOne([..."ABCDE"])), last[i]].map(symbol));
                const size = 100 / (run + 1);
                await move(strip, [{transform: `translateY(-${size * run}%)`}, {transform: "translateY(0)"}], {duration: 1100 + i * 380, easing: "cubic-bezier(.2,.6,.2,1.02)"});
                strip.replaceChildren(symbol(keys[i])); strip.style.transform = "";
                tone(300 + i * 80, .07);
              }));
              last = keys;
              box.setAttribute("aria-label", keys.map(k => names[k]).join(", "));
            },
          };
        }));
      },
    },
    çark: {
      name: "çark", title: "Çark",
      info: "Sekiz dilim var: bir tane 4×, bir tane 2×, iki tane 1×, dört tane 0×. İbrenin durduğu dilim bahsini çarpar.",
      // Sekiz dilimli çarkı ve çevirme düğmesini kurar.
      // Kullandığı: below, ticks, move, round, single, slice.
      open() {
        const fill = ["#141a29", "#0b6f8f", "#c21f72", "", "#b07a00"];
        const disc = h("svg:g", {class: "disc"}, ...rules.PRIZES.flatMap((prize, i) => [
          h("svg:path", {d: slice(94, i * 45 - 22.5, i * 45 + 22.5), fill: fill[prize], class: "wedge"}),
          h("svg:text", {class: "prize", transform: `rotate(${i * 45}) translate(0 -64)`}, prize + "×")]), h("svg:circle", {r: 16, class: "hub"}));
        stage.replaceChildren(h("svg:svg", {viewBox: "-104 -104 208 208", class: "wheel", role: "img", "aria-label": "Çarpan çarkı"}, h("svg:circle", {r: 100, class: "rim"}), h("svg:circle", {r: 100, class: "bulbs", pathLength: 80}), disc, h("svg:path", {class: "pin", d: "M-9-104H9L0-80Z"})));
        let a = 0;
        single("Çarkı çevir", () => round(() => {
          const index = below(8), mult = rules.PRIZES[index];
          return {
            mult, label: `${mult}× dilimi`,
            // Çarkı seçilen dilimin içinde durdurur. Küçük sapma her durağın aynı görünmesini
            // önler.
            // Kullandığı: below, ticks, move.
            async show() {
              const from = a;
              a = Math.ceil(a / 360) * 360 + 1800 - index * 45 + below(31) - 15;
              ticks(26, 3000);
              await move(disc, [{transform: `rotate(${from}deg)`}, {transform: `rotate(${a}deg)`}], {duration: 3200});
            },
          };
        }));
      },
    },
    poker: {
      name: "poker", title: "Poker",
      info: "Beş kart al, istediklerini bir kez değiştir. Ödemeyi elin belirler.",
      // Poker masasını kurar ve yarım kalan eli geri getirir.
      // Kullandığı: deck, save, tone, wallet, tell, take ve 4 yer daha.
      open() {
        const TABLE = [["Sıralı renk", 50], ["Kare", 25], ["Ful", 12], ["Renk", 8], ["Kent", 6], ["Üçlü", 4], ["İki çift", 3], ["Çift", 1]];
        const swap = new Set();
        // Kartları ve ödeme tablosunu çizer.
        // Çağıran: finish, playing, open.
        // Kullandığı: card, label.
        const draw = (cards, open, best) => stage.replaceChildren(h("div", {class: "hands"},
          h("div", {class: "hand five"}, ...cards.map((c, i) => open
            // Kartı değiştirileceklere ekler veya çıkarır.
            // Kullandığı: label.
            ? h("button", {type: "button", class: "swap", "aria-pressed": "false", onclick: e => {
                const on = !swap.has(i);
                on ? swap.add(i) : swap.delete(i);
                e.currentTarget.setAttribute("aria-pressed", String(on)); label();
              }}, card(c, i)) : card(c, i))),
          h("ul", {class: "pays"}, ...TABLE.map(([name, mult]) => h("li", {class: name === best ? "on" : ""}, name, h("b", {}, mult + "×"))))));
        // Düğmede kaç kartın değiştirileceğini yazar.
        // Çağıran: onclick, playing.
        const label = () => { $("#go").textContent = swap.size ? `${swap.size} kartı değiştir` : "Eli koru"; };
        // Seçilen kartları değiştirir, elin değerini hesaplar ve turu bitirir.
        // Çağıran: playing.
        // Kullandığı: settle, announce, draw, idle.
        const finish = () => {
          const hand = state.hands.poker;
          for (const i of swap) hand.player[i] = hand.deck.pop();
          const [name, mult] = rules.poker(hand.player);
          delete state.hands.poker;
          settle(hand.stake, hand.stake * mult, name); draw(hand.player, false, name); idle(); announce(hand.stake, hand.stake * mult, name);
        };
        // Kart değiştirme aşamasını başlatır.
        // Çağıran: idle, open.
        // Kullandığı: tell, single, draw, label, finish.
        const playing = () => {
          swap.clear(); draw(state.hands.poker.player, true, rules.poker(state.hands.poker.player)[0]);
          single("", finish); label(); tell("Değiştirmek istediğin kartlara dokun.");
        };
        // Yeni poker elini dağıtma düğmesini kurar.
        // Çağıran: finish, open.
        // Kullandığı: deck, save, tone, wallet, take, single ve 1 yer daha.
        const idle = () => single("Kartları dağıt", () => {
          if (busy || !take()) return;
          const cards = deck([..."23456789TJQKA"]);
          state.hands.poker = {stake: state.stake, player: cards.splice(0, 5), deck: cards};
          save(); wallet(); tone(420, .05); playing(); $("#go").focus({preventScroll: true});
        });
        if (state.hands.poker) playing();
        else { draw(["T♥", "J♥", "Q♥", "K♥", "A♥"], false, ""); idle(); }
      },
    },
  };

  // Seçilen oyun masasını açar. Süren tur bitmeden masa değiştirilemez.
  // Çağıran: sayfa açılışı.
  // Kullandığı: wallet, tell, asCommand.
  function open(key) {
    if (busy || !Object.hasOwn(games, key)) return;
    current = key; pick = null; tell("");
    for (const tab of document.querySelectorAll("#tables button")) tab.setAttribute("aria-pressed", String(tab.dataset.table === key));
    // Dar ekranda sekmeler yana kayar. Seçili masa görünür kalsın, sayfa yerinden oynamasın.
    const strip = $("#tables"), active = strip.querySelector("[aria-pressed=true]");
    strip.scrollLeft = active.offsetLeft - strip.offsetLeft - (strip.clientWidth - active.offsetWidth) / 2;
    stage.dataset.game = key;
    $("#gameTitle").textContent = games[key].title;
    $("#gameInfo").textContent = games[key].info;
    games[key].open(); asCommand(); wallet();
  }

  // Bahsi 1 ile 100000 arasında tutup saklar.
  // Çağıran: onclick, sayfa açılışı.
  // Kullandığı: save, wallet, asCommand.
  function setStake(value) {
    state.stake = Math.min(100000, Math.max(1, Math.trunc(value) || 1));
    save(); wallet(); asCommand();
  }

  // Hazır bahis miktarını seçer.
  // Kullandığı: setStake.
  $("#chips").append(...CHIPS.map(n => h("button", {type: "button", "data-chip": n, "aria-pressed": "false", "aria-label": n + " coin bahis", onclick: () => setStake(n)}, String(n))));
  $("#stake").addEventListener("change", e => setStake(Number(e.target.value)));
  $("#reset").addEventListener("click", () => { state = {...fresh(), sound: state.sound, stake: state.stake}; save(); open(current); tell(`Cüzdan ${START} coin ile yenilendi.`); });
  $("#sound").addEventListener("click", e => {
    state.sound = !state.sound; save();
    e.currentTarget.setAttribute("aria-pressed", String(state.sound));
    e.currentTarget.textContent = state.sound ? "Ses açık" : "Ses kapalı"; tone(660, .1);
  });
  $("#sound").setAttribute("aria-pressed", String(!!state.sound));
  $("#sound").textContent = state.sound ? "Ses açık" : "Ses kapalı";
  $("#copy").addEventListener("click", async e => {
    const button = e.currentTarget;
    try { await navigator.clipboard.writeText(command.textContent); button.textContent = "Kopyalandı"; }
    catch { getSelection().selectAllChildren(command); button.textContent = "Seçildi, kopyala"; }
    setTimeout(() => { button.textContent = "Kopyala"; }, 1800);
  });
  for (const tab of document.querySelectorAll("#tables button")) tab.addEventListener("click", () => open(tab.dataset.table));
  document.addEventListener("click", e => { const link = e.target.closest("[data-oyun]"); if (link) open(link.dataset.oyun); });
  const wanted = new URLSearchParams(location.search).get("oyun");
  open(wanted === "yazı-tura" || wanted === "yazi-tura" ? "para" : wanted === "cark" ? "çark" : Object.hasOwn(games, wanted) ? wanted : "rulet");
})();
