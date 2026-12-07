/* Profile template picker (edit page): live preview of the chosen template.
   Patrons save the choice with the form. Everyone else can try a template
   here but the server only stores it for Patrons. */

(() => {
    "use strict";

    const preview = document.getElementById("theme-preview");
    const picker = document.querySelector(".theme-picker");

    if (!preview || !picker) return;

    const label = document.getElementById("theme-preview-name");
    const isPatron = picker.dataset.patron === "true";

    const instance = window.CinefilmProfileFX
        ? window.CinefilmProfileFX.mount(preview, { respectPreference: false })
        : null;

    function show(key, name) {
        preview.dataset.theme = key;

        if (label) label.textContent = name;

        picker.querySelectorAll(".theme-card").forEach(card => {
            card.classList.toggle("is-previewing", card.dataset.theme === key);
        });

        if (instance) instance.restart();
    }

    picker.querySelectorAll(".theme-card").forEach(card => {
        const input = card.querySelector("input");
        const name = card.querySelector("strong").textContent;

        // Patrons: selecting the radio previews it.
        input.addEventListener("change", () => show(card.dataset.theme, name));

        // Everyone else: radios are disabled, so a click previews only.
        if (!isPatron) {
            card.addEventListener("click", event => {
                event.preventDefault();
                show(card.dataset.theme, name);
            });
        }
    });

    const checked = picker.querySelector("input:checked");
    const start = checked ? checked.closest(".theme-card") : picker.querySelector(".theme-card");

    show(start.dataset.theme, start.querySelector("strong").textContent);
})();
