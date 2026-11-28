"""WCAG 2.x contrast ratios for the proposed StudyMate "penguin exhibit" palette.

Run: python docs/agents/agent2/contrast.py  (prints the Markdown tables used in palette.md)
Only the standard library. Text needs 4.5:1, icons and other non-text UI need 3:1.
"""

LIGHT = {
    "frame": "#dbe7f0", "surface": "#ffffff", "surface-2": "#ebf2f7", "surface-3": "#dde8f0",
    "ink": "#0b1d2e", "muted": "#475b6e", "line": "#cbd9e4",
    "accent": "#0a5b96", "accent-hover": "#084878", "accent-ink": "#ffffff",
    "accent-soft": "#dcebf6",
    "ok": "#17764a", "ok-soft": "#dff1e7", "warn": "#9a5800", "warn-soft": "#fbebd3",
    "danger": "#bd3128", "danger-soft": "#fbe3e0", "focus": "#0a5b96",
    "icon-dashboard": "#0a7189", "icon-chat": "#1f5fc4", "icon-schedule": "#19804c",
    "icon-exams": "#b95600", "icon-library": "#b8336f", "icon-progress": "#cc3b2b",
    "icon-shop": "#9a6a00",
    "sun": "#f2a516", "sun-ink": "#573600", "sun-soft": "#fff1cc", "sun-on": "#573600",
    "coral": "#b5372a", "coral-soft": "#fde4df", "mint": "#13906f", "mint-soft": "#d9f2ea",
    "sea": "#1565b0", "sea-soft": "#dbeaf7",
    "mascot-body": "#1e2838", "mascot-belly": "#ffffff", "mascot-beak": "#f39a1d",
    "mascot-ink": "#141a24", "mascot-blush": "#f4a3ad", "mascot-rim": "#ffffff",
    # proposed new scene tokens (decorative only, never behind text)
    "scene-sky": "#f4f8fb", "scene-ice": "#e6f0f7", "scene-rock": "#9aabb9",
    "scene-water": "#7fb6dc", "scene-deep": "#2f6f9f", "scene-caustic": "#ffffff",
}

DARK = {
    "frame": "#040c15", "surface": "#0c1c2b", "surface-2": "#122536", "surface-3": "#1a3146",
    "ink": "#e4eef7", "muted": "#94abbf", "line": "#24394d",
    "accent": "#5cc2ec", "accent-hover": "#86d4f3", "accent-ink": "#04121e",
    "accent-soft": "#0e3148",
    "ok": "#5ccb8f", "ok-soft": "#123326", "warn": "#f0b257", "warn-soft": "#3a2a10",
    "danger": "#f5847b", "danger-soft": "#3e1b19", "focus": "#86d4f3",
    "icon-dashboard": "#4fd0df", "icon-chat": "#7fb4ff", "icon-schedule": "#5ccb8f",
    "icon-exams": "#f0a95a", "icon-library": "#f08fbd", "icon-progress": "#ff8b7e",
    "icon-shop": "#ffc848",
    "sun": "#ffc848", "sun-ink": "#ffe2a0", "sun-soft": "#38290a", "sun-on": "#2a1c00",
    "coral": "#ff8b7e", "coral-soft": "#3e1f1b", "mint": "#4fd6b0", "mint-soft": "#10352c",
    "sea": "#7fb4ff", "sea-soft": "#132c45",
    "mascot-body": "#5b6e8a", "mascot-belly": "#edf2f7", "mascot-beak": "#ffbb55",
    "mascot-ink": "#10151d", "mascot-blush": "#e88f9a", "mascot-rim": "#9fd9f2",
    "scene-sky": "#0a1726", "scene-ice": "#1a3047", "scene-rock": "#31465b",
    "scene-water": "#0f3a5c", "scene-deep": "#061a2c", "scene-caustic": "#4fd0df",
}

TEXT = 4.5
ICON = 3.0
PAIRS = [
    ("ink", "frame", TEXT), ("ink", "surface", TEXT), ("ink", "surface-2", TEXT),
    ("ink", "surface-3", TEXT), ("ink", "accent-soft", TEXT),
    ("muted", "frame", TEXT), ("muted", "surface", TEXT), ("muted", "surface-2", TEXT),
    ("accent", "surface", TEXT), ("accent", "surface-2", TEXT), ("accent", "frame", TEXT),
    ("accent", "accent-soft", TEXT),
    ("accent-ink", "accent", TEXT), ("accent-ink", "accent-hover", TEXT),
    ("ok", "surface", TEXT), ("ok", "ok-soft", TEXT),
    ("warn", "surface", TEXT), ("warn", "warn-soft", TEXT),
    ("danger", "surface", TEXT), ("danger", "danger-soft", TEXT),
    ("sun-ink", "sun-soft", TEXT), ("sun-ink", "surface", TEXT),
    ("sun-on", "sun", TEXT),  # label on a sun fill (proposed new token)
    ("coral", "surface", TEXT), ("coral", "surface-2", TEXT), ("coral", "coral-soft", TEXT),
    ("coral", "sea-soft", TEXT),  # streak count in the mascot card
    ("sea", "surface", TEXT), ("sea", "sea-soft", TEXT),
    ("mint", "surface", ICON),
    ("surface", "ink", TEXT),  # tooltip and speech bubble: surface text on ink
    ("focus", "surface", ICON), ("focus", "frame", ICON), ("focus", "surface-2", ICON),
    ("mascot-body", "frame", ICON), ("mascot-body", "surface", ICON),
    ("mascot-beak", "mascot-body", ICON),
]
for icon in ["dashboard", "chat", "schedule", "exams", "library", "progress", "shop"]:
    for bg in ["frame", "surface-2", "surface-3", "surface"]:
        PAIRS.append((f"icon-{icon}", bg, ICON))

# The penguin's outline against its scene. Light: the dark body carries it on pale water and
# ice, a white rim carries it on deep water. Dark: a moonlight rim carries it everywhere.
SCENE_PAIRS = {
    "light": [("mascot-body", "scene-ice", ICON), ("mascot-body", "scene-water", ICON),
              ("mascot-rim", "scene-deep", ICON)],
    "dark": [("mascot-rim", "scene-ice", ICON), ("mascot-rim", "scene-water", ICON),
             ("mascot-rim", "scene-deep", ICON)],
}

INFO = [("sun", "surface"), ("line", "surface"), ("surface-2", "surface"),
        ("frame", "surface"), ("surface-3", "surface-2")]


def lum(hex_color: str) -> float:
    h = hex_color.lstrip("#")
    rgb = [int(h[i:i + 2], 16) / 255 for i in (0, 2, 4)]
    lin = [c / 12.92 if c <= 0.04045 else ((c + 0.055) / 1.055) ** 2.4 for c in rgb]
    return 0.2126 * lin[0] + 0.7152 * lin[1] + 0.0722 * lin[2]


def ratio(a: str, b: str) -> float:
    la, lb = sorted((lum(a), lum(b)), reverse=True)
    return (la + 0.05) / (lb + 0.05)


def report(name: str, pal: dict, theme: str) -> int:
    fails = 0
    print(f"\n### {name}\n")
    print("| Foreground | Background | Ratio | Needs | Result |")
    print("|---|---|---|---|---|")
    for fg, bg, need in PAIRS + SCENE_PAIRS[theme]:
        r = ratio(pal[fg], pal[bg])
        ok = r >= need
        fails += not ok
        kind = "text" if need == TEXT else "icon/UI"
        print(f"| `{fg}` {pal[fg]} | `{bg}` {pal[bg]} | {r:.2f}:1 | {need}:1 {kind} | "
              f"{'pass' if ok else 'FAIL'} |")
    print("\nTone steps (information only, no minimum):\n")
    for fg, bg in INFO:
        print(f"- `{fg}` vs `{bg}`: {ratio(pal[fg], pal[bg]):.2f}:1")
    return fails


def blend(fg: str, bg: str, alpha: float) -> str:
    f = [int(fg[i:i + 2], 16) for i in (1, 3, 5)]
    b = [int(bg[i:i + 2], 16) for i in (1, 3, 5)]
    mixed = (round(alpha * x + (1 - alpha) * y) for x, y in zip(f, b, strict=True))
    return "#" + "".join(f"{c:02x}" for c in mixed)


# The chat backdrop (TankWindow mode="backdrop"): scene colours at these opacities over the
# sheet, with message text drawn straight on top. The opacities are the ones in TankWindow.tsx.
CHAT_LAYERS = [("scene-water", 0.2), ("scene-deep", 0.25), ("scene-caustic", 0.15)]


def report_chat(name: str, pal: dict) -> int:
    fails = 0
    print(f"\n### Chat backdrop, {name}\n")
    print("| Text | Backdrop (layer at opacity over `surface`) | Ratio | Result |")
    print("|---|---|---|---|")
    for layer, alpha in CHAT_LAYERS:
        bg = blend(pal[layer], pal["surface"], alpha)
        for fg in ("ink", "muted", "accent"):
            r = ratio(pal[fg], bg)
            ok = r >= TEXT
            fails += not ok
            print(f"| `{fg}` | `{layer}` at {alpha:.2f} = {bg} | {r:.2f}:1 | "
                  f"{'pass' if ok else 'FAIL'} |")
    return fails


if __name__ == "__main__":
    total = report("Light (day exhibit)", LIGHT, "light")
    total += report("Dark (night aquarium)", DARK, "dark")
    total += report_chat("light", LIGHT) + report_chat("dark", DARK)
    print(f"\nFailures: {total}")
