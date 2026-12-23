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
