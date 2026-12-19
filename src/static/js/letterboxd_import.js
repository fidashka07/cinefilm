(function () {
    "use strict";

    const BATCH_SIZE = 10;
    const $ = id => document.getElementById(id);

    const els = {
        file: $("lb-file"),
        drop: $("lb-drop"),
        error: $("lb-error"),
        reading: $("lb-reading"),
        uploadCard: $("lb-upload-card"),
        reviewCard: $("lb-review-card"),
        progressCard: $("lb-progress-card"),
        doneCard: $("lb-done-card"),
        filename: $("lb-filename"),
        tiles: $("lb-tiles"),
        optOverwrite: $("lb-opt-overwrite"),
        optWatched: $("lb-opt-watched"),
        optWatchedRow: $("lb-opt-watched-row"),
        optReviews: $("lb-opt-reviews"),
        optReviewsRow: $("lb-opt-reviews-row"),
        watchedCount: $("lb-watched-count"),
        reviewsCount: $("lb-reviews-count"),
        start: $("lb-start"),
        reset: $("lb-reset"),
        cancel: $("lb-cancel"),
        again: $("lb-again"),
        title: $("lb-progress-title"),
        current: $("lb-current"),
        percent: $("lb-percent"),
        bar: $("lb-bar"),
        barFill: $("lb-bar-fill"),
        live: $("lb-live"),
        doneTitle: $("lb-done-title"),
        doneText: $("lb-done-text"),
        doneTiles: $("lb-done-tiles"),
        unmatched: $("lb-unmatched"),
        unmatchedCount: $("lb-unmatched-count"),
        unmatchedList: $("lb-unmatched-list"),
        copyUnmatched: $("lb-copy-unmatched"),
    };

    let films = [];
    let summary = null;
    let cancelled = false;

    const csrf = () => document.querySelector('meta[name="csrf-token"]')?.content || "";
    const plural = (n, word) => `${n.toLocaleString()} ${word}${n === 1 ? "" : "s"}`;
    const label = film => film.year ? `${film.name} (${film.year})` : film.name;
    const sleep = ms => new Promise(resolve => setTimeout(resolve, ms));

    function show(card) {
        [els.uploadCard, els.reviewCard, els.progressCard, els.doneCard].forEach(c => { c.hidden = c !== card; });
        card.scrollIntoView({ behavior: "smooth", block: "start" });
    }

    function showError(message) {
        els.error.textContent = message;
        els.error.hidden = !message;
    }

    function renderTiles(container, tiles) {
        container.replaceChildren(...tiles.map(([value, text, kind]) => {
            const tile = document.createElement("div");
            tile.className = "lb-tile" + (kind ? " is-" + kind : "");
            const strong = document.createElement("strong");
            strong.textContent = value.toLocaleString();
            const span = document.createElement("span");
            span.textContent = text;
            tile.append(strong, span);
            return tile;
        }));
    }

    /* ------------------------------------------------ 1. upload + parse */

    async function handleFiles(fileList) {
        const files = Array.from(fileList || []);
        if (!files.length) return;

        showError("");
        els.reading.hidden = false;

        const body = new FormData();
        files.forEach(file => body.append("files", file));

        try {
            const response = await fetch("/import/letterboxd/parse", {
                method: "POST",
                headers: { "X-CSRFToken": csrf() },
                body,
            });

            if (response.status === 413) throw new Error("That file is too large (the limit is 6 MB).");

            let data = {};
            try { data = await response.json(); } catch (_) { /* not JSON */ }

            if (!response.ok) throw new Error(data.error || "We couldn't read that file.");

            films = data.films;
            summary = data.summary;
            els.filename.textContent = files.map(f => f.name).join(", ");
            renderReview();
            show(els.reviewCard);
        } catch (error) {
            showError(error.message || "Something went wrong. Please try again.");
        } finally {
            els.reading.hidden = true;
            els.file.value = "";
        }
    }

    function renderReview() {
        renderTiles(els.tiles, [
            [summary.films, "Films"],
            [summary.diary, "Diary entries", "good"],
            [summary.ratings, "Ratings", "good"],
            [summary.reviews, "Reviews"],
            [summary.watchlist, "Watchlist"],
        ]);

        els.optWatchedRow.hidden = summary.watched_only === 0;
        els.watchedCount.textContent = summary.watched_only ? `(${plural(summary.watched_only, "film")})` : "";
        els.optReviewsRow.hidden = summary.reviews === 0;
        els.reviewsCount.textContent = summary.reviews ? `(${plural(summary.reviews, "review")})` : "";

        els.optOverwrite.checked = false;
        els.optWatched.checked = false;
        els.optReviews.checked = false;
        updateStartLabel();
    }

    function selectedFilms() {
        const watched = els.optWatched.checked;
        const reviews = els.optReviews.checked;

        return films.filter(film =>
            film.diary.length > 0 ||
            film.rating !== null ||
            film.watchlist ||
            (reviews && film.review) ||
            (watched && film.watched_only)
        );
    }

    function updateStartLabel() {
        const count = selectedFilms().length;
        els.start.textContent = count ? `Import ${plural(count, "film")}` : "Nothing to import";
        els.start.disabled = count === 0;
    }

    [els.optWatched, els.optReviews, els.optOverwrite].forEach(input => input.addEventListener("change", updateStartLabel));

    els.file.addEventListener("change", () => handleFiles(els.file.files));

    ["dragenter", "dragover"].forEach(type => els.drop.addEventListener(type, event => {
        event.preventDefault();
        els.drop.classList.add("is-over");
    }));
    ["dragleave", "drop"].forEach(type => els.drop.addEventListener(type, event => {
        event.preventDefault();
        els.drop.classList.remove("is-over");
    }));
    els.drop.addEventListener("drop", event => handleFiles(event.dataTransfer.files));

    els.reset.addEventListener("click", () => { showError(""); show(els.uploadCard); });
    els.again.addEventListener("click", () => { showError(""); show(els.uploadCard); });

    /* ------------------------------------------------ 2. import in batches */

    async function postBatch(items, options) {
        for (let attempt = 0; attempt < 3; attempt += 1) {
            try {
                const response = await fetch("/import/letterboxd/process", {
                    method: "POST",
                    headers: { "Content-Type": "application/json", "X-CSRFToken": csrf() },
                    body: JSON.stringify({ items, options }),
                });

                if (response.ok) return (await response.json()).results;
                if (response.status === 401 || response.status === 403) throw new Error("auth");
            } catch (error) {
                if (error.message === "auth") throw error;
            }

            await sleep(900 * (attempt + 1));
        }

        return null;
    }

    function setProgress(done, total) {
        const pct = total ? Math.min(100, Math.round(done / total * 100)) : 100;
        els.percent.textContent = pct + "%";
        els.barFill.style.width = pct + "%";
        els.bar.setAttribute("aria-valuenow", String(pct));
    }

    function renderLive(totals, done, total) {
        const parts = [
            [done + " / " + total, "processed"],
            [totals.diary, "diary entries"],
            [totals.ratings, "ratings"],
            [totals.watchlist, "watchlist"],
        ];
        if (totals.reviews) parts.push([totals.reviews, "comments"]);

        els.live.replaceChildren(...parts.map(([value, text]) => {
            const span = document.createElement("span");
            const b = document.createElement("b");
            b.textContent = typeof value === "number" ? value.toLocaleString() : value;
            span.append(b, text);
            return span;
        }));
    }

    async function runImport() {
        const queue = selectedFilms();
        if (!queue.length) return;

        const options = {
            overwrite_ratings: els.optOverwrite.checked,
            import_watched: els.optWatched.checked,
            import_reviews: els.optReviews.checked,
        };

        const totals = { films: 0, diary: 0, ratings: 0, reviews: 0, watchlist: 0, kept: 0 };
        const unmatched = [];
        const total = queue.length;
        let done = 0;
        let retry = [];
        cancelled = false;

        els.title.textContent = "Importing…";
        els.cancel.disabled = false;
        setProgress(0, total);
        renderLive(totals, 0, total);
        show(els.progressCard);

        function absorb(batch, results, pass) {
            results.forEach((result, index) => {
                if (result.status === "imported") {
                    totals.films += 1;
                    totals.diary += result.added.diary;
                    totals.ratings += result.added.rating ? 1 : 0;
                    totals.reviews += result.added.review ? 1 : 0;
                    totals.watchlist += result.added.watchlist ? 1 : 0;
                    totals.kept += (result.notes || []).length ? 1 : 0;
                } else if (result.status === "error" && pass === 0) {
                    retry.push(batch[index]);
                    return;
                } else if (result.status === "unmatched") {
                    unmatched.push({ text: label(batch[index]), why: "" });
                } else if (result.status === "error") {
                    unmatched.push({ text: label(batch[index]), why: "temporary error" });
                }
                // "skipped" rows were unusable data; nothing to report.
            });
        }

        async function pass(items, passNumber) {
            for (let i = 0; i < items.length; i += BATCH_SIZE) {
                if (cancelled) return;

                const batch = items.slice(i, i + BATCH_SIZE);
                els.current.textContent = label(batch[0]) + (batch.length > 1 ? " …" : "");

                let results;
                try {
                    results = await postBatch(batch, options);
                } catch (error) {
                    throw new Error("Your session expired. Please log in again and retry.");
                }

                if (results === null) {
                    batch.forEach(film => unmatched.push({ text: label(film), why: "network error" }));
                } else {
                    absorb(batch, results, passNumber);
                }

                if (passNumber === 0) done += batch.length;
                setProgress(done, total);
                renderLive(totals, done, total);
            }
        }

        try {
            await pass(queue, 0);

            if (!cancelled && retry.length) {
                els.current.textContent = "Retrying a few films…";
                const again = retry;
                retry = [];
                await pass(again, 1);
            }
        } catch (error) {
            finish(totals, unmatched, total, error.message);
            return;
        }

        finish(totals, unmatched, total, cancelled ? "Stopped before the end. Run the import again to continue; films already added are skipped." : "");
    }

    function finish(totals, unmatched, total, message) {
        els.doneTitle.textContent = cancelled ? "Import stopped" : (message ? "Import interrupted" : "All done");
        els.doneText.textContent = message || (
            `${plural(totals.films, "film")} from Letterboxd are now on CINEFILM, ` +
            "with the dates you watched them."
        );

        renderTiles(els.doneTiles, [
            [totals.films, "Films matched", "good"],
            [totals.diary, "Diary entries", "good"],
            [totals.ratings, "Ratings"],
            [totals.watchlist, "Watchlist"],
            ...(totals.reviews ? [[totals.reviews, "Comments"]] : []),
            ...(unmatched.length ? [[unmatched.length, "Not matched", "warn"]] : []),
        ]);

        els.unmatched.hidden = unmatched.length === 0;
        els.unmatchedCount.textContent = plural(unmatched.length, "film");
        els.unmatchedList.replaceChildren(...unmatched.map(item => {
            const li = document.createElement("li");
            li.textContent = item.text;
            if (item.why) {
                const why = document.createElement("span");
                why.textContent = " — " + item.why;
                li.append(why);
            }
            return li;
        }));

        els.copyUnmatched.onclick = async () => {
            try {
                await navigator.clipboard.writeText(unmatched.map(i => i.text).join("\n"));
                els.copyUnmatched.textContent = "Copied ✓";
            } catch (_) {
                els.copyUnmatched.textContent = "Select the list and copy it";
            }
        };

        show(els.doneCard);
    }

    els.start.addEventListener("click", runImport);
    els.cancel.addEventListener("click", () => {
        cancelled = true;
        els.cancel.disabled = true;
        els.title.textContent = "Stopping…";
    });
})();
