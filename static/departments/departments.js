// Departments page: filter the tiles while typing.
document.addEventListener('DOMContentLoaded', function () {
    const input = document.getElementById('deptFilter');
    const tiles = document.querySelectorAll('#deptGrid .dept-tile');
    const none = document.getElementById('deptNone');
    if (!input) {
        return;
    }
    input.addEventListener('input', function () {
        const term = input.value.trim();
        let shown = 0;
        tiles.forEach(function (tile) {
            const match = !term || tile.dataset.name.indexOf(term) !== -1;
            tile.hidden = !match;
            shown += match ? 1 : 0;
        });
        if (none) {
            none.hidden = shown !== 0;
        }
    });
});
