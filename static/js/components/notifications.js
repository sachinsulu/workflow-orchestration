// Keep transient feedback on the submitting tab.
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
      link.href = location.pathname + location.search;
      link.addEventListener('click', event => {
        event.preventDefault();
        location.reload();
      });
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

  const invalid = document.querySelector('main [aria-invalid="true"]');
  if (invalid) {
    invalid.style.scrollMarginTop = (stack.offsetHeight + 24) + 'px';
    invalid.focus();
  }
  else {
    const summary = document.querySelector('main .errorlist.nonfield');
    if (summary) {
      summary.tabIndex = -1;
      summary.focus();
    }
  }
  return {show};
})();
