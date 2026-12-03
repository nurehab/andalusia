// Feedback page: a word under the stars for the chosen rating.
document.addEventListener('DOMContentLoaded', function () {
    const hint = document.getElementById('starHint');
    const words = { 1: 'سيئة 😞', 2: 'محتاجة تحسين 😐', 3: 'كويسة 🙂', 4: 'ممتازة 😊', 5: 'رائعة جدًا 🤩' };
    function update() {
        const checked = document.querySelector('input[name=rating]:checked');
        if (checked && hint) {
            hint.textContent = words[checked.value];
        }
    }
    document.querySelectorAll('input[name=rating]').forEach(function (radio) { radio.addEventListener('change', update); });
    update();
});
