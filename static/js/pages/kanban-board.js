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
    function setup() {
        board = document.querySelector('.kanban-container');
        board.querySelectorAll('.card-moves').forEach(actions => actions.hidden = false);
        lists = window.Sortable ? Array.from(board.querySelectorAll('.bucket'), bucket =>
            new Sortable(bucket, {
                group: 'shared', sort: false, animation: 150,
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

    async function move(item, destination, keyboard) {
        if (board.hasAttribute('aria-busy')) return;
        const id = item.dataset.taskId;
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
                    if (!await refreshTasks('#board-content')) return;
                    lists.forEach(list => list.destroy());
                    setup();
                    announceStatus('move-message', status, unchanged);
                    if (keyboard) {
                        const next = board.querySelector('[data-task-id="' + id + '"] a') ||
                            board.querySelector('#lane-' + destination);
                        next.focus();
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
                lists.forEach(list => list.option('disabled', false));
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
