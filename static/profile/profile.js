// Profile page: the current password is only needed when a new one is typed.
document.addEventListener('DOMContentLoaded', function () {
    const current = document.getElementById('current_password');
    const fresh = document.getElementById('new_password');
    if (!current || !fresh) {
        return;
    }
    fresh.addEventListener('input', function () {
        current.required = fresh.value.length > 0;
    });
});
