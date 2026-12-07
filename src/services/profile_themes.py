"""Profile templates. Choosing one is a Patron-only perk.

Each template has its own colours (profile.css, ``[data-theme="<key>"]``)
and its own interaction (profile_fx.js, keyed by the same name).
"""

DEFAULT_THEME = "velvet"

# key -> display data. ``swatch`` and ``interaction`` are only used by the
# picker; the real look lives in profile.css and the effect in profile_fx.js.
PROFILE_THEMES = {
    "velvet": {
        "label": "Velvet",
        "blurb": "Violet haze and gold. The classic Patron look.",
        "interaction": "Spotlight follows your cursor",
        "swatch": ["#211c2b", "#b6a0e8", "#e8c98b"],
    },
    "noir": {
        "label": "Noir",
        "blurb": "Black, white and silver. Posters bloom into colour.",
        "interaction": "Move a flashlight through the dark",
        "swatch": ["#0d0d0f", "#d9d9de", "#8b8b94"],
    },
    "technicolor": {
        "label": "Technicolor",
        "blurb": "Saturated red and teal, like a 1950s blockbuster.",
        "interaction": "Click for a confetti burst",
        "swatch": ["#2a1214", "#ff5a4d", "#3fd0c9"],
    },
    "neon": {
        "label": "Neon Nights",
        "blurb": "Cyan and magenta glow for late-night cinema.",
        "interaction": "Your cursor leaves a neon trail",
        "swatch": ["#0c1022", "#18e0ff", "#ff2fb3"],
    },
    "gold": {
        "label": "Gold Reel",
        "blurb": "Art deco gold on deep black. Opening night.",
        "interaction": "Sparkles follow every move",
        "swatch": ["#14110a", "#f0c35a", "#a9782a"],
    },
    "sakura": {
        "label": "Sakura",
        "blurb": "Soft rose and cream. Quiet, dreamy, Ghibli-ish.",
        "interaction": "Falling petals. Click to scatter more",
        "swatch": ["#26151d", "#ff9ec1", "#ffe3b8"],
    },
    "marquee": {
        "label": "Marquee",
        "blurb": "Chasing bulbs around a theatre sign. Centered layout.",
        "interaction": "Click to speed up the lights",
        "swatch": ["#2a0f12", "#ffcf4a", "#ff4d4d"],
    },
    "synthwave": {
        "label": "Drive-In",
        "blurb": "A retro sunset over a neon grid.",
        "interaction": "The sun and grid shift with your mouse",
        "swatch": ["#1a0b2e", "#ff4fd8", "#ffb347"],
    },
    "rain": {
        "label": "Midnight Rain",
        "blurb": "A stormy night outside the cinema window.",
        "interaction": "Click to call down lightning",
        "swatch": ["#0d1624", "#7fb4ff", "#bcd7ff"],
    },
    "stars": {
        "label": "Deep Space",
        "blurb": "A drifting starfield. Centered layout.",
        "interaction": "Parallax stars. Click to warp",
        "swatch": ["#0a0c24", "#9d8cff", "#ffe8a3"],
    },
    "vintage": {
        "label": "Silent Era",
        "blurb": "Sepia, film grain and projector flicker.",
        "interaction": "Click to make the projector jump",
        "swatch": ["#2a2016", "#d9b88a", "#f1dcb4"],
    },
    "terminal": {
        "label": "Terminal",
        "blurb": "Green phosphor and falling code.",
        "interaction": "Your name types itself out",
        "swatch": ["#07130d", "#39ff8a", "#9dffc4"],
    },
    "aurora": {
        "label": "Aurora",
        "blurb": "Slow northern lights in teal and violet.",
        "interaction": "The lights drift toward your cursor",
        "swatch": ["#0a1a1f", "#5dffc0", "#b7a6ff"],
    },
    "premiere": {
        "label": "Red Carpet",
        "blurb": "Premiere night with camera flashes. Centered layout.",
        "interaction": "Click to pop a camera flash",
        "swatch": ["#2b0a10", "#e63946", "#ffd76a"],
    },
}


def is_valid_theme(key):
    return key in PROFILE_THEMES


def theme_for(user):
    """The template to render for ``user``.

    Only Patrons get a template, so a theme saved before a membership
    ended is simply ignored.
    """
    if not getattr(user, "is_patron", False):
        return None

    key = getattr(user, "profile_theme", None)

    return key if is_valid_theme(key) else DEFAULT_THEME
