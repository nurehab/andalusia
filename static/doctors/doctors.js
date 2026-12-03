// Doctors page: changing the department filter runs the search right away.
document.addEventListener('DOMContentLoaded', function () {
    const select = document.querySelector('[data-autosubmit]');
    if (select) {
        select.addEventListener('change', function () { select.form.submit(); });
    }
});
