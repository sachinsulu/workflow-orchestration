document.addEventListener('DOMContentLoaded', function() {
    if (!window.Sortable) return;
    const message = document.getElementById('move-message');
    const board = document.querySelector('.kanban-container');
    const lists = Array.from(document.querySelectorAll('.bucket'), bucket =>
        new Sortable(bucket, {
            group: 'shared',
            sort: false,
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
        message.textContent = 'Saving status...';
        try {
            const response = await fetch(item.dataset.updateUrl, {
                method: 'POST',
                body: new URLSearchParams({ status: to.dataset.status, expected_revision: item.dataset.revision }),
                headers: { 'X-CSRFToken': board.dataset.csrfToken, 'HX-Request': 'true' },
                signal: AbortSignal.timeout(30000),
            });
            // Login redirects, rescored priority and paginated history all need a fresh GET.
            if (response.ok || response.status === 403) {
                window.location.reload();
                return;
            }
            const failure = response.headers.get('X-Task-Error');
            if (response.status === 503 && failure) {
                board.removeAttribute('aria-busy');
                message.textContent = failure;
                lists.forEach(list => list.option('disabled', false));
                return;
            }
            if (response.status === 409) {
                message.textContent = failure;
                const link = document.createElement('a');
                link.href = location.href;
                link.textContent = ' Reload board';
                message.append(link);
                board.removeAttribute('aria-busy');
                return;
            }
            throw new Error('Status update failed');
        } catch {
            board.removeAttribute('aria-busy');
            message.textContent = 'Could not confirm the move. ';
            const refresh = document.createElement('a');
            refresh.href = window.location.href;
            refresh.textContent = 'Refresh the board before trying again.';
            message.append(refresh);
            refresh.focus();
        }
    }
});
