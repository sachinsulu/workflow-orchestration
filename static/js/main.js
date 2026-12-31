document.addEventListener('change', event => {
    if (event.target.matches('select[data-auto-submit]')) {
        event.target.form.requestSubmit();
    }
});

document.addEventListener('submit', event => {
    const question = event.target.dataset.confirm;
    if (question && !window.confirm(question)) {
        event.preventDefault();
    }
}, true);

const menu = document.querySelector('.menu-toggle');
const navigation = document.getElementById('navbarContent');
function toggleMenu(open) {
    menu.setAttribute('aria-expanded', String(open));
    navigation.classList.toggle('is-open', open);
}
menu?.addEventListener('click', () => toggleMenu(!navigation.classList.contains('is-open')));
document.addEventListener('keydown', event => {
    if (event.key === 'Escape' && navigation?.classList.contains('is-open')) {
        toggleMenu(false);
        menu.focus();
    }
});

// Guard drafts only while they differ from the rendered form. Never persist their values.
const draft = document.querySelector('main form[data-task-save], main form[data-draft]');
if (draft) {
    const values = () => new URLSearchParams(new FormData(draft)).toString();
    const initial = values();
    const retained = !!draft.querySelector('.errorlist, [aria-invalid=true]');
    function warn(event) {
        if (!retained && values() === initial) return;
        event.preventDefault();
        event.returnValue = true;
    }
    function guard() { window.addEventListener('beforeunload', warn); }
    draft.addEventListener('input', guard);
    draft.addEventListener('change', guard);
    if (retained) guard();
    draft.addEventListener('submit', event => {
        if (!event.defaultPrevented) window.removeEventListener('beforeunload', warn);
    });
    window.addEventListener('pageshow', event => { if (event.persisted) guard(); });
}


// Search only changes available choices. Selecting an employee remains explicit.
document.addEventListener('input', event => {
    const input = event.target.closest('.people-search input');
    if (!input) return;
    clearTimeout(input.timer);
    input.request?.abort();
    const request = input.request = new AbortController();
    const select = document.getElementById(input.dataset.target);
    const feedback = input.nextElementSibling;
    feedback.textContent = 'Searching...';
    input.timer = setTimeout(async () => {
        try {
            const url = new URL(input.dataset.url, location.origin);
            url.searchParams.set('q', input.value);
            const response = await fetch(url, {signal:request.signal});
            if (!response.ok) throw new Error();
            const {people} = await response.json();
            if (request.signal.aborted) return;
            const keep = [...select.options].filter(o => !o.value || o.value === 'unassigned' || o.selected);
            const ids = new Set(keep.map(o => o.value));
            select.replaceChildren(...keep, ...people.filter(p => !ids.has(String(p.id)))
                .map(p => new Option(p.label, p.id)));
            feedback.textContent = people.length ?
                'Showing up to 25 matches. Choose below.' : 'No matches. Current selection retained.';
        } catch {
            if (!request.signal.aborted) feedback.textContent = 'Search unavailable. Try again.';
        }
    }, 250);
});
document.addEventListener('keydown', event => {
    if (event.key === 'Enter' && event.target.matches('.people-search input')) {
        event.preventDefault();
        document.getElementById(event.target.dataset.target).focus();
    }
});
