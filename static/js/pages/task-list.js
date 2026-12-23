// Preserve focus across status changes that reorder the current page.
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
  if (xhr.status === 200 && taskId && target.id === 'task-row-' + taskId && status) {
    sessionStorage.setItem(focusKey, JSON.stringify({id: target.id, index: target.sectionRowIndex}));
    notifications.confirmStatus(status, unchanged);
    return;
  }
  const failure = xhr.getResponseHeader('X-Task-Error');
  if (xhr.status === 200 && failure) {
    event.detail.shouldSwap = true;
    notifications.show('error', failure, {id: 'row-feedback'});
    return;
  }
  notifications.reloadWith('error', 'Save unconfirmed. Check the current status before retrying.');
});
