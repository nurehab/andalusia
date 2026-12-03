// Admin doctors: filter the table rows while typing.
document.addEventListener('DOMContentLoaded', function () {
    const input = document.getElementById('docFilter');
    if (!input) {
        return;
    }
    input.addEventListener('input', function () {
        const term = input.value.trim();
        document.querySelectorAll('#docTable tbody tr').forEach(function (row) {
            row.hidden = term !== '' && row.dataset.name.indexOf(term) === -1;
        });
    });
});
