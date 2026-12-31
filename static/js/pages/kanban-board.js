document.addEventListener('DOMContentLoaded', function() {
    let board, lists;
    function message(level, text, reloadLabel) {
        return notifications.show(level, text, {
            id: 'move-message', reloadLabel,
            onDismiss: reloadLabel ? offerReload : undefined,
        });
    }

    function offerReload() {
        // After an unknown result the board stays locked until a fresh GET.
        const link = document.createElement('a');
        link.href = location.pathname + location.search;
        link.addEventListener('click', event => {
            event.preventDefault();
            location.reload();
        });
        link.textContent = 'Reload the board to check the status and resume dragging.';
        board.before(link);
        link.focus();
    }
    const phone = matchMedia('(max-width:800px)');
    const positions = new Map();
    function laneKey(bucket) {
        const filters = new URLSearchParams(location.search);
        for (const key of [...filters.keys()]) if (key.endsWith('_page')) filters.delete(key);
        filters.sort();
        return ['board', phone.matches ? 'phone' : 'desktop', document.querySelector('.notifications').dataset.user, location.pathname,
            filters.toString(), bucket.id, bucket.dataset.page].join(':');
    }
    function remember() {
        board.querySelectorAll('.bucket').forEach(bucket => {
            if (!bucket.offsetWidth) return;
            const key = laneKey(bucket);
            const offset = phone.matches ? window.scrollY : bucket.scrollTop;
            positions.set(key, offset);
            try { sessionStorage.setItem(key, offset); } catch { /* storage disabled */ }
        });
    }
    function selectLane() {
        const lane = [...board.children].find(el => '#' + el.id === location.hash) ||
            board.querySelector('.lane:has(.task-card)') || board.firstElementChild;
        for (const item of board.children) item.classList.toggle('selected', item === lane);
        for (const link of document.querySelectorAll('.lane-links a')) {
            if (link.hash === '#' + lane.id) link.setAttribute('aria-current', 'page');
            else link.removeAttribute('aria-current');
        }
    }
    function restore() {
        board.querySelectorAll('.bucket').forEach(bucket => {
            const key = laneKey(bucket);
            let offset = positions.get(key);
            try { offset ??= Number(sessionStorage.getItem(key)); } catch { /* storage disabled */ }
            if (!phone.matches) bucket.scrollTop = offset || 0;
            else if (bucket.offsetWidth && offset) window.scrollTo({top: offset, behavior:'instant'});
        });
    }
    window.addEventListener('pagehide', remember);
    window.addEventListener('hashchange', selectLane);
    function setup() {
        board = document.querySelector('.kanban-container');
        board.classList.add('single-lane');
        selectLane();
        board.querySelectorAll('.card-moves').forEach(actions => actions.hidden = false);
        lists = window.Sortable ? Array.from(board.querySelectorAll('.bucket'), bucket =>
            new Sortable(bucket, {
                group: 'shared', sort: false, animation: 150,
                scroll: true, forceAutoScrollFallback: true, scrollSensitivity: 48, scrollSpeed: 12,
                bubbleScroll: false, disabled: phone.matches,
                filter: 'a, button, .locked', preventOnFilter: false,
                onStart: ({item}) => {
                    for (const lane of board.querySelectorAll('.bucket')) {
                        lane.classList.toggle('allowed', lane !== item.parentElement &&
                            item.dataset.allowed.split(' ').includes(lane.dataset.status));
                    }
                },
                onMove: ({dragged, to}) => dragged.dataset.allowed.split(' ').includes(to.dataset.status),
                onEnd: ({item, from, to, oldIndex}) => {
                    board.querySelectorAll('.allowed').forEach(el => el.classList.remove('allowed'));
                    if (from === to) return;
                    from.insertBefore(item, from.children[oldIndex] || null);
                    move(item, to.dataset.status, false);
                },
            })) : [];
        board.addEventListener('click', event => {
            const button = event.target.closest('[data-move]');
            if (button) move(button.closest('.task-card'), button.dataset.move, true);
        });
    }
    setup();
    window.addEventListener('pageshow', () => requestAnimationFrame(restore));
    phone.addEventListener('change', () => {
        lists.forEach(list => list.option('disabled', phone.matches || board.hasAttribute('aria-busy')));
        selectLane();
    });

    async function move(item, destination, keyboard) {
        if (board.hasAttribute('aria-busy')) return;
        const id = item.dataset.taskId;
        const source = item.parentElement.id;
        const index = [...item.parentElement.children].indexOf(item);
        const detail = item.querySelector('a');
        item.classList.add('pending');
        board.querySelectorAll('[data-move]').forEach(el => el.disabled = true);
        lists.forEach(list => list.option('disabled', true));
        board.setAttribute('aria-busy', 'true');
        message('saving', 'Saving status...');
        try {
            const response = await fetch(item.dataset.updateUrl, {
                method: 'POST',
                body: new URLSearchParams({ status: destination, expected_revision: item.dataset.revision }),
                headers: { 'X-CSRFToken': board.dataset.csrfToken, 'HX-Request': 'true' },
                signal: AbortSignal.timeout(30000),
            });

            if (response.redirected || response.status === 403) {
                window.location.reload();
                return;
            }
            const status = response.headers.get('X-Task-Status');
            const unchanged = response.headers.get('X-Task-Unchanged');
            const confirmedId = unchanged || response.headers.get('X-Task-Saved');
            if (response.ok && confirmedId === item.dataset.taskId && status) {
                try {
                    remember();
                    if (!await refreshTasks('#board-content')) return;
                    lists.forEach(list => list.destroy());
                    setup();
                    const last = document.getElementById('last-move');
                    last.href = detail.href;
                    last.hidden = false;
                    last.textContent = 'View moved task: ' + detail.textContent;
                    announceStatus('move-message', status, unchanged);
                    restore();
                    if (keyboard) {
                        const remaining = document.getElementById(source).children;
                        const next = remaining[Math.min(index, remaining.length - 1)]?.querySelector('a');
                        (next || last).focus({preventScroll:true});
                    }
                } catch {
                    message('error', 'Status confirmed. Board refresh failed.', 'Reload board');
                }
                return;
            }
            const failure = response.headers.get('X-Task-Error');
            if (response.status === 503 && failure) {
                board.removeAttribute('aria-busy');
                item.classList.remove('pending');
                board.querySelectorAll('[data-move]').forEach(el => el.disabled = false);
                message('error', failure);
                lists.forEach(list => list.option('disabled', phone.matches));
                return;
            }
            if (response.status === 409) {
                item.classList.remove('pending');
                message('error', failure || 'Task changed.', 'Reload board');
                return;
            }
            throw new Error('Status update failed');
        } catch {
            item.classList.remove('pending');
            message('error', 'Could not confirm the move.', 'Refresh the board before trying again.')
                .querySelector('a').focus();
        }
    }
});
