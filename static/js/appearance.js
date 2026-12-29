// Resolve the theme before styles load, including on the sign-in page.
(() => {
  const key = 'workflow-appearance';
  const system = matchMedia('(prefers-color-scheme: dark)');
  let preference = 'system';
  let picker;

  function apply(value) {
    preference = ['light', 'dark'].includes(value) ? value : 'system';
    document.documentElement.dataset.bsTheme = preference === 'system'
      ? (system.matches ? 'dark' : 'light') : preference;
    if (picker) picker.value = preference;
  }

  function restore() {
    let value = preference;
    try { value = localStorage.getItem(key); } catch { /* Storage may be disabled. */ }
    apply(value);
  }

  restore();
  system.addEventListener('change', () => apply(preference));
  window.addEventListener('pageshow', restore);
  window.addEventListener('storage', restore);
  document.addEventListener('DOMContentLoaded', () => {
    picker = document.getElementById('appearance');
    if (!picker) return;
    picker.value = preference;
    picker.closest('label').hidden = false;
    picker.addEventListener('change', () => {
      apply(picker.value);
      try { localStorage.setItem(key, preference); } catch { /* Keep this page usable. */ }
    });
  });
})();
