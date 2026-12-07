/* ========================================================================
   CINEFILM PATRON PROFILE TEMPLATES: interactive effects

   Auto-mounts on every  .patron-profile[data-theme]  (a real profile) and
   exposes  window.CinefilmProfileFX.mount(root)  for the live preview on
   the edit page.

   Rules every effect follows:
   - decorative only (aria-hidden, pointer-events: none)
   - nothing animates when the visitor prefers reduced motion
   - animation pauses when the header is off screen or the tab is hidden
   - visitors can switch effects off (remembered in localStorage)
======================================================================== */

(() => {
    "use strict";

    const STORE_KEY = "cf-profile-fx";
    const reduceMotion = window.matchMedia("(prefers-reduced-motion: reduce)").matches;
    const canHover = window.matchMedia("(hover: hover)").matches;

    // template key -> effect name
    const THEME_FX = {
        velvet: "spotlight",
        noir: "flashlight",
        technicolor: "confetti",
        neon: "trail",
        gold: "sparkle",
        sakura: "petals",
        marquee: "marquee",
        synthwave: "synthwave",
        rain: "rain",
        stars: "stars",
        vintage: "grain",
        terminal: "matrix",
        aurora: "aurora",
        premiere: "flash",
    };

    // Effects that are plain CSS decoration (no motion of their own).
    const STATIC_OK = new Set(["synthwave", "aurora", "marquee"]);

    const rand = (min, max) => min + Math.random() * (max - min);
    const pick = list => list[Math.floor(Math.random() * list.length)];

    function effectsEnabled() {
        try {
            return localStorage.getItem(STORE_KEY) !== "off";
        } catch {
            return true;
        }
    }

    function saveEffects(on) {
        try {
            localStorage.setItem(STORE_KEY, on ? "on" : "off");
        } catch {
            /* private mode: the choice just isn't remembered */
        }
    }

    /* ---------------------------------------------------------------
       Per-mount toolkit handed to every effect
    --------------------------------------------------------------- */

    function createToolkit(header) {
        const cleanups = [];
        const moveHandlers = [];
        const clickHandlers = [];

        const toolkit = {
            header,
            reduce: reduceMotion,

            color(name) {
                return getComputedStyle(header).getPropertyValue(name).trim() || "#ffffff";
            },

            onCleanup(fn) {
                cleanups.push(fn);
            },

            onMove(fn) {
                moveHandlers.push(fn);
            },

            onClick(fn) {
                clickHandlers.push(fn);
            },

            layer(className, above = false) {
                const node = document.createElement("div");

                node.className = `fx-layer ${className}${above ? " fx-above" : ""}`;
                node.setAttribute("aria-hidden", "true");
                header.prepend(node);
                cleanups.push(() => node.remove());

                return node;
            },

            canvas(className, above = false) {
                const canvas = document.createElement("canvas");
                const ctx = canvas.getContext("2d");

                canvas.className = `fx-layer fx-canvas ${className}${above ? " fx-above" : ""}`;
                canvas.setAttribute("aria-hidden", "true");
                header.prepend(canvas);

                const api = { canvas, ctx, w: 0, h: 0 };

                api.resize = () => {
                    const dpr = Math.min(window.devicePixelRatio || 1, 2);

                    api.w = header.offsetWidth;
                    api.h = header.offsetHeight;
                    canvas.width = Math.max(1, Math.round(api.w * dpr));
                    canvas.height = Math.max(1, Math.round(api.h * dpr));
                    ctx.setTransform(dpr, 0, 0, dpr, 0, 0);
                };

                api.resize();

                const observer = new ResizeObserver(api.resize);

                observer.observe(header);
                cleanups.push(() => {
                    observer.disconnect();
                    canvas.remove();
                });

                return api;
            },

            /* requestAnimationFrame loop that sleeps off screen. */
            loop(step) {
                let raf = 0;
                let last = 0;
                let wanted = false;
                let visible = true;

                const tick = now => {
                    raf = 0;

                    if (!wanted || !visible || document.hidden) {
                        last = 0;
                        return;
                    }

                    const dt = Math.min(50, last ? now - last : 16);

                    last = now;

                    if (step(dt, now) === false) {
                        wanted = false;
                        last = 0;
                        return;
                    }

                    raf = requestAnimationFrame(tick);
                };

                const kick = () => {
                    if (wanted && visible && !document.hidden && !raf) {
                        raf = requestAnimationFrame(tick);
                    }
                };

                const observer = new IntersectionObserver(([entry]) => {
                    visible = entry.isIntersecting;

                    if (visible) {
                        kick();
                    } else {
                        last = 0;
                    }
                });

                observer.observe(header);

                const onVisibility = () => (document.hidden ? (last = 0) : kick());

                document.addEventListener("visibilitychange", onVisibility);

                cleanups.push(() => {
                    wanted = false;

                    if (raf) cancelAnimationFrame(raf);

                    observer.disconnect();
                    document.removeEventListener("visibilitychange", onVisibility);
                });

                return {
                    start() {
                        wanted = true;
                        kick();
                    },
                    stop() {
                        wanted = false;
                    },
                };
            },

            timeout(fn, ms) {
                const id = setTimeout(fn, ms);

                cleanups.push(() => clearTimeout(id));

                return id;
            },

            /* Adds a class for a moment (used for one-shot CSS animations). */
            pulse(node, className, ms) {
                node.classList.add(className);
                toolkit.timeout(() => node.classList.remove(className), ms);
            },
        };

        /* -------- pointer tracking shared by every effect -------- */

        // html has `zoom`, so convert client coordinates to local CSS px.
        const local = event => {
            const rect = header.getBoundingClientRect();
            const scale = rect.width ? header.offsetWidth / rect.width : 1;

            return {
                x: (event.clientX - rect.left) * scale,
                y: (event.clientY - rect.top) * scale,
                w: header.offsetWidth,
                h: header.offsetHeight,
            };
        };

        const handleMove = event => {
            const p = local(event);

            header.style.setProperty("--mx", `${p.x}px`);
            header.style.setProperty("--my", `${p.y}px`);
            header.style.setProperty("--px", (p.x / p.w * 2 - 1).toFixed(3));
            header.style.setProperty("--py", (p.y / p.h * 2 - 1).toFixed(3));

            moveHandlers.forEach(fn => fn(p.x, p.y));
        };

        const handleEnter = () => header.classList.add("fx-hover");

        const handleLeave = () => {
            header.classList.remove("fx-hover");
            header.style.setProperty("--px", "0");
            header.style.setProperty("--py", "0");
        };

        const handleClick = event => {
            if (event.target.closest("a, button, form, input")) return;

            const p = local(event);

            clickHandlers.forEach(fn => fn(p.x, p.y));
        };

        header.addEventListener("pointermove", handleMove);
        header.addEventListener("pointerenter", handleEnter);
        header.addEventListener("pointerleave", handleLeave);
        header.addEventListener("click", handleClick);

        cleanups.push(() => {
            header.removeEventListener("pointermove", handleMove);
            header.removeEventListener("pointerenter", handleEnter);
            header.removeEventListener("pointerleave", handleLeave);
            header.removeEventListener("click", handleClick);

            header.classList.remove("fx-hover");
            ["--mx", "--my", "--px", "--py"].forEach(name => header.style.removeProperty(name));
        });

        toolkit.destroy = () => {
            while (cleanups.length) {
                try {
                    cleanups.pop()();
                } catch {
                    /* keep cleaning up */
                }
            }
        };

        return toolkit;
    }

    /* ---------------------------------------------------------------
       Particle helpers
    --------------------------------------------------------------- */

    function starPath(ctx, x, y, r) {
        ctx.beginPath();
        ctx.moveTo(x, y - r);
        ctx.quadraticCurveTo(x, y, x + r, y);
        ctx.quadraticCurveTo(x, y, x, y + r);
        ctx.quadraticCurveTo(x, y, x - r, y);
        ctx.quadraticCurveTo(x, y, x, y - r);
        ctx.closePath();
    }

    /* ---------------------------------------------------------------
       The effects
    --------------------------------------------------------------- */

    const EFFECTS = {

        /* Velvet: a soft light that follows the cursor */
        spotlight(fx) {
            fx.layer("fx-spot");
        },

        /* Noir: everything is dark except around the cursor */
        flashlight(fx) {
            fx.layer("fx-flashlight", true);
        },

        /* Technicolor: click for confetti */
        confetti(fx) {
            const cv = fx.canvas("fx-confetti", true);
            const colors = [fx.color("--pt-accent"), fx.color("--pt-gold"), fx.color("--pt-gold-2"), "#ffffff"];
            let pieces = [];

            const loop = fx.loop(dt => {
                const k = dt / 16;

                cv.ctx.clearRect(0, 0, cv.w, cv.h);

                pieces = pieces.filter(p => p.life > 0 && p.y < cv.h + 20);

                pieces.forEach(p => {
                    p.vy += 0.16 * k;
                    p.vx *= 0.992;
                    p.x += p.vx * k;
                    p.y += p.vy * k;
                    p.rot += p.spin * k;
                    p.life -= 0.006 * k;

                    cv.ctx.save();
                    cv.ctx.globalAlpha = Math.max(0, Math.min(1, p.life));
                    cv.ctx.translate(p.x, p.y);
                    cv.ctx.rotate(p.rot);
                    cv.ctx.fillStyle = p.color;
                    cv.ctx.fillRect(-p.size / 2, -p.size / 3, p.size, p.size * 0.6);
                    cv.ctx.restore();
                });

                return pieces.length ? undefined : false;
            });

            fx.onClick((x, y) => {
                for (let i = 0; i < 80; i++) {
                    const angle = rand(0, Math.PI * 2);
                    const speed = rand(2, 9);

                    pieces.push({
                        x,
                        y,
                        vx: Math.cos(angle) * speed,
                        vy: Math.sin(angle) * speed - 3,
                        size: rand(5, 11),
                        rot: rand(0, Math.PI),
                        spin: rand(-0.3, 0.3),
                        life: rand(0.8, 1.3),
                        color: pick(colors),
                    });
                }

                loop.start();
            });
        },

        /* Neon: glowing trail behind the cursor */
        trail(fx) {
            const cv = fx.canvas("fx-trail", true);
            const colors = [fx.color("--pt-accent"), fx.color("--pt-gold")];
            let dots = [];

            const loop = fx.loop(dt => {
                const k = dt / 16;

                cv.ctx.clearRect(0, 0, cv.w, cv.h);
                cv.ctx.globalCompositeOperation = "lighter";

                dots = dots.filter(d => d.life > 0);

                dots.forEach(d => {
                    d.x += d.vx * k;
                    d.y += d.vy * k;
                    d.life -= 0.022 * k;

                    cv.ctx.globalAlpha = Math.max(0, d.life);
                    cv.ctx.shadowBlur = 16;
                    cv.ctx.shadowColor = d.color;
                    cv.ctx.fillStyle = d.color;
                    cv.ctx.beginPath();
                    cv.ctx.arc(d.x, d.y, d.r * Math.max(0.2, d.life), 0, Math.PI * 2);
                    cv.ctx.fill();
                });

                cv.ctx.globalCompositeOperation = "source-over";
                cv.ctx.globalAlpha = 1;
                cv.ctx.shadowBlur = 0;

                return dots.length ? undefined : false;
            });

            fx.onMove((x, y) => {
                dots.push({
                    x,
                    y,
                    vx: rand(-0.4, 0.4),
                    vy: rand(-0.4, 0.4),
                    r: rand(3, 7),
                    life: 1,
                    color: pick(colors),
                });

                if (dots.length > 140) dots.splice(0, dots.length - 140);

                loop.start();
            });
        },

        /* Gold: sparkles on movement, a burst on click */
        sparkle(fx) {
            const cv = fx.canvas("fx-sparkle", true);
            const colors = [fx.color("--pt-gold"), fx.color("--pt-accent"), "#ffffff"];
            let stars = [];
            let lastX = -99;
            let lastY = -99;

            const loop = fx.loop(dt => {
                const k = dt / 16;

                cv.ctx.clearRect(0, 0, cv.w, cv.h);

                stars = stars.filter(s => s.life > 0);

                stars.forEach(s => {
                    s.x += s.vx * k;
                    s.y += s.vy * k;
                    s.vy += 0.015 * k;
                    s.life -= 0.016 * k;

                    cv.ctx.globalAlpha = Math.max(0, s.life);
                    cv.ctx.fillStyle = s.color;
                    starPath(cv.ctx, s.x, s.y, s.r * (0.5 + s.life / 2));
                    cv.ctx.fill();
                });

                cv.ctx.globalAlpha = 1;

                return stars.length ? undefined : false;
            });

            const spawn = (x, y, count, spread) => {
                for (let i = 0; i < count; i++) {
                    stars.push({
                        x: x + rand(-8, 8),
                        y: y + rand(-8, 8),
                        vx: rand(-spread, spread),
                        vy: rand(-spread, spread),
                        r: rand(4, 10),
                        life: rand(0.7, 1.1),
                        color: pick(colors),
                    });
                }

                if (stars.length > 160) stars.splice(0, stars.length - 160);

                loop.start();
            };

            fx.onMove((x, y) => {
                if (Math.hypot(x - lastX, y - lastY) < 22) return;

                lastX = x;
                lastY = y;
                spawn(x, y, 1, 0.8);
            });

            fx.onClick((x, y) => spawn(x, y, 22, 3.2));
        },

        /* Sakura: petals drift down; click scatters more */
        petals(fx) {
            const cv = fx.canvas("fx-petals", true);
            const colors = [fx.color("--pt-accent"), fx.color("--pt-gold"), fx.color("--pt-gold-2")];
            let petals = [];

            const make = (x, y, burst) => ({
                x,
                y,
                size: rand(5, 10),
                vx: burst ? rand(-3, 3) : rand(-0.3, 0.3),
                vy: burst ? rand(-3, 0.5) : rand(0.5, 1.3),
                rot: rand(0, Math.PI * 2),
                spin: rand(-0.04, 0.04),
                sway: rand(0, Math.PI * 2),
                color: pick(colors),
                alpha: rand(0.45, 0.9),
            });

            const seed = () => {
                petals = Array.from({ length: Math.min(30, Math.round(cv.w / 40)) }, () =>
                    make(rand(0, cv.w), rand(0, cv.h), false)
                );
            };

            seed();

            let wind = 0;

            fx.onMove((x) => {
                wind = (x / Math.max(1, cv.w) - 0.5) * 0.9;
            });

            const loop = fx.loop(dt => {
                const k = dt / 16;

                cv.ctx.clearRect(0, 0, cv.w, cv.h);

                petals.forEach((p, i) => {
                    p.sway += 0.03 * k;
                    p.vx += (wind * 0.02 + Math.sin(p.sway) * 0.012) * k;
                    p.vx *= 0.99;
                    p.vy += (0.9 - p.vy) * 0.01 * k;
                    p.x += p.vx * k;
                    p.y += p.vy * k;
                    p.rot += p.spin * k;

                    if (p.y > cv.h + 12 || p.x < -20 || p.x > cv.w + 20) {
                        petals[i] = make(rand(0, cv.w), -10, false);
                        return;
                    }

                    cv.ctx.save();
                    cv.ctx.globalAlpha = p.alpha;
                    cv.ctx.translate(p.x, p.y);
                    cv.ctx.rotate(p.rot);
                    cv.ctx.fillStyle = p.color;
                    cv.ctx.beginPath();
                    cv.ctx.ellipse(0, 0, p.size, p.size * 0.55, 0, 0, Math.PI * 2);
                    cv.ctx.fill();
                    cv.ctx.restore();
                });
            });

            fx.onClick((x, y) => {
                for (let i = 0; i < 18; i++) petals.push(make(x, y, true));

                if (petals.length > 70) petals.splice(0, petals.length - 70);
            });

            loop.start();
        },

        /* Marquee: bulbs chase around the frame; click for turbo */
        marquee(fx) {
            fx.layer("fx-bulbs");
            fx.onClick(() => fx.header.classList.toggle("fx-fast"));
            fx.onCleanup(() => fx.header.classList.remove("fx-fast"));
        },

        /* Drive-In: sun and grid shift with the mouse; click to pulse */
        synthwave(fx) {
            const sun = fx.layer("fx-sun");

            fx.layer("fx-grid");
            fx.onClick(() => fx.pulse(sun, "is-pulsing", 800));
        },

        /* Midnight Rain: rain + lightning on click and now and then */
        rain(fx) {
            const cv = fx.canvas("fx-rain");
            const flash = fx.layer("fx-lightning", true);
            const color = fx.color("--pt-gold");
            let drops = [];

            const make = initial => ({
                x: rand(0, cv.w),
                y: initial ? rand(0, cv.h) : rand(-60, -4),
                len: rand(10, 24),
                speed: rand(9, 16),
            });

            const seed = () => {
                drops = Array.from({ length: Math.min(140, Math.max(40, Math.round(cv.w / 9))) }, () => make(true));
            };

            seed();

            const loop = fx.loop(dt => {
                const k = dt / 16;

                cv.ctx.clearRect(0, 0, cv.w, cv.h);
                cv.ctx.strokeStyle = color;
                cv.ctx.lineWidth = 1;
                cv.ctx.globalAlpha = 0.32;
                cv.ctx.beginPath();

                drops.forEach((d, i) => {
                    d.y += d.speed * k;
                    d.x -= d.speed * 0.18 * k;

                    if (d.y > cv.h) {
                        drops[i] = make(false);
                        return;
                    }

                    cv.ctx.moveTo(d.x, d.y);
                    cv.ctx.lineTo(d.x + d.len * 0.18, d.y - d.len);
                });

                cv.ctx.stroke();
                cv.ctx.globalAlpha = 1;
            });

            const strike = () => fx.pulse(flash, "is-striking", 700);

            const schedule = () => {
                fx.timeout(() => {
                    strike();
                    schedule();
                }, rand(9000, 20000));
            };

            fx.onClick(strike);
            schedule();
            loop.start();
        },

        /* Deep Space: parallax starfield; click to warp */
        stars(fx) {
            const cv = fx.canvas("fx-stars");
            const tint = [fx.color("--pt-gold"), fx.color("--pt-accent"), "#ffffff"];
            let stars = [];
            let warp = 0;
            let warpUntil = 0;
            let px = 0;
            let py = 0;

            const seed = () => {
                stars = Array.from({ length: Math.min(220, Math.round(cv.w * cv.h / 5000)) }, () => ({
                    x: rand(0, cv.w),
                    y: rand(0, cv.h),
                    z: rand(0.2, 1),
                    color: pick(tint),
                }));
            };

            seed();

            fx.onMove((x, y) => {
                px = x / Math.max(1, cv.w) * 2 - 1;
                py = y / Math.max(1, cv.h) * 2 - 1;
            });

            const loop = fx.loop((dt, now) => {
                const k = dt / 16;
                const target = now < warpUntil ? 1 : 0;

                warp += (target - warp) * 0.08 * k;

                cv.ctx.clearRect(0, 0, cv.w, cv.h);

                stars.forEach(s => {
                    s.x -= (0.12 + s.z * 0.5 + warp * s.z * 14) * k;

                    if (s.x < -30) {
                        s.x = cv.w + rand(0, 30);
                        s.y = rand(0, cv.h);
                    }

                    const x = s.x + px * -22 * s.z;
                    const y = s.y + py * -14 * s.z;

                    cv.ctx.globalAlpha = 0.3 + s.z * 0.7;
                    cv.ctx.strokeStyle = s.color;
                    cv.ctx.fillStyle = s.color;

                    if (warp > 0.05) {
                        cv.ctx.lineWidth = s.z * 1.6;
                        cv.ctx.beginPath();
                        cv.ctx.moveTo(x, y);
                        cv.ctx.lineTo(x + warp * s.z * 46, y);
                        cv.ctx.stroke();
                    } else {
                        cv.ctx.beginPath();
                        cv.ctx.arc(x, y, s.z * 1.5, 0, Math.PI * 2);
                        cv.ctx.fill();
                    }
                });

                cv.ctx.globalAlpha = 1;
            });

            fx.onClick(() => {
                warpUntil = performance.now() + 1100;
            });

            loop.start();
        },

        /* Silent Era: grain, flicker, scratches; click makes it jump */
        grain(fx) {
            const canvas = document.createElement("canvas");
            const ctx = canvas.getContext("2d");

            canvas.className = "fx-layer fx-canvas fx-grain fx-above";
            canvas.setAttribute("aria-hidden", "true");
            fx.header.prepend(canvas);
            fx.onCleanup(() => canvas.remove());

            fx.layer("fx-flicker", true);
            fx.layer("fx-scratches", true);

            const size = () => {
                canvas.width = Math.max(1, Math.ceil(fx.header.offsetWidth / 3));
                canvas.height = Math.max(1, Math.ceil(fx.header.offsetHeight / 3));
            };

            size();

            const observer = new ResizeObserver(size);

            observer.observe(fx.header);
            fx.onCleanup(() => observer.disconnect());

            let elapsed = 0;

            const loop = fx.loop(dt => {
                elapsed += dt;

                if (elapsed < 85) return;

                elapsed = 0;

                const image = ctx.createImageData(canvas.width, canvas.height);
                const data = image.data;

                for (let i = 0; i < data.length; i += 4) {
                    const v = Math.random() * 255;

                    data[i] = data[i + 1] = data[i + 2] = v;
                    data[i + 3] = 255;
                }

                ctx.putImageData(image, 0, 0);
            });

            fx.onClick(() => fx.pulse(fx.header, "fx-jump", 420));
            loop.start();
        },

        /* Terminal: falling code + the name types itself out */
        matrix(fx) {
            const cv = fx.canvas("fx-matrix");
            const color = fx.color("--pt-accent");
            const glyphs = "01<>/{}[]=+*#$%&ABCDEFXYZ".split("");
            const fontSize = 15;
            let columns = [];
            let boost = 0;
            let elapsed = 0;

            const seed = () => {
                columns = Array.from({ length: Math.ceil(cv.w / fontSize) }, () => rand(-40, 0));
            };

            seed();

            const loop = fx.loop(dt => {
                elapsed += dt;

                const interval = boost > 0 ? 28 : 60;

                if (boost > 0) boost -= dt;

                if (elapsed < interval) return;

                elapsed = 0;

                cv.ctx.globalCompositeOperation = "destination-out";
                cv.ctx.fillStyle = "rgba(0,0,0,0.16)";
                cv.ctx.fillRect(0, 0, cv.w, cv.h);
                cv.ctx.globalCompositeOperation = "source-over";
                cv.ctx.fillStyle = color;
                cv.ctx.font = `${fontSize}px ui-monospace, Menlo, Consolas, monospace`;

                columns.forEach((y, i) => {
                    cv.ctx.globalAlpha = rand(0.35, 0.95);
                    cv.ctx.fillText(pick(glyphs), i * fontSize, y * fontSize);
                    cv.ctx.globalAlpha = 1;

                    columns[i] = y * fontSize > cv.h && Math.random() > 0.975 ? 0 : y + 1;
                });
            });

            fx.onClick(() => {
                boost = 1200;
            });

            loop.start();

            // Typewriter name (restored on cleanup).
            const heading = fx.header.querySelector(".profile-information h1");

            if (heading) {
                const full = heading.textContent;
                let index = 0;

                heading.setAttribute("aria-label", full);
                heading.textContent = "";
                heading.classList.add("is-typing");

                const type = () => {
                    index += 1;
                    heading.textContent = full.slice(0, index);

                    if (index < full.length) {
                        fx.timeout(type, 55);
                    } else {
                        heading.classList.remove("is-typing");
                    }
                };

                fx.timeout(type, 250);

                fx.onCleanup(() => {
                    heading.textContent = full;
                    heading.removeAttribute("aria-label");
                    heading.classList.remove("is-typing");
                });
            }

            fx.layer("fx-scanlines", true);
        },

        /* Aurora: soft lights that lean toward the cursor (CSS driven) */
        aurora(fx) {
            const wrap = fx.layer("fx-aurora");

            ["one", "two", "three"].forEach(name => {
                const blob = document.createElement("i");

                blob.className = `fx-blob fx-blob-${name}`;
                wrap.appendChild(blob);
            });
        },

        /* Red Carpet: camera flashes, on click and now and then */
        flash(fx) {
            const wrap = fx.layer("fx-flashes", true);

            const pop = (x, y) => {
                const bulb = document.createElement("i");

                bulb.className = "fx-flash";
                bulb.style.left = `${x}px`;
                bulb.style.top = `${y}px`;
                wrap.appendChild(bulb);

                setTimeout(() => bulb.remove(), 650);
            };

            fx.onClick((x, y) => {
                pop(x, y);
                fx.pulse(fx.header, "fx-camera", 260);
            });

            if (fx.reduce) return;

            const schedule = () => {
                fx.timeout(() => {
                    pop(rand(30, fx.header.offsetWidth - 30), rand(30, fx.header.offsetHeight - 30));
                    schedule();
                }, rand(1800, 4200));
            };

            schedule();
        },
    };

    /* ---------------------------------------------------------------
       Shared extras: tilting Top 5 posters, sections reveal on scroll
    --------------------------------------------------------------- */

    function attachTilt(root, toolkit) {
        if (!canHover) return;

        root.querySelectorAll(".top-movie-profile-card").forEach(card => {
            const move = event => {
                const rect = card.getBoundingClientRect();
                const x = (event.clientX - rect.left) / rect.width - 0.5;
                const y = (event.clientY - rect.top) / rect.height - 0.5;

                card.style.setProperty("--ty", `${(x * 14).toFixed(2)}deg`);
                card.style.setProperty("--tx", `${(-y * 14).toFixed(2)}deg`);
            };

            const reset = () => {
                card.style.removeProperty("--tx");
                card.style.removeProperty("--ty");
            };

            card.addEventListener("pointermove", move);
            card.addEventListener("pointerleave", reset);

            toolkit.onCleanup(() => {
                card.removeEventListener("pointermove", move);
                card.removeEventListener("pointerleave", reset);
                reset();
            });
        });
    }

    function attachReveal(root, toolkit) {
        const sections = root.querySelectorAll(".profile-section");

        if (!sections.length) return;

        root.classList.add("fx-ready");

        const observer = new IntersectionObserver(entries => {
            entries.forEach(entry => {
                if (entry.isIntersecting) {
                    entry.target.classList.add("is-in");
                    observer.unobserve(entry.target);
                }
            });
        }, { threshold: 0.12 });

        sections.forEach(section => observer.observe(section));

        toolkit.onCleanup(() => {
            observer.disconnect();
            root.classList.remove("fx-ready");
            sections.forEach(section => section.classList.remove("is-in"));
        });
    }

    /* ---------------------------------------------------------------
       Mounting
    --------------------------------------------------------------- */

    function startFx(root, header) {
        const name = THEME_FX[root.dataset.theme];
        const effect = EFFECTS[name];

        if (!effect) return () => {};

        // Reduced motion: only decoration that doesn't move on its own.
        if (reduceMotion && !STATIC_OK.has(name)) return () => {};

        const toolkit = createToolkit(header);

        try {
            effect(toolkit);

            if (!reduceMotion) {
                attachTilt(root, toolkit);
                attachReveal(root, toolkit);
            }
        } catch (error) {
            console.error("Profile effect failed:", error);
        }

        return toolkit.destroy;
    }

    function addToggle(root, header, instance) {
        const button = document.createElement("button");

        button.type = "button";
        button.className = "fx-toggle";

        const render = () => {
            const on = effectsEnabled();

            button.setAttribute("aria-pressed", String(on));
            button.textContent = on ? "✦ Effects on" : "✦ Effects off";
            button.title = on ? "Turn this profile's effects off" : "Turn this profile's effects on";
        };

        button.addEventListener("click", event => {
            event.stopPropagation();
            saveEffects(!effectsEnabled());
            render();
            instance.restart();
        });

        render();
        header.appendChild(button);
    }

    function mount(root, options = {}) {
        const header = root.querySelector(".profile-header");

        if (!header) return null;

        let stop = null;

        const instance = {
            start() {
                if (stop || (options.respectPreference !== false && !effectsEnabled())) return;

                stop = startFx(root, header);
                root.classList.add("fx-on");
            },

            stop() {
                if (stop) stop();

                stop = null;
                root.classList.remove("fx-on");
            },

            restart() {
                instance.stop();
                instance.start();
            },
        };

        if (options.toggle) addToggle(root, header, instance);

        instance.start();

        return instance;
    }

    window.CinefilmProfileFX = { mount, themes: Object.keys(THEME_FX) };

    document.addEventListener("DOMContentLoaded", () => {
        document
            .querySelectorAll(".patron-profile[data-theme]:not(.theme-preview)")
            .forEach(root => mount(root, { toggle: true }));
    });
})();
