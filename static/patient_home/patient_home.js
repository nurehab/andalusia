// Patient home: greeting that matches the time of day.
document.addEventListener('DOMContentLoaded', function () {
    const greeting = document.getElementById('greeting');
    if (greeting) {
        const hour = new Date().getHours();
        greeting.textContent = hour < 12 ? 'صباح الخير ☀️' : (hour < 18 ? 'مساء الخير 🌤️' : 'مساء النور 🌙');
    }
});
