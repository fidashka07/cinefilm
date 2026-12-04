const IMAGE_BASE = "https://image.tmdb.org/t/p/";
const CINEFILM_LOGGED_IN = window.CINEFILM_LOGGED_IN === true;

const collections = [
    { endpoint: "trending", element: "trending-grid" },
    { endpoint: "popular", element: "popular-grid" },
    { endpoint: "top-rated", element: "top-rated-grid" },
    { endpoint: "upcoming", element: "upcoming-grid" }
];

const movieCollections = {};


// ========================================
// LOAD MOVIES
// ========================================

async function loadMovies(category, elementId) {
    const container = document.getElementById(elementId);

    try {
        const response = await fetch(`/movies/${category}`);

        if (!response.ok) {
            throw new Error("Unable to load movies.");
        }

        const data = await response.json();

        movieCollections[category] = data.movies || [];
        addHeroMovies();

        renderMovies(data.movies || [], container);

    } catch (error) {
        container.innerHTML = `
            <p class="error-message">
                Unable to load movies. Please try again later.
            </p>
        `;

        console.error(error);
    }
}


// ========================================
// RENDER FILMSTRIP
// ========================================

function renderMovies(movies, container, append = false) {
    if (!movies.length) {
        if (!append) {
            container.innerHTML = `
                <p class="loading">No movies found.</p>
            `;
        }
        return;
    }

    const startIndex = append ? container.children.length : 0;

    const cards = movies.map((movie, index) => {
        const poster = movie.poster_path
            ? `${IMAGE_BASE}w500${movie.poster_path}`
            : null;

        const year = movie.release_date
            ? movie.release_date.substring(0, 4)
            : "N/A";

        const isComingSoon =
        movie.release_date &&
        new Date(`${movie.release_date}T00:00:00`) > new Date();
        const rating = Number(movie.vote_average || 0).toFixed(1);

        return `
            <article
                class="movie-card ${isComingSoon ? "coming-soon-card" : ""}"
                data-movie-id="${movie.tmdb_id}"
                tabindex="0"
                role="button"
                aria-label="View ${escapeHTML(movie.title)} details"
            >
                <div class="frame-number">
                    FRAME ${String(startIndex + index + 1).padStart(3, "0")}
                </div>

                <div class="poster-wrapper">
                    ${
                        poster
                        ? `
                            <img
                                src="${poster}"
                                alt="${escapeHTML(movie.title)}"
                                loading="lazy"
                            >
                        `
                        : `
                            <div class="poster-placeholder">NO POSTER</div>
                        `
                    }
                    ${isComingSoon ? `
                        <svg
                            class="coming-soon-lightning"
                            viewBox="0 0 100 150"
                            preserveAspectRatio="none"
                            aria-hidden="true"
                        >
                            <path
                                class="lightning-glow"
                                d="M 4 8 L 15 5 L 22 7 L 31 4 L 39 7 L 48 3 L 58 6 L 68 4 L 77 8 L 88 5 L 96 10 L 93 20 L 97 29 L 94 39 L 98 48 L 94 58 L 97 68 L 93 78 L 96 88 L 92 98 L 96 108 L 92 118 L 95 128 L 90 138 L 80 142 L 70 139 L 60 144 L 50 140 L 40 145 L 30 141 L 20 144 L 10 139 L 5 130 L 8 120 L 4 110 L 7 100 L 3 90 L 7 80 L 4 70 L 8 60 L 4 50 L 8 40 L 5 30 L 9 20 Z"
                            />
                            <path
                                class="lightning-core"
                                d="M 4 8 L 15 5 L 22 7 L 31 4 L 39 7 L 48 3 L 58 6 L 68 4 L 77 8 L 88 5 L 96 10 L 93 20 L 97 29 L 94 39 L 98 48 L 94 58 L 97 68 L 93 78 L 96 88 L 92 98 L 96 108 L 92 118 L 95 128 L 90 138 L 80 142 L 70 139 L 60 144 L 50 140 L 40 145 L 30 141 L 20 144 L 10 139 L 5 130 L 8 120 L 4 110 L 7 100 L 3 90 L 7 80 L 4 70 L 8 60 L 4 50 L 8 40 L 5 30 L 9 20 Z"
                            />
                        </svg>
                    ` : ""}

                    <div class="poster-overlay">
                        <span>★ ${rating}</span>
                        <span class="view-film">VIEW FILM ↗</span>
                    </div>
                </div>

                <div class="movie-info">
                    <h3>${escapeHTML(movie.title)}</h3>

                    <div class="movie-meta">
                        <span>${year}</span>
                        <span>★ ${rating}</span>
                    </div>

                    <button
                        class="watchlist-btn"
                        data-watchlist-id="${movie.tmdb_id}"
                        type="button"
                    >＋ Watchlist</button>
                </div>
            </article>
        `;
    }).join("");

    if (append) {
        container.insertAdjacentHTML("beforeend", cards);
    } else {
        container.innerHTML = cards;
    }
}


// ========================================
// HERO
// ========================================

// ========================================
// FEATURED HERO — ATTACK ON TITAN
// ========================================

// ========================================
// AUTOMATIC FEATURED MOVIE SLIDER
// ========================================

const HERO_INTERVAL = 6500;

let heroMovies = [];
let currentHeroIndex = 0;
let heroTimer = null;

const ATTACK_ON_TITAN = {
    title: "Attack on Titan",
    release_date: "2013-04-07",
    vote_average: 8.7,
    overview: "Humanity's fight for survival begins behind the walls.",
    backdrop_path: "/rqbCbjB19amtOtFQbb3K2lgm2zv.jpg",
    category: "THE LEGENDARY SERIES"
};

function initializeHero() {
    const hero = document.getElementById("hero-image");

    if (!hero) return;

    heroMovies = [ATTACK_ON_TITAN];

    updateHeroSlide(0);
    startHeroTimer();

    document.getElementById("hero-next").addEventListener(
        "click",
        () => changeHeroSlide(1)
    );

    document.getElementById("hero-prev").addEventListener(
        "click",
        () => changeHeroSlide(-1)
    );

    hero.addEventListener("mouseenter", stopHeroTimer);
    hero.addEventListener("mouseleave", startHeroTimer);

    hero.addEventListener("focusin", stopHeroTimer);
    hero.addEventListener("focusout", startHeroTimer);
}


function addHeroMovies() {
    const categories = [
        ["trending", "TRENDING NOW"],
        ["popular", "POPULAR FILMS"],
        ["top-rated", "ALL-TIME GREATS"]
    ];

    const existingIds = new Set(
        heroMovies.map(movie => movie.tmdb_id)
    );

    categories.forEach(([category, label]) => {

        const movies = movieCollections[category] || [];

        movies.forEach(movie => {

            if (!movie.backdrop_path) return;

            if (existingIds.has(movie.tmdb_id)) return;

            existingIds.add(movie.tmdb_id);

            heroMovies.push({
                ...movie,
                category: label
            });

        });

    });

    renderHeroDots();

if (currentHeroIndex === 0) {
    updateHeroSlide(0);
}

startHeroTimer();
}


function updateHeroSlide(index) {
    if (!heroMovies.length) return;

    currentHeroIndex =
        (index + heroMovies.length) % heroMovies.length;

    const movie = heroMovies[currentHeroIndex];
    const hero = document.getElementById("hero-image");

    const backdrop = movie.backdrop_path
        ? `${IMAGE_BASE}original${movie.backdrop_path}`
        : "";

    hero.classList.add("is-transitioning");

    window.setTimeout(() => {

        if (backdrop) {
            hero.style.backgroundImage = `
                linear-gradient(
                    0deg,
                    rgba(12, 10, 15, 0.96),
                    rgba(12, 10, 15, 0.05) 75%
                ),
                url("${backdrop}")
            `;
        }

        document.getElementById("hero-title").textContent =
            movie.title;

        document.getElementById("hero-year").textContent =
            movie.release_date
                ? movie.release_date.substring(0, 4)
                : "COMING SOON";

        document.getElementById("hero-rating").textContent =
            `★ ${Number(movie.vote_average || 0).toFixed(1)} / 10`;

        document.getElementById("hero-overview").textContent =
            movie.overview || "Discover this film on CINEFILM.";

        document.getElementById("hero-label").textContent =
            movie.category || "FEATURED FILM";

        document.getElementById("hero-counter").textContent =
            `${String(currentHeroIndex + 1).padStart(2, "0")} / ${String(heroMovies.length).padStart(2, "0")}`;

        renderHeroDots();

        hero.classList.remove("is-transitioning");

    }, 250);
}


function changeHeroSlide(direction) {
    updateHeroSlide(currentHeroIndex + direction);
    restartHeroTimer();
}


function renderHeroDots() {
    const container = document.getElementById("hero-dots");
    if (!container) return;

    const maxDots = 7;
    const total = heroMovies.length;

    const start = Math.max(
        0,
        Math.min(currentHeroIndex - 3, total - maxDots)
    );

    const end = Math.min(total, start + maxDots);

    container.innerHTML = Array.from(
        { length: end - start },
        (_, i) => start + i
    ).map(index => `
        <button
            class="hero-dot ${index === currentHeroIndex ? "active" : ""}"
            aria-label="Show featured movie ${index + 1}"
            aria-current="${index === currentHeroIndex ? "true" : "false"}"
            data-index="${index}"
            type="button"
        ></button>
    `).join("");

    container.querySelectorAll(".hero-dot").forEach(dot => {
        dot.addEventListener("click", () => {
            updateHeroSlide(Number(dot.dataset.index));
            restartHeroTimer();
        });
    });
}


function startHeroTimer() {
    stopHeroTimer();

    if (heroMovies.length <= 1) return;

    heroTimer = window.setInterval(() => {
        updateHeroSlide(currentHeroIndex + 1);
    }, HERO_INTERVAL);
}


function stopHeroTimer() {
    if (heroTimer) {
        clearInterval(heroTimer);
        heroTimer = null;
    }
}


function restartHeroTimer() {
    startHeroTimer();
}

// ========================================
// FILM REEL INTERACTIONS
// ========================================

function initializeReels() {

    document.querySelectorAll(".film-track").forEach(track => {

        let isDragging = false;
        let startX = 0;
        let scrollStart = 0;

        // Mouse drag

        track.addEventListener("mousedown", event => {
            if (event.target.closest(".movie-card")) {
                return;
            }

            isDragging = true;
            startX = event.pageX;
            scrollStart = track.scrollLeft;

            track.classList.add("is-dragging");
        });

        window.addEventListener("mouseup", () => {
            isDragging = false;
            track.classList.remove("is-dragging");
        });

        track.addEventListener("mouseleave", () => {
            isDragging = false;
            track.classList.remove("is-dragging");
        });

        track.addEventListener("mousemove", event => {
            if (!isDragging) return;

            event.preventDefault();

            const distance = event.pageX - startX;

            track.scrollLeft = scrollStart - distance * 1.3;
        });

        // Mouse wheel -> horizontal movement

        track.addEventListener("wheel", event => {
            if (Math.abs(event.deltaY) > Math.abs(event.deltaX)) {
                event.preventDefault();

                track.scrollBy({
                    left: event.deltaY * 1.2,
                    behavior: "auto"
                });
            }
        }, { passive: false });

    });


    // Navigation arrows

    document.querySelectorAll(".reel-arrow").forEach(button => {

        button.addEventListener("click", () => {
            const section = button.closest(".movie-section");
            const track = section.querySelector(".film-track");

            const direction = Number(button.dataset.direction);

            track.scrollBy({
                left: direction * 550,
                behavior: "smooth"
            });
        });

    });
}


// ========================================
// MOVIE DETAILS MODAL
// ========================================

function createMovieModal() {
    const modal = document.createElement("div");

    modal.id = "movie-modal";
    modal.className = "movie-modal";

    modal.innerHTML = `
        <div class="modal-backdrop"></div>

        <div class="modal-content" role="dialog" aria-modal="true">

            <button class="modal-close" aria-label="Close">×</button>

            <div class="modal-body">
                <p class="loading">Loading film details...</p>
            </div>

        </div>
    `;

    document.body.appendChild(modal);

    modal.querySelector(".modal-close").addEventListener(
        "click",
        closeMovieModal
    );

    modal.querySelector(".modal-backdrop").addEventListener(
        "click",
        closeMovieModal
    );

    document.addEventListener("keydown", event => {
        if (event.key === "Escape") {
            closeMovieModal();
        }
    });

    return modal;
}

const movieModal = createMovieModal();


function closeMovieModal() {
    movieModal.classList.remove("active");
    document.body.classList.remove("modal-open");
}


async function openMovieDetails(movieId) {
    if (!movieId) return;

    movieModal.classList.add("active");
    document.body.classList.add("modal-open");

    const body = movieModal.querySelector(".modal-body");

    body.innerHTML = `
        <p class="loading">Loading cinematic details...</p>
    `;

    try {
        const response = await fetch(`/movies/details/${movieId}`);

        if (!response.ok) {
            throw new Error("Unable to load movie details.");
        }

        const data = await response.json();

        const movie = data.movie || data;

        const backdrop = movie.backdrop_path
            ? `${IMAGE_BASE}original${movie.backdrop_path}`
            : "";

        const poster = movie.poster_path
            ? `${IMAGE_BASE}w500${movie.poster_path}`
            : "";

       const directors = (data.directors || [])
            .map(person => escapeHTML(
            typeof person === "string" ? person : person.name
        ))
    .join(", ");

        const cast = (data.cast || [])
            .slice(0, 8)
            .map(person => escapeHTML(person.name))
            .join(" · ");

        const trailer = (data.trailers || []).find(
            video => video.site === "YouTube"
        );

        body.innerHTML = `
            <div
                class="modal-hero"
                style="${backdrop ? `background-image: url('${backdrop}')` : ""}"
            >
                <div class="modal-hero-overlay"></div>

                <div class="modal-title">
                    <span class="eyebrow">CINEFILM PRESENTS</span>
                    <h2>${escapeHTML(movie.title || "Untitled")}</h2>

                    <p>
                        ${movie.release_date?.substring(0, 4) || "N/A"}
                        · ★ ${Number(movie.vote_average || 0).toFixed(1)}
                    </p>
                </div>
            </div>

            <div class="modal-details">

                ${
                    poster
                    ? `<img class="modal-poster" src="${poster}" alt="">`
                    : ""
                }

                <div class="modal-description">
                    <span class="eyebrow">THE STORY</span>

                    <p>
                        ${escapeHTML(movie.overview || "No synopsis available.")}
                    </p>

                    <div class="user-rating-panel">
                        <span class="eyebrow">YOUR RATING</span>

                        ${
                            data.can_rate
                            ? `
                                <div
                                    class="rating-stars"
                                    data-tmdb-id="${movie.tmdb_id}"
                                    data-current-rating="${data.user_rating || 0}"
                                    role="group"
                                    aria-label="Rate this movie from 0.5 to 10"
                                >
                                    ${Array.from({ length: 20 }, (_, index) => {
                                        const score = (index + 1) / 2;
                                        const halfClass = index % 2 === 0
                                            ? "star-left"
                                            : "star-right";

                                        return `
                                            <button
                                                type="button"
                                                class="rating-half-star ${halfClass}"
                                                data-rating-value="${score}"
                                                aria-label="${score} out of 10"
                                                title="${score}/10"
                                            >★</button>
                                        `;
                                    }).join("")}
                                </div>

                                <div class="rating-feedback">
                                    <span class="rating-score">
                                        ${data.user_rating
                                            ? `${Number(data.user_rating).toFixed(1)} / 10`
                                            : "Choose your rating"}
                                    </span>

                                    <span class="rating-status" aria-live="polite"></span>
                                </div>
                            `
                            : `
                                <p class="rating-login-message">
                                    Log in to rate this movie.
                                </p>
                            `
                        }
                    </div>

                    ${
                        directors
                        ? `
                            <div class="detail-row">
                                <span>DIRECTOR</span>
                                <p>${directors}</p>
                            </div>
                        `
                        : ""
                    }

                    ${
                        cast
                        ? `
                            <div class="detail-row">
                                <span>STARRING</span>
                                <p>${cast}</p>
                            </div>
                        `
                        : ""
                    }

                    ${
                        trailer
                        ? `
                            <a
                                class="primary-btn trailer-btn"
                                href="https://www.youtube.com/watch?v=${encodeURIComponent(trailer.key)}"
                                target="_blank"
                                rel="noopener noreferrer"
                            >
                                Watch trailer ↗
                            </a>
                        `
                        : ""
                    }
                </div>
            </div>
            <section class="film-community" data-movie-community-id="${movie.tmdb_id || movieId}">
                <div class="community-loading">🍿 Loading the film club lounge...</div>
            </section>
        `;

        loadMovieCommunity(movie.tmdb_id || movieId);

    } catch (error) {
        body.innerHTML = `
            <p class="error-message">
                Unable to load movie details. Please try again.
            </p>
        `;

        console.error(error);
    }
}

// ========================================
// ANIMATED MOVIE RATING
// ========================================

function updateRatingStars(container, score) {
    container.querySelectorAll(".rating-half-star").forEach(button => {
        const value = Number(button.dataset.ratingValue);

        button.classList.toggle("active", value <= score);
    });

    const scoreLabel = container
        .closest(".user-rating-panel")
        .querySelector(".rating-score");

    scoreLabel.textContent = score
        ? `${Number(score).toFixed(1)} / 10`
        : "Choose your rating";
}


movieModal.addEventListener("mouseover", event => {
    const button = event.target.closest(".rating-half-star");

    if (!button) return;

    const container = button.closest(".rating-stars");

    updateRatingStars(
        container,
        Number(button.dataset.ratingValue)
    );
});


movieModal.addEventListener("mouseleave", () => {
    const container = movieModal.querySelector(".rating-stars");

    if (!container) return;

    updateRatingStars(
        container,
        Number(container.dataset.currentRating)
    );
});


movieModal.addEventListener("click", async event => {
    const button = event.target.closest(".rating-half-star");

    if (!button) return;

    const container = button.closest(".rating-stars");
    const score = Number(button.dataset.ratingValue);
    const tmdbId = container.dataset.tmdbId;

    const panel = container.closest(".user-rating-panel");
    const status = panel.querySelector(".rating-status");

    if (!Number.isFinite(score) || !tmdbId) return;

    container.querySelectorAll("button").forEach(star => {
        star.disabled = true;
    });

    status.textContent = "Saving...";
    status.classList.remove("rating-success");

    try {
        const response = await fetch(`/movies/${tmdbId}/rating`, {
            method: "POST",
            headers: {
                "Content-Type": "application/json",
                "X-CSRFToken": getCSRFToken()
            },
            body: JSON.stringify({ score })
        });

        const responseText = await response.text();

        let data;

        try {
           data = JSON.parse(responseText);
            } catch {
               throw new Error(
               `Server returned HTML instead of JSON (HTTP ${response.status}). Check CSRF or login.`
           );
}

        if (!response.ok) {
            throw new Error(data.error || "Unable to save rating.");
        }

        container.dataset.currentRating = data.score;

        updateRatingStars(container, data.score);

        container.classList.remove("rating-celebrate");
        void container.offsetWidth;
        container.classList.add("rating-celebrate");

        status.textContent = "✓ Rating saved";
        status.classList.add("rating-success");

    } catch (error) {
        status.textContent = error.message;
    } finally {
        container.querySelectorAll("button").forEach(star => {
            star.disabled = false;
        });
    }
});

// Movie selection

document.addEventListener("click", event => {
    const card = event.target.closest(".movie-card");

    if (!card) return;

    openMovieDetails(card.dataset.movieId);
});

document.addEventListener("keydown", event => {
    const card = event.target.closest(".movie-card");

    if (!card) return;

    if (event.key === "Enter" || event.key === " ") {
        event.preventDefault();
        openMovieDetails(card.dataset.movieId);
    }
});


// ========================================
// SEARCH
// ========================================

function escapeHTML(value) {
    return String(value).replace(/[&<>"']/g, character => ({
        "&": "&amp;",
        "<": "&lt;",
        ">": "&gt;",
        '"': "&quot;",
        "'": "&#039;"
    })[character]);
}


// ========================================
// TMDB MOVIE SEARCH
// ========================================

const searchInput = document.getElementById("movie-search");
const searchSection = document.getElementById("search-results-section");
const searchResults = document.getElementById("search-results");
const searchTitle = document.getElementById("search-results-title");
const searchStatus = document.getElementById("search-status");
const searchLoadMore = document.getElementById("search-load-more");

let searchTimer = null;
let searchPage = 1;
let searchTotalPages = 1;
let currentSearchQuery = "";
let searchRequestId = 0;

async function searchMovies(query, page = 1, append = false) {
    const requestId = ++searchRequestId;

    searchLoadMore.disabled = true;

    if (!append) {
        searchSection.hidden = false;
        searchResults.innerHTML = "";
        searchLoadMore.hidden = true;
        searchStatus.textContent = "Searching movies...";
    }

    try {
        const response = await fetch(
            `/movies/search?q=${encodeURIComponent(query)}&page=${page}`
        );

        const data = await response.json();

        if (requestId !== searchRequestId) {
            return;
        }

        if (!response.ok) {
            throw new Error(data.error || "Unable to search movies.");
        }

        const movies = data.movies || [];

        searchPage = data.page;
        searchTotalPages = data.total_pages;

        if (!movies.length && !append) {
            searchStatus.textContent = "No movies found.";
            searchResults.innerHTML = "";
            return;
        }

        if (!append) {
            searchTitle.textContent = `Results for "${query}"`;
        }

        renderMovies(movies, searchResults, append);

        searchStatus.textContent =
            `${data.total_results} movies found`;

        searchLoadMore.hidden = searchPage >= searchTotalPages;

    } catch (error) {
        if (requestId !== searchRequestId) {
            return;
        }

        searchStatus.textContent = error.message;
        console.error(error);

    } finally {
        if (requestId === searchRequestId) {
            searchLoadMore.disabled = false;
        }
    }
}


searchInput.addEventListener("input", event => {
    const query = event.target.value.trim();

    clearTimeout(searchTimer);

    currentSearchQuery = query;
    searchPage = 1;

    if (!query) {
        searchRequestId++;
        searchSection.hidden = true;
        searchResults.innerHTML = "";
        searchStatus.textContent = "";
        searchLoadMore.hidden = true;
        return;
    }

    searchTimer = setTimeout(() => {
        searchMovies(query);
    }, 400);
});


searchLoadMore.addEventListener("click", () => {
    if (searchPage < searchTotalPages) {
        searchMovies(
            currentSearchQuery,
            searchPage + 1,
            true
        );
    }
});


// ========================================
// INITIALIZATION
// ========================================

initializeReels();
initializeHero();

collections.forEach(collection => {
    loadMovies(collection.endpoint, collection.element);
});

// ========================================
// CINEFILM POPCORN LOADER
// ========================================

(() => {
    const loader = document.getElementById("popcorn-loader");

    if (!loader) return;

    const startTime = performance.now();
    const minimumDisplayTime = 1900;
    let hiding = false;

    function hideLoader() {
        if (hiding) return;
        hiding = true;

        const elapsed = performance.now() - startTime;
        const remaining = Math.max(0, minimumDisplayTime - elapsed);

        window.setTimeout(() => {
            loader.classList.add("is-hidden");

            window.setTimeout(() => {
                loader.remove();
            }, 700);

        }, remaining);
    }

    if (document.readyState === "loading") {
        document.addEventListener("DOMContentLoaded", hideLoader, {
            once: true
        });
    } else {
        hideLoader();
    }

    // Fallback in case something delays page loading.
    window.setTimeout(hideLoader, 5000);
})();

// ========================================
// MOOD-BASED FILM DISCOVERY
// ========================================

const moodNames = {
    happy: "Feel-good films",
    heartbroken: "Films for a broken heart",
    romantic: "Stories about love",
    "mind-blown": "Films that challenge your mind",
    melancholic: "Deep and atmospheric cinema",
    motivated: "Films that inspire",
    thrilled: "Edge-of-your-seat cinema",
    adventurous: "Extraordinary adventures"
};

let selectedMood = null;
let moodPage = 1;
let moodTotalPages = 1;
let moodLoading = false;

const moodCards = document.querySelectorAll(".mood-card");
const moodResults = document.getElementById("mood-results");
const moodFilmGrid = document.getElementById("mood-film-grid");
const moodResultsTitle = document.getElementById("mood-results-title");
const moodLoadMore = document.getElementById("mood-load-more");


async function loadMoodMovies(mood, page = 1) {
    if (moodLoading) return;

    moodLoading = true;

    if (page === 1) {
        moodFilmGrid.innerHTML = `
            <p class="loading">Finding films that match your mood...</p>
        `;
    }

    moodLoadMore.disabled = true;

    try {
        const response = await fetch(
            `/movies/mood/${encodeURIComponent(mood)}?page=${page}`
        );

        if (!response.ok) {
            throw new Error("Unable to find mood recommendations.");
        }

        const data = await response.json();

        moodPage = data.page;
        moodTotalPages = data.total_pages;

        const movies = data.movies || [];

        if (page === 1 && !movies.length) {
            moodFilmGrid.innerHTML = `
                <p class="loading">No films found. Try another mood.</p>
            `;
            return;
        }

        const cards = movies.map((movie, index) => {
            const poster = movie.poster_path
                ? `${IMAGE_BASE}w500${movie.poster_path}`
                : null;

            const year = movie.release_date
                ? movie.release_date.substring(0, 4)
                : "N/A";

            const rating = Number(
                movie.vote_average || 0
            ).toFixed(1);
            const isComingSoon =
            movie.release_date &&
            new Date(`${movie.release_date}T00:00:00`) > new Date();

            return `
                <article
                    class="movie-card ${isComingSoon ? "coming-soon-card" : ""}"
                    data-movie-id="${movie.tmdb_id}"
                    tabindex="0"
                    role="button"
                    aria-label="View ${escapeHTML(movie.title)} details"
                >
                    <div class="frame-number">
                        FRAME ${String((page - 1) * 20 + index + 1).padStart(3, "0")}
                    </div>

                    <div class="poster-wrapper">
                        ${
                            poster
                            ? `
                                <img
                                    src="${poster}"
                                    alt="${escapeHTML(movie.title)}"
                                    loading="lazy"
                                >
                            `
                            : `<div class="poster-placeholder">NO POSTER</div>`
                        }

                                                ${isComingSoon ? `
                            <svg
                                class="coming-soon-lightning"
                                viewBox="0 0 100 150"
                                preserveAspectRatio="none"
                                aria-hidden="true"
                            >
                                <path
                                    class="lightning-glow"
                                    d="M 4 8 L 15 5 L 22 7 L 31 4 L 39 7 L 48 3 L 58 6 L 68 4 L 77 8 L 88 5 L 96 10 L 93 20 L 97 29 L 94 39 L 98 48 L 94 58 L 97 68 L 93 78 L 96 88 L 92 98 L 96 108 L 92 118 L 95 128 L 90 138 L 80 142 L 70 139 L 60 144 L 50 140 L 40 145 L 30 141 L 20 144 L 10 139 L 5 130 L 8 120 L 4 110 L 7 100 L 3 90 L 7 80 L 4 70 L 8 60 L 4 50 L 8 40 L 5 30 L 9 20 Z"
                                />
                                <path
                                    class="lightning-core"
                                    d="M 4 8 L 15 5 L 22 7 L 31 4 L 39 7 L 48 3 L 58 6 L 68 4 L 77 8 L 88 5 L 96 10 L 93 20 L 97 29 L 94 39 L 98 48 L 94 58 L 97 68 L 93 78 L 96 88 L 92 98 L 96 108 L 92 118 L 95 128 L 90 138 L 80 142 L 70 139 L 60 144 L 50 140 L 40 145 L 30 141 L 20 144 L 10 139 L 5 130 L 8 120 L 4 110 L 7 100 L 3 90 L 7 80 L 4 70 L 8 60 L 4 50 L 8 40 L 5 30 L 9 20 Z"
                                />
                            </svg>
                        ` : ""}

                        <div class="poster-overlay">
                            <span>★ ${rating}</span>
                            <span class="view-film">VIEW FILM ↗</span>
                        </div>

                    </div>

                    <div class="movie-info">
                        <h3>${escapeHTML(movie.title)}</h3>

                        <div class="movie-meta">
                            <span>${year}</span>
                            <span>★ ${rating}</span>
                        </div>

                        <button class="watchlist-btn" data-watchlist-id="${movie.tmdb_id}" type="button">＋ Watchlist</button>
                    </div>
                </article>
            `;
        }).join("");

        if (page === 1) {
            moodFilmGrid.innerHTML = cards;
        } else {
            moodFilmGrid.insertAdjacentHTML("beforeend", cards);
        }

        moodLoadMore.hidden = moodPage >= moodTotalPages;

    } catch (error) {
        if (page === 1) {
            moodFilmGrid.innerHTML = `
                <p class="error-message">
                    Unable to load recommendations. Please try again.
                </p>
            `;
        }

        console.error(error);

    } finally {
        moodLoading = false;
        moodLoadMore.disabled = false;
    }
}


moodCards.forEach(card => {
    card.addEventListener("click", () => {
        const mood = card.dataset.mood;

        selectedMood = mood;
        moodPage = 1;

        moodCards.forEach(item => {
            item.classList.toggle("selected", item === card);
            item.setAttribute(
                "aria-pressed",
                item === card ? "true" : "false"
            );
        });

        moodResults.hidden = false;

        moodResultsTitle.textContent = moodNames[mood];

        loadMoodMovies(mood, 1);

        moodResults.scrollIntoView({
            behavior: "smooth",
            block: "start"
        });
    });
});


document.getElementById("clear-mood").addEventListener("click", () => {
    selectedMood = null;
    moodPage = 1;

    moodCards.forEach(card => {
        card.classList.remove("selected");
        card.setAttribute("aria-pressed", "false");
    });

    moodResults.hidden = true;
});


moodLoadMore.addEventListener("click", () => {
    if (!selectedMood || moodPage >= moodTotalPages) return;

    loadMoodMovies(selectedMood, moodPage + 1);
});

document.addEventListener("click", async event => {
    const button = event.target.closest(".watchlist-btn");

    if (!button) return;

    event.preventDefault();
    event.stopPropagation();

    const movieId = button.dataset.watchlistId;

    button.disabled = true;

    try {
        const response = await fetch(`/movies/watchlist/${movieId}`, {
            method: "POST",
            headers: {
                "X-CSRFToken": getCSRFToken()
            }
        });

        const data = await response.json();

        if (response.status === 401) {
            window.location.href = "/auth/login";
            return;
        }

        if (!response.ok) {
            throw new Error(data.error || data.message || "Unable to add movie.");
        }

        button.textContent = "✓ Added";
        button.classList.add("watchlist-added");

    } catch (error) {
        alert(error.message);
        button.disabled = false;
    }
});

function getCSRFToken() {
    return document.querySelector('meta[name="csrf-token"]')?.content || "";
}
// ========================================
// PERSONALIZED FOR YOU RECOMMENDATIONS
// ========================================

const forYouGrid = document.getElementById("for-you-grid");
const forYouLoadMore = document.getElementById("for-you-load-more");

let forYouPage = 1;
let forYouTotalPages = 1;
let forYouLoading = false;


async function loadForYouMovies(page = 1) {
    if (!forYouGrid || forYouLoading) return;

    forYouLoading = true;

    if (page === 1) {
        forYouGrid.innerHTML = `
            <p class="loading">Finding films you'll love...</p>
        `;
    }

    if (forYouLoadMore) {
        forYouLoadMore.disabled = true;
    }

    try {
        const response = await fetch(`/movies/for-you?page=${page}`);

        if (response.status === 401) {
            window.location.href = "/auth/login";
            return;
        }

        if (!response.ok) {
            throw new Error("Unable to load personalized recommendations.");
        }

        const data = await response.json();

        forYouPage = data.page;
        forYouTotalPages = data.total_pages;

        const movies = data.movies || [];

        if (page === 1 && movies.length === 0) {
            forYouGrid.innerHTML = `
                <p class="loading">
                    No recommendations available yet.
                    Try adding favorite genres or rating some films!
                </p>
            `;
        } else {
            renderMovies(movies, forYouGrid, page > 1);
        }

        if (forYouLoadMore) {
            forYouLoadMore.hidden =
                movies.length === 0 || forYouPage >= forYouTotalPages;
        }

    } catch (error) {
        if (page === 1) {
            forYouGrid.innerHTML = `
                <p class="error-message">
                    Unable to load your recommendations. Please try again later.
                </p>
            `;
        }

        console.error("For You error:", error);

    } finally {
        forYouLoading = false;

        if (forYouLoadMore) {
            forYouLoadMore.disabled = false;
        }
    }
}


if (forYouGrid) {
    loadForYouMovies();
}

if (forYouLoadMore) {
    forYouLoadMore.addEventListener("click", () => {
        if (forYouPage < forYouTotalPages) {
            loadForYouMovies(forYouPage + 1);
        }
    });
}


// ========================================
// FILM CLUB LOUNGE — COMMENTS & REACTIONS
// ========================================

function popcornBurst(button) {
    if (!button) return;
    const rect = button.getBoundingClientRect();
    const burst = document.createElement("span");
    burst.className = "popcorn-burst";
    burst.textContent = "🍿";
    burst.setAttribute("aria-hidden", "true");
    burst.style.left = `${rect.left + rect.width / 2 + window.scrollX}px`;
    burst.style.top = `${rect.top + window.scrollY}px`;
    document.body.appendChild(burst);
    burst.addEventListener("animationend", () => burst.remove(), { once: true });
}

function formatCommentDate(value) {
    if (!value) return "Just now";
    const date = new Date(value);
    if (Number.isNaN(date.getTime())) return "Just now";
    return new Intl.DateTimeFormat(undefined, {
        dateStyle: "medium",
        timeStyle: "short"
    }).format(date);
}

function commentAvatar(comment) {
    const name = comment.display_name || comment.username || "Cinefilm user";
    return comment.avatar_url
        ? `<div class="comment-avatar"><img src="${escapeHTML(comment.avatar_url)}" alt=""></div>`
        : `<div class="comment-avatar" aria-hidden="true">${escapeHTML(name.slice(0, 1).toUpperCase())}</div>`;
}

function renderComment(comment, isReply = false) {
    const name = comment.display_name || comment.username || "Cinefilm user";
    const replies = !isReply && Array.isArray(comment.replies)
        ? comment.replies.map(reply => renderComment(reply, true)).join("")
        : "";
    return `
        <article class="cine-comment ${isReply ? "cine-comment-reply" : ""}" data-comment-id="${Number(comment.id)}">
            ${commentAvatar(comment)}
            <div class="comment-main">
                <div class="comment-byline">
                    <strong>${escapeHTML(name)}</strong>
                    <time>${escapeHTML(formatCommentDate(comment.created_at))}</time>
                </div>
                <p class="comment-copy">${escapeHTML(comment.content || "")}</p>
                <div class="comment-actions">
                    <button type="button" class="comment-like-btn ${comment.liked ? "is-liked" : ""}" data-comment-like="${Number(comment.id)}" aria-pressed="${comment.liked ? "true" : "false"}" ${CINEFILM_LOGGED_IN ? "" : "disabled title=\"Log in to like comments\""}>
                        ${comment.liked ? "♥" : "♡"} Like <span>${Number(comment.like_count || 0)}</span>
                    </button>
                    ${!isReply && CINEFILM_LOGGED_IN ? `<button type="button" class="comment-reply-btn" data-reply-toggle="${Number(comment.id)}">↳ Reply</button>` : ""}
                </div>
                ${!isReply && CINEFILM_LOGGED_IN ? `<form class="reply-form" data-reply-form="${Number(comment.id)}" hidden><textarea name="content" maxlength="1000" placeholder="Add to the conversation..." required></textarea><div class="comment-form-footer"><span>Keep it kind. Keep it cinematic.</span><button class="comment-submit-btn" type="submit">Post reply ↗</button></div><p class="form-error" aria-live="polite"></p></form>` : ""}
                ${replies ? `<div class="comment-replies">${replies}</div>` : ""}
            </div>
        </article>
    `;
}

async function loadMovieCommunity(tmdbId) {
    const community = document.querySelector(`.film-community[data-movie-community-id="${CSS.escape(String(tmdbId))}"]`);
    if (!community) return;
    try {
        const response = await fetch(`/movies/${encodeURIComponent(tmdbId)}/comments`);
        const data = await response.json();
        if (!response.ok) throw new Error(data.error || "Unable to load the discussion.");
        const comments = data.comments || [];
        const commentCount = comments.reduce((total, item) => total + 1 + (item.replies || []).length, 0);
        community.innerHTML = `
            <div class="community-heading">
                <div><span class="eyebrow">THE FILM CLUB</span><h3>After the <span>credits</span></h3><p>Share a thought. Find your people. Keep the conversation rolling.</p></div>
                <div class="community-count"><strong>${commentCount}</strong><span>COMMENTS</span></div>
            </div>
            <div class="movie-like-row">
                <button type="button" class="movie-like-btn ${data.movie_liked ? "is-liked" : ""}" data-movie-like="${Number(tmdbId)}" aria-pressed="${data.movie_liked ? "true" : "false"}" ${CINEFILM_LOGGED_IN ? "" : "disabled title=\"Log in to like this film\""}>
                    <span aria-hidden="true">${data.movie_liked ? "♥" : "♡"}</span> I love this film <b>${Number(data.movie_like_count || 0)}</b>
                </button>
                <span>Good films are even better when shared.</span>
            </div>
            ${CINEFILM_LOGGED_IN ? `
                <form class="main-comment-form" data-main-comment-form>
                    <textarea name="content" maxlength="1000" placeholder="What did this film make you feel? Drop your review, favorite scene, or hot take..." required></textarea>
                    <div class="comment-form-footer"><span>Up to 1,000 characters · Be respectful</span><button class="comment-submit-btn" type="submit">Post comment ↗</button></div>
                    <p class="form-error" aria-live="polite"></p>
                </form>
            ` : `<p class="community-login-prompt"><a href="/auth/login">Log in</a> to comment, reply, and leave some love.</p>`}
            <div class="comment-list">
                ${comments.length ? comments.map(comment => renderComment(comment)).join("") : `<div class="empty-comments"><span>🍿</span><strong>It's quiet in this cinema...</strong><p>Be the first to start the conversation.</p></div>`}
            </div>
        `;
    } catch (error) {
        community.innerHTML = `<p class="community-error">${escapeHTML(error.message || "Unable to load comments.")} <button type="button" class="comment-retry-btn" data-community-retry="${Number(tmdbId)}">Try again</button></p>`;
    }
}

async function submitCommunityComment(form, tmdbId, parentId = null) {
    const textarea = form.querySelector("textarea[name='content']");
    const button = form.querySelector("button[type='submit']");
    const errorNode = form.querySelector(".form-error");
    const content = textarea.value.trim();
    if (!content) {
        errorNode.textContent = "Write something before posting.";
        return;
    }
    button.disabled = true;
    errorNode.textContent = "";
    try {
        const response = await fetch(`/movies/${encodeURIComponent(tmdbId)}/comments`, {
            method: "POST",
            headers: { "Content-Type": "application/json", "X-CSRFToken": getCSRFToken() },
            body: JSON.stringify({ content, parent_id: parentId })
        });
        const data = await response.json();
        if (!response.ok) throw new Error(data.error || "Unable to post your comment.");
        await loadMovieCommunity(tmdbId);
    } catch (error) {
        errorNode.textContent = error.message;
        button.disabled = false;
    }
}

document.addEventListener("submit", event => {
    const mainForm = event.target.closest("[data-main-comment-form]");
    const replyForm = event.target.closest("[data-reply-form]");
    if (!mainForm && !replyForm) return;
    event.preventDefault();
    const community = event.target.closest(".film-community");
    const tmdbId = community?.dataset.movieCommunityId;
    if (!tmdbId) return;
    const parentId = replyForm ? Number(replyForm.dataset.replyForm) : null;
    submitCommunityComment(event.target, tmdbId, parentId);
});

document.addEventListener("click", async event => {
    const retry = event.target.closest("[data-community-retry]");
    if (retry) {
        loadMovieCommunity(retry.dataset.communityRetry);
        return;
    }
    const replyToggle = event.target.closest("[data-reply-toggle]");
    if (replyToggle) {
        const form = replyToggle.closest(".comment-main")?.querySelector(`[data-reply-form="${CSS.escape(replyToggle.dataset.replyToggle)}"]`);
        if (form) {
            form.hidden = !form.hidden;
            if (!form.hidden) form.querySelector("textarea")?.focus();
        }
        return;
    }
    const movieLike = event.target.closest("[data-movie-like]");
    const commentLike = event.target.closest("[data-comment-like]");
    if (!movieLike && !commentLike) return;
    const button = movieLike || commentLike;
    if (!CINEFILM_LOGGED_IN) {
        window.location.href = "/auth/login";
        return;
    }
    button.disabled = true;
    try {
        const url = movieLike
            ? `/movies/${encodeURIComponent(movieLike.dataset.movieLike)}/like`
            : `/movies/comments/${encodeURIComponent(commentLike.dataset.commentLike)}/like`;
        const response = await fetch(url, {
            method: "POST",
            headers: { "X-CSRFToken": getCSRFToken() }
        });
        const data = await response.json();
        if (!response.ok) throw new Error(data.error || "Unable to update your like.");
        if (movieLike) {
            movieLike.classList.toggle("is-liked", data.liked);
            movieLike.setAttribute("aria-pressed", String(data.liked));
            movieLike.querySelector("span").textContent = data.liked ? "♥" : "♡";
            movieLike.querySelector("b").textContent = data.like_count;
        } else {
            commentLike.classList.toggle("is-liked", data.liked);
            commentLike.setAttribute("aria-pressed", String(data.liked));
            commentLike.innerHTML = `${data.liked ? "♥" : "♡"} Like <span>${data.like_count}</span>`;
        }
        if (data.liked) popcornBurst(button);
    } catch (error) {
        const community = button.closest(".film-community");
        if (community) {
            let message = community.querySelector(".community-action-error");
            if (!message) {
                message = document.createElement("p");
                message.className = "community-action-error form-error";
                community.prepend(message);
            }
            message.textContent = error.message;
        }
    } finally {
        button.disabled = false;
    }
});
