// Progressive enhancement: the Share button is hidden until this runs. It opens the browser's share sheet where there
// is one and copies the page link otherwise; heading anchors also copy their link on click.
(() => {
  const button = document.getElementById("share");
  const url = () => location.origin + location.pathname;
  const done = (text) => {
    if (button) {
      const label = button.dataset.label ?? button.textContent;
      button.dataset.label = label;
      button.textContent = text;
      setTimeout(() => {
        button.textContent = label;
      }, 2000);
    }
  };
  const copy = (link) =>
    navigator.clipboard ? navigator.clipboard.writeText(link).then(() => done("Link copied")) : Promise.resolve();
  if (button) {
    button.hidden = false;
    button.addEventListener("click", () => {
      if (navigator.share) {
        navigator.share({ title: document.title, url: url() }).catch(() => undefined);
      } else {
        copy(url()).catch(() => done("Copy failed"));
      }
    });
  }
  for (const anchor of document.querySelectorAll("a.anchor")) {
    anchor.addEventListener("click", () => {
      if (navigator.clipboard) {
        navigator.clipboard.writeText(url() + anchor.getAttribute("href")).catch(() => undefined);
      }
    });
  }
})();
