// A status change can reorder every page and change other tasks' priorities.
// Read the same scoped URL once, without replacing the current document.
async function refreshTasks(selector, url = location.href, signal = AbortSignal.timeout(30000)) {
  const response = await fetch(url, {cache: 'no-store', signal, headers: {'X-Task-Results': '1'}});
  if (response.redirected || response.status === 403) {
    location.reload();
    return null;
  }
  if (!response.ok) throw new Error('Refresh failed');
  const doc = new DOMParser().parseFromString(await response.text(), 'text/html');
  signal.throwIfAborted();
  const next = doc.querySelector(selector);
  if (!next || response.headers.get('X-Task-User') !== document.querySelector('.notifications').dataset.user) {
    throw new Error('Unexpected view');
  }
  const {scrollX, scrollY} = window;
  document.querySelector(selector).replaceWith(next);
  window.scrollTo(scrollX, scrollY);
  return next;
}

function announceStatus(id, status, unchanged) {
  notifications.show(unchanged ? 'info' : 'success',
    (unchanged ? 'Task is already in ' : 'Task moved to ') + status + '.', {id});
}
