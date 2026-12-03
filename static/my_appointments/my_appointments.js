// My appointments: scroll to the booking that was just made.
document.addEventListener('DOMContentLoaded', function () {
    const fresh = document.querySelector('.rec.is-new');
    if (fresh) {
        fresh.scrollIntoView({ behavior: 'smooth', block: 'center' });
    }
});
