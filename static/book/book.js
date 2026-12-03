// Booking page: show the picked time in the summary card, and make sure a time is picked before sending.
document.addEventListener('DOMContentLoaded', function () {
    const form = document.getElementById('bookForm');
    const summary = document.getElementById('summaryTime');
    if (!form) {
        return;
    }
    form.querySelectorAll('input[name=time]').forEach(function (radio) {
        radio.addEventListener('change', function () {
            summary.textContent = radio.nextElementSibling.textContent;
            const note = form.querySelector('.slots .invalid-msg');
            if (note) {
                note.remove();
            }
        });
    });
    form.addEventListener('submit', function (event) {
        const slots = form.querySelector('.slots');
        if (slots && !form.querySelector('input[name=time]:checked')) {
            event.preventDefault();
            if (!slots.querySelector('.invalid-msg')) {
                const note = document.createElement('div');
                note.className = 'invalid-msg';
                note.textContent = 'اختار ميعاد من المواعيد المتاحة.';
                slots.appendChild(note);
            }
            slots.scrollIntoView({ behavior: 'smooth', block: 'center' });
        }
    });
});
