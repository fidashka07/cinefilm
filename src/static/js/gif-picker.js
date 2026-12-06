(() => {
    let modal = null;
    let searchInput = null;
    let results = null;
    let timer = null;
    let activeCallback = null;
    let requestId = 0;

    function close() {
        if (modal) modal.hidden = true;
        activeCallback = null;
    }

    function createModal() {
        if (modal) return;

        modal = document.createElement("div");
        modal.className = "cf-gif-overlay";
        modal.hidden = true;

        modal.innerHTML = `
            <section class="cf-gif-modal" role="dialog" aria-modal="true"
                     aria-label="Choose a GIF">
                <header class="cf-gif-header">
                    <div>
                        <h2>Find a GIF</h2>
                        <p>Make your conversation more expressive.</p>
                    </div>
                    <button type="button" class="cf-gif-close"
                            aria-label="Close">×</button>
                </header>
                <input class="cf-gif-search" type="search"
                       placeholder="Search GIFs..." autocomplete="off">
                <div class="cf-gif-results"></div>
                <footer class="cf-gif-footer">
                    Powered by <strong>GIPHY</strong>
                </footer>
            </section>
        `;

        document.body.appendChild(modal);

        searchInput = modal.querySelector(".cf-gif-search");
        results = modal.querySelector(".cf-gif-results");

        modal.querySelector(".cf-gif-close").addEventListener("click", close);

        modal.addEventListener("click", event => {
            if (event.target === modal) close();
        });

        document.addEventListener("keydown", event => {
            if (event.key === "Escape" && !modal.hidden) close();
        });

        searchInput.addEventListener("input", () => {
            clearTimeout(timer);
            timer = setTimeout(() => load(searchInput.value.trim()), 350);
        });
    }

    async function load(query = "") {
        const id = ++requestId;
        results.innerHTML = '<p class="cf-gif-status">Finding GIFs…</p>';

        try {
            const response = await fetch(
                `/movies/gifs?q=${encodeURIComponent(query)}`,
                { headers: { Accept: "application/json" } }
            );

            const data = await response.json();

            if (!response.ok) throw new Error(data.error || "GIF search failed.");
            if (id !== requestId) return;

            results.replaceChildren();

            if (!data.gifs.length) {
                results.innerHTML = '<p class="cf-gif-status">No GIFs found.</p>';
                return;
            }

            data.gifs.forEach(gif => {
                const item = document.createElement("button");
                item.type = "button";
                item.className = "cf-gif-result";
                item.title = gif.title;

                const image = document.createElement("img");
                image.src = gif.preview;
                image.alt = gif.title;
                image.loading = "lazy";

                item.appendChild(image);

                item.addEventListener("click", () => {
                    if (activeCallback) activeCallback(gif.url);
                    close();
                });

                results.appendChild(item);
            });
        } catch (error) {
            if (id !== requestId) return;
            results.innerHTML = "";
            const message = document.createElement("p");
            message.className = "cf-gif-status";
            message.textContent = error.message;
            results.appendChild(message);
        }
    }

    window.CinefilmGifPicker = {
        open(callback) {
            createModal();
            activeCallback = callback;
            modal.hidden = false;
            searchInput.value = "";
            load("");
            searchInput.focus();
        }
    };
})();
