/* ========================================
   CINEFILM SOCIAL: comments, replies and popcorn likes
   Mounted into the movie modal by home.js:
       window.CinefilmSocial?.mount(modalBody, tmdbId)
======================================== */

(() => {
    const MAX_LENGTH = 1000;
    const REPLY_LABELS = ["reply", "replies"];

    const PLACEHOLDERS = [
        "What did you think? Quote your favourite line…",
        "Hot take? Hit us with it 🔥",
        "Best scene? Worst plot hole? Tell us…",
        "Would you watch it again?",
        "Who should you watch this with tonight?",
    ];

    const reduceMotion = window.matchMedia(
        "(prefers-reduced-motion: reduce)"
    ).matches;

    /* ---------- Helpers ---------- */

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

    function button(className, text, label) {
        const node = make("button", className, text);
        node.type = "button";

        if (label) {
            node.setAttribute("aria-label", label);
        }

        return node;
    }

    function csrfToken() {
        return document.querySelector('meta[name="csrf-token"]')?.content || "";
    }

    async function api(url, { method = "GET", json, formData } = {}) {
        const headers = {
            Accept: "application/json",
            "X-CSRFToken": csrfToken(),
        };

        const init = { method, headers, credentials: "same-origin" };

        if (formData !== undefined) {
            init.body = formData;
        } else if (json !== undefined) {
            headers["Content-Type"] = "application/json";
            init.body = JSON.stringify(json);
        }

        const response = await fetch(url, init);
        let data = null;

        try {
            data = await response.json();
        } catch (error) {
            data = null;
        }

        if (!response.ok) {
            const failure = new Error(
                (data && data.error) ||
                (response.status === 429
                    ? "Slow down a little! Try again in a moment."
                    : "Something went wrong. Please try again.")
            );
            failure.status = response.status;
            throw failure;
        }

        return data;
    }

    function formatCount(number) {
        if (number >= 10000) {
            return `${Math.round(number / 1000)}K`;
        }

        if (number >= 1000) {
            return `${(number / 1000).toFixed(1).replace(/\.0$/, "")}K`;
        }

        return String(number);
    }

    function timeAgo(iso) {
        const seconds = Math.max(0, (Date.now() - Date.parse(iso)) / 1000);

        if (Number.isNaN(seconds)) {
            return "";
        }

        if (seconds < 45) {
            return "just now";
        }

        const minutes = Math.round(seconds / 60);

        if (minutes < 60) {
            return `${minutes}m ago`;
        }

        const hours = Math.round(minutes / 60);

        if (hours < 24) {
            return `${hours}h ago`;
        }

        const days = Math.round(hours / 24);

        if (days < 30) {
            return `${days}d ago`;
        }

        return new Date(iso).toLocaleDateString(undefined, {
            year: "numeric",
            month: "short",
            day: "numeric",
        });
    }

    function loginUrl() {
        return `/auth/login?next=${encodeURIComponent(
            window.location.pathname + window.location.search
        )}`;
    }

    function toast(message, withLogin = false) {
        const node = make("div", "cf-toast");
        node.setAttribute("role", "status");
        node.append(message);

        if (withLogin) {
            const link = make("a", "cf-toast-link", "Log in");
            link.href = loginUrl();
            node.append(" ", link);
        }

        document.body.appendChild(node);
        setTimeout(() => node.remove(), 3600);
    }

    function avatar(user, extraClass = "") {
        const node = make("div", `cf-avatar ${extraClass}`.trim());
        const url = user && user.avatar_url;

        if (typeof url === "string" && /^https?:\/\//i.test(url)) {
            const img = document.createElement("img");
            img.src = url;
            img.alt = "";
            img.referrerPolicy = "no-referrer";
            img.addEventListener("error", () => {
                img.remove();
                node.textContent = initialOf(user);
            });
            node.appendChild(img);
        } else {
            node.textContent = initialOf(user);
        }

        return node;
    }

    function initialOf(user) {
        const name = (user && (user.display_name || user.username)) || "?";
        return name.trim().charAt(0).toUpperCase() || "?";
    }

    /* ---------- The popcorn: exactly one pops out of the button ---------- */

    function popcorn(target) {
        if (reduceMotion) {
            return;
        }

        const piece = make("span", "cf-popcorn", "🍿");
        piece.setAttribute("aria-hidden", "true");

        const drift = (Math.random() - 0.5) * 56;
        const tilt = (Math.random() - 0.5) * 70;

        target.appendChild(piece);

        const animation = piece.animate(
            [
                {
                    transform: "translate(-50%, 4px) scale(.3) rotate(0deg)",
                    opacity: 0,
                },
                {
                    transform:
                        `translate(calc(-50% + ${drift * 0.5}px), -34px) ` +
                        `scale(1.3) rotate(${tilt * 0.6}deg)`,
                    opacity: 1,
                    offset: 0.38,
                },
                {
                    transform:
                        `translate(calc(-50% + ${drift}px), -82px) ` +
                        `scale(1) rotate(${tilt}deg)`,
                    opacity: 0,
                },
            ],
            {
                duration: 1000,
                easing: "cubic-bezier(.2,.8,.3,1)",
                fill: "forwards",
            }
        );

        animation.onfinish = () => piece.remove();
    }

    /* ---------- A like button (used for movies and comments) ---------- */

    function likeButton(ctx, options) {
        const {
            liked,
            count,
            endpoint,
            className,
            label = "",
            ariaLabel,
        } = options;

        const node = button(className);
        const icon = make("span", "cf-like-icon", "🍿");
        const text = label ? make("span", "cf-like-label", label) : null;
        const number = make("span", "cf-like-count");

        icon.setAttribute("aria-hidden", "true");
        node.append(icon);

        if (text) {
            node.append(text);
        }

        node.append(number);

        let state = { liked: Boolean(liked), count: Number(count) || 0 };
        let busy = false;

        function paint(bump = false) {
            node.classList.toggle("is-liked", state.liked);
            node.setAttribute("aria-pressed", String(state.liked));
            node.setAttribute(
                "aria-label",
                `${ariaLabel}${state.liked ? " (liked)" : ""}, ${state.count} likes`
            );
            number.textContent = formatCount(state.count);

            if (bump && !reduceMotion) {
                node.classList.remove("cf-bump");
                void node.offsetWidth;
                node.classList.add("cf-bump");
            }
        }

        node.addEventListener("click", async () => {
            if (!ctx.viewer) {
                toast("Log in to give it some popcorn.", true);
                return;
            }

            if (busy) {
                return;
            }

            const previous = { ...state };
            const next = !state.liked;

            state = {
                liked: next,
                count: Math.max(0, state.count + (next ? 1 : -1)),
            };

            paint(true);

            if (next) {
                popcorn(node);
            }

            busy = true;

            try {
                const data = await api(endpoint, {
                    method: next ? "POST" : "DELETE",
                });

                state = { liked: data.liked, count: data.like_count };
                paint();
            } catch (error) {
                state = previous;
                paint();

                if (error.status === 401) {
                    toast("Your session ended.", true);
                } else {
                    toast(error.message);
                }
            } finally {
                busy = false;
            }
        });

        paint();

        return node;
    }

    /* ---------- Composer (new comment or reply) ---------- */

    function buildComposer(ctx, options = {}) {
        const {
            parentId = null,
            prefill = "",
            compact = false,
            onPosted = null,
            onCancel = null,
        } = options;

        const form = make("form", `cf-composer${compact ? " is-compact" : ""}`);
        form.noValidate = true;

        const box = make("div", "cf-composer-box");

        const area = document.createElement("textarea");
        area.className = "cf-input";
        area.rows = compact ? 2 : 3;
        area.maxLength = MAX_LENGTH;
        area.value = prefill;
        area.placeholder = compact
            ? "Write a reply…"
            : PLACEHOLDERS[Math.floor(Math.random() * PLACEHOLDERS.length)];
        area.setAttribute(
            "aria-label",
            compact ? "Write a reply" : "Write a comment"
        );

        const bar = make("div", "cf-composer-bar");

        const spoilerLabel = make("label", "cf-spoiler-toggle");
        const spoilerBox = document.createElement("input");
        spoilerBox.type = "checkbox";
        spoilerLabel.append(spoilerBox, make("span", "", "⚠️ Spoiler"));

        const mediaInput = document.createElement("input");
        mediaInput.type = "file";
        mediaInput.accept = "image/jpeg,image/png,image/webp,image/gif";
        mediaInput.hidden = true;
        mediaInput.setAttribute("aria-label", "Attach an image or GIF");

        const mediaLabel = make("label", "cf-media-attach", "＋ Add image");
        mediaLabel.appendChild(mediaInput);

        const gifButton = button("cf-gif-trigger", "GIF");
        let selectedGifUrl = null;

        const mediaPreview = make("div", "cf-media-preview");
        mediaPreview.hidden = true;

        const counter = make("span", "cf-counter");
        const errorLine = make("p", "cf-form-error");
        errorLine.hidden = true;

        const actions = make("div", "cf-composer-actions");

        if (onCancel) {
            const cancel = button("cf-link-btn", "Cancel");
            cancel.addEventListener("click", onCancel);
            actions.appendChild(cancel);
        }

        const submit = make("button", "cf-post-btn", compact ? "Reply" : "Post");
        submit.type = "submit";
        actions.appendChild(submit);

        bar.append(spoilerLabel, mediaLabel, gifButton, counter, actions);
        box.append(area, mediaPreview, bar, errorLine);
        form.append(avatar(ctx.viewer), box);

        let busy = false;

        function refresh() {
            const length = area.value.length;
            counter.textContent = `${length}/${MAX_LENGTH}`;
            counter.classList.toggle("is-near", length > MAX_LENGTH * 0.9);
            submit.disabled = busy || (!area.value.trim() && !mediaInput.files.length && !selectedGifUrl);

            area.style.height = "auto";
            area.style.height = `${Math.min(area.scrollHeight, 220)}px`;
        }

        async function send() {
            const text = area.value.trim();

            const mediaFile = mediaInput.files[0];

            if ((!text && !mediaFile && !selectedGifUrl) || busy) {
                return;
            }

            busy = true;
            errorLine.hidden = true;
            submit.textContent = "Posting…";
            refresh();

            try {
                const payload = new FormData();
                payload.append("body", text);
                payload.append("has_spoiler", spoilerBox.checked ? "true" : "false");

                if (parentId !== null) {
                    payload.append("parent_id", parentId);
                }

                if (mediaFile) {
                    payload.append("media", mediaFile);
                } else if (selectedGifUrl) {
                    payload.append("gif_url", selectedGifUrl);
                }

                const data = await api(`/movies/${ctx.tmdbId}/comments`, {
                    method: "POST",
                    formData: payload,
                });

                area.value = "";
                spoilerBox.checked = false;
                mediaInput.value = "";
                selectedGifUrl = null;
                mediaPreview.replaceChildren();
                mediaPreview.hidden = true;

                if (onPosted) {
                    await onPosted(data.comment);
                }
            } catch (error) {
                errorLine.textContent = error.message;
                errorLine.hidden = false;
            } finally {
                busy = false;
                submit.textContent = compact ? "Reply" : "Post";
                refresh();
            }
        }

        form.addEventListener("submit", (event) => {
            event.preventDefault();
            send();
        });

        gifButton.addEventListener("click", () => {
            window.CinefilmGifPicker.open(url => {
                selectedGifUrl = url;
                mediaInput.value = "";
                mediaPreview.replaceChildren();

                const image = make("img", "cf-media-preview-image");
                image.src = url;
                image.alt = "Selected GIF";
                mediaPreview.appendChild(image);
                mediaPreview.hidden = false;
                refresh();
            });
        });

        mediaInput.addEventListener("change", () => {
            selectedGifUrl = null;
            mediaPreview.replaceChildren();
            const file = mediaInput.files[0];

            if (file) {
                const image = make("img", "cf-media-preview-image");
                image.src = URL.createObjectURL(file);
                image.alt = "Selected attachment preview";
                mediaPreview.appendChild(image);
                mediaPreview.hidden = false;
            } else {
                mediaPreview.hidden = true;
            }

            refresh();
        });

        area.addEventListener("input", refresh);
        area.addEventListener("keydown", (event) => {
            if ((event.ctrlKey || event.metaKey) && event.key === "Enter") {
                event.preventDefault();
                send();
            }
        });

        refresh();

        return { form, area };
    }

    /* ---------- One comment ---------- */

    function renderComment(ctx, data, { isReply = false, fresh = false } = {}) {
        const el = make(
            "article",
            `cf-comment${isReply ? " cf-reply" : ""}${fresh ? " cf-fresh" : ""}`
        );

        el.dataset.id = String(data.id);
        el.dataset.deleted = data.deleted ? "1" : "0";
        el.dataset.replyCount = String(data.reply_count || 0);

        const main = make("div", "cf-main");

        /* header */
        const head = make("div", "cf-comment-head");

        if (data.deleted) {
            head.appendChild(make("span", "cf-author cf-author-ghost", "Deleted"));
        } else {
            const author = make("a", "cf-author", data.user.display_name);
            author.href = `/u/${encodeURIComponent(data.user.username)}`;
            head.appendChild(author);

            if (data.is_mine) {
                head.appendChild(make("span", "cf-you", "You"));
            }

            const time = make("time", "cf-time", timeAgo(data.created_at));
            time.dateTime = data.created_at;
            time.title = new Date(data.created_at).toLocaleString();
            head.appendChild(time);
        }

        /* body */
        let body;

        if (data.deleted) {
            body = make("p", "cf-body cf-body-deleted", "This comment was deleted.");
        } else if (data.has_spoiler) {
            body = make("div", "cf-spoiler");
            const text = make("p", "cf-body", data.body);
            const reveal = button(
                "cf-spoiler-reveal",
                "⚠️ Spoiler. Click to reveal",
                "Reveal spoiler"
            );

            reveal.addEventListener("click", () => {
                body.classList.add("is-revealed");
                reveal.remove();
            });

            body.append(text, reveal);
        } else {
            body = make("p", "cf-body", data.body);
        }

        /* image / GIF attachment */
        if (data.media_url && !data.deleted) {
            const media = make("img", "cf-comment-media");
            media.src = data.media_url;
            media.alt = data.media_type === "gif" ? "GIF attachment" : "Comment attachment";
            media.loading = "lazy";

            if (data.has_spoiler) {
                body.appendChild(media);
            } else {
                const content = make("div", "cf-comment-content");
                content.append(body, media);
                body = content;
            }
        }

        /* actions */
        const actions = make("div", "cf-actions");

        if (!data.deleted) {
            actions.appendChild(
                likeButton(ctx, {
                    liked: data.liked,
                    count: data.like_count,
                    endpoint: `/movies/comments/${data.id}/like`,
                    className: "cf-like",
                    ariaLabel: "Give popcorn to this comment",
                })
            );

            const reply = button("cf-link-btn", "Reply");
            reply.addEventListener("click", () => toggleReplyComposer(ctx, el, data));
            actions.appendChild(reply);

            if (data.is_mine) {
                actions.appendChild(deleteButton(ctx, el, data, isReply));
            }
        }

        const toggle = button("cf-link-btn cf-replies-toggle");
        toggle.hidden = true;
        toggle.addEventListener("click", () => toggleReplies(ctx, el));
        actions.appendChild(toggle);

        const replySlot = make("div", "cf-reply-slot");
        const replies = make("div", "cf-replies");
        replies.hidden = true;

        main.append(head, body, actions, replySlot, replies);
        el.append(
            data.deleted ? make("div", "cf-avatar cf-avatar-ghost", "…") : avatar(data.user),
            main
        );

        syncRepliesToggle(el);

        return el;
    }

    /* ---------- Replies ---------- */

    function topLevelOf(el) {
        return el.classList.contains("cf-reply")
            ? el.parentElement.closest(".cf-comment")
            : el;
    }

    function syncRepliesToggle(el) {
        const count = Number(el.dataset.replyCount) || 0;
        const toggle = el.querySelector(":scope > .cf-main > .cf-actions > .cf-replies-toggle");
        const replies = el.querySelector(":scope > .cf-main > .cf-replies");

        if (!toggle) {
            return;
        }

        toggle.hidden = count === 0;

        toggle.textContent = replies.hidden
            ? `View ${count} ${REPLY_LABELS[count === 1 ? 0 : 1]}`
            : "Hide replies";
    }

    async function loadReplies(ctx, el, { highlight = null } = {}) {
        const replies = el.querySelector(":scope > .cf-main > .cf-replies");

        replies.replaceChildren(make("div", "cf-skeleton cf-skeleton-small"));
        replies.hidden = false;

        try {
            const data = await api(`/movies/comments/${el.dataset.id}/replies`);

            if (!el.isConnected) {
                return;
            }

            replies.replaceChildren(
                ...data.replies.map((reply) =>
                    renderComment(ctx, reply, {
                        isReply: true,
                        fresh: reply.id === highlight,
                    })
                )
            );

            el.dataset.replyCount = String(data.replies.length);
            replies.dataset.loaded = "1";
        } catch (error) {
            replies.replaceChildren(
                make("p", "cf-form-error", "Couldn't load replies. Try again.")
            );
            replies.hidden = true;
            toast(error.message);
        }

        syncRepliesToggle(el);
    }

    async function toggleReplies(ctx, el) {
        const replies = el.querySelector(":scope > .cf-main > .cf-replies");

        if (!replies.hidden) {
            replies.hidden = true;
            syncRepliesToggle(el);
            return;
        }

        if (replies.dataset.loaded === "1") {
            replies.hidden = false;
            syncRepliesToggle(el);
            return;
        }

        await loadReplies(ctx, el);
    }

    function toggleReplyComposer(ctx, el, data) {
        if (!ctx.viewer) {
            toast("Log in to join the conversation.", true);
            return;
        }

        const slot = el.querySelector(":scope > .cf-main > .cf-reply-slot");

        if (slot.firstChild) {
            slot.replaceChildren();
            return;
        }

        const top = topLevelOf(el);

        const composer = buildComposer(ctx, {
            parentId: data.id,
            compact: true,
            prefill: el.classList.contains("cf-reply") ? `@${data.user.username} ` : "",
            onCancel: () => slot.replaceChildren(),
            onPosted: async (comment) => {
                slot.replaceChildren();
                ctx.total += 1;
                updateCount(ctx);

                top.dataset.replyCount = String(
                    (Number(top.dataset.replyCount) || 0) + 1
                );

                await loadReplies(ctx, top, { highlight: comment.id });
            },
        });

        slot.appendChild(composer.form);
        composer.area.focus();
        composer.area.setSelectionRange(
            composer.area.value.length,
            composer.area.value.length
        );
    }

    /* ---------- Delete (needs a second click to confirm) ---------- */

    function deleteButton(ctx, el, data, isReply) {
        const node = button("cf-link-btn cf-delete", "Delete");
        let timer = null;

        function disarm() {
            clearTimeout(timer);
            node.classList.remove("is-armed");
            node.textContent = "Delete";
            node.disabled = false;
        }

        node.addEventListener("click", async () => {
            if (!node.classList.contains("is-armed")) {
                node.classList.add("is-armed");
                node.textContent = "Sure? Click again";
                timer = setTimeout(disarm, 3200);
                return;
            }

            clearTimeout(timer);
            node.disabled = true;

            try {
                const result = await api(`/movies/comments/${data.id}`, {
                    method: "DELETE",
                });

                afterDelete(ctx, el, data, isReply, result.placeholder);
            } catch (error) {
                disarm();
                toast(error.message);
            }
        });

        return node;
    }

    function removeWithFade(node) {
        if (reduceMotion) {
            node.remove();
            return;
        }

        node.classList.add("cf-removing");
        setTimeout(() => node.remove(), 320);
    }

    function afterDelete(ctx, el, data, isReply, placeholder) {
        ctx.total = Math.max(0, ctx.total - 1);
        updateCount(ctx);

        if (placeholder) {
            const wasOpen = !el.querySelector(":scope > .cf-main > .cf-replies").hidden;

            const ghost = renderComment(ctx, {
                ...data,
                deleted: true,
                body: null,
                user: null,
                like_count: 0,
                liked: false,
                has_spoiler: false,
                is_mine: false,
            });

            el.replaceWith(ghost);

            if (wasOpen) {
                loadReplies(ctx, ghost);
            }

            return;
        }

        if (isReply) {
            const top = topLevelOf(el);
            const left = Math.max(0, (Number(top.dataset.replyCount) || 1) - 1);

            top.dataset.replyCount = String(left);
            removeWithFade(el);

            if (left === 0 && top.dataset.deleted === "1") {
                removeWithFade(top);
            } else {
                syncRepliesToggle(top);
            }

            setTimeout(() => showEmptyIfNeeded(ctx), 340);
            return;
        }

        ctx.ids.delete(data.id);
        removeWithFade(el);
        setTimeout(() => showEmptyIfNeeded(ctx), 340);
    }

    /* ---------- Section: header, list, paging ---------- */

    function updateCount(ctx) {
        ctx.countEl.textContent = String(ctx.total);
    }

    function showEmptyIfNeeded(ctx) {
        if (!ctx.section.isConnected) {
            return;
        }

        const hasComments = ctx.list.querySelector(".cf-comment");
        const existing = ctx.list.querySelector(".cf-empty");

        if (!hasComments && !existing) {
            const empty = make("div", "cf-empty");
            empty.append(
                make("span", "cf-empty-icon", "🍿"),
                make("p", "", "No comments yet. Be the first to start the conversation!")
            );
            ctx.list.appendChild(empty);
        }
    }

    function skeletons(count) {
        return Array.from({ length: count }, () => make("div", "cf-skeleton"));
    }

    function ensureComposer(ctx) {
        ctx.composerSlot.replaceChildren();

        if (!ctx.viewer) {
            const prompt = make("div", "cf-login-prompt");
            const link = make("a", "cf-login-link", "Log in");
            link.href = loginUrl();

            prompt.append(
                make("span", "cf-login-icon", "🍿"),
                link,
                " to comment, reply and give popcorn."
            );
            ctx.composerSlot.appendChild(prompt);
            return;
        }

        const composer = buildComposer(ctx, {
            onPosted: (comment) => {
                ctx.list.querySelector(".cf-empty")?.remove();

                ctx.ids.add(comment.id);
                ctx.list.prepend(renderComment(ctx, comment, { fresh: true }));
                ctx.total += 1;
                updateCount(ctx);
            },
        });

        ctx.composerSlot.appendChild(composer.form);
    }

    function ensureFilmButton(ctx, film) {
        if (ctx.filmButton) {
            return;
        }

        ctx.filmButton = likeButton(ctx, {
            liked: film.liked,
            count: film.like_count,
            endpoint: `/movies/${ctx.tmdbId}/like`,
            className: "cf-film-like",
            label: "Love it",
            ariaLabel: "Give this movie popcorn",
        });

        const anchor = ctx.body.querySelector(".modal-title") || ctx.section;
        anchor.appendChild(ctx.filmButton);
    }

    async function load(ctx, { append = false } = {}) {
        const sequence = ++ctx.sequence;

        if (append) {
            ctx.more.disabled = true;
            ctx.more.textContent = "Loading…";
        } else {
            ctx.page = 1;
            ctx.ids.clear();
            ctx.list.replaceChildren(...skeletons(3));
            ctx.more.hidden = true;
        }

        try {
            const data = await api(
                `/movies/${ctx.tmdbId}/comments?sort=${ctx.sort}&page=${ctx.page}`
            );

            if (sequence !== ctx.sequence || !ctx.section.isConnected) {
                return;
            }

            ctx.viewer = data.viewer;
            ctx.total = data.total;
            updateCount(ctx);

            if (!append) {
                ctx.list.replaceChildren();
                ensureComposer(ctx);
                ensureFilmButton(ctx, data.film);
            }

            data.comments.forEach((comment) => {
                if (ctx.ids.has(comment.id)) {
                    return;
                }

                ctx.ids.add(comment.id);
                ctx.list.appendChild(renderComment(ctx, comment));
            });

            ctx.more.hidden = !data.has_more;
            ctx.more.disabled = false;
            ctx.more.textContent = "Load more comments";

            showEmptyIfNeeded(ctx);
        } catch (error) {
            if (sequence !== ctx.sequence || !ctx.section.isConnected) {
                return;
            }

            const failure = make("div", "cf-empty cf-failure");
            const retry = button("cf-post-btn", "Try again");
            retry.addEventListener("click", () => {
                ctx.page = append ? ctx.page : 1;
                load(ctx, { append });
            });

            failure.append(
                make("p", "", error.message || "Couldn't load comments."),
                retry
            );

            if (append) {
                ctx.more.disabled = false;
                ctx.more.textContent = "Load more comments";
                toast(error.message);
                return;
            }

            ctx.list.replaceChildren(failure);
        }
    }

    function buildSection(ctx) {
        const section = make("section", "cf-section");
        section.setAttribute("aria-label", "Comments");

        const head = make("div", "cf-head");
        const title = make("h3", "cf-title");
        ctx.countEl = make("span", "cf-count", "0");
        title.append("💬 Comments ", ctx.countEl);

        const sorts = make("div", "cf-sort");
        sorts.setAttribute("role", "group");
        sorts.setAttribute("aria-label", "Sort comments");

        [
            ["new", "Newest"],
            ["top", "🔥 Top"],
        ].forEach(([value, label]) => {
            const tab = button(`cf-sort-btn${value === ctx.sort ? " is-active" : ""}`, label);
            tab.dataset.sort = value;
            tab.setAttribute("aria-pressed", String(value === ctx.sort));

            tab.addEventListener("click", () => {
                if (ctx.sort === value) {
                    return;
                }

                ctx.sort = value;

                sorts.querySelectorAll(".cf-sort-btn").forEach((other) => {
                    const active = other === tab;
                    other.classList.toggle("is-active", active);
                    other.setAttribute("aria-pressed", String(active));
                });

                load(ctx);
            });

            sorts.appendChild(tab);
        });

        head.append(title, sorts);

        ctx.composerSlot = make("div", "cf-composer-slot");
        ctx.list = make("div", "cf-list");
        ctx.list.setAttribute("aria-live", "polite");

        ctx.more = button("cf-more", "Load more comments");
        ctx.more.hidden = true;
        ctx.more.addEventListener("click", () => {
            ctx.page += 1;
            load(ctx, { append: true });
        });

        section.append(head, ctx.composerSlot, ctx.list, ctx.more);

        return section;
    }

    /* ---------- Public API ---------- */

    function mount(body, tmdbId) {
        if (!body || !tmdbId) {
            return;
        }

        const ctx = {
            body,
            tmdbId: Number(tmdbId),
            sort: "new",
            page: 1,
            total: 0,
            viewer: null,
            sequence: 0,
            ids: new Set(),
            filmButton: null,
        };

        ctx.section = buildSection(ctx);
        body.appendChild(ctx.section);

        load(ctx);
    }

    window.CinefilmSocial = { mount, popcorn };
})();
