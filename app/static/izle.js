// Agentlər işləyərkən addımları 2 saniyədən bir yeniləyir. Sual, cavab və ya xəta çıxanda dayanır,
// ona görə vətəndaşın yazdığı ünvan silinmir.
const qutu = document.getElementById("izle");
const link = qutu.dataset.link + location.search;

async function yenile() {
  if (qutu.firstElementChild.dataset.davam !== "1") return;
  try {
    const cavab = await fetch(link, { cache: "no-store" });
    if (cavab.ok) {
      const html = await cavab.text();
      if (html !== yenile.evvelki) qutu.innerHTML = yenile.evvelki = html;
    }
  } catch { /* şəbəkə kəsilib: növbəti dəfə yenidən yoxlanacaq */ }
  setTimeout(yenile, 2000);
}
setTimeout(yenile, 2000);
