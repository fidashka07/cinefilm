/* CINEFILM Wrapped: story navigation, autoplay and count-up. */
(function () {
    "use strict";

    var card = document.getElementById("w-card");
    if (!card) return;

    // The site stylesheet zooms the page, so size the card from the real
    // visible height in CSS pixels.
    function fit() {
        var zoom = parseFloat(getComputedStyle(document.documentElement).zoom) || 1;
        var nav = document.querySelector(".navbar");
        var root = document.documentElement.style;
        root.setProperty("--wh", String(window.innerHeight / zoom));
        if (nav) root.setProperty("--nav", String(nav.getBoundingClientRect().height / zoom));
    }

    fit();
    window.addEventListener("resize", fit);

    var slides = Array.prototype.slice.call(card.querySelectorAll(".w-slide"));
    var progress = document.getElementById("w-progress");
    var reduced = window.matchMedia("(prefers-reduced-motion: reduce)").matches;
    var SLIDE_MS = 7000;

    var index = -1;
    var elapsed = 0;
    var paused = false;
    var last = 0;
    var raf = null;
    var fills = [];

    slides.forEach(function () {
        var seg = document.createElement("span");
        var fill = document.createElement("i");
        seg.appendChild(fill);
        progress.appendChild(seg);
        fills.push(fill);
    });

    function formatNumber(value, decimals) {
        return value.toLocaleString(undefined, {
            minimumFractionDigits: decimals,
            maximumFractionDigits: decimals
        });
    }

    function countUp(slide) {
        var nodes = slide.querySelectorAll("[data-count]");

        Array.prototype.forEach.call(nodes, function (node) {
            var target = parseFloat(node.getAttribute("data-count"));
            var decimals = parseInt(node.getAttribute("data-decimals") || "0", 10);

            if (isNaN(target)) return;

            if (reduced) {
                node.textContent = formatNumber(target, decimals);
                return;
            }

            var start = null;
            var duration = 1300;

            function frame(now) {
                if (start === null) start = now;
                var t = Math.min((now - start) / duration, 1);
                var eased = 1 - Math.pow(1 - t, 3);
                node.textContent = formatNumber(target * eased, decimals);
                if (t < 1 && slide.classList.contains("active")) {
                    requestAnimationFrame(frame);
                } else {
                    node.textContent = formatNumber(target, decimals);
                }
            }

            node.textContent = formatNumber(0, decimals);
            setTimeout(function () { requestAnimationFrame(frame); }, 350);
        });
    }

    function paint() {
        fills.forEach(function (fill, i) {
            var value = i < index ? 1 : i === index ? Math.min(elapsed / SLIDE_MS, 1) : 0;
            fill.style.transform = "scaleX(" + value + ")";
        });
    }

    function isLast() { return slides[index].hasAttribute("data-last"); }

    function show(next) {
        next = Math.max(0, Math.min(next, slides.length - 1));
        if (next === index) return;

        if (index >= 0) slides[index].classList.remove("active");

        index = next;
        elapsed = 0;

        var slide = slides[index];
        slide.classList.add("active");
        card.setAttribute("data-theme", slide.getAttribute("data-theme") || "ember");
        paint();
        countUp(slide);
    }

    function advance(step) {
        if (step > 0 && index >= slides.length - 1) return;
        show(index + step);
    }

    function tick(now) {
        if (!last) last = now;
        var dt = now - last;
        last = now;

        if (!paused && !reduced && !document.hidden && !isLast()) {
            elapsed += dt;
            if (elapsed >= SLIDE_MS) {
                advance(1);
            } else {
                paint();
            }
        }

        raf = requestAnimationFrame(tick);
    }

    // ---- input
    function bind(id, step) {
        var node = document.getElementById(id);
        if (node) node.addEventListener("click", function () {
            if (holdFired) { holdFired = false; return; }
            advance(step);
        });
    }

    var holdTimer = null;
    var holdFired = false;

    card.addEventListener("pointerdown", function (event) {
        if (event.target.closest("a, #w-share, #w-replay")) return;
        holdTimer = setTimeout(function () {
            paused = true;
            holdFired = true;
        }, 220);
    });

    function release() {
        clearTimeout(holdTimer);
        paused = false;
    }

    card.addEventListener("pointerup", release);
    card.addEventListener("pointerleave", release);
    card.addEventListener("pointercancel", release);

    bind("w-prev", -1);
    bind("w-next", 1);

    document.addEventListener("keydown", function (event) {
        if (event.key === "ArrowRight" || event.key === " ") {
            event.preventDefault();
            advance(1);
        } else if (event.key === "ArrowLeft") {
            advance(-1);
        } else if (event.key === "Escape") {
            var close = card.querySelector(".w-close");
            if (close) window.location.href = close.href;
        }
    });

    // ---- recap actions
    var replay = document.getElementById("w-replay");
    if (replay) replay.addEventListener("click", function () {
        slides[index].classList.remove("active");
        index = -1;
        show(0);
    });

    var share = document.getElementById("w-share");
    var note = document.getElementById("w-share-note");

    function say(text) {
        if (note) note.textContent = text;
    }

    if (share) share.addEventListener("click", function () {
        var text = card.getAttribute("data-share") || "My year on CINEFILM";
        var url = window.location.origin;

        if (navigator.share) {
            navigator.share({ title: "CINEFILM Wrapped", text: text, url: url })
                .catch(function () {});
        } else if (navigator.clipboard) {
            navigator.clipboard.writeText(text + " " + url).then(
                function () { say("Copied to your clipboard."); },
                function () { say("Couldn't copy. Select and copy the text manually."); }
            );
        } else {
            say(text);
        }
    });

    // Wait for the site's loading screen so the first slide isn't missed.
    function start() {
        show(0);
        raf = requestAnimationFrame(tick);
    }

    (function waitForLoader(tries) {
        if (!document.getElementById("popcorn-loader") || tries > 40) {
            start();
        } else {
            setTimeout(function () { waitForLoader(tries + 1); }, 100);
        }
    })(0);
})();
