document.addEventListener("DOMContentLoaded", () => {
    const searchInput = document.getElementById("top-actor-search");
    const resultsContainer = document.getElementById("top-actor-search-results");
    const selectedContainer = document.getElementById("selected-top-actors");
    const hiddenInput = document.getElementById("top-actors-data");

    if (!searchInput || !resultsContainer || !selectedContainer || !hiddenInput) {
        return;
    }

    const IMAGE_BASE = "https://image.tmdb.org/t/p/w342";

    let selectedActors = [];

    try {
        const parsed = JSON.parse(hiddenInput.value || "[]");

        if (Array.isArray(parsed)) {
            selectedActors = parsed
                .filter(actor => actor && typeof actor === "object"
                    && actor.tmdb_id && actor.name)
                .slice(0, 5);
        }
    } catch (error) {
        console.error("Could not load saved actors:", error);
    }

    function escapeHTML(value) {
        return String(value ?? "").replace(/[&<>"']/g, character => ({
            "&": "&amp;",
            "<": "&lt;",
            ">": "&gt;",
            '"': "&quot;",
            "'": "&#039;"
        })[character]);
    }

    function syncInput() {
        hiddenInput.value = JSON.stringify(selectedActors);
    }

    function renderSelected() {
        selectedContainer.innerHTML = "";

        selectedActors.forEach((actor, index) => {
            const card = document.createElement("div");
            card.className = "selected-top-movie";

            const image = actor.profile_path
                ? `${IMAGE_BASE}${actor.profile_path}`
                : "";

            card.innerHTML = `
                ${image
                    ? `<img src="${escapeHTML(image)}" alt="${escapeHTML(actor.name)}">`
                    : `<div class="top-movie-no-poster">No photo</div>`
                }

                <button
                    type="button"
                    class="remove-top-actor"
                    data-index="${index}"
                    aria-label="Remove ${escapeHTML(actor.name)}"
                >×</button>

                <h4>${escapeHTML(actor.name)}</h4>
            `;

            selectedContainer.appendChild(card);
        });

        syncInput();
    }

    function renderResults(actors) {
        resultsContainer.innerHTML = "";

        if (!actors.length) {
            resultsContainer.innerHTML =
                '<p class="top-movie-message">No actors found.</p>';
            return;
        }

        actors.forEach(actor => {
            const alreadySelected = selectedActors.some(
                selected => Number(selected.tmdb_id) === Number(actor.id)
            );

            const result = document.createElement("div");
            result.className = "top-movie-result";

            const image = actor.profile_path
                ? `${IMAGE_BASE}${actor.profile_path}`
                : "";

            result.innerHTML = `
                ${image
                    ? `<img src="${escapeHTML(image)}" alt="">`
                    : `<div class="top-movie-no-poster">No photo</div>`
                }

                <div class="top-movie-result-info">
                    <h4>${escapeHTML(actor.name)}</h4>
                    <span>${escapeHTML(actor.known_for_department || "Actor")}</span>
                </div>

                <span>${alreadySelected ? "Added ✓" : "＋"}</span>
            `;

            if (!alreadySelected) {
                result.addEventListener("click", () => {
                    if (selectedActors.length >= 5) {
                        alert("You can select a maximum of 5 actors.");
                        return;
                    }

                    selectedActors.push({
                        tmdb_id: actor.id,
                        name: actor.name,
                        profile_path: actor.profile_path
                    });

                    renderSelected();
                    renderResults(actors);
                });
            }

            resultsContainer.appendChild(result);
        });
    }

    let searchTimeout;
    let requestId = 0;

    searchInput.addEventListener("input", () => {
        clearTimeout(searchTimeout);

        const query = searchInput.value.trim();
        const currentRequest = ++requestId;

        if (!query) {
            resultsContainer.innerHTML = "";
            return;
        }

        searchTimeout = setTimeout(async () => {
            resultsContainer.innerHTML =
                '<p class="top-movie-message">Searching...</p>';

            try {
                const response = await fetch(
                    `/movies/people/search?q=${encodeURIComponent(query)}`
                );

                if (!response.ok) {
                    throw new Error("Actor search failed.");
                }

                const data = await response.json();

                if (currentRequest !== requestId) return;

                renderResults(data.people || []);

            } catch (error) {
                if (currentRequest !== requestId) return;

                console.error(error);

                resultsContainer.innerHTML =
                    '<p class="top-movie-message">Could not search actors. Please try again.</p>';
            }
        }, 350);
    });

    selectedContainer.addEventListener("click", event => {
        const button = event.target.closest(".remove-top-actor");

        if (!button) return;

        selectedActors.splice(Number(button.dataset.index), 1);

        renderSelected();

        if (searchInput.value.trim()) {
            searchInput.dispatchEvent(new Event("input"));
        }
    });

    renderSelected();
});