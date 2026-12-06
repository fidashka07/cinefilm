/*
 * Patron / Admin profile badges.
 * On its own the badge opens for ~3.2s, closes for ~1.8s and repeats.
 * Click pins it open; click again unpins it and the loop continues.
 */
(function () {
    "use strict";

    var OPEN_MS = 3200;
    var CLOSED_MS = 1800;
    var START_MS = 1200;

    document.querySelectorAll("[data-cf-badge]").forEach(function (badge) {
        var pinned = false;
        var phase = false;
        var timer = null;

        function render() {
            badge.classList.toggle("open", pinned || phase);
        }

        function step() {
            var delay = 1000;
            if (!pinned) {
                phase = !phase;
                delay = phase ? OPEN_MS : CLOSED_MS;
                render();
            }
            timer = setTimeout(step, delay);
        }

        badge.addEventListener("click", function () {
            pinned = !pinned;
            phase = false;
            render();
        });

        if (window.matchMedia && window.matchMedia("(prefers-reduced-motion: reduce)").matches) {
            // No looping animation: show the badge revealed.
            pinned = true;
            render();
            return;
        }

        timer = setTimeout(step, START_MS);
    });
})();
