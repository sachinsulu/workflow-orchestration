// Preserve the clicked submitter's name and value for Django admin.
document.addEventListener('submit', event => {
  const form = event.target;
  if (!form.matches('[data-task-save], #task_form') || event.defaultPrevented) return;
  if (form.hasAttribute('aria-busy')) {
    event.preventDefault();
    return;
  }
  form.setAttribute('aria-busy', 'true');
  const status = document.createElement('div');
  status.setAttribute('role', 'status');
  status.textContent = 'Saving...';
  status.dataset.saveFeedback = '';
  if (event.submitter) event.submitter.after(status);
  else form.append(status);
  form.querySelectorAll('[type=submit]').forEach(button => button.setAttribute('aria-disabled', 'true'));
});
window.addEventListener('pageshow', () => {
  document.querySelectorAll('[data-save-feedback]').forEach(status => {
    const form = status.closest('form');
    form.removeAttribute('aria-busy');
    form.querySelectorAll('[type=submit]').forEach(button => button.removeAttribute('aria-disabled'));
    status.remove();
  });
});
