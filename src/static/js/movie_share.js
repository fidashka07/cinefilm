(() => {
    const modal = document.getElementById("movie-share-modal");
    const peopleContainer = document.getElementById("movie-share-people");
    const submitButton = document.getElementById("movie-share-submit");
    const status = document.getElementById("movie-share-status");

    if (!modal || !peopleContainer || !submitButton || !status) return;

    let selectedMovie = null;
    let people = [];

    const escapeHTML = value =>
        String(value ?? "").replace(/[&<>"']/g, char => ({
            "&": "&amp;",
            "<": "&lt;",
            ">": "&gt;",
            '"': "&quot;",
            "'": "&#039;"
        })[char]);

    function selectedIds() {
        return [
            ...peopleContainer.querySelectorAll(
                "input[name='share-recipient']:checked"
            )
        ].map(input => Number(input.value));
    }

    function renderPeople() {
        if (!people.length) {
            peopleContainer.innerHTML =
                '<p class="movie-share-empty">You are not following anyone yet.</p>';

            submitButton.disabled = true;
            return;
        }

        peopleContainer.innerHTML = people.map(person => `
            <label class="movie-share-person">
                <input
                    type="checkbox"
                    name="share-recipient"
                    value="${person.id}"
                >

                <span class="movie-share-avatar">
                    ${person.avatar_url
                        ? `<img src="${escapeHTML(person.avatar_url)}" alt="">`
                        : escapeHTML((person.name || person.username).charAt(0).toUpperCase())
                    }
                </span>

                <span class="movie-share-person-name">
                    <strong>${escapeHTML(person.name)}</strong>
                    <small>@${escapeHTML(person.username)}</small>
                </span>

                <span class="movie-share-check">✓</span>
            </label>
        `).join("");

        peopleContainer.querySelectorAll("input").forEach(input => {
            input.addEventListener("change", () => {
                submitButton.disabled = selectedIds().length === 0;
            });
        });

        submitButton.disabled = true;
    }

    async function openShare(button) {
        if (document.body.dataset.authenticated !== "true") {
            window.location.href = "/auth/login";
            return;
        }

        selectedMovie = {
            tmdb_id: Number(button.dataset.shareMovie),
            title: button.dataset.shareTitle || "this movie"
        };

        status.textContent = "";
        submitButton.disabled = true;
        peopleContainer.innerHTML = "<p>Loading people…</p>";

        document.getElementById("movie-share-title").textContent =
            `Share ${selectedMovie.title}`;

        modal.hidden = false;
        modal.setAttribute("aria-hidden", "false");

        document.body.classList.add("movie-share-open");

        try {
            const response = await fetch("/messages/share-recipients");
            const data = await response.json();

            if (!response.ok) {
                throw new Error(data.error || "Could not load people.");
            }

            people = data.people || [];
            renderPeople();

        } catch (error) {
            peopleContainer.innerHTML =
                `<p class="movie-share-empty">${escapeHTML(error.message)}</p>`;
        }
    }

    function closeShare() {
        modal.hidden = true;
        modal.setAttribute("aria-hidden", "true");

        document.body.classList.remove("movie-share-open");

        selectedMovie = null;
    }

    document.addEventListener("click", event => {
        const shareButton = event.target.closest("[data-share-movie]");

        if (shareButton) {
            event.preventDefault();
            event.stopPropagation();

            openShare(shareButton);
            return;
        }

        if (event.target.closest("[data-share-close]")) {
            closeShare();
        }
    });

    document.addEventListener("keydown", event => {
        if (event.key === "Escape" && !modal.hidden) {
            closeShare();
        }
    });

    submitButton.addEventListener("click", async () => {
        if (!selectedMovie) return;

        const recipientIds = selectedIds();

        if (!recipientIds.length) return;

        submitButton.disabled = true;
        status.textContent = "Sending movie…";

        try {
            const response = await fetch("/messages/share-movie", {
                method: "POST",

                headers: {
                    "Content-Type": "application/json",
                    "X-CSRFToken":
                        document.querySelector('meta[name="csrf-token"]')?.content || ""
                },

                body: JSON.stringify({
                    tmdb_id: selectedMovie.tmdb_id,
                    recipient_ids: recipientIds
                })
            });

            const data = await response.json();

            if (!response.ok) {
                throw new Error(data.error || "Could not share this movie.");
            }

            status.textContent =
                `Movie sent to ${data.sent} ${data.sent === 1 ? "person" : "people"}.`;

            window.setTimeout(closeShare, 1100);

        } catch (error) {
            status.textContent = error.message;
            submitButton.disabled = false;
        }
    });
})();