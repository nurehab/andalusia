// Medical file: print button.
document.addEventListener('DOMContentLoaded', function () {
    const button = document.getElementById('printFile');
    if (button) {
        button.addEventListener('click', function () { window.print(); });
    }
});
