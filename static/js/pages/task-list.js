// Preserve focus across status changes that reorder the current page.
const focusKey = 'task-list-focus:' + location.href;
const savedFocus = sessionStorage.getItem(focusKey);
if (savedFocus) {
  sessionStorage.removeItem(focusKey);
  const {id, index} = JSON.parse(savedFocus);
  const controls = document.querySelectorAll('tbody select[name=status]');
  const row = document.getElementById(id) || controls[Math.min(index, controls.length - 1)]?.closest('tr');
  // After a member finishes a task the status is locked. Focus its link instead.
  const next = row?.querySelector('select:enabled') || row?.querySelector('.queue-title');
  (next || document.querySelector('[name=q]')).focus();
}

function unconfirmed(event) {
  const form = event.detail.elt.closest('form');
  if (!form) return;
  const text = 'Save unconfirmed. Reload to check the current status before retrying.';
  const warning = document.createElement('div');
  warning.setAttribute('role', 'alert');
  warning.textContent = text;
  form.replaceWith(warning);
  notifications.show('error', text, {id: 'row-feedback', reloadLabel: 'Reload task list'});
}
document.body.addEventListener('htmx:sendError', unconfirmed);
document.body.addEventListener('htmx:timeout', unconfirmed);
document.body.addEventListener('htmx:beforeRequest', event => {
  if (event.detail.target.matches('tr')) {
    notifications.show('saving', 'Saving status...', {id: 'row-feedback'});
  }
});

document.body.addEventListener('htmx:beforeSwap', event => {
  const {xhr, target} = event.detail;
  if (!target.matches('tr')) return;
  event.detail.shouldSwap = false;
  // Never treat a redirected login page as a successful update.
  if (xhr.responseURL && new URL(xhr.responseURL).pathname !== target.querySelector('form').getAttribute('action')) {
    location.reload();
    return;
  }
  const unchanged = xhr.getResponseHeader('X-Task-Unchanged');
  const taskId = unchanged || xhr.getResponseHeader('X-Task-Saved');
  const status = xhr.getResponseHeader('X-Task-Status');
  const failure = xhr.getResponseHeader('X-Task-Error');
  if (xhr.status === 200 && failure && !xhr.getResponseHeader('X-Task-Conflict')) {
    // Keep the original list links and revision after a confirmed rollback.
    const form = target.querySelector('form');
    form.reset();
    let alert = form.parentElement.querySelector('[role=alert]');
    if (!alert) {
      alert = document.createElement('div');
      alert.setAttribute('role', 'alert');
      alert.className = 'text-danger';
      form.before(alert);
    }
    alert.textContent = failure;
    notifications.show('error', failure, {id: 'row-feedback'});
    return;
  }
  if (xhr.status === 200 && (failure || (taskId && target.id === 'task-row-' + taskId && status))) {
    // A stale row may now belong to another group or page.
    const rows = document.querySelectorAll('.queue-table tr[id]');
    sessionStorage.setItem(focusKey, JSON.stringify({id: target.id, index: [...rows].indexOf(target)}));
    if (failure) notifications.reloadWith('error', failure);
    else notifications.confirmStatus(status, unchanged);
    return;
  }
  notifications.reloadWith('error', 'Save unconfirmed. Check the current status before retrying.');
});

document.addEventListener('keydown', event => {
  const menu = event.target.closest('.queue-actions details[open]');
  if (event.key === 'Escape' && menu) {
    menu.open = false;
    menu.querySelector('summary').focus();
  }
});
for (const type of ['click', 'focusin']) {
  document.addEventListener(type, event => {
    const menu = document.querySelector('.queue-actions details[open]');
    if (menu && !menu.contains(event.target)) menu.open = false;
  });
}
