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
    "gold": {
        "label": "Gold Reel",
        "blurb": "Art deco gold on deep black. Opening night.",
        "interaction": "Sparkles follow every move",
        "swatch": ["#14110a", "#f0c35a", "#a9782a"],
    },
    "tickets": {
        "label": "Box Office",
        "blurb": "Cinema tickets drifting down from a night sky.",
        "interaction": "Tickets fall from the sky. Click for a downpour",
        "swatch": ["#14203d", "#ff8a5b", "#ffe2a8"],
    },
    "marquee": {
        "label": "Marquee",
        "blurb": "Chasing bulbs around a theatre sign. Centered layout.",
        "interaction": "Click to speed up the lights",
        "swatch": ["#2a0f12", "#ffcf4a", "#ff4d4d"],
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
    "snow": {
        "label": "Snowfall",
        "blurb": "Quiet snow, frosted blue and warm string lights.",
        "interaction": "Snow drifts with your cursor. Click for a gust",
        "swatch": ["#12203a", "#9fd4ff", "#eaf6ff"],
    },
    "newyear": {
        "label": "New Year's Eve",
        "blurb": "Midnight blue and champagne gold, with the countdown running.",
        "interaction": "Click to launch fireworks",
        "swatch": ["#0b1030", "#e8c76f", "#fff1c9"],
    },
    "popcorn": {
        "label": "Popcorn Night",
        "blurb": "Butter yellow and red stripes, fresh from the machine.",
        "interaction": "Click to pop some popcorn",
        "swatch": ["#2b1710", "#ffd24d", "#e4392e"],
    },
    "clapper": {
        "label": "Action!",
        "blurb": "A clapperboard on set. Every click is a new take.",
        "interaction": "Click to clap. The take number counts up",
        "swatch": ["#10242b", "#ffd23f", "#5fb7c4"],
    },
    "fireflies": {
        "label": "Fireflies",
        "blurb": "A warm summer night at the edge of the woods.",
        "interaction": "Fireflies gather around your cursor",
        "swatch": ["#0e1f17", "#c8ff5a", "#4fbf86"],
    },
    "haunted": {
        "label": "Haunted Hall",
        "blurb": "Creeping fog, dying bulbs and a very bad feeling.",
        "interaction": "Click to cut the lights",
        "swatch": ["#1f0c10", "#c1272d", "#e8d9c8"],
    },
    "projector": {
        "label": "Projection Booth",
        "blurb": "A volumetric projector beam cutting through cinema dust.",
        "interaction": "Aim the beam with your cursor. Click to pull focus",
        "swatch": ["#15161c", "#ffd9a0", "#8fb4ff"],
    },
    "curtain": {
        "label": "Curtain Call",
        "blurb": "Wine-red velvet curtains, a gold valance and a single spotlight.",
        "interaction": "Click for a curtain call. The curtains close, then part",
        "swatch": ["#240a10", "#e0b765", "#a3202f"],
    },
    "prism": {
        "label": "Prism",
        "blurb": "Liquid glass orbs floating over a slow, iridescent gradient.",
        "interaction": "Glass orbs chase your cursor. Click to send a ripple",
        "swatch": ["#141629", "#8ab4ff", "#ff9ad5"],
    },
    "skyline": {
        "label": "Midnight City",
        "blurb": "A noir skyline in depth layers. Windows flicker and a searchlight sweeps the sky.",
        "interaction": "Look around with your cursor. Click to aim the searchlight",
        "swatch": ["#121827", "#f0b866", "#6f86b8"],
    },
    "credits": {
        "label": "End Credits",
        "blurb": "Your name rolls up the screen and your favourites get top billing.",
        "interaction": "Hover to slow the roll. Click to pause the credits",
        "swatch": ["#101012", "#e8dcc0", "#b99a5b"],
    },
    "viewfinder": {
        "label": "Viewfinder",
        "blurb": "A camera viewfinder with frame lines, timecode and an exposure readout.",
        "interaction": "Autofocus tracks your cursor. Click to lock focus",
        "swatch": ["#15171b", "#ff5d5d", "#7dd3c0"],
    },
    "anamorphic": {
        "label": "Anamorphic",
        "blurb": "Blue lens streaks and bokeh, shot through a widescreen lens.",
        "interaction": "Drag the light source around. Click to flare",
        "swatch": ["#0a1220", "#5ab4ff", "#ffd9a8"],
    },
    "garden": {
        "label": "Night Garden",
        "blurb": "Luminous flowers that bloom as you approach, swaying in a night breeze.",
        "interaction": "Flowers bloom as your cursor nears. Click to bloom them all",
        "swatch": ["#0c1a1f", "#ff8fc7", "#6fe0c2"],
    },
    "abyss": {
        "label": "Abyss",
        "blurb": "Bioluminescent jellyfish drifting through a deep, silent sea.",
        "interaction": "Plankton lights up where you pass. Click to startle the jellyfish",
        "swatch": ["#06152b", "#4de2ff", "#c06bff"],
    },
    "alpine": {
        "label": "Golden Hour",
        "blurb": "Mountain ridges and drifting mist under a sky that moves through the day.",
        "interaction": "Move across to run the day. Click to send a flock of birds",
        "swatch": ["#1a2236", "#ffb26b", "#7aa7d6"],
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
