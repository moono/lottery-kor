// Apply the saved/browser theme before styles and page content are painted.
(() => {
  const storageKey = "lotto-lab-color-mode";
  const modes = new Set(["system", "light", "dark"]);
  const media = window.matchMedia("(prefers-color-scheme: dark)");
  const root = document.documentElement;

  function readMode() {
    try {
      const saved = localStorage.getItem(storageKey);
      return modes.has(saved) ? saved : "system";
    } catch {
      return "system";
    }
  }

  let mode = readMode();

  function apply() {
    const theme = mode === "system" ? (media.matches ? "dark" : "light") : mode;
    const previous = root.dataset.theme;
    root.dataset.colorMode = mode;
    root.dataset.theme = theme;
    document.querySelector('meta[name="theme-color"]').content =
      theme === "dark" ? "#0f171d" : "#f5f6f8";
    document.querySelectorAll("button[data-color-mode]").forEach((button) => {
      button.setAttribute(
        "aria-pressed",
        String(button.dataset.colorMode === mode),
      );
      if (button.dataset.colorMode === "system") {
        button.setAttribute(
          "aria-label",
          `브라우저 설정 따르기 (현재 ${theme === "dark" ? "다크" : "라이트"})`,
        );
      }
    });
    if (previous !== theme) {
      window.dispatchEvent(
        new CustomEvent("lotto:themechange", { detail: { theme, mode } }),
      );
    }
  }

  apply();
  media.addEventListener("change", () => {
    if (mode === "system") apply();
  });
  window.addEventListener("storage", (event) => {
    if (event.key === storageKey || event.key === null) {
      mode = readMode();
      apply();
    }
  });
  document.addEventListener(
    "DOMContentLoaded",
    () => {
      apply();
      document.querySelectorAll("button[data-color-mode]").forEach((button) => {
        button.addEventListener("click", () => {
          mode = button.dataset.colorMode;
          try {
            if (mode === "system") localStorage.removeItem(storageKey);
            else localStorage.setItem(storageKey, mode);
          } catch {
            // Theme switching still works when browser storage is unavailable.
          }
          apply();
        });
      });
    },
    { once: true },
  );
})();
