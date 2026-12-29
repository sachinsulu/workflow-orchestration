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
