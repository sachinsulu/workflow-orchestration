document.addEventListener('DOMContentLoaded', function() {
    if (!window.Sortable) return;
    function message(level, text, reloadLabel) {
        return notifications.show(level, text, {
            id: 'move-message', reloadLabel,
            onDismiss: reloadLabel ? offerReload : undefined,
        });
    }

    function offerReload() {
        // After an unknown result the board stays locked until a fresh GET.
        const link = document.createElement('a');
        link.href = location.href;
        link.textContent = 'Reload the board to check the status and resume dragging.';
        board.before(link);
        link.focus();
    }
    const board = document.querySelector('.kanban-container');
    const lists = Array.from(document.querySelectorAll('.bucket'), bucket =>
        new Sortable(bucket, {
            group: 'shared',
            sort: false,
            onMove: ({dragged, to}) => dragged.dataset.allowed.split(' ').includes(to.dataset.status),
            animation: 150,
            onEnd: saveMove,
        })
    );

    async function saveMove({ item, from, to, oldIndex }) {
        if (from === to) return;
        // Keep counts and cards at their last confirmed positions during scoring.
        from.insertBefore(item, from.children[oldIndex] || null);
        lists.forEach(list => list.option('disabled', true));
        board.setAttribute('aria-busy', 'true');
        message('saving', 'Saving status...');
        try {
            const response = await fetch(item.dataset.updateUrl, {
                method: 'POST',
                body: new URLSearchParams({ status: to.dataset.status, expected_revision: item.dataset.revision }),
                headers: { 'X-CSRFToken': board.dataset.csrfToken, 'HX-Request': 'true' },
                signal: AbortSignal.timeout(30000),
            });
            // Login redirects, rescored priority and paginated history all need a fresh GET.
            if (response.redirected || response.status === 403) {
                window.location.reload();
                return;
            }
            const status = response.headers.get('X-Task-Status');
            const unchanged = response.headers.get('X-Task-Unchanged');
            const confirmedId = unchanged || response.headers.get('X-Task-Saved');
            if (response.ok && confirmedId === item.dataset.taskId && status) {
                notifications.confirmStatus(status, unchanged);
                return;
            }
            const failure = response.headers.get('X-Task-Error');
            if (response.status === 503 && failure) {
                board.removeAttribute('aria-busy');
                message('error', failure);
                lists.forEach(list => list.option('disabled', false));
                return;
            }
            if (response.status === 409) {
                message('error', failure || 'Task changed.', 'Reload board');
                board.removeAttribute('aria-busy');
                return;
            }
            throw new Error('Status update failed');
        } catch {
            board.removeAttribute('aria-busy');
            message('error', 'Could not confirm the move.', 'Refresh the board before trying again.')
                .querySelector('a').focus();
        }
    }
});
