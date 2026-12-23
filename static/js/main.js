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
