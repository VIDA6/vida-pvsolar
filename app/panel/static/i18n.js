(function () {
  const REGISTRY = [
    { id: "fa", native: "فارسی", dir: "rtl", locale: "fa-IR" },
    { id: "en", native: "English", dir: "ltr", locale: "en" },
  ];
  let pack = { en: {} };
  let current = "en";

  function entry() {
    return REGISTRY.find((item) => item.id === current) || REGISTRY[1];
  }

  function t(key) {
    const local = pack[current] || {};
    if (local[key]) return local[key];
    if (pack.en && pack.en[key]) return pack.en[key];
    return key;
  }

  function apply(root) {
    const scope = root || document;
    scope.querySelectorAll("[data-i18n]").forEach((node) => {
      node.textContent = t(node.getAttribute("data-i18n"));
    });
    const meta = entry();
    document.documentElement.lang = meta.locale;
    document.documentElement.dir = meta.dir;
    document.documentElement.dataset.lang = meta.id;
  }

  function detect() {
    const stored = localStorage.getItem("vida-lang");
    if (stored === "fa" || stored === "en") return stored;
    const prefs = navigator.languages && navigator.languages.length ? navigator.languages : [navigator.language || "en"];
    for (const pref of prefs) {
      const base = String(pref || "").toLowerCase().split("-")[0];
      if (base === "fa") return "fa";
    }
    return "en";
  }

  window.VIDA_I18N = {
    REGISTRY,
    init(data, lang) {
      pack = data || { en: {} };
      current = lang === "fa" ? "fa" : "en";
      apply(document);
    },
    set(lang) {
      if (lang !== "fa" && lang !== "en") return;
      current = lang;
      apply(document);
      document.dispatchEvent(new CustomEvent("vida-lang"));
    },
    t,
    apply,
    detect,
    get id() { return current; },
    locale() { return entry().locale; },
    dir() { return entry().dir; },
  };
})();
