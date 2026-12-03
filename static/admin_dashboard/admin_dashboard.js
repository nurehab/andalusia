// Admin dashboard: bars grow from zero when the page opens.
document.addEventListener('DOMContentLoaded', function () {
    document.querySelectorAll('.bar span').forEach(function (bar) {
        const width = bar.style.width;
        bar.style.width = '0';
        requestAnimationFrame(function () {
            requestAnimationFrame(function () { bar.style.width = width; });
        });
    });
});
