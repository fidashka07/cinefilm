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
        gold: "sparkle",
        tickets: "tickets",
        marquee: "marquee",
        rain: "rain",
        stars: "stars",
        vintage: "grain",
        terminal: "matrix",
        aurora: "aurora",
        premiere: "flash",
        snow: "snow",
        newyear: "fireworks",
        popcorn: "popcorn",
        clapper: "clapper",
        fireflies: "fireflies",
        haunted: "haunted",
        projector: "projector",
        curtain: "curtain",
        prism: "prism",
        skyline: "skyline",
        credits: "credits",
        viewfinder: "viewfinder",
        anamorphic: "anamorphic",
        garden: "garden",
        abyss: "abyss",
        alpine: "alpine",
    };

    // Effects that are plain CSS decoration (no motion of their own).
    const STATIC_OK = new Set(["aurora", "marquee", "clapper", "curtain"]);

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

    /* A cinema ticket outline: rounded corners and a semicircle notch on each side. */
    function ticketPath(ctx, w, h) {
        const x = -w / 2;
        const y = -h / 2;
        const r = Math.min(4, h * 0.18);
        const n = h * 0.2;

        ctx.beginPath();
        ctx.moveTo(x + r, y);
        ctx.lineTo(x + w - r, y);
        ctx.quadraticCurveTo(x + w, y, x + w, y + r);
        ctx.lineTo(x + w, y + h / 2 - n);
        ctx.arc(x + w, y + h / 2, n, -Math.PI / 2, Math.PI / 2, true);
        ctx.lineTo(x + w, y + h - r);
        ctx.quadraticCurveTo(x + w, y + h, x + w - r, y + h);
        ctx.lineTo(x + r, y + h);
        ctx.quadraticCurveTo(x, y + h, x, y + h - r);
        ctx.lineTo(x, y + h / 2 + n);
        ctx.arc(x, y + h / 2, n, Math.PI / 2, -Math.PI / 2, true);
        ctx.lineTo(x, y + r);
        ctx.quadraticCurveTo(x, y, x + r, y);
        ctx.closePath();
    }

    /* ---------------------------------------------------------------
       Helpers for the cinematic templates
    --------------------------------------------------------------- */

    function hexRgb(value) {
        const v = String(value || "").trim();
        let m = v.match(/^#([0-9a-f]{3})$/i);

        if (m) return m[1].split("").map(c => parseInt(c + c, 16));

        m = v.match(/^#([0-9a-f]{6})$/i);

        if (m) return [0, 2, 4].map(i => parseInt(m[1].slice(i, i + 2), 16));

        m = v.match(/rgba?\(\s*([\d.]+)[,\s]+([\d.]+)[,\s]+([\d.]+)/i);

        if (m) return [Number(m[1]), Number(m[2]), Number(m[3])];

        return [255, 255, 255];
    }

    function rgba(value, alpha) {
        const [r, g, b] = hexRgb(value);

        return `rgba(${r},${g},${b},${alpha})`;
    }

    function el(tag, className, text) {
        const node = document.createElement(tag);

        if (className) node.className = className;
        if (text !== undefined) node.textContent = text;

        return node;
    }

    function angleDiff(a, b) {
        let d = a - b;

        while (d > Math.PI) d -= Math.PI * 2;
        while (d < -Math.PI) d += Math.PI * 2;

        return d;
    }

    const ease = {
        in: p => p * p * p,
        out: p => 1 - Math.pow(1 - p, 3),
    };

    /* A soft volumetric cone: several nested, additive wedges so the
       edges fade out instead of ending in a hard line. */
    function softBeam(ctx, ox, oy, angle, half, length, color, alpha) {
        const layers = 8;
        const end = { x: Math.cos(angle) * length, y: Math.sin(angle) * length };

        for (let i = 0; i < layers; i++) {
            const h = half * (1.9 - i * (1.55 / (layers - 1)));
            const gradient = ctx.createLinearGradient(ox, oy, ox + end.x, oy + end.y);

            gradient.addColorStop(0, rgba(color, alpha * 1.5 / layers));
            gradient.addColorStop(0.55, rgba(color, alpha * 0.7 / layers));
            gradient.addColorStop(1, rgba(color, 0));

            ctx.fillStyle = gradient;
            ctx.beginPath();
            ctx.moveTo(ox, oy);
            ctx.lineTo(ox + Math.cos(angle - h) * length, oy + Math.sin(angle - h) * length);
            ctx.lineTo(ox + Math.cos(angle + h) * length, oy + Math.sin(angle + h) * length);
            ctx.closePath();
            ctx.fill();
        }
    }

    /* ---------------------------------------------------------------
       Helpers for the nature templates
    --------------------------------------------------------------- */

    function mulberry(seed) {
        let a = seed | 0;

        return function () {
            a = (a + 0x6D2B79F5) | 0;

            let t = Math.imul(a ^ (a >>> 15), 1 | a);

            t = (t + Math.imul(t ^ (t >>> 7), 61 | t)) ^ t;

            return ((t ^ (t >>> 14)) >>> 0) / 4294967296;
        };
    }

    /* Seeded 1D value noise, smooth and repeatable, used for mountain ridges. */
    function makeNoise(seed) {
        const random = mulberry(seed);
        const lattice = Array.from({ length: 512 }, () => random());

        return x => {
            const i = Math.floor(x);
            const f = x - i;
            const u = f * f * (3 - 2 * f);
            const a = lattice[((i % 512) + 512) % 512];
            const b = lattice[(((i + 1) % 512) + 512) % 512];

            return a + (b - a) * u;
        };
    }

    function smoothstep(p) {
        const c = Math.max(0, Math.min(1, p));

        return c * c * (3 - 2 * c);
    }

    function lerpRgb(a, b, t) {
        return [a[0] + (b[0] - a[0]) * t, a[1] + (b[1] - a[1]) * t, a[2] + (b[2] - a[2]) * t];
    }

    function rgbaArr(c, alpha) {
        return `rgba(${Math.round(c[0])},${Math.round(c[1])},${Math.round(c[2])},${alpha})`;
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

        /* Box Office: cinema tickets fall from the sky; click for a downpour */
        tickets(fx) {
            const cv = fx.canvas("fx-tickets", true);
            const colors = [fx.color("--pt-accent"), fx.color("--pt-gold"), fx.color("--pt-gold-2"), "#f4e4c1"];
            let tickets = [];
            let base = 0;
            let wind = 0;

            const make = (x, y, burst) => {
                const w = rand(26, 44);

                return {
                    x,
                    y,
                    w,
                    h: w * 0.54,
                    vx: burst ? rand(-3.5, 3.5) : rand(-0.2, 0.2),
                    vy: burst ? rand(-6, -1) : rand(0.6, 1.5),
                    rot: rand(0, Math.PI * 2),
                    spin: rand(-0.03, 0.03),
                    flip: rand(0, Math.PI * 2),
                    flipSpeed: rand(0.025, 0.06),
                    sway: rand(0, Math.PI * 2),
                    color: pick(colors),
                    alpha: rand(0.65, 0.95),
                };
            };

            const seed = () => {
                base = Math.min(26, Math.max(10, Math.round(cv.w / 42)));
                tickets = Array.from({ length: base }, () => make(rand(0, cv.w), rand(0, cv.h), false));
            };

            seed();

            fx.onMove(x => {
                wind = (x / Math.max(1, cv.w) - 0.5) * 0.8;
            });

            const loop = fx.loop(dt => {
                const k = dt / 16;
                const ctx = cv.ctx;

                ctx.clearRect(0, 0, cv.w, cv.h);

                for (let i = tickets.length - 1; i >= 0; i--) {
                    const t = tickets[i];

                    t.sway += 0.03 * k;
                    t.vx += (wind * 0.02 + Math.sin(t.sway) * 0.014) * k;
                    t.vx *= 0.99;
                    t.vy += (1.1 - t.vy) * 0.012 * k;
                    t.x += t.vx * k;
                    t.y += t.vy * k;
                    t.rot += t.spin * k;
                    t.flip += t.flipSpeed * k;

                    if (t.y > cv.h + 30 || t.x < -50 || t.x > cv.w + 50) {
                        if (tickets.length > base) {
                            tickets.splice(i, 1);
                        } else {
                            tickets[i] = make(rand(0, cv.w), -24, false);
                        }

                        continue;
                    }

                    ctx.save();
                    ctx.globalAlpha = t.alpha;
                    ctx.translate(t.x, t.y);
                    ctx.rotate(t.rot);
                    ctx.scale(1, Math.max(0.18, Math.abs(Math.cos(t.flip))));

                    ticketPath(ctx, t.w, t.h);
                    ctx.fillStyle = t.color;
                    ctx.fill();

                    // perforation between the stub and the ticket
                    ctx.strokeStyle = "rgba(20,10,10,.4)";
                    ctx.lineWidth = 1;
                    ctx.setLineDash([2, 2]);
                    ctx.beginPath();
                    ctx.moveTo(-t.w * 0.2, -t.h / 2 + t.h * 0.16);
                    ctx.lineTo(-t.w * 0.2, t.h / 2 - t.h * 0.16);
                    ctx.stroke();
                    ctx.setLineDash([]);

                    // a star on the stub and two lines of "print"
                    ctx.fillStyle = "rgba(20,10,10,.38)";
                    starPath(ctx, -t.w * 0.296, 0, t.h * 0.14);
                    ctx.fill();
                    ctx.fillRect(-t.w * 0.1, -t.h * 0.16, t.w * 0.42, 2);
                    ctx.fillRect(-t.w * 0.1, t.h * 0.04, t.w * 0.3, 2);

                    ctx.restore();
                }
            });

            fx.onClick((x, y) => {
                for (let i = 0; i < 16; i++) tickets.push(make(x + rand(-10, 10), y, true));

                if (tickets.length > 80) tickets.splice(0, tickets.length - 80);
            });

            loop.start();
        },

        /* Marquee: bulbs chase around the frame; click for turbo */
        marquee(fx) {
            fx.layer("fx-bulbs");
            fx.onClick(() => fx.header.classList.toggle("fx-fast"));
            fx.onCleanup(() => fx.header.classList.remove("fx-fast"));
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

        /* Snowfall: snow drifts with the cursor; click for a gust */
        snow(fx) {
            const cv = fx.canvas("fx-snow", true);
            const tint = [fx.color("--pt-gold"), fx.color("--pt-accent"), "#ffffff"];
            let flakes = [];
            let base = 0;
            let wind = 0;

            const make = (x, y) => {
                const z = rand(0.25, 1);

                return {
                    x,
                    y,
                    z,
                    r: 0.9 + z * 2.6,
                    vx: 0,
                    vy: 0.35 + z * 1.05,
                    drift: rand(0, Math.PI * 2),
                    color: pick(tint),
                };
            };

            const seed = () => {
                base = Math.min(130, Math.max(36, Math.round(cv.w * cv.h / 6500)));
                flakes = Array.from({ length: base }, () => make(rand(0, cv.w), rand(0, cv.h)));
            };

            seed();

            fx.onMove(x => {
                wind = (x / Math.max(1, cv.w) - 0.5) * 2;
            });

            const loop = fx.loop(dt => {
                const k = dt / 16;
                const ctx = cv.ctx;

                ctx.clearRect(0, 0, cv.w, cv.h);

                for (let i = flakes.length - 1; i >= 0; i--) {
                    const f = flakes[i];

                    f.drift += 0.02 * k;
                    f.vx *= 0.97;
                    f.x += (Math.sin(f.drift) * 0.35 + wind * f.z * 1.3 + f.vx) * k;
                    f.vy += (0.35 + f.z * 1.05 - f.vy) * 0.03 * k;
                    f.y += f.vy * k;

                    if (f.y > cv.h + 6 || f.y < -90 || f.x < -12 || f.x > cv.w + 12) {
                        if (flakes.length > base) {
                            flakes.splice(i, 1);
                            continue;
                        }

                        Object.assign(f, make(rand(0, cv.w), -6));
                    }

                    ctx.globalAlpha = 0.35 + f.z * 0.6;
                    ctx.fillStyle = f.color;
                    ctx.beginPath();
                    ctx.arc(f.x, f.y, f.r, 0, Math.PI * 2);
                    ctx.fill();
                }

                ctx.globalAlpha = 1;
            });

            fx.onClick((x, y) => {
                // shove nearby flakes away from the click and lift them
                flakes.forEach(f => {
                    const dx = f.x - x;
                    const dy = f.y - y;
                    const d = Math.hypot(dx, dy);

                    if (d < 220) {
                        const power = 1 - d / 220;

                        f.vx += (dx / (d || 1)) * 7 * power * f.z;
                        f.vy -= 4 * power;
                    }
                });

                // and a puff of extra flakes
                for (let i = 0; i < 26; i++) {
                    const f = make(x + rand(-6, 6), y + rand(-6, 6));
                    const angle = rand(0, Math.PI * 2);

                    f.vx = Math.cos(angle) * rand(1, 5);
                    f.vy = Math.sin(angle) * rand(1, 5) - 1;
                    flakes.push(f);
                }

                if (flakes.length > base + 60) flakes.splice(0, flakes.length - base - 60);
            });

            loop.start();
        },

        /* New Year's Eve: countdown to midnight, fireworks on click and now and then */
        fireworks(fx) {
            const cv = fx.canvas("fx-fireworks", true);
            const palette = [
                fx.color("--pt-accent"),
                fx.color("--pt-gold"),
                fx.color("--pt-gold-2"),
                "#ffffff",
                "#ff8fb1",
                "#8fd0ff",
            ];
            let rockets = [];
            let sparks = [];
            let lastX = -99;
            let lastY = -99;

            /* -------- the countdown -------- */

            const clock = fx.layer("fx-countdown");
            const label = document.createElement("span");

            clock.appendChild(label);

            const tickClock = () => {
                const now = new Date();
                const year = now.getFullYear();

                if (now.getMonth() === 0 && now.getDate() <= 3) {
                    label.textContent = `HAPPY NEW YEAR ${year}`;
                    return;
                }

                const left = new Date(year + 1, 0, 1) - now;
                const pad = n => String(n).padStart(2, "0");
                const d = Math.floor(left / 86400000);
                const h = Math.floor(left / 3600000) % 24;
                const m = Math.floor(left / 60000) % 60;
                const s = Math.floor(left / 1000) % 60;

                label.textContent = `${year + 1} IN ${d}D ${pad(h)}H ${pad(m)}M ${pad(s)}S`;
            };

            tickClock();

            const clockTimer = setInterval(tickClock, 1000);

            fx.onCleanup(() => clearInterval(clockTimer));

            /* -------- the fireworks -------- */

            const burst = (x, y) => {
                const first = pick(palette);
                const second = pick(palette);
                const count = Math.round(rand(46, 72));
                const ring = Math.random() < 0.35;

                for (let i = 0; i < count; i++) {
                    const angle = (i / count) * Math.PI * 2 + rand(-0.05, 0.05);
                    const speed = ring ? 3.4 : rand(1.2, 4.6);

                    sparks.push({
                        x,
                        y,
                        vx: Math.cos(angle) * speed,
                        vy: Math.sin(angle) * speed,
                        life: rand(0.8, 1.2),
                        size: rand(1.2, 2.4),
                        color: i % 3 === 0 ? second : first,
                    });
                }
            };

            const loop = fx.loop(dt => {
                const k = dt / 16;
                const ctx = cv.ctx;

                // fade what is already there so every spark leaves a trail
                ctx.globalCompositeOperation = "destination-out";
                ctx.fillStyle = "rgba(0,0,0,0.22)";
                ctx.fillRect(0, 0, cv.w, cv.h);
                ctx.globalCompositeOperation = "lighter";

                for (let i = rockets.length - 1; i >= 0; i--) {
                    const r = rockets[i];

                    r.y += r.vy * k;
                    r.vy += 0.12 * k;

                    ctx.globalAlpha = 1;
                    ctx.fillStyle = r.color;
                    ctx.beginPath();
                    ctx.arc(r.x, r.y, 2, 0, Math.PI * 2);
                    ctx.fill();

                    if (r.y <= r.ty || r.vy > -1.2) {
                        burst(r.x, r.y);
                        rockets.splice(i, 1);
                    }
                }

                for (let i = sparks.length - 1; i >= 0; i--) {
                    const s = sparks[i];

                    s.vx *= 0.985;
                    s.vy = s.vy * 0.985 + 0.045 * k;
                    s.x += s.vx * k;
                    s.y += s.vy * k;
                    s.life -= 0.012 * k;

                    if (s.life <= 0) {
                        sparks.splice(i, 1);
                        continue;
                    }

                    ctx.globalAlpha = Math.min(1, s.life * 1.4);
                    ctx.fillStyle = s.color;
                    ctx.beginPath();
                    ctx.arc(s.x, s.y, s.size * Math.max(0.4, s.life), 0, Math.PI * 2);
                    ctx.fill();
                }

                ctx.globalAlpha = 1;
                ctx.globalCompositeOperation = "source-over";

                if (!rockets.length && !sparks.length) {
                    ctx.clearRect(0, 0, cv.w, cv.h);
                    return false;
                }
            });

            const launch = (x, targetY) => {
                rockets.push({
                    x,
                    y: cv.h,
                    ty: Math.max(50, Math.min(targetY, cv.h * 0.7)),
                    vy: -rand(7, 9.5),
                    color: pick(palette),
                });

                loop.start();
            };

            fx.onClick((x, y) => launch(x, y));

            fx.onMove((x, y) => {
                if (Math.hypot(x - lastX, y - lastY) < 40) return;

                lastX = x;
                lastY = y;

                for (let i = 0; i < 2; i++) {
                    sparks.push({
                        x,
                        y,
                        vx: rand(-0.6, 0.6),
                        vy: rand(-0.6, 0.6),
                        life: rand(0.4, 0.6),
                        size: rand(1, 1.8),
                        color: pick(palette),
                    });
                }

                loop.start();
            });

            if (fx.reduce) return;

            const schedule = () => {
                fx.timeout(() => {
                    launch(rand(60, Math.max(61, cv.w - 60)), rand(60, Math.max(61, cv.h * 0.55)));
                    schedule();
                }, rand(2200, 4600));
            };

            schedule();
        },

        /* Popcorn Night: click to pop; a few kernels pop by themselves */
        popcorn(fx) {
            const cv = fx.canvas("fx-popcorn", true);
            const tones = ["#fff4cf", "#ffe9a6", "#fffaf0", fx.color("--pt-gold")];
            let kernels = [];
            let lastX = -999;
            let lastY = -999;

            const ground = () => cv.h - 30;

            const loop = fx.loop(dt => {
                const k = dt / 16;
                const ctx = cv.ctx;
                const floor = ground();

                ctx.clearRect(0, 0, cv.w, cv.h);

                for (let i = kernels.length - 1; i >= 0; i--) {
                    const p = kernels[i];

                    p.vy += 0.34 * k;
                    p.x += p.vx * k;
                    p.y += p.vy * k;
                    p.rot += p.spin * k;

                    if (p.x < 8 || p.x > cv.w - 8) {
                        p.vx *= -0.6;
                        p.x = Math.max(8, Math.min(cv.w - 8, p.x));
                    }

                    if (p.y >= floor) {
                        p.y = floor;

                        if (Math.abs(p.vy) > 1.4 && p.bounces < 3) {
                            p.vy *= -0.45;
                            p.vx *= 0.7;
                            p.spin *= 0.6;
                            p.bounces += 1;
                        } else {
                            p.vy = 0;
                            p.vx *= 0.8;
                            p.spin = 0;
                            p.rest += dt;
                        }
                    }

                    const fade = p.rest > 1400 ? 1 - (p.rest - 1400) / 800 : 1;

                    if (fade <= 0) {
                        kernels.splice(i, 1);
                        continue;
                    }

                    ctx.save();
                    ctx.globalAlpha = fade;
                    ctx.translate(p.x, p.y);
                    ctx.rotate(p.rot);

                    // a soft shadow, then the puffs, then the little golden kernel
                    ctx.fillStyle = "rgba(150,95,20,.28)";
                    p.puffs.forEach(b => {
                        ctx.beginPath();
                        ctx.arc(b.dx + 1.5, b.dy + 2, b.s, 0, Math.PI * 2);
                        ctx.fill();
                    });

                    ctx.fillStyle = p.tone;
                    p.puffs.forEach(b => {
                        ctx.beginPath();
                        ctx.arc(b.dx, b.dy, b.s, 0, Math.PI * 2);
                        ctx.fill();
                    });

                    ctx.fillStyle = "#e0a63a";
                    ctx.beginPath();
                    ctx.arc(p.puffs[0].dx * 0.4, p.puffs[0].dy * 0.4 + p.r * 0.25, p.r * 0.22, 0, Math.PI * 2);
                    ctx.fill();

                    ctx.restore();
                }

                return kernels.length ? undefined : false;
            });

            const pop = (x, y, power) => {
                const r = rand(6, 10);

                kernels.push({
                    x,
                    y,
                    r,
                    vx: rand(-2.6, 2.6) * power,
                    vy: -rand(5, 10) * power,
                    rot: rand(0, Math.PI * 2),
                    spin: rand(-0.18, 0.18),
                    bounces: 0,
                    rest: 0,
                    tone: pick(tones),
                    puffs: Array.from({ length: 4 }, (_, i) => {
                        const angle = (i / 4) * Math.PI * 2 + rand(-0.5, 0.5);

                        return {
                            dx: Math.cos(angle) * r * 0.5,
                            dy: Math.sin(angle) * r * 0.5,
                            s: r * rand(0.55, 0.75),
                        };
                    }),
                });

                if (kernels.length > 90) kernels.shift();

                loop.start();
            };

            fx.onClick((x, y) => {
                for (let i = 0; i < 16; i++) pop(x + rand(-8, 8), y, rand(0.7, 1.15));
            });

            fx.onMove((x, y) => {
                if (Math.hypot(x - lastX, y - lastY) < 110) return;

                lastX = x;
                lastY = y;
                pop(x, y, 0.55);
            });

            if (fx.reduce) return;

            const schedule = () => {
                fx.timeout(() => {
                    const count = Math.round(rand(2, 4));

                    for (let i = 0; i < count; i++) {
                        pop(rand(40, Math.max(41, cv.w - 40)), ground(), rand(0.7, 1));
                    }

                    schedule();
                }, rand(1500, 3200));
            };

            schedule();
        },

        /* Action!: a clapperboard on set; every click is a new take */
        clapper(fx) {
            const wrap = fx.layer("fx-clapper-wrap");
            const board = document.createElement("div");
            const arm = document.createElement("i");
            const sticks = document.createElement("i");
            const body = document.createElement("div");
            const heading = fx.header.querySelector(".profile-information h1");
            let take = 1;
            let timer = 0;

            board.className = "fx-clapper";
            arm.className = "fx-clapper-arm";
            sticks.className = "fx-clapper-sticks";
            body.className = "fx-clapper-body";

            const row = (name, value, extra) => {
                const line = document.createElement("span");
                const label = document.createElement("em");
                const text = document.createElement("b");

                label.textContent = name;
                text.textContent = value;

                if (extra) text.className = extra;

                line.append(label, text);
                body.appendChild(line);

                return text;
            };

            row("PROD.", "CINEFILM");
            row("SCENE", "1");

            const takeText = row("TAKE", "1", "fx-clapper-take");

            row("DIR.", (heading ? heading.textContent.trim() : "YOU").slice(0, 16).toUpperCase());

            board.append(arm, sticks, body);
            wrap.appendChild(board);

            fx.onClick(() => {
                take += 1;
                takeText.textContent = String(take);

                clearTimeout(timer);
                board.classList.remove("is-clapping");
                void board.offsetWidth; // restart the animation on quick clicks
                board.classList.add("is-clapping");
                timer = fx.timeout(() => board.classList.remove("is-clapping"), 720);

                fx.pulse(fx.header, "fx-camera", 260);
            });
        },

        /* Fireflies: they wander, blink, and gather around the cursor */
        fireflies(fx) {
            const cv = fx.canvas("fx-fireflies", true);
            const colors = [fx.color("--pt-accent"), fx.color("--pt-gold")];
            let flies = [];
            let mx = 0;
            let my = 0;
            let excite = 0;

            const make = () => ({
                x: rand(0, cv.w),
                y: rand(0, cv.h),
                vx: rand(-0.3, 0.3),
                vy: rand(-0.3, 0.3),
                r: rand(1.6, 3),
                phase: rand(0, Math.PI * 2),
                speed: rand(0.015, 0.04),
                color: pick(colors),
            });

            const seed = () => {
                flies = Array.from({ length: Math.min(40, Math.max(16, Math.round(cv.w * cv.h / 12000))) }, make);
            };

            seed();

            fx.onMove((x, y) => {
                mx = x;
                my = y;
            });

            const loop = fx.loop(dt => {
                const k = dt / 16;
                const ctx = cv.ctx;
                const hover = fx.header.classList.contains("fx-hover");

                excite = Math.max(0, excite - 0.012 * k);
                ctx.clearRect(0, 0, cv.w, cv.h);

                flies.forEach(f => {
                    f.phase += f.speed * k;
                    f.vx += rand(-0.025, 0.025) * k;
                    f.vy += rand(-0.025, 0.025) * k;

                    if (hover) {
                        const dx = mx - f.x;
                        const dy = my - f.y;
                        const d = Math.hypot(dx, dy) || 1;

                        if (d < 260 && d > 46) {
                            f.vx += (dx / d) * 0.02 * k;
                            f.vy += (dy / d) * 0.02 * k;
                        } else if (d <= 46) {
                            f.vx -= (dx / d) * 0.03 * k;
                            f.vy -= (dy / d) * 0.03 * k;
                        }
                    }

                    const limit = 0.9 + excite * 2;
                    const speed = Math.hypot(f.vx, f.vy);

                    if (speed > limit) {
                        f.vx *= limit / speed;
                        f.vy *= limit / speed;
                    }

                    f.x += f.vx * k;
                    f.y += f.vy * k;

                    if (f.x < 0 || f.x > cv.w) {
                        f.vx *= -1;
                        f.x = Math.max(0, Math.min(cv.w, f.x));
                    }

                    if (f.y < 0 || f.y > cv.h) {
                        f.vy *= -1;
                        f.y = Math.max(0, Math.min(cv.h, f.y));
                    }

                    const glow = Math.min(1, 0.25 + 0.75 * Math.max(0, Math.sin(f.phase)) + excite * 0.5);

                    ctx.globalAlpha = glow;
                    ctx.shadowColor = f.color;
                    ctx.shadowBlur = 8 + 16 * glow;
                    ctx.fillStyle = f.color;
                    ctx.beginPath();
                    ctx.arc(f.x, f.y, f.r * (0.8 + 0.5 * glow), 0, Math.PI * 2);
                    ctx.fill();
                });

                ctx.globalAlpha = 1;
                ctx.shadowBlur = 0;
            });

            fx.onClick((x, y) => {
                excite = 1;

                flies.forEach(f => {
                    const dx = f.x - x;
                    const dy = f.y - y;
                    const d = Math.hypot(dx, dy) || 1;

                    f.vx += (dx / d) * 2.2;
                    f.vy += (dy / d) * 2.2;
                });
            });

            loop.start();
        },

        /* Haunted Hall: creeping fog, dying bulbs; click to cut the lights */
        haunted(fx) {
            const cv = fx.canvas("fx-fog");
            const dark = fx.layer("fx-blackout", true);
            const sprite = document.createElement("canvas");
            let clouds = [];

            // one soft puff of fog, drawn once and reused
            sprite.width = 256;
            sprite.height = 256;

            const sctx = sprite.getContext("2d");
            const gradient = sctx.createRadialGradient(128, 128, 0, 128, 128, 128);

            gradient.addColorStop(0, "rgba(200,212,205,0.55)");
            gradient.addColorStop(1, "rgba(200,212,205,0)");
            sctx.fillStyle = gradient;
            sctx.fillRect(0, 0, 256, 256);

            const seed = () => {
                clouds = Array.from({ length: 7 }, () => ({
                    x: rand(0, cv.w),
                    y: rand(cv.h * 0.2, cv.h),
                    size: rand(260, 460),
                    vx: rand(0.12, 0.35) * (Math.random() < 0.5 ? -1 : 1),
                    alpha: rand(0.12, 0.26),
                }));
            };

            seed();

            const loop = fx.loop(dt => {
                const k = dt / 16;
                const ctx = cv.ctx;

                ctx.clearRect(0, 0, cv.w, cv.h);

                clouds.forEach(c => {
                    c.x += c.vx * k;

                    if (c.x < -c.size) c.x = cv.w + c.size / 2;
                    if (c.x > cv.w + c.size) c.x = -c.size / 2;

                    ctx.globalAlpha = c.alpha;
                    ctx.drawImage(sprite, c.x - c.size / 2, c.y - c.size / 2, c.size, c.size);
                });

                ctx.globalAlpha = 1;
            });

            fx.onClick(() => {
                dark.classList.remove("is-flicker", "is-blackout");
                void dark.offsetWidth;
                fx.pulse(dark, "is-blackout", 1100);
            });

            if (!fx.reduce) {
                const schedule = () => {
                    fx.timeout(() => {
                        fx.pulse(dark, "is-flicker", 700);
                        schedule();
                    }, rand(5000, 12000));
                };

                schedule();
            }

            loop.start();
        },

        /* Projection Booth: a volumetric beam through cinema dust; click to pull focus */
        projector(fx) {
            const cv = fx.canvas("fx-projector", true);
            const beam = fx.color("--pt-gold");
            const warm = fx.color("--pt-accent");
            let motes = [];
            let aimX = cv.w * 0.62;
            let aimY = cv.h * 0.6;
            let mouseX = 0;
            let mouseY = 0;
            let focus = 0;

            fx.layer("fx-gate", true);

            const seed = () => {
                const count = Math.min(110, Math.max(40, Math.round(cv.w * cv.h / 4200)));

                motes = Array.from({ length: count }, () => ({
                    x: rand(0, cv.w),
                    y: rand(0, cv.h),
                    vx: rand(-0.12, 0.12),
                    vy: rand(-0.16, 0.04),
                    r: rand(0.7, 2.1),
                    tw: rand(0, Math.PI * 2),
                    tws: rand(0.01, 0.03),
                }));
            };

            seed();

            fx.onMove((x, y) => {
                mouseX = x;
                mouseY = y;
            });

            const loop = fx.loop((dt, now) => {
                const k = dt / 16;
                const ctx = cv.ctx;
                const hovering = fx.header.classList.contains("fx-hover");
                const wantX = hovering ? mouseX : cv.w * (0.62 + 0.16 * Math.sin(now * 0.00031));
                const wantY = hovering ? mouseY : cv.h * (0.58 + 0.18 * Math.sin(now * 0.00047 + 1));

                aimX += (wantX - aimX) * 0.06 * k;
                aimY += (wantY - aimY) * 0.06 * k;
                focus *= Math.pow(0.95, k);

                // the projector hangs just outside the top-left corner
                const ox = -40;
                const oy = -50;
                const angle = Math.atan2(aimY - oy, aimX - ox);
                const dist = Math.hypot(aimX - ox, aimY - oy);
                const half = 0.15 * (1 + focus * 0.8);
                const flicker = 0.96 + Math.random() * 0.06;
                const power = (0.27 + focus * 0.3) * flicker;
                const length = Math.max(dist * 1.35, cv.w);

                ctx.clearRect(0, 0, cv.w, cv.h);
                ctx.globalCompositeOperation = "lighter";

                softBeam(ctx, ox, oy, angle, half, length, beam, power);

                // the bright patch where the beam lands
                const radius = 120 + focus * 80;
                const spot = ctx.createRadialGradient(aimX, aimY, 0, aimX, aimY, radius);

                spot.addColorStop(0, rgba(beam, 0.26 + focus * 0.35));
                spot.addColorStop(1, rgba(beam, 0));
                ctx.fillStyle = spot;
                ctx.fillRect(aimX - radius, aimY - radius, radius * 2, radius * 2);

                // dust only really shows where the light is
                motes.forEach(m => {
                    m.tw += m.tws * k;
                    m.vx = Math.max(-0.3, Math.min(0.3, m.vx + rand(-0.004, 0.004) * k));
                    m.vy = Math.max(-0.3, Math.min(0.2, m.vy + rand(-0.004, 0.004) * k));
                    m.x += m.vx * k;
                    m.y += m.vy * k;

                    if (m.x < -4) m.x = cv.w + 4;
                    if (m.x > cv.w + 4) m.x = -4;
                    if (m.y < -4) m.y = cv.h + 4;
                    if (m.y > cv.h + 4) m.y = -4;

                    const dx = m.x - ox;
                    const dy = m.y - oy;
                    const inside = 1 - Math.min(1, Math.abs(angleDiff(Math.atan2(dy, dx), angle)) / half);
                    const twinkle = 0.55 + 0.45 * Math.sin(m.tw);
                    const a = Math.min(1, (0.06 + 0.9 * Math.pow(inside, 0.7)) * twinkle * (1 + focus * 0.5));

                    ctx.fillStyle = rgba(inside > 0.02 ? beam : warm, a);
                    ctx.beginPath();
                    ctx.arc(m.x, m.y, m.r, 0, Math.PI * 2);
                    ctx.fill();

                    if (inside > 0.35) {
                        ctx.fillStyle = rgba(beam, a * 0.18);
                        ctx.beginPath();
                        ctx.arc(m.x, m.y, m.r * 3.2, 0, Math.PI * 2);
                        ctx.fill();
                    }
                });

                ctx.globalCompositeOperation = "source-over";
            });

            fx.onClick(() => {
                focus = 1;
            });

            loop.start();
        },

        /* Curtain Call: velvet curtains and a gold valance; click for a curtain call */
        curtain(fx) {
            const stage = fx.layer("fx-stage");
            const wrap = fx.layer("fx-curtains", true);
            const left = el("i", "fx-curtain fx-curtain-l");
            const right = el("i", "fx-curtain fx-curtain-r");
            const mark = el("b", "fx-curtain-mark", "CINEFILM");
            const valance = el("i", "fx-valance");
            const openWidth = () => (fx.header.offsetWidth < 650 ? 20 : 46);
            let closed = 0;
            let mode = "idle";
            let since = 0;
            let sway = 0;

            wrap.append(left, right, mark, valance);

            const apply = (amount, offset) => {
                const half = fx.header.offsetWidth / 2 + 2;
                const open = openWidth();
                const width = open + (half - open) * amount + offset;

                wrap.style.setProperty("--cw", `${width.toFixed(1)}px`);
                wrap.style.setProperty("--closed", amount.toFixed(3));
                stage.style.setProperty("--lift", (1 - amount * 0.85).toFixed(3));
            };

            apply(0, 0);

            // reduced motion: the curtains simply hang open
            if (fx.reduce) return;

            const loop = fx.loop((dt, now) => {
                const elapsed = now - since;

                if (mode === "closing") {
                    const p = Math.min(1, elapsed / 700);

                    closed = ease.in(p);

                    if (p >= 1) {
                        mode = "hold";
                        since = now;
                    }
                } else if (mode === "hold") {
                    closed = 1;

                    if (elapsed > 650) {
                        mode = "opening";
                        since = now;
                    }
                } else if (mode === "opening") {
                    const p = Math.min(1, elapsed / 1300);

                    closed = 1 - ease.out(p);

                    if (p >= 1) {
                        mode = "idle";
                        closed = 0;
                    }
                }

                // a slow breath, and the curtains lean a little with the cursor
                const px = parseFloat(fx.header.style.getPropertyValue("--px")) || 0;

                sway += ((Math.sin(now / 1800) * 2 + px * 7) - sway) * 0.05;
                apply(closed, mode === "idle" ? sway : 0);
            });

            fx.onClick(() => {
                if (mode !== "idle") return;

                mode = "closing";
                since = performance.now();
            });

            loop.start();
        },

        /* Prism: liquid glass orbs over a slow, iridescent gradient */
        prism(fx) {
            const orbsWrap = fx.layer("fx-orbs");

            fx.layer("fx-prism-mesh");
            fx.layer("fx-sheen", true);

            const ripples = fx.layer("fx-ripples", true);
            const specs = [
                { size: 132, fx: 0.72, fy: 0.3, depth: 0.5 },
                { size: 84, fx: 0.56, fy: 0.74, depth: 0.8 },
                { size: 56, fx: 0.86, fy: 0.64, depth: 1 },
                { size: 104, fx: 0.4, fy: 0.2, depth: 0.35 },
                { size: 42, fx: 0.64, fy: 0.1, depth: 0.9 },
                { size: 70, fx: 0.93, fy: 0.2, depth: 0.6 },
            ];
            let mouseX = 0;
            let mouseY = 0;
            let ready = false;

            const orbs = specs.map(spec => {
                const node = el("i", "fx-orb");

                node.style.width = `${spec.size}px`;
                node.style.height = `${spec.size}px`;
                orbsWrap.appendChild(node);

                return { ...spec, node, x: 0, y: 0, vx: 0, vy: 0, phase: rand(0, Math.PI * 2) };
            });

            fx.onMove((x, y) => {
                mouseX = x;
                mouseY = y;
            });

            const loop = fx.loop((dt, now) => {
                const k = dt / 16;
                const w = fx.header.offsetWidth;
                const h = fx.header.offsetHeight;
                const hovering = fx.header.classList.contains("fx-hover");

                orbs.forEach(o => {
                    const hx = o.fx * w;
                    const hy = o.fy * h;
                    let tx = hx + Math.sin(now * 0.0006 + o.phase) * 16 * o.depth;
                    let ty = hy + Math.cos(now * 0.0005 + o.phase) * 12 * o.depth;

                    if (hovering) {
                        tx += (mouseX - hx) * 0.22 * o.depth;
                        ty += (mouseY - hy) * 0.22 * o.depth;
                    }

                    if (!ready) {
                        o.x = tx;
                        o.y = ty;
                    }

                    o.vx = (o.vx + (tx - o.x) * 0.012 * k) * Math.pow(0.9, k);
                    o.vy = (o.vy + (ty - o.y) * 0.012 * k) * Math.pow(0.9, k);
                    o.x += o.vx * k;
                    o.y += o.vy * k;
                    o.node.style.transform = `translate3d(${(o.x - o.size / 2).toFixed(1)}px, ${(o.y - o.size / 2).toFixed(1)}px, 0)`;
                });

                ready = true;
            });

            fx.onClick((x, y) => {
                const ring = el("i", "fx-ripple");

                ring.style.left = `${x}px`;
                ring.style.top = `${y}px`;
                ripples.appendChild(ring);
                setTimeout(() => ring.remove(), 1000);

                orbs.forEach(o => {
                    const dx = o.x - x;
                    const dy = o.y - y;
                    const d = Math.hypot(dx, dy) || 1;
                    const push = 22 * o.depth / (1 + d / 180);

                    o.vx += (dx / d) * push;
                    o.vy += (dy / d) * push;
                });
            });

            loop.start();
        },

        /* Midnight City: a noir skyline in three depth layers; click to aim the searchlight */
        skyline(fx) {
            const cv = fx.canvas("fx-skyline");
            const amber = fx.color("--pt-accent");
            const steel = fx.color("--pt-gold-2");
            const light = fx.color("--pt-gold");
            const defs = [
                { depth: 0.25, fill: "#0d1322", minH: 0.16, maxH: 0.4, minW: 26, maxW: 62, lit: 0.1, alpha: 0.5 },
                { depth: 0.55, fill: "#080c17", minH: 0.22, maxH: 0.56, minW: 32, maxW: 78, lit: 0.18, alpha: 0.8 },
                { depth: 1, fill: "#03050a", minH: 0.28, maxH: 0.7, minW: 36, maxW: 92, lit: 0.22, alpha: 1 },
            ];
            const PAD = 36;
            const TRAVEL = 34;
            let layers = [];
            let built = { w: 0, h: 0 };
            let px = 0;
            let aim = null;
            let aimUntil = 0;
            let angle = -1.2;
            let nextToggle = 0;

            const build = () => {
                const dpr = Math.min(window.devicePixelRatio || 1, 2);
                const W = cv.w + PAD * 2;
                const H = cv.h;

                built = { w: cv.w, h: cv.h };

                layers = defs.map(def => {
                    const canvas = document.createElement("canvas");
                    const ctx = canvas.getContext("2d");
                    const buildings = [];
                    let x = -rand(0, 30);

                    canvas.width = Math.ceil(W * dpr);
                    canvas.height = Math.ceil(H * dpr);
                    ctx.setTransform(dpr, 0, 0, dpr, 0, 0);

                    while (x < W) {
                        const w = rand(def.minW, def.maxW);
                        // keep the left side low so the profile text stays readable
                        const bias = 0.3 + 0.7 * Math.max(0, Math.min(1, (x / W - 0.28) / 0.4));
                        const h = H * rand(def.minH, def.maxH) * bias;
                        const cols = Math.max(1, Math.floor((w - 10) / 9));
                        const rows = Math.max(1, Math.floor((h - 16) / 12));
                        const windows = [];

                        for (let c = 0; c < cols; c++) {
                            for (let r = 0; r < rows; r++) {
                                windows.push({
                                    x: x + 6 + c * 9,
                                    y: H - h + 10 + r * 12,
                                    on: Math.random() < def.lit,
                                    a: rand(0.35, 0.95),
                                });
                            }
                        }

                        buildings.push({
                            x,
                            w,
                            h,
                            windows,
                            beacon: def.depth === 1 && Math.random() < 0.28,
                        });

                        x += w + rand(0, 6);
                    }

                    return { ...def, canvas, ctx, buildings, W, H, dirty: true };
                });
            };

            const paint = layer => {
                const { ctx, buildings, W, H, fill, depth, alpha } = layer;

                ctx.clearRect(0, 0, W, H);

                buildings.forEach(b => {
                    ctx.fillStyle = fill;
                    ctx.fillRect(b.x, H - b.h, b.w, b.h);

                    // a thin rim of moonlight along the roof
                    ctx.fillStyle = rgba(steel, 0.22 * alpha);
                    ctx.fillRect(b.x, H - b.h, b.w, 1);

                    if (b.beacon) {
                        ctx.fillStyle = fill;
                        ctx.fillRect(b.x + b.w / 2 - 1, H - b.h - 16, 2, 16);
                    }

                    b.windows.forEach(win => {
                        if (!win.on) return;

                        ctx.fillStyle = rgba(depth < 0.5 ? steel : amber, win.a * (0.35 + 0.65 * alpha));
                        ctx.fillRect(win.x, win.y, 4, 6);
                    });
                });

                layer.dirty = false;
            };

            build();

            fx.onMove(x => {
                px = x / Math.max(1, cv.w) * 2 - 1;
            });

            const baseX = () => cv.w * 0.3;
            const baseY = () => cv.h * 0.74;

            let parallax = 0;

            const loop = fx.loop((dt, now) => {
                const k = dt / 16;
                const ctx = cv.ctx;

                if (cv.w !== built.w || cv.h !== built.h) build();

                parallax += (px - parallax) * 0.06 * k;

                // a few windows change every half second
                if (now > nextToggle) {
                    nextToggle = now + rand(250, 700);

                    const layer = layers[1 + Math.round(Math.random())] || layers[1];
                    const b = pick(layer.buildings);
                    const win = b && pick(b.windows);

                    if (win) {
                        win.on = !win.on;
                        layer.dirty = true;
                    }
                }

                layers.forEach(layer => {
                    if (layer.dirty) paint(layer);
                });

                ctx.clearRect(0, 0, cv.w, cv.h);

                // the moon and a glow on the horizon
                const mx = cv.w * 0.82 - parallax * 6;
                const my = cv.h * 0.26;
                const halo = ctx.createRadialGradient(mx, my, 0, mx, my, 110);

                halo.addColorStop(0, rgba(light, 0.26));
                halo.addColorStop(1, rgba(light, 0));
                ctx.fillStyle = halo;
                ctx.fillRect(mx - 110, my - 110, 220, 220);
                ctx.fillStyle = rgba(light, 0.88);
                ctx.beginPath();
                ctx.arc(mx, my, 15, 0, Math.PI * 2);
                ctx.fill();

                const glow = ctx.createRadialGradient(cv.w / 2, cv.h, 0, cv.w / 2, cv.h, cv.w * 0.6);

                glow.addColorStop(0, rgba(amber, 0.16));
                glow.addColorStop(1, rgba(amber, 0));
                ctx.fillStyle = glow;
                ctx.fillRect(0, 0, cv.w, cv.h);

                const drawLayer = layer => {
                    ctx.drawImage(layer.canvas, -PAD - parallax * TRAVEL * layer.depth, 0, layer.W, layer.H);
                };

                drawLayer(layers[0]);
                drawLayer(layers[1]);

                // the searchlight rises behind the nearest rooftops
                let want = -Math.PI / 2 + Math.sin(now * 0.0004) * 0.75;

                if (aim && now < aimUntil) {
                    want = Math.atan2(aim.y - baseY(), aim.x - baseX());
                } else {
                    aim = null;
                }

                angle += angleDiff(want, angle) * 0.07 * k;

                ctx.globalCompositeOperation = "lighter";
                softBeam(ctx, baseX(), baseY(), angle, 0.085, cv.h * 1.7, light, 0.22);
                ctx.globalCompositeOperation = "source-over";

                drawLayer(layers[2]);

                // red beacons on the tallest roofs
                const near = layers[2];
                const blink = Math.sin(now * 0.004) > 0.2;

                if (blink) {
                    ctx.fillStyle = "rgba(255,80,70,.95)";
                    near.buildings.forEach(b => {
                        if (!b.beacon) return;

                        const bx = b.x + b.w / 2 - PAD - parallax * TRAVEL;
                        const by = cv.h - b.h - 16;

                        ctx.beginPath();
                        ctx.arc(bx, by, 2, 0, Math.PI * 2);
                        ctx.fill();
                    });
                }

                // low haze that melts the street into the sky
                const haze = ctx.createLinearGradient(0, cv.h * 0.55, 0, cv.h);

                haze.addColorStop(0, rgba(steel, 0));
                haze.addColorStop(1, rgba(steel, 0.16));
                ctx.fillStyle = haze;
                ctx.fillRect(0, cv.h * 0.55, cv.w, cv.h * 0.45);
            });

            fx.onClick((x, y) => {
                aim = { x, y };
                aimUntil = performance.now() + 2400;
            });

            loop.start();
        },

        /* End Credits: your own profile rolls up the screen */
        credits(fx) {
            const wrap = fx.layer("fx-credits");
            const roll = el("div", "fx-credits-roll");
            const scope = fx.header.parentElement || document;
            const read = selector => Array.from(scope.querySelectorAll(selector))
                .map(node => node.textContent.trim())
                .filter(Boolean);
            const heading = fx.header.querySelector(".profile-information h1");
            const name = heading ? heading.textContent.trim() : "You";
            const unique = list => Array.from(new Set(list));
            const actors = unique(read(".profile-list-item h3")).slice(0, 5);
            const films = unique(read(".top-movie-profile-card h3")).slice(0, 5);
            let genres = unique(read(".patron-dna-name"));

            if (!genres.length) genres = unique(read(".genre-list > span"));

            const blocks = [
                ["A CINEFILM PROFILE", []],
                ["DIRECTED BY", [name]],
                ["STARRING", actors.length ? actors : ["Your Favourite Actors"]],
                ["FEATURING", films.length ? films : ["Your Favourite Films"]],
                ["GENRES", genres.length ? genres.slice(0, 4) : ["Every Genre There Is"]],
                ["SPECIAL THANKS", ["Friday Nights", "The Last Row", "Extra Butter"]],
                ["PRODUCED BY", ["CINEFILM"]],
            ];

            blocks.forEach(([role, names]) => {
                const group = el("div", "fx-credit");

                group.appendChild(el("small", "", role));
                names.forEach(text => group.appendChild(el("span", "", text)));
                roll.appendChild(group);
            });

            roll.appendChild(el("div", "fx-credits-end", "THE END"));
            wrap.appendChild(roll);

            let y = 0;
            let speed = 34;
            let paused = false;
            let rollHeight = 0;
            let viewHeight = 0;

            const measure = () => {
                rollHeight = roll.offsetHeight;
                viewHeight = wrap.offsetHeight;
            };

            measure();
            y = viewHeight * 0.3;

            const observer = new ResizeObserver(measure);

            observer.observe(wrap);
            fx.onCleanup(() => observer.disconnect());

            const loop = fx.loop(dt => {
                const hovering = fx.header.classList.contains("fx-hover");
                const want = paused ? 0 : hovering ? 12 : 34;

                speed += (want - speed) * 0.06 * (dt / 16);
                y -= speed * dt / 1000;

                if (y < -rollHeight) y = viewHeight;

                roll.style.transform = `translateY(${y.toFixed(1)}px)`;
            });

            fx.onClick(() => {
                paused = !paused;
                wrap.classList.toggle("is-paused", paused);
            });

            loop.start();
        },

        /* Viewfinder: a camera HUD; autofocus tracks the cursor, click locks it */
        viewfinder(fx) {
            const hud = fx.layer("fx-vf", true);
            const stops = ["1.4", "2", "2.8", "4", "5.6", "8", "11", "16"];
            const isos = ["100", "200", "400", "800", "1600", "3200", "6400"];
            const began = performance.now();
            let mouseX = 0;
            let mouseY = 0;
            let boxX = fx.header.offsetWidth * 0.7;
            let boxY = fx.header.offsetHeight * 0.5;
            let locked = null;
            let shown = "";

            ["tl", "tr", "bl", "br"].forEach(c => hud.appendChild(el("i", `fx-vf-corner fx-vf-${c}`)));
            hud.appendChild(el("i", "fx-vf-grid"));

            const rec = el("div", "fx-vf-rec");
            const timecode = el("span", "fx-vf-tc", "00:00:00:00");

            rec.append(el("i", "fx-vf-dot"), el("span", "", "REC"), timecode);
            hud.appendChild(rec);

            const readout = el("div", "fx-vf-read");
            const fText = el("b", "", "f/2.8");
            const isoText = el("b", "", "ISO 800");

            readout.append(el("span", "", "24P"), el("span", "", "1/48"), fText, isoText);
            hud.appendChild(readout);

            const meters = el("div", "fx-vf-meters");
            const bars = [0, 1].map(() => {
                const track = el("i", "fx-vf-meter");
                const fill = el("i", "");

                track.appendChild(fill);
                meters.appendChild(track);

                return { fill, level: 0.3 };
            });

            hud.appendChild(meters);

            const box = el("div", "fx-vf-focus");
            const tag = el("em", "", "AF-C");

            box.appendChild(tag);
            hud.appendChild(box);

            fx.onMove((x, y) => {
                mouseX = x;
                mouseY = y;

                const w = Math.max(1, fx.header.offsetWidth);
                const h = Math.max(1, fx.header.offsetHeight);

                fText.textContent = `f/${stops[Math.min(stops.length - 1, Math.floor(x / w * stops.length))]}`;
                isoText.textContent = `ISO ${isos[Math.min(isos.length - 1, Math.floor(y / h * isos.length))]}`;
            });

            const loop = fx.loop((dt, now) => {
                const k = dt / 16;
                const hovering = fx.header.classList.contains("fx-hover");
                const w = fx.header.offsetWidth;
                const h = fx.header.offsetHeight;

                // timecode at 24 fps
                const frames = Math.floor((performance.now() - began) / 1000 * 24);
                const ff = String(frames % 24).padStart(2, "0");
                const ss = String(Math.floor(frames / 24) % 60).padStart(2, "0");
                const mm = String(Math.floor(frames / 1440) % 60).padStart(2, "0");
                const hh = String(Math.floor(frames / 86400)).padStart(2, "0");
                const text = `${hh}:${mm}:${ss}:${ff}`;

                if (text !== shown) {
                    shown = text;
                    timecode.textContent = text;
                }

                // audio meters
                bars.forEach(bar => {
                    bar.level += ((Math.random() < 0.12 ? rand(0.2, 1) : bar.level * 0.97) - bar.level) * 0.35 * k;
                    bar.fill.style.transform = `scaleY(${Math.max(0.04, Math.min(1, bar.level)).toFixed(3)})`;
                });

                // autofocus box
                let tx = w * (0.7 + 0.08 * Math.sin(now * 0.0007));
                let ty = h * (0.5 + 0.1 * Math.sin(now * 0.0011 + 1));

                if (locked) {
                    tx = locked.x;
                    ty = locked.y;
                } else if (hovering) {
                    tx = mouseX;
                    ty = mouseY;
                }

                const travel = Math.hypot(tx - boxX, ty - boxY);

                boxX += (tx - boxX) * 0.14 * k;
                boxY += (ty - boxY) * 0.14 * k;

                box.classList.toggle("is-hunting", !locked && travel > 24);
                box.style.transform = `translate3d(${(boxX - 36).toFixed(1)}px, ${(boxY - 36).toFixed(1)}px, 0)`;
            });

            fx.onClick((x, y) => {
                locked = locked ? null : { x, y };
                box.classList.toggle("is-locked", Boolean(locked));
                tag.textContent = locked ? "AF-S LOCK" : "AF-C";
                fx.pulse(fx.header, "fx-camera", 260);
            });

            loop.start();
        },

        /* Anamorphic: widescreen lens streaks and bokeh; click to flare */
        anamorphic(fx) {
            const cv = fx.canvas("fx-flare", true);
            const blue = fx.color("--pt-accent");
            const amber = fx.color("--pt-gold");
            const teal = fx.color("--pt-gold-2");
            let lx = cv.w * 0.35;
            let ly = cv.h * 0.45;
            let mouseX = 0;
            let mouseY = 0;
            let burst = 0;

            fx.layer("fx-grade", true);

            const bokeh = Array.from({ length: 16 }, () => ({
                x: rand(0, cv.w),
                y: rand(0, cv.h),
                r: rand(8, 46),
                a: rand(0.05, 0.14),
                z: rand(0.2, 1),
                vx: rand(-0.1, 0.1),
                color: pick([amber, blue, teal]),
            }));

            fx.onMove((x, y) => {
                mouseX = x;
                mouseY = y;
            });

            const streak = (ctx, x, y, length, color, alpha) => {
                ctx.save();
                ctx.translate(x, y);
                ctx.scale(1, 0.014);

                const gradient = ctx.createRadialGradient(0, 0, 0, 0, 0, length);

                gradient.addColorStop(0, rgba(color, alpha));
                gradient.addColorStop(0.4, rgba(color, alpha * 0.25));
                gradient.addColorStop(1, rgba(color, 0));
                ctx.fillStyle = gradient;
                ctx.fillRect(-length, -length, length * 2, length * 2);
                ctx.restore();
            };

            const loop = fx.loop((dt, now) => {
                const k = dt / 16;
                const ctx = cv.ctx;
                const hovering = fx.header.classList.contains("fx-hover");
                const tx = hovering ? mouseX : cv.w * (0.5 + 0.28 * Math.sin(now * 0.00022));
                const ty = hovering ? mouseY : cv.h * (0.42 + 0.14 * Math.sin(now * 0.00031 + 1.3));

                lx += (tx - lx) * 0.09 * k;
                ly += (ty - ly) * 0.09 * k;
                burst *= Math.pow(0.93, k);

                const power = 1 + burst * 1.6;
                const cx = cv.w / 2;
                const cy = cv.h / 2;

                ctx.clearRect(0, 0, cv.w, cv.h);
                ctx.globalCompositeOperation = "lighter";

                // ambient bokeh shifts a little against the light (depth)
                bokeh.forEach(b => {
                    b.x += b.vx * k;

                    if (b.x < -60) b.x = cv.w + 60;
                    if (b.x > cv.w + 60) b.x = -60;

                    const bx = b.x + (lx - cx) * 0.05 * b.z;
                    const by = b.y + (ly - cy) * 0.05 * b.z;

                    ctx.fillStyle = rgba(b.color, b.a * 0.5);
                    ctx.beginPath();
                    ctx.arc(bx, by, b.r, 0, Math.PI * 2);
                    ctx.fill();
                    ctx.strokeStyle = rgba(b.color, b.a * 1.5);
                    ctx.lineWidth = 1;
                    ctx.stroke();
                });

                // the long horizontal streak that anamorphic glass is known for
                streak(ctx, lx, ly, cv.w * 0.55 * power, blue, 0.6);
                streak(ctx, lx, ly, cv.w * 0.22 * power, "#ffffff", 0.5);

                // the source itself
                const radius = 70 * power;
                const core = ctx.createRadialGradient(lx, ly, 0, lx, ly, radius);

                core.addColorStop(0, "rgba(255,255,255,.95)");
                core.addColorStop(0.18, rgba(amber, 0.55));
                core.addColorStop(1, rgba(amber, 0));
                ctx.fillStyle = core;
                ctx.fillRect(lx - radius, ly - radius, radius * 2, radius * 2);

                // ghosts bounce along the axis through the middle of the frame
                const dist = Math.hypot(cx - lx, cy - ly);
                const strength = Math.min(1, dist / (cv.w * 0.4)) * 0.9 + 0.1;

                [[0.55, 26, teal], [0.95, 52, amber], [1.4, 18, blue], [1.9, 40, teal]].forEach(([t, r, color]) => {
                    const gx = lx + (cx - lx) * t;
                    const gy = ly + (cy - ly) * t;
                    const size = r * (0.8 + burst * 0.6);

                    ctx.fillStyle = rgba(color, 0.07 * strength * power);
                    ctx.beginPath();
                    ctx.arc(gx, gy, size, 0, Math.PI * 2);
                    ctx.fill();
                    ctx.strokeStyle = rgba(color, 0.32 * strength * power);
                    ctx.lineWidth = 1.2;
                    ctx.stroke();
                });

                ctx.globalCompositeOperation = "source-over";
            });

            fx.onClick(() => {
                burst = 1;
            });

            loop.start();
        },

        /* Night Garden: flowers bloom as the cursor nears; click blooms them all */
        garden(fx) {
            const TAU = Math.PI * 2;
            const cv = fx.canvas("fx-garden");
            const teal = fx.color("--pt-gold-2");
            const dust = fx.color("--pt-gold");
            const rose = fx.color("--pt-accent");
            const palettes = [
                { base: "#ff5fae", tip: "#ffe3f1" },
                { base: "#9a78ff", tip: "#efe6ff" },
                { base: "#ff9a5c", tip: "#fff0d2" },
                { base: rose, tip: "#fff5fa" },
            ];
            let plants = [];
            let blades = [];
            let pollen = [];
            let built = { w: 0, h: 0 };
            let mouseX = -999;
            let mouseY = -999;
            let lastX = 0;
            let lean = 0;
            let bloomUntil = 0;

            const build = () => {
                built = { w: cv.w, h: cv.h };

                const count = Math.min(9, Math.max(4, Math.round(cv.w / 150)));

                plants = Array.from({ length: count }, (_, i) => {
                    const depth = rand(0.62, 1);

                    return {
                        x: cv.w * (0.3 + 0.68 * (i + rand(0.15, 0.85)) / count),
                        depth,
                        height: cv.h * rand(0.36, 0.64) * (0.6 + 0.4 * depth),
                        radius: rand(26, 40) * depth,
                        petals: pick([5, 6, 7]),
                        palette: pick(palettes),
                        phase: rand(0, TAU),
                        open: 0.1,
                        bloomed: false,
                        tipX: 0,
                        tipY: 0,
                    };
                }).sort((a, b) => a.depth - b.depth);

                blades = Array.from({ length: Math.round(cv.w / 11) }, () => ({
                    x: rand(0, cv.w),
                    h: rand(14, 46),
                    phase: rand(0, TAU),
                    shade: rand(0.35, 0.85),
                }));
            };

            build();

            const petal = (ctx, L, W) => {
                ctx.beginPath();
                ctx.moveTo(0, 0);
                ctx.bezierCurveTo(W, -L * 0.25, W * 0.9, -L * 0.8, 0, -L);
                ctx.bezierCurveTo(-W * 0.9, -L * 0.8, -W, -L * 0.25, 0, 0);
                ctx.closePath();
            };

            const leaf = (ctx, x, y, angle, length) => {
                ctx.save();
                ctx.translate(x, y);
                ctx.rotate(angle);

                ctx.beginPath();
                ctx.moveTo(0, 0);
                ctx.bezierCurveTo(length * 0.3, -length * 0.28, length * 0.75, -length * 0.2, length, 0);
                ctx.bezierCurveTo(length * 0.75, length * 0.2, length * 0.3, length * 0.28, 0, 0);

                const g = ctx.createLinearGradient(0, 0, length, 0);

                g.addColorStop(0, rgba(teal, 0.6));
                g.addColorStop(1, rgba(teal, 0.16));
                ctx.fillStyle = g;
                ctx.fill();

                ctx.strokeStyle = rgba(teal, 0.28);
                ctx.lineWidth = 0.8;
                ctx.beginPath();
                ctx.moveTo(0, 0);
                ctx.lineTo(length * 0.86, 0);
                ctx.stroke();
                ctx.restore();
            };

            const flower = (ctx, p, rotation, now) => {
                const eased = smoothstep(p.open);
                const R = p.radius;
                const breathe = 1 + 0.025 * Math.sin(now * 0.002 + p.phase);

                ctx.save();
                ctx.translate(p.tipX, p.tipY);
                ctx.rotate(rotation);

                // a soft glow behind the bloom
                ctx.globalCompositeOperation = "lighter";

                const glow = ctx.createRadialGradient(0, -R * 0.6, 0, 0, -R * 0.6, R * 3.2);

                glow.addColorStop(0, rgba(p.palette.base, 0.1 + 0.28 * eased));
                glow.addColorStop(1, rgba(p.palette.base, 0));
                ctx.fillStyle = glow;
                ctx.fillRect(-R * 3.4, -R * 4, R * 6.8, R * 6.8);
                ctx.globalCompositeOperation = "source-over";

                const rows = [
                    { count: p.petals, len: 1.9, wid: 0.62, spread: 1.36 },
                    { count: p.petals, len: 1.55, wid: 0.56, spread: 0.98 },
                    { count: Math.max(3, p.petals - 2), len: 1.15, wid: 0.46, spread: 0.52 },
                ];

                rows.forEach(row => {
                    for (let i = 0; i < row.count; i++) {
                        const frac = row.count === 1 ? 0 : (i / (row.count - 1)) * 2 - 1;
                        const fan = frac * (0.1 + (row.spread - 0.1) * eased) * breathe;
                        const L = R * row.len * (0.5 + 0.5 * eased);
                        const W = R * row.wid * (0.42 + 0.58 * eased);

                        ctx.save();
                        ctx.rotate(fan);
                        petal(ctx, L, W);

                        const g = ctx.createLinearGradient(0, 0, 0, -L);

                        g.addColorStop(0, rgba(p.palette.base, 0.95));
                        g.addColorStop(0.6, rgba(p.palette.base, 0.8));
                        g.addColorStop(1, rgba(p.palette.tip, 0.92));
                        ctx.fillStyle = g;
                        ctx.fill();

                        ctx.strokeStyle = "rgba(255,255,255,.2)";
                        ctx.lineWidth = 0.8;
                        ctx.stroke();

                        ctx.strokeStyle = rgba(p.palette.tip, 0.28);
                        ctx.beginPath();
                        ctx.moveTo(0, -L * 0.12);
                        ctx.lineTo(0, -L * 0.8);
                        ctx.stroke();
                        ctx.restore();
                    }
                });

                // golden stamens appear as the flower opens
                if (eased > 0.4) {
                    const a = Math.min(1, (eased - 0.4) / 0.4);

                    ctx.lineWidth = 1;

                    for (let i = 0; i < 7; i++) {
                        const angle = (i / 6 - 0.5) * 1.5;
                        const len = R * (0.7 + 0.2 * Math.sin(i * 2.3 + p.phase));
                        const sx = Math.sin(angle) * len;
                        const sy = -Math.cos(angle) * len;

                        ctx.strokeStyle = rgba(dust, 0.7 * a);
                        ctx.beginPath();
                        ctx.moveTo(0, -R * 0.1);
                        ctx.lineTo(sx, sy);
                        ctx.stroke();

                        ctx.fillStyle = rgba(dust, a);
                        ctx.beginPath();
                        ctx.arc(sx, sy, 2 * p.depth + 0.6, 0, TAU);
                        ctx.fill();
                    }
                }

                ctx.restore();
            };

            const release = (p, count) => {
                for (let i = 0; i < count; i++) {
                    pollen.push({
                        x: p.tipX + rand(-8, 8),
                        y: p.tipY - p.radius * 0.5,
                        vx: rand(-0.6, 0.6),
                        vy: -rand(0.3, 1.1),
                        life: 1,
                        size: rand(0.8, 2.2),
                    });
                }

                if (pollen.length > 220) pollen.splice(0, pollen.length - 220);
            };

            fx.onMove((x, y) => {
                lean = Math.max(-1.5, Math.min(1.5, lean + Math.max(-1, Math.min(1, (x - lastX) * 0.01))));
                lastX = x;
                mouseX = x;
                mouseY = y;
            });

            const loop = fx.loop((dt, now) => {
                const k = dt / 16;
                const ctx = cv.ctx;
                const hovering = fx.header.classList.contains("fx-hover");
                const forced = now < bloomUntil;

                if (cv.w !== built.w || cv.h !== built.h) build();

                lean *= Math.pow(0.97, k);
                ctx.clearRect(0, 0, cv.w, cv.h);

                // moonlight and a low breath of mist
                const moon = ctx.createRadialGradient(cv.w * 0.82, cv.h * 0.1, 0, cv.w * 0.82, cv.h * 0.1, cv.w * 0.5);

                moon.addColorStop(0, rgba(dust, 0.1));
                moon.addColorStop(1, rgba(dust, 0));
                ctx.fillStyle = moon;
                ctx.fillRect(0, 0, cv.w, cv.h);

                const mist = ctx.createLinearGradient(0, cv.h * 0.6, 0, cv.h);

                mist.addColorStop(0, rgba(teal, 0));
                mist.addColorStop(1, rgba(teal, 0.14));
                ctx.fillStyle = mist;
                ctx.fillRect(0, cv.h * 0.6, cv.w, cv.h * 0.4);

                plants.forEach(p => {
                    const bx = p.x;
                    const by = cv.h + 6;
                    const sway = Math.sin(now * 0.0009 + p.phase) * 9 * p.depth + lean * 34 * p.depth;
                    const tx = bx + sway;
                    const ty = by - p.height;
                    const cx = bx - sway * 0.25;
                    const cy = by - p.height * 0.55;

                    p.tipX = tx;
                    p.tipY = ty;

                    // the bloom follows the cursor
                    let target = 0.1;

                    if (forced) {
                        target = 1;
                    } else if (hovering) {
                        target = 0.1 + 0.9 * smoothstep(1 - Math.hypot(mouseX - tx, mouseY - ty) / 260);
                    }

                    target += 0.04 * Math.sin(now * 0.0012 + p.phase);
                    p.open += (Math.max(0, Math.min(1, target)) - p.open) * 0.04 * k;

                    if (p.open > 0.7 && !p.bloomed) {
                        p.bloomed = true;
                        release(p, 12);
                    } else if (p.open < 0.35) {
                        p.bloomed = false;
                    }

                    if (p.open > 0.4 && Math.random() < 0.03 * p.open * k) release(p, 1);

                    // stem
                    const stem = ctx.createLinearGradient(bx, by, tx, ty);

                    stem.addColorStop(0, rgba(teal, 0.15));
                    stem.addColorStop(1, rgba(teal, 0.85));
                    ctx.strokeStyle = stem;
                    ctx.lineWidth = 1.5 + 2.2 * p.depth;
                    ctx.lineCap = "round";
                    ctx.beginPath();
                    ctx.moveTo(bx, by);
                    ctx.quadraticCurveTo(cx, cy, tx, ty);
                    ctx.stroke();

                    // leaves along the stem
                    [0.3, 0.5, 0.7].forEach((t, i) => {
                        const m = 1 - t;
                        const lx = m * m * bx + 2 * m * t * cx + t * t * tx;
                        const ly = m * m * by + 2 * m * t * cy + t * t * ty;
                        const dx = 2 * m * (cx - bx) + 2 * t * (tx - cx);
                        const dy = 2 * m * (cy - by) + 2 * t * (ty - cy);
                        const side = i % 2 ? 1 : -1;
                        const angle = Math.atan2(dy, dx) + side * (0.95 + 0.1 * Math.sin(now * 0.0012 + p.phase + i));

                        leaf(ctx, lx, ly, angle, (46 - i * 7) * p.depth);
                    });

                    flower(ctx, p, Math.atan2(ty - cy, tx - cx) + Math.PI / 2, now);
                });

                // grass in front of everything
                ctx.lineWidth = 1.2;
                blades.forEach(b => {
                    const bx = b.x + Math.sin(now * 0.0014 + b.phase) * 8 + lean * 14;

                    ctx.strokeStyle = rgba(teal, 0.28 * b.shade);
                    ctx.beginPath();
                    ctx.moveTo(b.x, cv.h + 2);
                    ctx.quadraticCurveTo(b.x + (bx - b.x) * 0.2, cv.h - b.h * 0.6, bx, cv.h - b.h);
                    ctx.stroke();
                });

                // pollen drifting up into the dark
                ctx.globalCompositeOperation = "lighter";

                for (let i = pollen.length - 1; i >= 0; i--) {
                    const d = pollen[i];

                    d.x += d.vx * k + Math.sin(now * 0.002 + d.y * 0.02) * 0.25;
                    d.y += d.vy * k;
                    d.vy *= 0.998;
                    d.life -= 0.0035 * k;

                    if (d.life <= 0 || d.y < -10) {
                        pollen.splice(i, 1);
                        continue;
                    }

                    ctx.fillStyle = rgba(dust, d.life * 0.9);
                    ctx.beginPath();
                    ctx.arc(d.x, d.y, d.size, 0, TAU);
                    ctx.fill();
                    ctx.fillStyle = rgba(dust, d.life * 0.16);
                    ctx.beginPath();
                    ctx.arc(d.x, d.y, d.size * 3.4, 0, TAU);
                    ctx.fill();
                }

                ctx.globalCompositeOperation = "source-over";
            });

            fx.onClick(() => {
                bloomUntil = performance.now() + 3400;
                plants.forEach(p => release(p, 8));
            });

            loop.start();
        },

        /* Abyss: bioluminescent jellyfish; plankton lights up where you pass, click startles them */
        abyss(fx) {
            const TAU = Math.PI * 2;
            const cv = fx.canvas("fx-abyss");
            const cyan = fx.color("--pt-accent");
            const pale = fx.color("--pt-gold");
            const violet = fx.color("--pt-gold-2");
            let jellies = [];
            let plankton = [];
            let rings = [];
            let built = { w: 0, h: 0 };
            let mouseX = -999;
            let mouseY = -999;

            const build = () => {
                built = { w: cv.w, h: cv.h };

                const count = Math.min(6, Math.max(3, Math.round(cv.w / 230)));

                jellies = Array.from({ length: count }, (_, i) => {
                    const depth = rand(0.55, 1);

                    return {
                        x: cv.w * (0.2 + 0.78 * (i + rand(0.1, 0.9)) / count),
                        y: cv.h * rand(0.2, 0.8),
                        r: rand(30, 62) * depth,
                        depth,
                        color: [cyan, violet, pale][i % 3],
                        phase: rand(0, TAU),
                        rate: rand(0.035, 0.05) * (0.75 + depth * 0.25),
                        seed: rand(0, TAU),
                        vx: 0,
                        vy: 0,
                        thin: Array.from({ length: 9 }, (_, n) => ({
                            off: (n / 8) * 2 - 1,
                            len: rand(70, 130) * depth,
                            wave: rand(0, TAU),
                        })),
                        arms: Array.from({ length: 3 }, (_, n) => ({
                            off: (n / 2) * 1.0 - 0.5,
                            len: rand(50, 84) * depth,
                            wave: rand(0, TAU),
                        })),
                    };
                }).sort((a, b) => a.depth - b.depth);

                plankton = Array.from({ length: Math.min(150, Math.round(cv.w * cv.h / 5200)) }, () => ({
                    x: rand(0, cv.w),
                    y: rand(0, cv.h),
                    z: rand(0.3, 1),
                    vx: rand(-0.06, 0.06),
                    vy: rand(-0.12, 0.04),
                    s: rand(0.7, 1.7),
                    glow: 0,
                }));
            };

            build();

            fx.onMove((x, y) => {
                mouseX = x;
                mouseY = y;
            });

            const bell = (ctx, j, c, now) => {
                const bw = j.r * (1 - 0.14 * c);
                const bh = j.r * (0.8 + 0.1 * c);

                // dome, then a gently rippling skirt
                ctx.beginPath();
                ctx.moveTo(-bw, 0);
                ctx.bezierCurveTo(-bw, -bh * 1.35, bw, -bh * 1.35, bw, 0);

                for (let s = 0; s <= 24; s++) {
                    const u = 1 - (2 * s) / 24;

                    ctx.lineTo(u * bw, bh * 0.14 * (1 - u * u) + Math.sin(u * 16 + j.phase * 2) * bh * 0.035);
                }

                ctx.closePath();

                const fill = ctx.createRadialGradient(0, -bh * 0.3, 0, 0, -bh * 0.3, bw * 1.15);

                fill.addColorStop(0, rgba(j.color, 0.05));
                fill.addColorStop(0.6, rgba(j.color, 0.16));
                fill.addColorStop(1, rgba(j.color, 0.64));
                ctx.fillStyle = fill;
                ctx.fill();

                // bright rim on the dome
                ctx.strokeStyle = rgba(pale, 0.68);
                ctx.lineWidth = 1.5;
                ctx.beginPath();
                ctx.moveTo(-bw, 0);
                ctx.bezierCurveTo(-bw, -bh * 1.35, bw, -bh * 1.35, bw, 0);
                ctx.stroke();

                // radial canals and the little ring of organs inside
                ctx.strokeStyle = rgba(j.color, 0.18);
                ctx.lineWidth = 0.8;

                for (let i = 0; i < 9; i++) {
                    const a = Math.PI + (i / 8) * Math.PI;

                    ctx.beginPath();
                    ctx.moveTo(0, -bh * 0.2);
                    ctx.lineTo(Math.cos(a) * bw * 0.92, Math.sin(a) * bh * 1.0 - bh * 0.1);
                    ctx.stroke();
                }

                ctx.strokeStyle = rgba(pale, 0.45);
                ctx.lineWidth = 1.2;
                ctx.beginPath();
                ctx.ellipse(0, -bh * 0.38, bw * 0.38, bh * 0.2, 0, Math.PI * 1.08, Math.PI * 1.92);
                ctx.stroke();
            };

            const strand = (ctx, j, x0, y0, len, wave, width, alpha, c, now) => {
                const N = 14;
                const points = [];

                for (let i = 0; i <= N; i++) {
                    const t = i / N;
                    const sway = Math.sin(j.phase * 0.9 - t * 5 + wave) * 9 * t * j.depth;
                    const lag = -j.vx * t * len * 0.22;

                    points.push([x0 + sway + lag, y0 + t * len * (1 - 0.12 * c) - Math.min(0, j.vy) * t * 14]);
                }

                // three chunks, fading toward the tip
                [[0, 5, 1], [5, 10, 0.6], [10, 14, 0.28]].forEach(([from, to, fade]) => {
                    ctx.strokeStyle = rgba(j.color, alpha * fade);
                    ctx.lineWidth = width * (1 - from / 22);
                    ctx.beginPath();
                    ctx.moveTo(points[from][0], points[from][1]);

                    for (let i = from + 1; i <= to; i++) ctx.lineTo(points[i][0], points[i][1]);

                    ctx.stroke();
                });
            };

            const loop = fx.loop((dt, now) => {
                const k = dt / 16;
                const ctx = cv.ctx;
                const hovering = fx.header.classList.contains("fx-hover");

                if (cv.w !== built.w || cv.h !== built.h) build();

                ctx.clearRect(0, 0, cv.w, cv.h);
                ctx.globalCompositeOperation = "lighter";
                ctx.lineCap = "round";
                ctx.lineJoin = "round";

                // faint shafts of light from the surface
                for (let i = 0; i < 3; i++) {
                    const ox = cv.w * (0.18 + i * 0.3) + Math.sin(now * 0.0002 + i) * 40;

                    softBeam(ctx, ox, -70, 1.28 + Math.sin(now * 0.00018 + i * 2) * 0.05, 0.1, cv.h * 1.9, pale, 0.065);
                }

                // plankton lights up when something moves through it
                plankton.forEach(p => {
                    p.x += p.vx * k + Math.sin(now * 0.0006 + p.y * 0.01) * 0.04;
                    p.y += p.vy * k;

                    if (p.x < -4) p.x = cv.w + 4;
                    if (p.x > cv.w + 4) p.x = -4;
                    if (p.y < -4) p.y = cv.h + 4;
                    if (p.y > cv.h + 4) p.y = -4;

                    if (hovering && Math.hypot(p.x - mouseX, p.y - mouseY) < 80) p.glow = 1;

                    jellies.forEach(j => {
                        if (Math.hypot(p.x - j.x, p.y - j.y) < j.r * 1.5) p.glow = Math.max(p.glow, 0.6);
                    });

                    p.glow *= Math.pow(0.95, k);

                    const a = 0.1 + 0.2 * p.z + p.glow * 0.8;

                    ctx.fillStyle = rgba(cyan, a);
                    ctx.beginPath();
                    ctx.arc(p.x, p.y, p.s * (1 + p.glow * 1.6), 0, TAU);
                    ctx.fill();

                    if (p.glow > 0.12) {
                        ctx.fillStyle = rgba(cyan, p.glow * 0.14);
                        ctx.beginPath();
                        ctx.arc(p.x, p.y, p.s * 7, 0, TAU);
                        ctx.fill();
                    }
                });

                // the jellyfish: pulse, thrust upward, sink, drift
                jellies.forEach(j => {
                    j.phase += j.rate * k;

                    const c = Math.max(0, Math.sin(j.phase));
                    let ax = Math.sin(now * 0.0003 + j.seed) * 0.004;
                    let ay = 0;

                    if (hovering) {
                        const d = Math.hypot(mouseX - j.x, mouseY - j.y);

                        if (d < 380) {
                            ax = (mouseX - j.x) * 0.00009;
                            ay = (mouseY - j.y) * 0.00005;
                        }
                    }

                    j.vy += (-c * 0.058 * j.depth + 0.018 + ay) * k;
                    j.vx = (j.vx + ax * k) * Math.pow(0.985, k);
                    j.vy *= Math.pow(0.975, k);

                    if (j.y < cv.h * 0.12) j.vy += 0.03 * k;
                    if (j.y > cv.h * 0.9) j.vy -= 0.045 * k;
                    if (j.x < -30) j.vx += 0.03 * k;
                    if (j.x > cv.w + 30) j.vx -= 0.03 * k;

                    j.x += j.vx * k;
                    j.y += j.vy * k;

                    // halo
                    const halo = ctx.createRadialGradient(j.x, j.y, 0, j.x, j.y, j.r * 2.8);

                    halo.addColorStop(0, rgba(j.color, 0.2));
                    halo.addColorStop(1, rgba(j.color, 0));
                    ctx.fillStyle = halo;
                    ctx.fillRect(j.x - j.r * 2.8, j.y - j.r * 2.8, j.r * 5.6, j.r * 5.6);

                    ctx.save();
                    ctx.translate(j.x, j.y);
                    ctx.rotate(Math.max(-0.3, Math.min(0.3, j.vx * 0.08)));

                    j.thin.forEach(t => strand(ctx, j, t.off * j.r * 0.82, j.r * 0.12, t.len, t.wave + t.off, 1.2, 0.36, c, now));
                    j.arms.forEach(a => strand(ctx, j, a.off * j.r * 0.5, j.r * 0.1, a.len, a.wave, 2.8, 0.28, c, now));

                    bell(ctx, j, c, now);
                    ctx.restore();
                });

                // shock rings from clicks
                for (let i = rings.length - 1; i >= 0; i--) {
                    const r = rings[i];

                    r.r += 5 * k;
                    r.a -= 0.014 * k;

                    if (r.a <= 0) {
                        rings.splice(i, 1);
                        continue;
                    }

                    ctx.strokeStyle = rgba(cyan, r.a);
                    ctx.lineWidth = 1.5;
                    ctx.beginPath();
                    ctx.arc(r.x, r.y, r.r, 0, TAU);
                    ctx.stroke();
                }

                ctx.globalCompositeOperation = "source-over";
            });

            fx.onClick((x, y) => {
                rings.push({ x, y, r: 6, a: 0.7 });

                jellies.forEach(j => {
                    const dx = j.x - x;
                    const dy = j.y - y;
                    const d = Math.hypot(dx, dy) || 1;
                    const push = 3.2 / (1 + d / 220);

                    j.vx += (dx / d) * push;
                    j.vy += (dy / d) * push - 1.2;
                    j.phase = Math.PI / 2;
                });

                plankton.forEach(p => {
                    if (Math.hypot(p.x - x, p.y - y) < 260) p.glow = 1;
                });
            });

            loop.start();
        },

        /* Golden Hour: mountain ridges and mist; the cursor moves the sky through the day */
        alpine(fx) {
            const TAU = Math.PI * 2;
            fx.layer("fx-alpine-shade");
            const cv = fx.canvas("fx-alpine");
            const STEP = 6;
            const PAD = 40;
            const TRAVEL = 36;
            const dark = [9, 13, 26];

            // five moments of the day: pre-dawn, sunrise, day, sunset, night
            const keys = [
                { t: 0, top: [8, 12, 40], mid: [24, 32, 78], hor: [58, 54, 104], night: 1 },
                { t: 0.22, top: [26, 38, 88], mid: [122, 88, 138], hor: [255, 178, 122], night: 0.15 },
                { t: 0.5, top: [34, 70, 112], mid: [62, 104, 146], hor: [158, 186, 204], night: 0 },
                { t: 0.78, top: [40, 30, 88], mid: [176, 90, 122], hor: [255, 166, 92], night: 0.15 },
                { t: 1, top: [4, 7, 18], mid: [11, 19, 48], hor: [29, 42, 82], night: 1 },
            ];

            const defs = [
                { depth: 0.15, base: 0.64, amp: 0.34, freq: 0.012, ridged: true, seed: 11, haze: 0.78 },
                { depth: 0.3, base: 0.7, amp: 0.3, freq: 0.016, ridged: true, seed: 23, haze: 0.6 },
                { depth: 0.5, base: 0.78, amp: 0.25, freq: 0.022, ridged: false, seed: 37, haze: 0.42 },
                { depth: 0.75, base: 0.86, amp: 0.2, freq: 0.03, ridged: false, seed: 51, haze: 0.22 },
                { depth: 1, base: 0.95, amp: 0.15, freq: 0.04, ridged: false, seed: 73, haze: 0.08 },
            ];

            let layers = [];
            let stars = [];
            let clouds = [];
            let mist = [];
            let trees = [];
            let birds = [];
            let built = { w: 0, h: 0 };
            let mouseX = 0;
            let time = 0.3;
            let parallax = 0;
            let px = 0;

            const sky = t => {
                let i = 0;

                while (i < keys.length - 2 && t > keys[i + 1].t) i++;

                const a = keys[i];
                const b = keys[i + 1];
                const p = smoothstep((t - a.t) / (b.t - a.t));

                return {
                    top: lerpRgb(a.top, b.top, p),
                    mid: lerpRgb(a.mid, b.mid, p),
                    hor: lerpRgb(a.hor, b.hor, p),
                    night: a.night + (b.night - a.night) * p,
                };
            };

            const build = () => {
                built = { w: cv.w, h: cv.h };

                const W = cv.w + PAD * 2;
                const count = Math.ceil(W / STEP) + 1;

                layers = defs.map(def => {
                    const noise = makeNoise(def.seed);
                    const ys = new Float32Array(count);

                    for (let i = 0; i < count; i++) {
                        const x = i * STEP;
                        let n = 0;
                        let amp = 1;
                        let total = 0;

                        for (let o = 0; o < 4; o++) {
                            n += noise(x * def.freq * Math.pow(2, o) + def.seed) * amp;
                            total += amp;
                            amp *= 0.5;
                        }

                        n /= total;

                        const v = def.ridged ? 1 - Math.abs(2 * n - 1) : n;

                        // keep the left side lower so the profile text stays readable
                        const bias = 0.5 + 0.5 * smoothstep((x / W - 0.18) / 0.5);

                        ys[i] = cv.h * def.base - cv.h * def.amp * Math.pow(v, 1.15) * bias;
                    }

                    return { ...def, ys, count };
                });

                stars = Array.from({ length: 90 }, () => ({
                    x: rand(0, cv.w),
                    y: rand(0, cv.h * 0.55),
                    r: rand(0.5, 1.4),
                    tw: rand(0, TAU),
                }));

                clouds = Array.from({ length: 4 }, () => ({
                    x: rand(0, cv.w),
                    y: cv.h * rand(0.12, 0.4),
                    sx: cv.w * rand(0.18, 0.3),
                    sy: cv.h * rand(0.025, 0.05),
                    vx: rand(0.05, 0.14),
                    a: rand(0.1, 0.18),
                }));

                mist = Array.from({ length: 6 }, (_, i) => ({
                    band: i % 3,
                    x: rand(0, cv.w),
                    sx: cv.w * rand(0.3, 0.55),
                    sy: cv.h * rand(0.06, 0.1),
                    vx: rand(-0.12, 0.12),
                    a: rand(0.22, 0.4),
                }));

                // pines along the nearest ridge
                const near = layers[layers.length - 1];

                trees = Array.from({ length: Math.round(cv.w / 24) }, () => {
                    const x = rand(0, W);
                    const i = Math.min(near.count - 1, Math.round(x / STEP));
                    const h = rand(24, 58);

                    return { x, y: near.ys[i] + 5, h, w: h * 0.42 };
                });
            };

            build();

            fx.onMove(x => {
                mouseX = x;
                px = x / Math.max(1, cv.w) * 2 - 1;
            });

            const ridge = (ctx, layer, offset, fill, rim) => {
                ctx.beginPath();
                ctx.moveTo(offset, cv.h + 2);

                for (let i = 0; i < layer.count; i++) ctx.lineTo(offset + i * STEP, layer.ys[i]);

                ctx.lineTo(offset + (layer.count - 1) * STEP, cv.h + 2);
                ctx.closePath();
                ctx.fillStyle = fill;
                ctx.fill();

                if (rim) {
                    ctx.beginPath();

                    for (let i = 0; i < layer.count; i++) {
                        if (i === 0) ctx.moveTo(offset, layer.ys[0]);
                        else ctx.lineTo(offset + i * STEP, layer.ys[i]);
                    }

                    ctx.strokeStyle = rim;
                    ctx.lineWidth = 1.2;
                    ctx.stroke();
                }
            };

            const blob = (ctx, x, y, sx, sy, color, alpha) => {
                ctx.save();
                ctx.translate(x, y);
                ctx.scale(sx, sy);

                const g = ctx.createRadialGradient(0, 0, 0, 0, 0, 1);

                g.addColorStop(0, rgbaArr(color, alpha));
                g.addColorStop(1, rgbaArr(color, 0));
                ctx.fillStyle = g;
                ctx.fillRect(-1, -1, 2, 2);
                ctx.restore();
            };

            const loop = fx.loop((dt, now) => {
                const k = dt / 16;
                const ctx = cv.ctx;
                const hovering = fx.header.classList.contains("fx-hover");

                if (cv.w !== built.w || cv.h !== built.h) build();

                // the cursor scrubs through the day; otherwise the day drifts slowly
                const wanted = hovering
                    ? Math.max(0, Math.min(1, mouseX / Math.max(1, cv.w)))
                    : 0.5 + 0.35 * Math.sin(now * 0.00008);

                time += (wanted - time) * 0.035 * k;
                parallax += (px - parallax) * 0.06 * k;

                const s = sky(time);
                const night = s.night;
                const W = cv.w + PAD * 2;

                // sky
                const gradient = ctx.createLinearGradient(0, 0, 0, cv.h * 0.82);

                gradient.addColorStop(0, rgbaArr(s.top, 1));
                gradient.addColorStop(0.55, rgbaArr(s.mid, 1));
                gradient.addColorStop(1, rgbaArr(s.hor, 1));
                ctx.fillStyle = gradient;
                ctx.fillRect(0, 0, cv.w, cv.h);

                // stars
                if (night > 0.02) {
                    stars.forEach(star => {
                        const a = night * (0.4 + 0.6 * Math.sin(now * 0.002 + star.tw) * 0.5 + 0.3);

                        ctx.fillStyle = `rgba(255,255,255,${Math.max(0, Math.min(1, a))})`;
                        ctx.beginPath();
                        ctx.arc(star.x, star.y, star.r, 0, TAU);
                        ctx.fill();
                    });
                }

                // sun on an arc across the sky, moon at night
                const sunT = Math.max(0, Math.min(1, (time - 0.08) / 0.84));
                const sunX = cv.w * (0.08 + 0.84 * sunT);
                const sunY = cv.h * 0.66 - Math.sin(Math.PI * sunT) * cv.h * 0.5;
                const sunAlpha = smoothstep((time - 0.04) / 0.1) * smoothstep((0.96 - time) / 0.1);
                const warm = lerpRgb([255, 118, 66], [255, 228, 164], Math.pow(Math.sin(Math.PI * sunT), 0.6));

                ctx.globalCompositeOperation = "lighter";

                if (sunAlpha > 0.01) {
                    const glow = ctx.createRadialGradient(sunX, sunY, 0, sunX, sunY, 300);

                    glow.addColorStop(0, rgbaArr(warm, 0.5 * sunAlpha));
                    glow.addColorStop(0.3, rgbaArr(warm, 0.16 * sunAlpha));
                    glow.addColorStop(1, rgbaArr(warm, 0));
                    ctx.fillStyle = glow;
                    ctx.fillRect(sunX - 300, sunY - 300, 600, 600);

                    ctx.fillStyle = rgbaArr(warm, 0.95 * sunAlpha);
                    ctx.beginPath();
                    ctx.arc(sunX, sunY, 24, 0, TAU);
                    ctx.fill();
                }

                const moonAlpha = smoothstep((night - 0.5) / 0.5);

                if (moonAlpha > 0.01) {
                    const mx = cv.w * 0.78;
                    const my = cv.h * 0.2;
                    const halo = ctx.createRadialGradient(mx, my, 0, mx, my, 120);

                    halo.addColorStop(0, `rgba(210,225,255,${0.22 * moonAlpha})`);
                    halo.addColorStop(1, "rgba(210,225,255,0)");
                    ctx.fillStyle = halo;
                    ctx.fillRect(mx - 120, my - 120, 240, 240);
                    ctx.fillStyle = `rgba(232,240,255,${0.9 * moonAlpha})`;
                    ctx.beginPath();
                    ctx.arc(mx, my, 14, 0, TAU);
                    ctx.fill();
                }

                // thin drifting clouds lit by the horizon colour
                clouds.forEach(c => {
                    c.x += c.vx * k;

                    if (c.x > cv.w + c.sx) c.x = -c.sx;

                    blob(ctx, c.x, c.y, c.sx, c.sy, s.hor, c.a * (1 - night * 0.6));
                });

                ctx.globalCompositeOperation = "source-over";

                // ridges, far to near, with mist settling in between
                const sunLight = sunAlpha * (1 - night);

                layers.forEach((layer, index) => {
                    const hazeMix = layer.haze * (0.4 + 0.6 * (1 - night));
                    const body = lerpRgb(dark, lerpRgb(s.hor, s.mid, 0.4), hazeMix);
                    const foot = lerpRgb(body, s.hor, 0.35);
                    const offset = -PAD - parallax * TRAVEL * layer.depth;
                    const fill = ctx.createLinearGradient(0, cv.h * (layer.base - layer.amp), 0, cv.h);

                    fill.addColorStop(0, rgbaArr(body, 1));
                    fill.addColorStop(1, rgbaArr(foot, 1));

                    const rim = index < 3 ? rgbaArr(warm, 0.3 * sunLight * (1 - index * 0.25)) : null;

                    ridge(ctx, layer, offset, fill, rim);

                    if (index < 3) {
                        mist.forEach(m => {
                            if (m.band !== index) return;

                            m.x += m.vx * k;

                            if (m.x < -m.sx) m.x = cv.w + m.sx;
                            if (m.x > cv.w + m.sx) m.x = -m.sx;

                            blob(ctx, m.x - parallax * TRAVEL * layer.depth, cv.h * (layer.base + 0.03), m.sx, m.sy, s.hor, m.a * (0.55 + 0.45 * (1 - night)));
                        });
                    }
                });

                // pines on the nearest ridge
                const treeOffset = -PAD - parallax * TRAVEL;

                ctx.fillStyle = "rgb(5,8,14)";
                trees.forEach(tree => {
                    const x = treeOffset + tree.x;

                    for (let i = 0; i < 3; i++) {
                        const top = tree.y - tree.h * (1 - i * 0.28);
                        const spread = tree.w * (0.5 + i * 0.28);
                        const bottom = tree.y - tree.h * (0.6 - i * 0.3) + tree.h * 0.12;

                        ctx.beginPath();
                        ctx.moveTo(x, top);
                        ctx.lineTo(x - spread, bottom);
                        ctx.lineTo(x + spread, bottom);
                        ctx.closePath();
                        ctx.fill();
                    }
                });

                // a flock crosses the sky
                ctx.lineCap = "round";
                ctx.lineWidth = 1.5;

                for (let i = birds.length - 1; i >= 0; i--) {
                    const b = birds[i];

                    b.x += b.speed * k;
                    b.phase += 0.22 * k;

                    if (b.x > cv.w + 40) {
                        birds.splice(i, 1);
                        continue;
                    }

                    const y = b.y + Math.sin(b.x * 0.012 + b.wave) * 6;
                    const flap = Math.sin(b.phase) * b.size * 0.7;

                    ctx.strokeStyle = "rgba(8,10,20,.82)";
                    ctx.beginPath();
                    ctx.moveTo(b.x - b.size, y - flap);
                    ctx.quadraticCurveTo(b.x - b.size * 0.4, y + b.size * 0.15, b.x, y);
                    ctx.quadraticCurveTo(b.x + b.size * 0.4, y + b.size * 0.15, b.x + b.size, y - flap);
                    ctx.stroke();
                }
            });

            fx.onClick((x, y) => {
                const baseY = Math.max(40, Math.min(cv.h * 0.5, y));

                // a loose V that enters from the left
                for (let i = 0; i < 9; i++) {
                    const row = Math.ceil(i / 2);
                    const side = i % 2 ? 1 : -1;

                    birds.push({
                        x: -20 - row * 20,
                        y: baseY + side * row * 11,
                        size: rand(6, 9),
                        speed: rand(2.1, 2.7),
                        phase: rand(0, TAU),
                        wave: rand(0, TAU),
                    });
                }

                if (birds.length > 40) birds.splice(0, birds.length - 40);
            });

            loop.start();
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
