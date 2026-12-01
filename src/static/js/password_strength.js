(function () {
    const input = document.getElementById("password");
    const label = document.getElementById("password-strength-label");
    const fill = document.getElementById("password-strength-fill");

    if (!input || !label || !fill) return;

    function updateStrength() {
        const value = input.value;
        if (!value) {
            label.textContent = "—";
            fill.style.width = "0";
            fill.style.background = "#c94b4b";
            return;
        }

        let score = 0;
        if (value.length >= 8) score++;
        if (value.length >= 12) score++;
        if (/[a-z]/.test(value) && /[A-Z]/.test(value)) score++;
        if (/\d/.test(value)) score++;
        if (/[^A-Za-z0-9]/.test(value)) score++;

        let strength;
        let width;
        let color;
        if (value.length < 8 || score <= 1) {
            strength = "Weak";
            width = "33%";
            color = "#c94b4b";
        } else if (score <= 3) {
            strength = "Medium";
            width = "66%";
            color = "#d99a36";
        } else {
            strength = "Strong";
            width = "100%";
            color = "#319b68";
        }

        label.textContent = strength;
        fill.style.width = width;
        fill.style.background = color;
    }

    input.addEventListener("input", updateStrength);
    updateStrength();
})();
