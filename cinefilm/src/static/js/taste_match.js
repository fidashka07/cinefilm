document.addEventListener("DOMContentLoaded", () => {
    const reduceMotion = window.matchMedia(
        "(prefers-reduced-motion: reduce)"
    ).matches;

    /* ---------- Reveal sections as they scroll into view ---------- */
    const revealItems = document.querySelectorAll(".tm-reveal");

    if ("IntersectionObserver" in window && !reduceMotion) {
        const observer = new IntersectionObserver(
            (entries) => {
                entries.forEach((entry) => {
                    if (entry.isIntersecting) {
                        entry.target.classList.add("is-visible");
                        observer.unobserve(entry.target);
                    }
                });
            },
            { threshold: 0.12 }
        );

        revealItems.forEach((item) => observer.observe(item));
    } else {
        revealItems.forEach((item) => item.classList.add("is-visible"));
    }

    /* ---------- Animated match percentage ---------- */
    const meter = document.querySelector(".tm-meter[data-score]");

    if (!meter) {
        return;
    }

    const score = Number(meter.dataset.score);
    const fill = meter.querySelector(".tm-meter-fill");
    const counter = meter.querySelector("[data-count-to]");
    const circumference = 2 * Math.PI * 54;
    const finalOffset = circumference * (1 - score / 100);

    if (reduceMotion || !fill || !counter) {
        return;
    }

    // Start empty, then animate to the real value.
    fill.style.transition = "none";
    fill.style.strokeDashoffset = circumference;
    counter.textContent = "0";

    // Force a reflow so the starting state is applied before animating.
    void fill.getBoundingClientRect();

    const duration = 1800;
    const startTime = performance.now();

    fill.style.transition = "";
    fill.style.strokeDashoffset = finalOffset;

    function tick(now) {
        const progress = Math.min((now - startTime) / duration, 1);
        const eased = 1 - Math.pow(1 - progress, 3);

        counter.textContent = Math.round(score * eased);

        if (progress < 1) {
            requestAnimationFrame(tick);
        }
    }

    requestAnimationFrame(tick);
});
