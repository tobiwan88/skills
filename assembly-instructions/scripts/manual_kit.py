#!/usr/bin/env python3
"""Reusable LEGO-style HTML/A4-print assembly manual builder and linter.

Project-agnostic (stdlib only): projects supply their BOM, step list, chapter
names, optional brand SVG, and rendered images.

Run unit tests:
    python3 -I manual_kit.py --selftest
"""

from __future__ import annotations

import argparse
import re
import sys
import tempfile
from collections.abc import Callable
from dataclasses import dataclass, field
from html import escape
from pathlib import Path
from typing import Any


@dataclass(frozen=True)
class Theme:
    title: str = "Assembly Manual"
    lang: str = "en"
    ink: str = "#22182C"
    gold: str = "#FFB703"
    blue: str = "#0077E6"
    red: str = "#D7263D"
    green: str = "#00A859"
    line: str = "#DDD8D0"
    bg: str = "#F1EEE8"
    tray_bg: str = "#EAF3FC"
    font_family: str = "Sora,system-ui,sans-serif"
    font_link: str = (
        "https://fonts.googleapis.com/css2?family=Sora:wght@600;700;800&display=swap"
    )
    brand_svg: str = ""
    storage_key: str = "assembly_manual_done"
    labels: dict[str, str] = field(default_factory=dict)

    def label(self, key: str) -> str:
        defaults_en = {
            "steps": "steps",
            "tools": "Tools",
            "stops": "Stop here first",
            "start": "Start building",
            "parts_nav": "Parts",
            "manual_nav": "Manual",
            "done": "Done",
            "left": "left",
            "right": "right",
            "left_right": "left + right",
            "per_side": "per side",
        }
        defaults_de = {
            "steps": "Schritte",
            "tools": "Werkzeug",
            "stops": "Hier noch anhalten",
            "start": "Los geht’s",
            "parts_nav": "Teile",
            "manual_nav": "Bauanleitung",
            "done": "Fertig",
            "left": "links",
            "right": "rechts",
            "left_right": "links + rechts",
            "per_side": "je Seite",
        }
        base = defaults_de if self.lang.startswith("de") else defaults_en
        return self.labels.get(key, base[key])


def icon(kind: str, theme: Theme | None = None) -> str:
    t = theme or Theme()
    shapes = {
        "stop": (
            f'<path d="M15 3H33L45 15V33L33 45H15L3 33V15Z" fill="{t.red}"/>'
            '<path d="M24 12V27M24 34V36" stroke="#fff" stroke-width="5" '
            'stroke-linecap="round"/>'
        ),
        "heat": (
            f'<path d="M24 3L46 43H2Z" fill="{t.gold}" stroke="{t.ink}" '
            'stroke-width="3" stroke-linejoin="round"/>'
            f'<path d="M17 36C13 31 21 28 17 22M25 36C21 31 29 28 25 20'
            f'M33 36C29 31 35 29 32 25" stroke="{t.ink}" stroke-width="3" fill="none"/>'
        ),
        "battery": (
            f'<rect x="4" y="13" width="36" height="24" rx="4" fill="#fff" '
            f'stroke="{t.red}" stroke-width="4"/>'
            f'<path d="M43 20V30" stroke="{t.red}" stroke-width="5"/>'
            f'<path d="M12 25H20M16 21V29M26 25H34" stroke="{t.ink}" stroke-width="3"/>'
            f'<path d="M5 45L43 5" stroke="{t.red}" stroke-width="5"/>'
        ),
        "info": (
            f'<circle cx="24" cy="24" r="21" fill="{t.blue}"/>'
            '<path d="M24 22V35M24 13V14" stroke="#fff" stroke-width="5" '
            'stroke-linecap="round"/>'
        ),
    }
    if kind not in shapes:
        raise ValueError(f"Unknown icon kind: {kind!r}")
    return (
        f'<svg class="icon" viewBox="0 0 48 48" aria-hidden="true">{shapes[kind]}</svg>'
    )


def frame_shown(frame: tuple[Any, ...]) -> dict[str, int]:
    return frame[2] if len(frame) > 2 else {}


def lint_steps(
    steps: list[dict[str, Any]],
    step_parts_fn: Callable[[dict[str, Any]], list[tuple[str, int]]],
    *,
    caption_max_words: int = 6,
    note_max_words: int = 8,
    fastener_prefixes: tuple[str, ...] = ("H",),
    bom_step_refs: list[tuple[str, str]] | None = None,
) -> list[str]:
    """Verify word budgets, BOM step coverage, and exact fastener parity per step."""
    issues: list[str] = []
    known = {str(s["num"]) for s in steps}
    for pn, step_num in bom_step_refs or []:
        if str(step_num) not in known:
            issues.append(f"{pn}: unknown step {step_num}")

    for s in steps:
        where = f"step {s['num']}"
        texts: list[tuple[str, int]] = [
            (f[1], caption_max_words) for f in s.get("frames", [])
        ]
        texts += [(text, note_max_words) for _, text in s.get("warn", [])]
        if "stop" in s:
            texts.append((s["stop"], note_max_words))
        for text, limit in texts:
            if len(text.split()) > limit:
                issues.append(f"{where}: more than {limit} words in {text!r}")

        need = {
            pn: qty
            for pn, qty in step_parts_fn(s)
            if any(pn.startswith(pfx) for pfx in fastener_prefixes)
        }
        drawn: dict[str, int] = {}
        repeat = int(s.get("times", 1))
        for frame in s.get("frames", []):
            for pn, qty in frame_shown(frame).items():
                drawn[pn] = drawn.get(pn, 0) + qty * repeat
        if need != drawn:
            issues.append(f"{where}: BOM has {need}, frames show {drawn}")
    return issues


def validate_pages(pages: dict[str, str], out_dir: Path) -> list[str]:
    """Check duplicate HTML IDs, missing local images, and dead #anchor links."""
    issues: list[str] = []
    ids = {name: re.findall(r' id="([^"]+)"', html) for name, html in pages.items()}
    for name, html in pages.items():
        if len(set(ids[name])) != len(ids[name]):
            issues.append(f"{name}: duplicate HTML ids")
        for src in sorted(set(re.findall(r'(?:src|href)="(img/[^"]+)"', html))):
            if not (out_dir / src).is_file():
                issues.append(f"{name}: missing {src}")
        for target, key in re.findall(r'href="([a-zA-Z0-9._-]*)#([^"]+)"', html):
            dest = target or name
            if dest not in ids or (key not in ids[dest] and key != "top"):
                issues.append(f"{name}: dead link {target}#{key}")
    return issues


def check_or_write(
    pages: dict[str, str], out_dir: Path, *, check_only: bool = False
) -> list[str]:
    """Validate and either write pages or assert they match disk (`--check`)."""
    issues = validate_pages(pages, out_dir)
    if issues:
        return issues
    for name, html in pages.items():
        path = out_dir / name
        if check_only:
            if not path.is_file() or path.read_text(encoding="utf-8") != html:
                issues.append(f"outdated {path}")
        else:
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_text(html, encoding="utf-8")
    return issues


def base_style(theme: Theme) -> str:
    return f"""
:root{{--ink:{theme.ink};--gold:{theme.gold};--blue:{theme.blue};--red:{theme.red};--green:{theme.green};--line:{theme.line};--bg:{theme.bg};--tray:{theme.tray_bg}}}
*{{box-sizing:border-box}}
body{{margin:0;background:var(--bg);color:var(--ink);font:18px/1.35 {theme.font_family};-webkit-print-color-adjust:exact;print-color-adjust:exact}}
a{{color:inherit}} img,svg{{display:block;max-width:100%}} ul{{list-style:none;margin:0;padding:0}} p{{margin:0}}
.bar{{position:sticky;top:0;z-index:5;display:flex;align-items:center;gap:20px;padding:10px 20px;background:#fff;border-bottom:3px solid var(--ink)}}
.bar svg{{height:26px;width:auto}} .bar nav{{display:flex;gap:6px;flex:1;overflow-x:auto}} .bar a{{white-space:nowrap;text-decoration:none;font-weight:700;font-size:15px;padding:6px 10px}}
.bar output{{font-weight:800;white-space:nowrap}}
main{{max-width:1180px;margin:0 auto;padding:20px}}
.cover,.step,.sheet{{background:#fff;border-radius:20px;padding:28px;margin:0 0 24px;scroll-margin-top:70px}}
.cover{{display:grid;grid-template-columns:1fr 1fr;gap:28px;align-items:center}}
.cover h1{{font-size:clamp(38px,6vw,68px);line-height:1;margin:0 0 6px;letter-spacing:-.03em}}
.cover>img{{width:100%;max-height:800px;object-fit:contain}}
.cover h2{{font-size:18px;margin:22px 0 8px}}
.kit{{display:flex;flex-wrap:wrap;gap:10px}} .kit li{{width:104px;text-align:center;font-size:13px;font-weight:700}} .kit svg{{width:72px;height:72px;margin:0 auto 4px}}
.go{{display:inline-block;margin-top:24px;background:var(--gold);padding:14px 26px;border-radius:40px;font-weight:800;text-decoration:none}}
.halts a{{display:flex;align-items:center;gap:10px;padding:5px 0;text-decoration:none;font-size:16px;font-weight:600}}
.icon{{width:38px;height:38px;flex:none}}
.chapter{{font-size:40px;margin:44px 0 16px;letter-spacing:-.02em}}
.step{{position:relative}} .step.halt{{box-shadow:inset 0 0 0 5px var(--red)}}
.step header{{display:flex;align-items:center;gap:20px;margin-bottom:14px}}
.step header strong{{font-size:76px;line-height:1;font-weight:800;letter-spacing:-.04em}} .step h3{{font-size:24px;margin:0;flex:1}}
.twice{{background:var(--gold);border-radius:14px;padding:6px 14px;font-size:32px;line-height:1;text-align:center}} .twice small{{display:block;font-size:12px;margin-top:3px}} .twice.blue{{background:var(--blue);color:#fff}}
.stop{{display:flex;align-items:center;gap:12px;background:var(--red);color:#fff;font-weight:800;font-size:21px;padding:10px 16px;border-radius:12px;margin-bottom:14px}} .stop .icon path:first-child{{stroke:#fff;stroke-width:3}}
.parts{{display:inline-flex;flex-wrap:wrap;gap:6px 18px;border:3px solid var(--ink);border-radius:14px;padding:12px 16px;margin-bottom:18px;background:var(--tray)}}
.parts li{{display:grid;grid-template-columns:auto auto;column-gap:6px;align-items:end;justify-content:start}} .parts a{{grid-column:1/3}} .parts img{{width:104px;height:84px;object-fit:contain;mix-blend-mode:multiply}}
.parts i{{display:flex;align-items:center;justify-content:center;width:104px;height:84px;font:700 13px/1.2 {theme.font_family};text-align:center;overflow-wrap:anywhere}}
.parts b{{font-size:24px;line-height:1;align-self:start}} .parts span{{font-size:12px;line-height:1.25;font-weight:600;color:#5A4F64}}
.frames{{display:grid;grid-template-columns:1fr 1fr;gap:18px}} .frames.c1{{grid-template-columns:1fr}} .frames.c1 :is(figure>img,figure>svg){{height:min(620px,72vw)}}
.frames.c3 figure:first-child,.frames.c5 figure:first-child{{grid-column:1/3}}
figure{{position:relative;margin:0;border:2px solid var(--line);border-radius:14px;overflow:hidden;background:#fff}}
figure>img,figure>svg{{width:100%;height:min(410px,60vw);object-fit:contain;cursor:zoom-in;padding:6px}}
figcaption{{padding:10px 16px 14px;font-weight:700;font-size:19px;text-align:center}}
.n{{position:absolute;left:10px;top:10px;z-index:1;width:42px;height:42px;border-radius:50%;background:var(--ink);color:#fff;font-weight:800;font-size:22px;display:grid;place-items:center}}
.use{{position:absolute;right:10px;top:10px;z-index:1;display:flex;align-items:center;background:var(--tray);border:2px solid var(--ink);border-radius:10px;padding:2px 10px 2px 2px;font-weight:800;font-size:22px}} .use~.use{{top:72px}} .use~.use~.use{{top:134px}} .use img{{width:64px;height:50px;object-fit:contain;mix-blend-mode:multiply}}
.step footer{{display:flex;flex-wrap:wrap;gap:12px 22px;align-items:center;margin-top:18px}}
.warn{{display:flex;flex-wrap:wrap;gap:8px 22px}} .warn li{{display:flex;align-items:center;gap:10px;font-weight:700;font-size:17px}}
.tools{{display:flex;gap:6px;flex-wrap:wrap}} .tools span{{border:2px solid var(--ink);border-radius:8px;padding:3px 10px;font-size:14px;font-weight:700}}
.done{{margin-left:auto;display:flex;gap:18px}} .done label{{display:flex;align-items:center;gap:8px;font-weight:700;font-size:16px;cursor:pointer}} .done input{{width:30px;height:30px;accent-color:var(--green)}}
dialog{{border:0;border-radius:16px;padding:12px;max-width:96vw;max-height:96vh;background:#fff}} dialog::backdrop{{background:#22182Ccc}} dialog :is(img,svg){{width:min(92vw,1200px);height:88vh;object-fit:contain}}
@media(max-width:700px){{main{{padding:10px}}.cover,.step,.sheet{{padding:16px;border-radius:14px}}.cover,.frames{{grid-template-columns:1fr}}.frames figure:first-child{{grid-column:auto!important}}.cover>img{{order:-1;max-height:60vh}}
 .step header strong{{font-size:58px}}.step h3{{font-size:19px}}.step header{{gap:12px}}.frames :is(figure>img,figure>svg){{height:74vw!important}}.bar nav{{display:none}}.bar{{justify-content:space-between}}}}
@media print{{@page{{size:A4;margin:9mm}}body{{background:#fff;font-size:12pt}}.bar,.done,.go,.chapter{{display:none}}main{{max-width:none;padding:0}}
 .cover,.step{{height:277mm;margin:0;padding:0;border-radius:0;break-after:page;break-inside:avoid;overflow:hidden}}.step{{display:flex;flex-direction:column}}.step.halt{{box-shadow:none}}.parts{{align-self:flex-start}}
 .step:last-of-type{{break-after:auto}}.frames{{flex:1;min-height:0;grid-auto-rows:minmax(0,1fr)}}.frames.c2:not(.tall){{grid-template-columns:1fr}}figure{{display:flex;flex-direction:column;min-height:0}}figure>img,figure>svg,.frames.c1 :is(figure>img,figure>svg){{flex:1;min-height:0;height:0}}}}
"""


def manual_script(theme: Theme) -> str:
    return f"""
const KEY={theme.storage_key!r},boxes=[...document.querySelectorAll('.done input')],steps=[...document.querySelectorAll('.step')];
let done;try{{done=new Set(JSON.parse(localStorage.getItem(KEY)||'[]'))}}catch{{done=new Set()}}
function sync(){{boxes.forEach(b=>b.checked=done.has(b.dataset.key));
 const open=steps.filter(s=>[...s.querySelectorAll('.done input')].some(b=>!b.checked));
 document.querySelector('output').textContent=(steps.length-open.length)+' / '+steps.length;
 if(open.length)document.querySelector('.go').href='#'+open[0].id}}
boxes.forEach(b=>b.onchange=()=>{{b.checked?done.add(b.dataset.key):done.delete(b.dataset.key);try{{localStorage.setItem(KEY,JSON.stringify([...done]))}}catch{{}}sync()}});sync();
const zoom=document.querySelector('dialog');
document.querySelectorAll('figure>img,figure>svg').forEach(e=>{{e.tabIndex=0;e.onclick=()=>{{const c=e.cloneNode(true);c.removeAttribute('tabindex');zoom.replaceChildren(c);zoom.showModal()}};e.onkeydown=k=>{{if(k.key==='Enter')e.onclick()}}}});
zoom.onclick=()=>zoom.close();
addEventListener('beforeprint',()=>document.querySelectorAll('img').forEach(i=>i.loading='eager'));
"""


def wrap_page(title: str, style: str, body: str, theme: Theme) -> str:
    font_tag = (
        f'<link href="{escape(theme.font_link)}" rel="stylesheet">'
        if theme.font_link
        else ""
    )
    return (
        f'<!DOCTYPE html>\n<html lang="{escape(theme.lang)}"><head>'
        f'<meta charset="utf-8">'
        f'<meta name="viewport" content="width=device-width,initial-scale=1">'
        f"<title>{escape(title)}</title>{font_tag}<style>{style}</style>"
        f"</head><body>{body}</body></html>\n"
    )


def render_step_card(
    step: dict[str, Any],
    *,
    parts: list[tuple[str, int]],
    part_name_fn: Callable[[str], str],
    part_image_fn: Callable[[str], str | None],
    drivers: dict[str, str] | None = None,
    mirrored: bool = False,
    theme: Theme | None = None,
) -> str:
    t = theme or Theme()
    num = str(step["num"])
    drivers = drivers or {}
    notes = step.get("notes", {})

    def _pic(source: str, label: str) -> str:
        if source.startswith("<svg"):
            return source
        return f'<img src="img/{source}.png" alt="{escape(label)}" loading="lazy">'

    part_items = []
    for pn, qty in parts:
        src = part_image_fn(pn)
        name = part_name_fn(pn)
        thumb = f'<img src="{escape(src)}" alt="">' if src else f"<i>{escape(name)}</i>"
        extra = f"<br>{escape(notes[pn])}" if pn in notes else ""
        part_items.append(
            f'<li><a href="parts.html#{escape(pn)}">{thumb}</a>'
            f"<b>{qty}×</b><span>{escape(pn)}{extra}</span></li>"
        )

    tools = dict.fromkeys(
        [drivers[pn] for f in step["frames"] for pn in frame_shown(f) if pn in drivers]
        + list(step.get("tools", []))
    )
    tool_row = (
        f'<p class="tools">{"".join(f"<span>{escape(x)}</span>" for x in tools)}</p>'
        if tools
        else ""
    )

    frames_html = []
    for i, frame in enumerate(step["frames"], 1):
        badges = "".join(
            f'<span class="use"><img src="{escape(part_image_fn(pn) or "")}" '
            f'alt="{escape(pn)}">{qty}×</span>'
            for pn, qty in frame_shown(frame).items()
        )
        frames_html.append(
            f'<figure><span class="n">{i}</span>{_pic(frame[0], frame[1])}'
            f"{badges}<figcaption>{escape(frame[1])}</figcaption></figure>"
        )

    stop_html = (
        f'<p class="stop">{icon("stop", t)}{escape(step["stop"])}</p>'
        if "stop" in step
        else ""
    )
    warn_html = "".join(
        f"<li>{icon(k, t)}{escape(txt)}</li>" for k, txt in step.get("warn", [])
    )
    repeat = (
        f'<b class="twice">2×<small>{escape(t.label("left_right"))}</small></b>'
        if mirrored
        else ""
    )
    if step.get("times"):
        repeat += (
            f'<b class="twice blue">{step["times"]}×'
            f"<small>{escape(t.label('per_side'))}</small></b>"
        )
    sides = (t.label("left"), t.label("right")) if mirrored else ("",)
    checks = "".join(
        f'<label><input type="checkbox" data-key="{escape(num)}{side[:1]}">'
        f"{escape(side or t.label('done'))}</label>"
        for side in sides
    )
    count = len(step["frames"])
    tall = " tall" if step["frames"] and step["frames"][0][0].startswith("<svg") else ""
    parts_ul = f'<ul class="parts">{"".join(part_items)}</ul>' if part_items else ""
    warn_ul = f'<ul class="warn">{warn_html}</ul>' if warn_html else ""
    return (
        f'<article class="step{" halt" if stop_html else ""}" id="step-{escape(num)}">'
        f"<header><strong>{escape(num)}</strong><h3>{escape(step['title'])}</h3>"
        f"{repeat}</header>{stop_html}{parts_ul}"
        f'<div class="frames c{count}{tall}">{"".join(frames_html)}</div>'
        f'<footer>{warn_ul}{tool_row}<div class="done">{checks}</div></footer>'
        f"</article>"
    )


def _selftest() -> None:
    theme = Theme(title="Demo", lang="en")
    steps = [
        {
            "num": "1",
            "chapter": "base",
            "title": "Mount bracket",
            "frames": [("frame_1", "Insert two bolts", {"H01": 2})],
            "warn": [("info", "Tighten evenly")],
        }
    ]
    assert lint_steps(steps, lambda _: [("P01", 1), ("H01", 2)]) == []
    bad_words = lint_steps(
        [{"num": "1", "frames": [("f", "one two three four five six seven")]}],
        lambda _: [],
    )
    assert any("more than 6 words" in e for e in bad_words)
    bad_qty = lint_steps(steps, lambda _: [("H01", 4)])
    assert any("BOM has" in e for e in bad_qty)

    card = render_step_card(
        steps[0],
        parts=[("P01", 1), ("H01", 2)],
        part_name_fn=lambda pn: f"Part {pn}",
        part_image_fn=lambda pn: f"img/thumb_{pn}.png",
        drivers={"H01": "Hex 2.5"},
        theme=theme,
    )
    html = wrap_page("Demo", base_style(theme), f"<main>{card}</main>", theme)
    with tempfile.TemporaryDirectory() as tmp:
        out = Path(tmp)
        (out / "img").mkdir()
        for name in ("frame_1.png", "thumb_P01.png", "thumb_H01.png"):
            (out / "img" / name).write_bytes(b"png")
        pages = {
            "index.html": html,
            "parts.html": '<div id="P01"></div><div id="H01"></div>',
        }
        assert check_or_write(pages, out, check_only=False) == []
        assert check_or_write(pages, out, check_only=True) == []
        (out / "index.html").write_text("stale", encoding="utf-8")
        assert any("outdated" in e for e in check_or_write(pages, out, check_only=True))
    print("manual_kit selftest: PASS")


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--selftest", action="store_true", help="run unit tests")
    args = parser.parse_args(argv)
    if args.selftest:
        _selftest()
        return 0
    parser.print_help()
    return 0


if __name__ == "__main__":
    sys.exit(main())
