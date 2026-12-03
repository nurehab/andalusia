// Register page: tell the user right away when the two passwords don't match.
document.addEventListener('DOMContentLoaded', function () {
    const password = document.getElementById('password');
    const confirm = document.getElementById('password_confirm');
    if (!password || !confirm) {
        return;
    }
    function check() {
        confirm.setCustomValidity(confirm.value && confirm.value !== password.value ? 'mismatch' : '');
        confirm.dataset.msg = confirm.validity.customError ? 'كلمتا المرور مش متطابقتين.' : '';
        if (!confirm.dataset.msg) {
            delete confirm.dataset.msg;
        }
    }
    password.addEventListener('input', check);
    confirm.addEventListener('input', check);
});
