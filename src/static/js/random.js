document.addEventListener("DOMContentLoaded", () => {
    const root = document.querySelector(".rr-page");

    if (!root) {
        return;
    }

    /* ---------- Config & state ---------- */

    const IMAGE_BASE = "https://image.tmdb.org/t/p/";
    const SAFE_PATH = /^\/[\w.-]+$/;
    const SAFE_VIDEO_KEY = /^[\w-]{6,20}$/;

    const TOTAL_CARDS = 30;
    const WINNER_INDEX = 22;
    const IDLE_CARDS = 16;
    const LAND_MS = 3400;
    const MIN_SPIN_MS = 900;
    const MAX_SEEN = 50;
    const MAX_HISTORY = 8;

    const reduceMotion = window.matchMedia(
        "(prefers-reduced-motion: reduce)"
    ).matches;

    const isLoggedIn = root.dataset.auth === "1";

    const state = {
        genre: "any",
        genreName: "any genre",
        spinning: false,
        seen: [],
        history: [],
        current: null,
    };

    const els = {
        chips: Array.from(root.querySelectorAll(".rr-chip")),
        skip: document.getElementById("rr-skip"),
        reel: document.getElementById("rr-reel"),
        track: document.getElementById("rr-track"),
        confetti: document.getElementById("rr-confetti"),
        spin: document.getElementById("rr-spin"),
        spinLabel: document.getElementById("rr-spin-label"),
        status: document.getElementById("rr-status"),
        error: document.getElementById("rr-error"),
        slot: document.getElementById("rr-result-slot"),
        history: document.getElementById("rr-history"),
        historyList: document.getElementById("rr-history-list"),
        template: document.getElementById("rr-result-template"),
    };

    /* ---------- Small helpers ---------- */

    function make(tag, className, text) {
        const node = document.createElement(tag);

        if (className) {
            node.className = className;
        }

        if (text !== undefined) {
            node.textContent = text;
        }

        return node;
    }

    function sleep(ms) {
        return new Promise((resolve) => setTimeout(resolve, ms));
    }

    function shuffle(items) {
        for (let i = items.length - 1; i > 0; i--) {
            const j = Math.floor(Math.random() * (i + 1));
            [items[i], items[j]] = [items[j], items[i]];
        }

        return items;
    }

    function imageUrl(path, size) {
        return typeof path === "string" && SAFE_PATH.test(path)
            ? `${IMAGE_BASE}${size}${path}`
            : null;
    }

    function setStatus(message) {
        els.status.textContent = message;
    }

    function showError(message) {
        els.error.textContent = message;
        els.error.hidden = false;
    }

    function clearError() {
        els.error.hidden = true;
        els.error.textContent = "";
    }

    function toast(message) {
        const node = make("div", "rr-toast", message);
        node.setAttribute("role", "status");
        document.body.appendChild(node);
        setTimeout(() => node.remove(), 2800);
    }

    function csrfToken() {
        return document.querySelector('meta[name="csrf-token"]')?.content || "";
    }

    /* ---------- Genre chips ---------- */

    function selectGenre(chip) {
        els.chips.forEach((other) => {
            const active = other === chip;
            other.classList.toggle("is-active", active);
            other.setAttribute("aria-checked", active ? "true" : "false");
        });

        state.genre = chip.dataset.genre;
        state.genreName = chip.dataset.name || "any genre";

        if (!state.spinning) {
            setStatus(`Ready to spin for ${state.genreName}.`);
        }
    }

    els.chips.forEach((chip) => {
        chip.addEventListener("click", () => selectGenre(chip));
    });

    /* ---------- Reel ---------- */

    function setReelState(value) {
        els.reel.dataset.state = value;
    }

    function buildCard(posterPath, title) {
        const card = make("div", "rr-card");
        const url = imageUrl(posterPath, "w342");

        function showFallback() {
            card.replaceChildren();

            if (title) {
                card.appendChild(make("span", "rr-card-title", title));
            } else {
                card.classList.add("rr-card-empty");
                card.textContent = "🎬";
            }
        }

        if (!url) {
            showFallback();
            return card;
        }

        const img = document.createElement("img");
        img.alt = "";
        img.decoding = "async";
        img.src = url;
        img.addEventListener("error", showFallback);
        card.appendChild(img);

        return card;
    }

    function renderIdleReel() {
        const cards = [];

        for (let i = 0; i < IDLE_CARDS; i++) {
            cards.push(buildCard(null, null));
        }

        els.track.style.transition = "none";
        els.track.style.transform = "";
        els.track.replaceChildren(...cards);
    }

    function transitionDone(node, fallbackMs) {
        return new Promise((resolve) => {
            let finished = false;

            function finish() {
                if (finished) {
                    return;
                }

                finished = true;
                node.removeEventListener("transitionend", onEnd);
                resolve();
            }

            function onEnd(event) {
                if (
                    event.target === node &&
                    event.propertyName === "transform"
                ) {
                    finish();
                }
            }

            node.addEventListener("transitionend", onEnd);
            setTimeout(finish, fallbackMs);
        });
    }

    async function landOn(data) {
        const movie = data.movie;
        const posters = shuffle((data.reel || []).slice());

        let winner = null;
        const cards = [];

        for (let i = 0; i < TOTAL_CARDS; i++) {
            if (i === WINNER_INDEX) {
                winner = buildCard(movie.poster_path, movie.title);
                cards.push(winner);
            } else {
                cards.push(
                    buildCard(
                        posters.length ? posters[i % posters.length] : null,
                        null
                    )
                );
            }
        }

        setReelState("idle");

        const viewport = els.track.parentElement;

        els.track.style.transition = "none";
        els.track.replaceChildren(...cards);
        els.track.style.transform = `translateX(${viewport.clientWidth * 0.12}px)`;

        // Force layout so the starting position is applied first.
        void els.track.offsetWidth;

        const target =
            viewport.clientWidth / 2 -
            (winner.offsetLeft + winner.offsetWidth / 2);

        if (reduceMotion) {
            els.track.style.transform = `translateX(${target}px)`;
        } else {
            els.track.style.transition =
                `transform ${LAND_MS}ms cubic-bezier(.12,.72,.14,1.02)`;
            els.track.style.transform = `translateX(${target}px)`;

            await transitionDone(els.track, LAND_MS + 700);
        }

        winner.classList.add("is-winner");
        setReelState("landed");
    }

    function celebrate() {
        if (reduceMotion) {
            return;
        }

        const colors = [
            "#e8a45b", "#f4c18d", "#b6a0e8", "#7fd1ae", "#e58a9f", "#ffffff",
        ];

        for (let i = 0; i < 80; i++) {
            const piece = document.createElement("i");
            piece.style.background = colors[i % colors.length];
            els.confetti.appendChild(piece);

            const angle = Math.random() * Math.PI * 2;
            const distance = 140 + Math.random() * 280;
            const dx = Math.cos(angle) * distance;
            const dy = Math.sin(angle) * distance * 0.6 - 90;

            const animation = piece.animate(
                [
                    { transform: "translate(0, 0) rotate(0deg)", opacity: 1 },
                    {
                        transform:
                            `translate(${dx}px, ${dy + 240}px) ` +
                            `rotate(${Math.random() * 720 - 360}deg)`,
                        opacity: 0,
                    },
                ],
                {
                    duration: 1100 + Math.random() * 900,
                    easing: "cubic-bezier(.15,.7,.3,1)",
                    fill: "forwards",
                }
            );

            animation.onfinish = () => piece.remove();
        }
    }

    /* ---------- API ---------- */

    async function fetchPick() {
        const params = new URLSearchParams({ genre: state.genre });

        if (state.seen.length) {
            params.set("exclude", state.seen.slice(-MAX_SEEN).join(","));
        }

        if (els.skip && els.skip.checked) {
            params.set("skip_mine", "1");
        }

        const response = await fetch(
            `${root.dataset.pickUrl}?${params.toString()}`,
            { headers: { Accept: "application/json" } }
        );

        let body = null;

        try {
            body = await response.json();
        } catch (error) {
            body = null;
        }

        if (response.status === 429) {
            throw new Error("Easy there! Too many spins. Try again in a minute.");
        }

        if (!response.ok || !body || !body.movie) {
            throw new Error(
                (body && body.error) ||
                "Something went wrong. Please try again."
            );
        }

        return body;
    }

    /* ---------- Result card ---------- */

    function field(node, name) {
        return node.querySelector(`[data-field="${name}"]`);
    }

    function fillResult(node, movie) {
        const posterUrl = imageUrl(movie.poster_path, "w500");
        const backdropUrl =
            imageUrl(movie.backdrop_path, "w780") || posterUrl;

        if (backdropUrl) {
            field(node, "backdrop").style.backgroundImage =
                `url("${backdropUrl}")`;
        }

        const poster = field(node, "poster");
        field(node, "poster-fallback").textContent = movie.title;

        if (posterUrl) {
            poster.src = posterUrl;
            poster.alt = `${movie.title} poster`;
            poster.addEventListener("error", () => poster.remove());
        } else {
            poster.remove();
        }

        const score = field(node, "score");

        if (typeof movie.vote_average === "number" && movie.vote_average > 0) {
            score.textContent = `★ ${movie.vote_average.toFixed(1)}`;
            score.title = `${Number(movie.vote_count || 0).toLocaleString()} votes`;
            score.hidden = false;
        }

        field(node, "title").textContent = movie.title;

        if (movie.tagline) {
            const tagline = field(node, "tagline");
            tagline.textContent = movie.tagline;
            tagline.hidden = false;
        }

        const meta = field(node, "meta");

        [movie.year, movie.runtime_label, movie.language].forEach((value) => {
            if (value) {
                meta.appendChild(make("span", "", String(value)));
            }
        });

        const tags = field(node, "genres");

        (movie.genres || []).forEach((name) => {
            tags.appendChild(make("span", "rr-tag", name));
        });

        field(node, "overview").textContent =
            movie.overview || "No description is available for this movie yet.";

        if (movie.directors && movie.directors.length) {
            const director = field(node, "director");
            director.append("Directed by ");
            director.appendChild(
                make("strong", "", movie.directors.slice(0, 3).join(", "))
            );
            director.hidden = false;
        }

        const cast = field(node, "cast");

        (movie.cast || []).slice(0, 6).forEach((person) => {
            const chip = make("span", "rr-cast-chip", person.name);

            if (person.character) {
                chip.appendChild(make("small", "", person.character));
            }

            cast.appendChild(chip);
        });

        const link = field(node, "tmdb");

        if (
            typeof movie.tmdb_url === "string" &&
            movie.tmdb_url.startsWith("https://www.themoviedb.org/movie/")
        ) {
            link.href = movie.tmdb_url;
        } else {
            link.remove();
        }
    }

    function setupActions(node, movie) {
        /* Trailer */
        const trailerButton = node.querySelector('[data-action="trailer"]');
        const trailerBox = field(node, "trailer");

        if (movie.trailer_key && SAFE_VIDEO_KEY.test(movie.trailer_key)) {
            trailerButton.hidden = false;

            trailerButton.addEventListener("click", () => {
                if (!trailerBox.hidden) {
                    trailerBox.replaceChildren();
                    trailerBox.hidden = true;
                    trailerButton.textContent = "▶ Watch trailer";
                    return;
                }

                const frame = document.createElement("iframe");
                frame.src =
                    "https://www.youtube-nocookie.com/embed/" +
                    `${movie.trailer_key}?autoplay=1&rel=0`;
                frame.title = `${movie.title} trailer`;
                frame.allow =
                    "autoplay; encrypted-media; picture-in-picture";
                frame.allowFullscreen = true;

                trailerBox.replaceChildren(frame);
                trailerBox.hidden = false;
                trailerButton.textContent = "✕ Close trailer";
            });
        }

        /* Watchlist */
        const watchlistButton = node.querySelector('[data-action="watchlist"]');

        function markSaved() {
            watchlistButton.textContent = "✓ In your watchlist";
            watchlistButton.classList.add("is-done");
            watchlistButton.disabled = true;
        }

        if (!isLoggedIn) {
            watchlistButton.textContent = "Log in to save";
            watchlistButton.addEventListener("click", () => {
                window.location.href = root.dataset.loginUrl;
            });
        } else if (movie.in_watchlist) {
            markSaved();
        } else {
            watchlistButton.addEventListener("click", async () => {
                watchlistButton.disabled = true;
                watchlistButton.textContent = "Saving…";

                try {
                    const response = await fetch(
                        root.dataset.watchlistUrl.replace(
                            /0$/,
                            String(movie.tmdb_id)
                        ),
                        {
                            method: "POST",
                            headers: {
                                Accept: "application/json",
                                "X-CSRFToken": csrfToken(),
                            },
                        }
                    );

                    if (response.redirected) {
                        window.location.href = root.dataset.loginUrl;
                        return;
                    }

                    if (response.status === 201 || response.status === 409) {
                        movie.in_watchlist = true;
                        markSaved();
                        toast(`${movie.title} is in your watchlist.`);
                        return;
                    }

                    throw new Error("save failed");
                } catch (error) {
                    watchlistButton.disabled = false;
                    watchlistButton.textContent = "+ Add to watchlist";
                    toast("Couldn't save that. Please try again.");
                }
            });
        }

        /* Spin again */
        node
            .querySelector('[data-action="again"]')
            .addEventListener("click", spin);
    }

    function renderResult(movie, animate) {
        const node = els.template.content.firstElementChild.cloneNode(true);

        fillResult(node, movie);
        setupActions(node, movie);

        if (animate && !reduceMotion) {
            node.classList.add("rr-enter");
        }

        els.slot.replaceChildren(node);
        state.current = movie;
        renderHistory();

        node.scrollIntoView({
            behavior: reduceMotion ? "auto" : "smooth",
            block: "start",
        });
    }

    /* ---------- History ---------- */

    function rememberPick(movie) {
        state.history = [
            movie,
            ...state.history.filter(
                (item) => item.tmdb_id !== movie.tmdb_id
            ),
        ].slice(0, MAX_HISTORY);

        if (!state.seen.includes(movie.tmdb_id)) {
            state.seen.push(movie.tmdb_id);
        }
    }

    function renderHistory() {
        if (state.history.length < 2) {
            els.history.hidden = true;
            return;
        }

        const thumbs = state.history.map((movie) => {
            const button = make("button", "rr-thumb");
            button.type = "button";
            button.title = movie.title;
            button.setAttribute("aria-label", `Show ${movie.title} again`);

            if (state.current && movie.tmdb_id === state.current.tmdb_id) {
                button.classList.add("is-current");
            }

            const url = imageUrl(movie.poster_path, "w185");

            if (url) {
                const img = document.createElement("img");
                img.src = url;
                img.alt = "";
                img.loading = "lazy";
                img.addEventListener("error", () => {
                    img.remove();
                    button.textContent = movie.title;
                });
                button.appendChild(img);
            } else {
                button.textContent = movie.title;
            }

            button.addEventListener("click", () => {
                if (!state.spinning) {
                    renderResult(movie, false);
                }
            });

            return button;
        });

        els.historyList.replaceChildren(...thumbs);
        els.history.hidden = false;
    }

    /* ---------- Spin ---------- */

    function setSpinning(value) {
        state.spinning = value;
        els.spin.disabled = value;
        els.spinLabel.textContent = value ? "Spinning…" : "Spin";
        els.chips.forEach((chip) => {
            chip.disabled = value;
        });

        if (els.skip) {
            els.skip.disabled = value;
        }
    }

    async function spin() {
        if (state.spinning) {
            return;
        }

        setSpinning(true);
        clearError();
        els.slot.replaceChildren();
        state.current = null;

        els.reel.scrollIntoView({
            behavior: reduceMotion ? "auto" : "smooth",
            block: "center",
        });

        setStatus(`Spinning for ${state.genreName}…`);

        renderIdleReel();
        setReelState("spinning");

        try {
            const [data] = await Promise.all([
                fetchPick(),
                sleep(reduceMotion ? 0 : MIN_SPIN_MS),
            ]);

            await landOn(data);

            rememberPick(data.movie);
            celebrate();
            setStatus(`Tonight's pick: ${data.movie.title}`);

            await sleep(reduceMotion ? 0 : 650);
            renderResult(data.movie, true);
        } catch (error) {
            setReelState("idle");
            renderIdleReel();
            setStatus("Pick a genre, then spin.");
            showError(error.message || "Something went wrong.");
        } finally {
            setSpinning(false);
        }
    }

    els.spin.addEventListener("click", spin);

    document.addEventListener("keydown", (event) => {
        const isTrigger =
            event.code === "Space" ||
            event.key === " " ||
            event.key === "Enter";

        if (!isTrigger || event.repeat || event.ctrlKey || event.metaKey) {
            return;
        }

        if (
            event.target.closest(
                "button, a, input, textarea, select, iframe, [role='radio']"
            )
        ) {
            return;
        }

        event.preventDefault();
        spin();
    });

    renderIdleReel();
});
