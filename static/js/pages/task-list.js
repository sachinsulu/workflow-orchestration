document.body.addEventListener('htmx:sendError', event => {
  const form = event.detail.elt.closest('form');
  if (!form) return;
  const warning = document.createElement('div');
  warning.setAttribute('role', 'alert');
  warning.textContent = 'Save unconfirmed. Reload to check the current status before retrying.';
  form.replaceWith(warning);
});
// Re-query the current page after scoring, including changes to sort keys.
const focusKey = 'task-list-focus:' + location.href;
const savedFocus = sessionStorage.getItem(focusKey);
if (savedFocus) {
  sessionStorage.removeItem(focusKey);
  const {id, index} = JSON.parse(savedFocus);
  const controls = document.querySelectorAll('tbody select[name=status]');
  const next = document.getElementById(id)?.querySelector('select') ||
               controls[Math.min(index, controls.length - 1)] || document.querySelector('[name=q]');
  next.focus();
}
// Never swap a redirected login page into a table row.
document.body.addEventListener('htmx:beforeSwap', event => {
  const { xhr, target } = event.detail;
  if (target.matches('tr') && xhr.getResponseHeader('X-Task-Saved')) {
    event.detail.shouldSwap = false;
    sessionStorage.setItem(focusKey, JSON.stringify({id: target.id, index: target.sectionRowIndex}));
    window.location.reload();
    return;
  }
  if (target.matches('tr') && (xhr.status >= 400 || !xhr.responseURL ||
      new URL(xhr.responseURL).pathname !== target.querySelector("form").getAttribute("action"))) {
    event.detail.shouldSwap = false;
    window.location.reload();
  }
});
