#!/usr/bin/env python3
"""Draw the two animated pictures of the README, each as dark, light and phone files.

    python scripts/build_pictures.py

The packages, the order of the layers and every quoted message are read from the repo or
checked against its source, so the script stops when one of them changes. The answers are
the ones that a real server gave on 2026-12-31: `examples/basic-auth-server.ts` called
through the MCP Inspector, and the HTTP server of the README called five times in a row.
"""

from __future__ import annotations

import html
import re
from dataclasses import dataclass, field
from itertools import pairwise
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
OUT = ROOT / "docs" / "readme"

THEMES = {
    "dark": {
        "canvas": "#0b1012",
        "paper": "#12191d",
        "edge": "rgba(255,255,255,.13)",
        "bar": "rgba(255,255,255,.15)",
        "text": "#eef2f5",
        "dim": "#9ba8b2",
        "accent": "#60a5fa",
        "tint": "rgba(96,165,250,.14)",
        "done": "#4ade80",
        "bad": "#f87171",
    },
    "light": {
        "canvas": "#f4f6f8",
        "paper": "#ffffff",
        "edge": "rgba(11,16,18,.16)",
        "bar": "rgba(11,16,18,.13)",
        "text": "#10181d",
        "dim": "#56636d",
        "accent": "#2563eb",
        "tint": "rgba(37,99,235,.09)",
        "done": "#15803d",
        "bad": "#b91c1c",
    },
}

SANS = (
    "-apple-system,BlinkMacSystemFont,'Segoe UI','Noto Sans',Helvetica,Arial,sans-serif"
)
MONO = (
    "ui-monospace,SFMono-Regular,'SF Mono',Menlo,Consolas,'Liberation Mono',monospace"
)

Box = tuple[float, float, float, float]


# ------------------------------------------------------------------------ one picture


def num(value: float) -> str:
    return f"{value:.4f}".rstrip("0").rstrip(".")


def wrap(text: str, width: int) -> list[str]:
    lines, gap = [""], ""
    for word in text.split():
        parts = [word]
        if len(word) > width - 2:
            cut = word.index("/", 8) + 1
            parts = [word[:cut], word[cut:]]
        for part in parts:
            if lines[-1] and len(lines[-1]) + len(gap) + len(part) > width:
                lines.append("")
            lines[-1] += (gap if lines[-1] else "") + part
            gap = ""
        gap = " "
    return lines


def say(x: float, y: float, text: str, kind: str = "", anchor: str = "") -> str:
    """One text. kind: m mono, b bold, d dim, a accent, and the size classes of write()."""
    label = f' class="{kind}"' if kind else ""
    place = f' text-anchor="{anchor}"' if anchor else ""
    return f'<text{label} x="{num(x)}" y="{num(y)}"{place}>{html.escape(text)}</text>'


def pair(
    x: float, y: float, kind: str, first: str, second: str, kinds: tuple[str, str]
) -> str:
    """Two texts in one line, the second right behind the first in every font."""
    return (
        f'<text class="{kind}" x="{num(x)}" y="{num(y)}">'
        f'<tspan class="{kinds[0]}">{html.escape(first)}</tspan>'
        f'<tspan class="{kinds[1]}" dx="7">{html.escape(second)}</tspan></text>'
    )


class Picture:
    """Opens on its finished state, clears it, and builds it again on one clock."""

    def __init__(
        self, ident: str, theme: str, phone: bool, clock: float, clear: float
    ) -> None:
        self.ident = ident
        self.color = THEMES[theme]
        self.phone = phone
        self.file = f"-{theme}{'-phone' if phone else ''}"
        self.width = 340 if phone else 880
        self.clock = clock
        self.clear = clear
        self.parts: list[str] = []

    def add(self, *parts: str) -> None:
        self.parts.extend(parts)

    def track(self, name: str, points: list[tuple], jump: bool = False) -> str:
        """One attribute over the whole loop. It holds a value or eases to the next one."""
        points = [*points, (self.clock, points[-1][1])]
        times = ";".join(num(at / self.clock) for at, _ in points)
        values = ";".join(
            " ".join(map(num, value)) if isinstance(value, tuple) else num(value)
            for _, value in points
        )
        mode = 'calcMode="discrete"'
        if not jump:
            eases = [
                "0 0 1 1" if a[1] == b[1] else ".3 .7 .2 1" for a, b in pairwise(points)
            ]
            mode = f'calcMode="spline" keySplines="{";".join(eases)}"'
        return (
            f'<animate attributeName="{name}" dur="{num(self.clock)}s" '
            f'repeatCount="indefinite" keyTimes="{times}" values="{values}" {mode}/>'
        )

    def enter(
        self, at: float, content: str, back: tuple[float, float] | None = None
    ) -> str:
        """There at rest, gone at the clear, in again at its beat. `back` dims it."""
        points = [
            (0, 1),
            (self.clear, 1),
            (self.clear + 0.3, 0),
            (at, 0),
            (at + 0.3, 1),
        ]
        if back:
            start, end = back
            points += [(start, 1), (start + 0.3, 0.4), (end, 0.4), (end + 0.3, 1)]
        return f'<g opacity="1">{self.track("opacity", points)}{content}</g>'

    def carry(
        self, leave: float, start: Box, place: Box, content: str, late: float = 0
    ) -> str:
        """Like enter, but it travels with the frame from one box to its own place."""
        gone, way = self.clear + 0.3, (start[0] - place[0], start[1] - place[1])
        shown = [
            (0, 1),
            (self.clear, 1),
            (gone, 0),
            (leave + late, 0),
            (leave + 0.3 + late, 1),
        ]
        moves = [(0, (0, 0)), (gone, (0, 0)), (gone + 0.01, way), (leave, way)]
        moves.append((leave + 0.6, (0, 0)))
        slide = self.track("transform", moves).replace(
            "<animate ", '<animateTransform type="translate" ', 1
        )
        return f'<g opacity="1">{self.track("opacity", shown)}{slide}{content}</g>'

    def typed(
        self, name: str, box: Box, beat: Box, count: int, content: str, stays: bool
    ) -> str:
        """Uncovers a line character by character. beat: start, end, gone, back."""
        x, y, width, height = box
        start, end, gone, back = beat
        steps = [
            (start + (end - start) * i / count, width * i / count)
            for i in range(1, count + 1)
        ]
        clip = [(0, width), (back, 0), *steps] if stays else [(0, 0), *steps, (gone, 0)]
        shown = [(0, 1), (gone, 1), (gone + 0.3, 0), (back, 0), (back + 0.02, 1)]
        fade = self.track("opacity", shown) if stays else ""
        ident = f"{self.ident}-{name}"
        return (
            f'<clipPath id="{ident}"><rect x="{num(x)}" y="{num(y)}" '
            f'width="{num(clip[0][1])}" height="{num(height)}">'
            f"{self.track('width', clip, jump=True)}</rect></clipPath>"
            f'<g clip-path="url(#{ident})"><g opacity="1">{fade}{content}</g></g>'
        )

    def frame(self, stops: list[tuple[float, Box]]) -> str:
        """The one blue frame: it fades in at the first stop and moves to the others."""
        rest, gone = stops[-1][1], self.clear + 0.3
        shown = stops[0][0]
        moves = self.track(
            "opacity",
            [(0, 1), (self.clear, 1), (gone, 0), (shown - 0.3, 0), (shown, 1)],
        )
        for i, name in enumerate(("x", "y", "width", "height")):
            points = [(0, rest[i]), (gone, rest[i]), (gone + 0.01, stops[0][1][i])]
            for (_, before), (at, box) in pairwise(stops):
                points += [(at - 0.6, before[i]), (at, box[i])]
            if len({value for _, value in points}) > 1:
                moves += self.track(name, points)
        return self.box(
            rest, 6, "tint", f'{self.color["accent"]}" stroke-width="1.5', moves
        )

    def box(
        self, box: Box, radius: float, fill: str, stroke: str = "", inside: str = ""
    ) -> str:
        x, y, width, height = map(num, box)
        return (
            f'<rect x="{x}" y="{y}" width="{width}" height="{height}" '
            f'rx="{num(radius)}" fill="{self.color[fill]}" '
            f'stroke="{stroke or self.color["edge"]}"'
            f"{f'>{inside}</rect>' if inside else '/>'}"
        )

    def line(
        self, path: str, color: str = "edge", width: float = 1, fill: str = "none"
    ) -> str:
        return (
            f'<path d="{path}" fill="{self.color.get(fill, fill)}" '
            f'stroke="{self.color[color]}" stroke-width="{width}" '
            'stroke-linecap="round" stroke-linejoin="round"/>'
        )

    def check(self, x: float, y: float) -> str:
        return self.line(f"M{num(x)} {num(y)}l3.6 3.8 7-8", "done", 2.2)

    def cross(self, x: float, y: float) -> str:
        return self.line(f"M{num(x + 1)} {num(y - 4)}l8 8m0-8l-8 8", "bad", 2.2)

    def sheet(self, box: Box) -> str:
        """A page with its corner turned down."""
        x, y, width, height = box
        edge = (
            f"M{num(x)} {num(y)}h{num(width - 14)}l14 14v{num(height - 14)}"
            f"h-{num(width)}z"
        )
        fold = f"M{num(x + width - 14)} {num(y)}v14h14"
        return self.line(edge, fill="paper") + self.line(fold)

    def bars(self, x: float, y: float, *widths: float, gap: float = 9) -> str:
        """Lines of text too small to read."""
        return "".join(
            f'<rect x="{num(x)}" y="{num(y + i * gap)}" width="{num(width)}" '
            f'height="3" rx="1.5" fill="{self.color["bar"]}"/>'
            for i, width in enumerate(widths)
        )

    def panel(self, box: Box, head: float, pad: float, title: str, where: str) -> str:
        """A paper card with a title on the left and its place on the right."""
        x, y, width, _ = box
        low = y + head / 2 + 5
        return (
            self.box(box, 10, "paper")
            + self.line(f"M{num(x)} {num(y + head + 0.5)}h{num(width)}")
            + say(x + pad, low, title, "t b")
            + say(x + width - pad, low, where, "s d", "end")
        )

    def write(
        self, name: str, height: float, title: str, about: str, sizes: dict
    ) -> None:
        """sizes: class name to font size in px. about: the whole story in words."""
        width, color, ident = self.width, self.color, self.ident
        size = "".join(f".{key}{{font-size:{value}px}}" for key, value in sizes.items())
        body = "\n".join(self.parts)
        text = (
            f'<svg xmlns="http://www.w3.org/2000/svg" width="{width}" '
            f'height="{num(height)}" viewBox="0 0 {width} {num(height)}" role="img" '
            f'aria-labelledby="{ident}-t {ident}-d">\n'
            f'<title id="{ident}-t">{html.escape(title)}</title>\n'
            f'<desc id="{ident}-d">{html.escape(about)}</desc>\n'
            f"<style>text{{font-family:{SANS};fill:{color['text']}}}"
            f".m{{font-family:{MONO}}}.d{{fill:{color['dim']}}}"
            f".a{{fill:{color['accent']}}}.b{{font-weight:600}}{size}</style>\n"
            f"{self.box((0.5, 0.5, width - 1, height - 1), 14, 'canvas')}\n"
            f"{body}\n</svg>\n"
        )
        OUT.mkdir(parents=True, exist_ok=True)
        path = OUT / f"{name}{self.file}.svg"
        path.write_bytes(text.encode("utf-8"))
        print(f"{path.name}: {len(text.encode('utf-8')) / 1024:.1f} KB")


# ---------------------------------------------------------------------------- install


@dataclass
class Install:
    """Left: what is typed and what is there afterwards. Right: one call, two answers."""

    lines: list[tuple[str, str]]  # ("run", command), ("out", output)
    lands: str  # what the list below the output is
    items: list[tuple[str, str]]  # name, a few words
    pick: int  # the item that the call goes through
    call: list[str]  # the command of the call, broken where it reads well
    chip: str  # what the picked item does with the call
    answer: list[tuple[str, str]]  # kind, text. kinds: d, m, ok, bad, gap
    title: str
    where: str
    then: str
    agent: str
    about: str = field(default="", kw_only=True)


def install(data: Install, theme: str, phone: bool, name: str = "install") -> None:
    if phone:
        x, y, width, ax, awidth, pad = 10, 10, 320, 10, 320, 14
        head, mono, small, row, space, line = 36, 11, 11, 19, 12, 17
        sizes = {"t": 14, "s": 11, "c": 11, "n": 11, "k": 11.5}
    else:
        x, y, width, ax, awidth, pad = 20, 20, 412, 446, 414, 16
        head, mono, small, row, space, line = 40, 13, 12, 22, 16, 21
        sizes = {"t": 15, "s": 12.5, "c": 13, "n": 12, "k": 12.5}
    char = 0.6 * mono
    columns = int((width - 2 * pad - 2 * char) / char)

    # The beats: every line of the terminal, the list, the call, the answers.
    rows, at = [], 1.35
    for kind, text in data.lines:
        parts = wrap(text, columns)
        took = max(len(text) / 40, 0.45) if kind == "run" else 0
        rows.append((kind, parts, at, at + took))
        at += took + 0.3
    call = [part for text in data.call for part in wrap(text, columns)]
    listed, asked = at, at + 0.9
    sent = asked + sum(map(len, call)) / 70
    chosen, answered = sent + 0.9, sent + 1.3
    pic = Picture(name[:2], theme, phone, round(answered + 4.4, 1), 0.9)

    def command(ident: str, left: float, low: float, parts: list, beat: tuple) -> float:
        """A prompt and its command, typed line by line. Returns the next baseline."""
        begin, end = beat
        pic.add(say(left, low, "$", "m c a"))
        total = sum(map(len, parts))
        for j, part in enumerate(parts):
            took = (end - begin) * len(part) / total
            pic.add(
                pic.typed(
                    f"{ident}{j}",
                    (left + 2 * char - 1, low - mono - 2, len(part) * char + 14, 20),
                    (begin, begin + took, 0.9, 1.25),
                    len(part),
                    say(left + 2 * char, low, part, "m c b"),
                    stays=True,
                )
            )
            begin += took
            low += row
        return low

    # The sizes of both panels.
    ink, first = x + pad, y + head + (24 if phone else 28)
    left, right = ax + pad - 2, ax + awidth - pad + 2
    top = first + sum(row * len(parts) + 5 for _, parts, *_ in rows) - row + 14
    pitch = 23 if phone else 26
    end = top + 34 + pitch * len(data.items) + 12
    ay = end + 10 if phone else y
    call_y = ay + head + (24 if phone else 28)
    chip_y = call_y + row * (len(call) - 1) + space
    chip_h = 28 if phone else 30
    note_y = chip_y + chip_h + space
    cells = 45 if phone else 58
    answer = [
        (kind if i == 0 else f"{kind}+", part)
        for kind, text in data.answer
        for i, part in enumerate(wrap(text, cells) if text else [""])
    ]
    note_h = sum(10 if kind == "gap" else line for kind, _ in answer) + 20
    done = note_y + note_h + 12
    spare = 0.0
    if not phone:
        spare = max(0, end - done)
        end = done = max(end, done)
        note_h += spare
    list_h = end - 12 - top
    pitch = min((list_h - 34) / len(data.items), pitch + 8)

    pic.add(
        pic.panel((x, y, width, end - y), head, pad, data.title, data.where),
        pic.panel((ax, ay, awidth, done - ay), head, pad, data.then, data.agent),
    )
    shelf: Box = (ink - 6, top, width - 2 * pad + 12, list_h)
    names = max(len(item) for item, _ in data.items) * 0.6 * small + 12
    spots = [
        (ink - 1, top + 28 + pitch * i, width - 2 * pad + 2, pitch - 2)
        for i in range(len(data.items))
    ]
    picked = data.items[data.pick][0]
    chip_w = (len(picked) * 0.6 + len(data.chip) * 0.5) * small + 46
    chip = (left, chip_y, min(chip_w, right - left), chip_h)
    stops = [(listed + 0.4, spots[data.pick]), (chosen, chip)]
    cards = pic.box(shelf, 8, "canvas") + say(ink + 6, top + 19, data.lands, "s d")
    words = "".join(
        say(ink + 8, spot[1] + pitch / 2 + 3, item, "m n b")
        + say(ink + 8 + names, spot[1] + pitch / 2 + 3, text, "s d")
        for spot, (item, text) in zip(spots, data.items)
    )
    pic.add(pic.enter(listed, cards), pic.frame(stops))
    low = first
    for i, (kind, parts, start, stop) in enumerate(rows):
        if kind == "run":
            low = command(f"c{i}", ink, low, parts, (start, stop)) + 5
        else:
            texts = "".join(
                say(ink + 2 * char, low + j * row, part, "m c d")
                for j, part in enumerate(parts)
            )
            pic.add(pic.enter(start, texts))
            low += row * len(parts) + 5
    pic.add(pic.enter(listed, words))
    command("k", ax + pad, call_y, call, (asked, sent))

    icon_x, icon_y = chip[0] + 11, chip[1] + chip[3] / 2
    icon = f"M{num(icon_x)} {num(icon_y - 6.5)}h6l4 4v9h-10zm6 0v4h4"
    pic.add(
        pic.carry(
            chosen - 0.6,
            (ink + 8, spots[data.pick][1] + pitch / 2 + 3, 0, 0),
            (icon_x + 18, icon_y + 4.4, 0, 0),
            pic.line(icon, "accent", 1.3)
            + pair(icon_x + 18, icon_y + 4.4, "n", picked, data.chip, ("m b", "s d")),
        )
    )
    blocks, low = [""], note_y + 24 + spare / 4
    for kind, text in answer:
        if kind == "gap":
            middle = low - line + 10 + spare / 4
            path = f"M{num(left)} {num(middle)}h{num(right - left)}"
            blocks.append(pic.line(path))
            low += 10 + spare / 2
            continue
        mark = {"ok": pic.check, "bad": pic.cross}.get(kind)
        if mark:
            blocks[-1] += mark(left + 13, low - 4)
        look = "m n" if kind.startswith("m") else "k d" if kind[0] == "d" else "k"
        indent = 31 if kind.strip("+") in ("ok", "bad", "m") else 13
        blocks[-1] += say(left + indent, low, text, look)
        low += line
    note = pic.box((left, note_y, right - left, note_h), 8, "canvas")
    pic.add(pic.enter(answered, note + blocks[0]))
    pic.add(*(pic.enter(answered + 0.9 * i, b) for i, b in enumerate(blocks) if i))
    pic.write(
        name,
        done + (10 if phone else 20),
        f"{data.title}, then call",
        data.about,
        sizes,
    )


def draw(*pictures) -> None:
    """Every picture as dark, light, dark for phones and light for phones."""
    for theme in THEMES:
        for phone in (False, True):
            for picture in pictures:
                picture(theme, phone)


# ------------------------------------------------------------------------ this repo


def source(path: str, *quotes: str) -> str:
    """The text of a file, after a check that it still says every quote."""
    text = (ROOT / path).read_text(encoding="utf-8")
    for quote in quotes:
        assert quote in text, f"{path} no longer says: {quote}"
    return text


PACKAGES = {
    "auth": "API key, JWT, custom",
    "cache": "answers repeats",
    "cors": "checks the origin",
    "logger": "JSON logs on stderr",
    "rate-limit": "token bucket",
}
assert sorted(PACKAGES) == sorted(p.name for p in (ROOT / "packages").iterdir())

EXAMPLE = "examples/basic-auth-server.ts"
KEY = "dev-api-key-12345"
GREETING = "Hello, Ada! You have been successfully authenticated."
NO_KEY = 'Missing API key in "x-api-key" header'
source(EXAMPLE, KEY, "Hello, ${name}!" + GREETING.removeprefix("Hello, Ada!"))
source("packages/auth/src/index.ts", '`Missing API key in "${header}" header`')

INSTALL = Install(
    lines=[
        ("run", "git clone https://github.com/Sagargupta16/mcp-toolkit"),
        ("out", "Cloning into 'mcp-toolkit'..."),
        ("run", "cd mcp-toolkit"),
        ("run", "npm install"),
        ("run", "npm run build"),
    ],
    lands="Built in packages/*/dist",
    items=[(f"@mcp-toolkit/{name}", text) for name, text in PACKAGES.items()],
    pick=0,
    call=[
        "npx -y @modelcontextprotocol/inspector --cli",
        f"npx tsx {EXAMPLE}",
        "--method tools/call --tool-name greet",
        "--tool-arg name=Ada",
        f"--metadata x-api-key={KEY}",
    ],
    chip="checks the key",
    answer=[
        ("ok", GREETING),
        ("gap", ""),
        ("d", "The same call without the last line:"),
        ("bad", NO_KEY),
        ("m", '"isError": true'),
    ],
    title="Clone and build",
    where="your terminal",
    then="Call an example server",
    agent="MCP Inspector",
    about="In a terminal: git clone, npm install and npm run build. That builds "
    f"{len(PACKAGES)} packages: {', '.join(PACKAGES)}. Then one command starts "
    f"{EXAMPLE} and calls its tool greet with the name Ada and an API key. The auth "
    f"package checks the key and the answer is: {GREETING} The same call without the "
    f"key gets a tool error: {NO_KEY}.",
)

# The layers, outermost first, in the order in which the example applies them.
STACK = source("examples/full-middleware-stack.ts", "`Data for: ${query}`")
LAYERS = [
    line.split("(")[0].strip()
    for line in STACK.splitlines()
    if line.lstrip().startswith("with") and "(server, {" in line
]
assert LAYERS == ["withCors", "withAuth", "withRateLimit", "withCache"], LAYERS
source("packages/cors/src/index.ts", '`Origin "${origin ?? "unknown"}" is not allowed`')
source(
    "packages/rate-limit/src/index.ts",
    "`Rate limited. Retry after ${retryAfter.toFixed(1)}s`",
)
source("README.md", 'allowedOrigins: ["https://claude.ai"]', "new TokenBucket(2, 1)")

# Who calls, what each layer finds, and what comes back. The last layer decides.
CALLS = [
    (
        "A new call",
        ["origin ok", "key ok", "1 token left", "miss", "runs"],
        "Data for: tea",
    ),
    (
        "The same call again",
        ["origin ok", "key ok", "0 tokens left", "hit"],
        "Data for: tea",
    ),
    (
        "One call too many",
        ["origin ok", "key ok", "empty"],
        "Rate limited. Retry after 1.0s",
    ),
    ("No API key", ["origin ok", "no key"], NO_KEY),
    ("Wrong origin", ["not listed"], 'Origin "https://evil.example" is not allowed'),
]


def how_it_works(theme: str, phone: bool) -> None:
    """Five calls against the same four layers: each one turns around at another layer."""
    if phone:
        x, width, row = 12, 316, 79
        walls, wide = [12, 95, 162, 225, 272], [83, 67, 63, 47, 56]
        top, rows, step, tool = 52, 152, 17, "tool"
        mark, sign, edge = 7, 13, 3
        sizes = {"t": 14, "s": 11, "n": 11, "r": 12.5, "k": 11.5, "c": 11}
    else:
        x, width, row = 24, 832, 60
        walls, wide = [332, 440, 532, 654, 744], [108, 92, 122, 90, 88]
        top, rows, step, tool = 58, 112, 6, "your tool"
        mark, sign, edge = 13, 14, 9
        sizes = {"t": 15, "s": 12.5, "n": 12, "r": 13.5, "k": 12.5, "c": 12}
    gate = x + 284  # where a call leaves the caller's side on a wide screen
    names = [*LAYERS, tool]

    # The beats: a call goes in cell by cell, turns, and comes back with its answer.
    beats, at = [], 1.5
    for _, found, _ in CALLS:
        goes = [at + 0.4 + 0.28 * i for i in range(len(found))]
        back = goes[-1] + 0.4
        beats.append((at, goes, back))
        at = back + 0.7
    pic = Picture("how", theme, phone, round(at + 3, 1), 0.9)

    # The server: every layer is a box around the next one.
    low = rows + row * len(CALLS) + (4 if phone else 8)
    if phone:
        pic.add(
            say(x, 25, "One call, layer by layer", "t b"),
            say(x, 42, "each layer wraps the next one", "s d"),
        )
    else:
        pic.add(
            say(x, 36, "What the caller sends and gets", "t b"),
            say(walls[0], 36, "Your server", "t b"),
            say(x + width, 36, "each layer wraps the next one", "s d", "end"),
        )
    for i, (wall, name) in enumerate(zip(walls, names)):
        if phone:
            box = (wall, top + step * i, x + width - wall, rows - top - step * i - 4)
            spot = (wall + 7, top + step * i + 13)
        else:
            high = top + step * i
            box = (wall, high, x + width - step * i - wall, low + 30 - step * i - high)
            spot = (wall + 11, top + 44)
        pic.add(pic.box(box, 8, "paper"), say(*spot, name, "m n b"))

    stops, dots, seen = [], [], []
    for i, ((who, found, answer), (start, goes, back)) in enumerate(zip(CALLS, beats)):
        y, last = rows + row * i, len(found) - 1
        ends = walls[last] + wide[last] - edge
        if phone:
            y += 4
            out, home, mid, begin = y + 20, y + 50, y + 35, x
            if i:
                pic.add(pic.line(f"M{x} {y - 2}h{width}"))
        else:
            out, home, mid, begin = y + 13, y + 45, y + 29, gate
            if i:
                pic.add(pic.line(f"M{x} {y}h{gate - x - 8}"))
        good = last >= len(LAYERS) - 1
        turn = (home - out) / 2
        # The way of the call: in at the top, around the layer that answers, and out.
        way = (
            f"M{num(begin)} {num(out)}H{num(ends - turn)}a{num(turn)} {num(turn)} 0 0 1 0 "
            f"{num(2 * turn)}H{num(begin + 1)}m4 -4l-4 4 4 4"
        )
        pic.add(pic.enter(start, pic.line(way, "dim", 1.2)))
        spot = walls[last] + mark - (4 if phone else 7)
        stops.append((goes[-1], (spot, mid - 10, ends - 7 - spot, 20)))
        for j, (word, when) in enumerate(zip(found, goes)):
            left, look, gap = walls[j] + mark, "c b", sign
            if phone:
                word = re.sub(" tokens? left", " left", word)
            if j < last:
                look, gap = "c d", 9
                what = pic.line(f"M{num(left + 1)} {num(mid - 3)}l3 3-3 3", "dim", 1.4)
            else:
                what = (pic.check if good else pic.cross)(left, mid)
            seen.append(pic.enter(when, what + say(left + gap, mid + 4, word, look)))
        status = (
            "" if good else say(gate - 8, y + 18, '"isError": true', "m n d", "end")
        )
        if phone:
            status = status and say(
                x + width, y + 13, '"isError": true', "m n d", "end"
            )
            pic.add(say(x, y + 13, who, "r b"))
            seen.append(pic.enter(back + 0.35, status + say(x, y + 67, answer, "k")))
        else:
            pic.add(say(x, y + 18, who, "r b"))
            seen.append(pic.enter(back + 0.35, status + say(x, y + 49, answer, "k")))
        # The dot that is the call.
        dots += [(start + 0.1, begin, out, 0), (start + 0.25, begin, out, 1)]
        for j, when in enumerate(goes):
            stop = ends - turn if j == last else walls[j] + wide[j] / 2
            dots.append((when, stop, out, 1))
        dots += [
            (goes[-1] + 0.2, ends, mid, 1),
            (back, ends - turn, home, 1),
            (back + 0.35, begin, home, 1),
            (back + 0.5, begin, home, 0),
        ]
    first = dots[0]
    moves = "".join(
        pic.track(name, [(0, first[k]), *((d[0], d[k]) for d in dots)])
        for name, k in (("cx", 1), ("cy", 2), ("opacity", 3))
    )
    pic.add(
        pic.frame(stops),
        *seen,
        f'<circle cx="{num(first[1])}" cy="{num(first[2])}" r="5" opacity="0" '
        f'fill="{pic.color["accent"]}">{moves}</circle>',
    )
    story = " ".join(
        f"{who}: {', '.join(f'{n} {w}' for n, w in zip(names, found))}. Back: {answer}."
        for who, found, answer in CALLS
    )
    pic.write(
        "how-it-works",
        low + (8 if phone else 50),
        "How far each call gets",
        "Five tool calls against one server with four layers, each layer wrapped around the "
        f"next one, your tool in the middle. {story} A refused call is a tool error with "
        "isError true.",
        sizes,
    )


def install_once(theme: str, phone: bool) -> None:
    install(INSTALL, theme, phone)


draw(install_once, how_it_works)
