// Keep feedback on the submitting tab, even when the board or list reloads.
window.notifications = (() => {
  const stack = document.querySelector('.notifications');
  const symbols = {success: '✓', error: '!', warning: '!', info: 'i', saving: '…'};

  function show(level, text, {id, reloadLabel, onDismiss} = {}) {
    if (id) document.getElementById(id)?.remove();
    const notice = document.createElement('div');
    notice.className = 'notice';
    notice.dataset.level = level;
    if (id) notice.id = id;
    const symbol = document.createElement('span');
    symbol.className = 'notice-mark';
    symbol.setAttribute('aria-hidden', 'true');
    symbol.textContent = symbols[level] || 'i';
    const body = document.createElement('div');
    body.setAttribute('role', level === 'error' ? 'alert' : 'status');
    notice.append(symbol, body);
    stack.append(notice);
    body.textContent = text;
    if (reloadLabel) {
      const link = document.createElement('a');
      link.href = location.href;
      link.textContent = reloadLabel;
      body.append(link);
    }
    if (level === 'saving') return notice;

    const close = document.createElement('button');
    close.type = 'button';
    close.setAttribute('aria-label', 'Dismiss notification');
    close.textContent = '×';
    notice.append(close);
    let timer;
    let schedule;
    function dismiss() {
      clearTimeout(timer);
      if (schedule) document.removeEventListener('visibilitychange', schedule);
      notice.remove();
      onDismiss?.();
    }
    close.addEventListener('click', dismiss);
    if (level === 'success') {
      schedule = () => {
        clearTimeout(timer);
        if (notice.isConnected && !notice.matches(':hover, :focus-within') && !document.hidden) {
          timer = setTimeout(dismiss, 4000);
        }
      };
      notice.addEventListener('mouseenter', schedule);
      notice.addEventListener('mouseleave', schedule);
      notice.addEventListener('focusin', schedule);
      notice.addEventListener('focusout', () => queueMicrotask(schedule));
      document.addEventListener('visibilitychange', schedule);
      schedule();
    }
    return notice;
  }

  for (const message of [...stack.children]) {
    show(message.dataset.level, message.textContent);
    message.remove();
  }

  function reloadWith(level, text) {
    const feedback = {level, text, user: stack.dataset.user};
    history.replaceState({...history.state, feedback}, '');
    location.reload();
  }

  const {feedback, ...rest} = history.state || {};
  if (feedback) {
    history.replaceState(rest, '');
    if (feedback.user === stack.dataset.user && performance.getEntriesByType('navigation')[0]?.type === 'reload') {
      show(feedback.level, feedback.text);
    }
  }
  window.addEventListener('pagehide', () => stack.replaceChildren());
  function confirmStatus(status, unchanged) {
    if (unchanged) reloadWith('info', 'Task is already in ' + status + '.');
    else reloadWith('success', 'Task moved to ' + status + '.');
  }
  return {show, reloadWith, confirmStatus};
})();
