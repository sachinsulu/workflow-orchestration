let updating = false;
let pendingRead;
let currentSearch = location.search;

// Keep search, owner, sorting and pagination shareable. Never replay a status POST.
async function showQueue(url, focusName, push) {
  if (updating) {
    if (!push) location.reload();
    return;
  }
  pendingRead?.abort();
  const read = new AbortController();
  pendingRead = read;
  const queue = document.querySelector('.queue');
  queue.setAttribute('aria-busy', 'true');
  queue.inert = true;
  const timeout = setTimeout(() => read.abort(), 30000);
  try {
    const next = await refreshTasks('.queue', url, read.signal);
    if (!next) return;
    htmx.process(next);
    if (push) history.pushState(null, '', url);
    currentSearch = url.search;
    const control = next.querySelector('.queue-tools').elements.namedItem(focusName);
    (control || next.querySelector('h1')).focus();
  } catch {
    // Fall back to a normal GET if this is still the requested view.
    if (pendingRead === read) location.assign(url);
  } finally {
    clearTimeout(timeout);
    if (pendingRead === read) pendingRead = null;
  }
}

document.addEventListener('submit', event => {
  if (!event.target.matches('.queue-tools') || !window.htmx) return;
  event.preventDefault();
  const url = new URL(location.pathname, location.origin);
  url.search = new URLSearchParams(new FormData(event.target));
  showQueue(url, document.activeElement.name || 'q', true);
});

document.addEventListener('click', event => {
  const link = event.target.closest('.queue .pagination-links a, .queue-tools a');
  if (!link || event.defaultPrevented || event.button !== 0 || event.ctrlKey || event.metaKey ||
      event.shiftKey || event.altKey || !window.htmx) return;
  event.preventDefault();
  showQueue(new URL(link.href), '', true);
});

window.addEventListener('popstate', () => {
  if (location.search !== currentSearch || pendingRead) showQueue(new URL(location.href), '', false);
});

function unconfirmed(event) {
  const form = event.detail.elt.closest('form');
  if (!form) return;
  updating = false;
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
    if (updating || pendingRead) {
      event.preventDefault();
      event.detail.elt.reset();
      return;
    }
    updating = true;
    notifications.show('saving', 'Saving status...', {id: 'row-feedback'});
  }
});

document.body.addEventListener('htmx:beforeSwap', event => {
  const {xhr, target} = event.detail;
  if (!target.matches('tr')) return;
  event.detail.shouldSwap = false;
  // Never treat a redirected login page as a successful update.
  if (xhr.responseURL && new URL(xhr.responseURL).pathname !== new URL(target.querySelector('form').action).pathname) {
    location.reload();
    return;
  }
  const unchanged = xhr.getResponseHeader('X-Task-Unchanged');
  const taskId = unchanged || xhr.getResponseHeader('X-Task-Saved');
  const status = xhr.getResponseHeader('X-Task-Status');
  const failure = xhr.getResponseHeader('X-Task-Error');
  if (xhr.status === 200 && failure && !xhr.getResponseHeader('X-Task-Conflict')) {
    updating = false;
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
    reconcile(target.id, [...rows].indexOf(target), failure, status, unchanged);
    return;
  }
  unconfirmed(event);
});

async function reconcile(id, index, failure, status, unchanged) {
  const queue = document.querySelector('.queue');
  const search = queue.querySelector('[name=q]');
  const draft = search.value;
  const editing = document.activeElement === search;
  const range = [search.selectionStart, search.selectionEnd];
  queue.inert = true;
  try {
    const next = await refreshTasks('.queue');
    if (!next) return;
    htmx.process(next);
    const input = next.querySelector('[name=q]');
    input.value = draft;
    input.setSelectionRange(...range);
    const rows = next.querySelectorAll('.queue-table tr[id]');
    const row = document.getElementById(id) || rows[Math.min(index, rows.length - 1)];
    const control = row?.querySelector('select:enabled') || row?.querySelector('.queue-title');
    (editing ? input : control || input).focus({preventScroll:true});
    if (failure) notifications.show('error', failure, {id:'row-feedback'});
    else announceStatus('row-feedback', status, unchanged);
    updating = false;
  } catch {
    notifications.show('error', failure || 'Status confirmed. List refresh failed.', {
      id:'row-feedback', reloadLabel:'Reload task list',
      onDismiss: () => {
        const retry = document.createElement('button');
        retry.className = 'btn btn-outline-secondary';
        retry.textContent = 'Reload task list';
        retry.onclick = () => location.reload();
        queue.before(retry);
        retry.focus();
      },
    });
  }
}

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
