(() => {
  function fit(frame) {
    const doc = frame.contentDocument;
    if (!doc?.body || !window.ResizeObserver) return;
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
