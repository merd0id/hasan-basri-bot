(() => {
  // Botun WordPress içindeki çerçevesini içeriği kadar uzatır. Tarayıcı içeriğe erişemiyorsa
  // sayfanın varsayılan yüksekliğini korur.
  // Çağıran: sayfa açılışı.
  function fit(frame) {
    const doc = frame.contentDocument;
    if (!doc?.body || !window.ResizeObserver) return;
    // İçeriğin son yüksekliğini çerçeveye yazar. Gövde boyutu değiştikçe yeniden çalışır.
    // Çağıran: fit.
    const resize = () => {
      frame.style.height = Math.ceil(doc.body.getBoundingClientRect().height) + "px";
    };
    new ResizeObserver(resize).observe(doc.body);
    resize();
  }
  document.querySelectorAll("iframe.hb-bot-frame").forEach(frame => {
    frame.addEventListener("load", () => fit(frame));
    fit(frame);
  });
})();
