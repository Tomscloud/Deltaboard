// Texts live in lang/<code>.json. Language: last choice, otherwise the browser's.
const I18n = { lang: "en", texts: {} };

function t(key, vars = {}) {
  return (I18n.texts[key] ?? key).replace(/\{(\w+)\}/g, (_, name) => vars[name]);
}

const num = (value, digits = 0) =>
  value.toLocaleString(I18n.lang, { minimumFractionDigits: digits, maximumFractionDigits: digits, useGrouping: false });

async function loadLanguage(lang) {
  const res = await fetch(`lang/${lang}.json`);
  if (!res.ok) throw new Error(`lang/${lang}.json -> ${res.status}`);
  I18n.texts = await res.json();
  I18n.lang = lang;
  document.documentElement.lang = lang;
  document.querySelectorAll("[data-t]").forEach((el) => (el.textContent = t(el.dataset.t)));
}

function preferredLanguage() {
  const saved = localStorage.getItem("lang");
  if (saved === "de" || saved === "en") return saved;
  return navigator.language.toLowerCase().startsWith("de") ? "de" : "en";
}
