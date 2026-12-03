// Landing page: count the numbers up when the stats strip scrolls into view.
document.addEventListener('DOMContentLoaded', function () {
    const numbers = document.querySelectorAll('[data-count]');
    if (!numbers.length || !('IntersectionObserver' in window)) {
        return;
    }
    const observer = new IntersectionObserver(function (entries) {
        entries.forEach(function (entry) {
            if (!entry.isIntersecting) {
                return;
            }
            const element = entry.target;
            const target = parseInt(element.dataset.count, 10) || 0;
            const start = performance.now();
            function step(now) {
                const progress = Math.min((now - start) / 1200, 1);
                element.textContent = Math.round(target * (1 - Math.pow(1 - progress, 3)));
                if (progress < 1) {
                    requestAnimationFrame(step);
                }
            }
            requestAnimationFrame(step);
            observer.unobserve(element);
        });
    }, { threshold: .6 });
    numbers.forEach(function (n) { observer.observe(n); });
});
