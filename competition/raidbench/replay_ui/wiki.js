// Predecoded local bitmaps. The only image source used during playback is embedded data.
const wikiCatalog = __WIKI_ART__;
const wikiImages = new Map();
function fitWiki(c, kind, centerX, bottom, maxW, maxH) {
  const image = wikiImages.get(kind);
  if (!image) return false;
  const scale = Math.min(maxW / image.naturalWidth, maxH / image.naturalHeight);
  const width = image.naturalWidth * scale, height = image.naturalHeight * scale;
  c.drawImage(image, centerX - width / 2, bottom - height, width, height);
  return true;
}
function loadWikiArt() {
  if (typeof Image === "undefined" || !Object.keys(wikiCatalog).length) return;
  const credit = el("artCredits"), list = el("artList");
  credit.hidden = false;
  let repaint = false;
  const decoded = () => {
    if (repaint) return;
    repaint = true;
    requestAnimationFrame(() => {
      repaint = false;
      paint(frames[index].observation, frames[index - 1]?.observation, false);
    });
  };
  for (const [kind, entry] of Object.entries(wikiCatalog)) {
    const li = append(list, "li"), link = append(li, "a", null, title(kind));
    link.href = entry.page;
    link.target = "_blank";
    link.rel = "noopener noreferrer";
    append(li, "span", "art-variant", entry.variant);
    for (const src of entry.layers || []) {
      const extra = append(li, "a", null, src.variant);
      extra.href = src.page;
      extra.target = "_blank";
      extra.rel = "noopener noreferrer";
    }
    const image = new Image();
    image.onload = () => { wikiImages.set(kind, image); decoded(); };
    image.src = entry.data;
  }
}
