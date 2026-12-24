"""An electronic book as an installable offline web app (opensiddur-processor#423, step 5).

The one-file book is the download: it works from email or a USB stick, with no host. A book
whose settings say `electronic.pwa: true` is also published as a small web site, one folder per
book, that a reader can open from a link, install on the home screen and read offline:

- `index.html`: the one-file book itself, with a manifest link, an icon, and a script that
  registers the service worker, asks the browser to keep its storage, and offers a new edition
  when one is published ("A new edition is available: reload"), never reloading by itself;
- the fonts the book names, compressed, and their licences (app_fonts.py);
- `manifest.webmanifest`, the icons, and `sw.js`, which keeps the folder's files in a cache
  named for the edition (the release tag) and answers from it first, offline or not.

The page is the book unchanged, so a book in parts (`electronic.layout: parts`) builds its parts
on the device as it does from a file. `write_index` writes the landing page, on which
readers choose a book of the site and learn how to install it.

    python -m opensiddur.exporter.html.pwa book.html site/<project>/<variant> --tag v20270115
    python -m opensiddur.exporter.html.pwa --index site
"""

from __future__ import annotations

import argparse
import html
import json
import re
import sys
from collections.abc import Sequence
from dataclasses import dataclass
from pathlib import Path

from PIL import Image, ImageDraw

from opensiddur.exporter.html.app_fonts import FONT_LICENCES, AppFont, write_fonts
from opensiddur.exporter.notices import OPEN_SIDDUR_LOGO

#: The files the service worker keeps, beside itself and the book's fonts.
#: The book itself is kept once, as the folder ("./"), however it is asked for.
FILES = ("./", "manifest.webmanifest", "icon-192.png", "icon-512.png")
BACKGROUND = "#1f3a5f"
FOREGROUND = "#f4efe3"

_TITLE = re.compile(r"<title>(.*?)</title>", re.S)

SERVICE_WORKER = """// The offline copy of one electronic book (opensiddur-processor#423).
// Its files are kept in a cache named for the edition; a new edition waits until the reader
// asks for it (the page posts "update"), so a book never changes under its reader mid-service.
"use strict";
var EDITION = @@EDITION@@;
var CACHE = "opensiddur-book-" + EDITION;
var FILES = @@FILES@@;

self.addEventListener("install", function (event) {
  event.waitUntil(caches.open(CACHE).then(function (cache) { return cache.addAll(FILES); }));
});

self.addEventListener("activate", function (event) {
  event.waitUntil(caches.keys().then(function (names) {
    return Promise.all(names.filter(function (name) {
      return name.indexOf("opensiddur-book-") === 0 && name !== CACHE;
    }).map(function (name) { return caches.delete(name); }));
  }).then(function () { return self.clients.claim(); }));
});

self.addEventListener("message", function (event) {
  if (event.data === "update") self.skipWaiting();
});

self.addEventListener("fetch", function (event) {
  if (event.request.method !== "GET") return;
  event.respondWith(caches.open(CACHE).then(function (cache) {
    return cache.match(event.request, { ignoreSearch: true }).then(function (hit) {
      // However the book itself is asked for (index.html, say), it is kept as the folder.
      return hit || (event.request.mode === "navigate" ? cache.match("./") : undefined);
    }).then(function (hit) {
      return hit || fetch(event.request);
    });
  }));
});
"""

REGISTER = """<div id="os-edition" class="os-edition" hidden role="status">
<span>A new edition of this book is available.</span>
<button type="button" id="os-edition-reload">Reload</button>
</div>
<style>
.os-edition{position:fixed;inset:auto 0.5rem 0.5rem auto;z-index:20;display:flex;gap:0.5rem;
align-items:center;padding:0.5rem 0.75rem;background:#1f3a5f;color:#f4efe3;border-radius:0.4rem;
font:0.9rem/1.3 system-ui,sans-serif;box-shadow:0 1px 4px rgba(0,0,0,0.3)}
.os-edition[hidden]{display:none}
.os-edition button{font:inherit}
@media print{.os-edition{display:none}}
</style>
<script>
// @license magnet:?xt=urn:btih:0ef1b8170b3b615170ff270def6427c317705f85&dn=lgpl-3.0.txt LGPL-3.0
// The book as an installable offline web app (pwa.py): keep it offline, and offer a new
// edition when one is published, without reloading by itself.
(function () {
  "use strict";
  if (!("serviceWorker" in navigator) || location.protocol === "file:") return;
  if (navigator.storage && navigator.storage.persist) navigator.storage.persist();
  var notice = document.getElementById("os-edition");
  // Reload only when the reader asked for the new edition, not when the first one takes over.
  var asked = false;
  function offer(worker) {
    notice.hidden = false;
    document.getElementById("os-edition-reload").onclick = function () {
      asked = true;
      worker.postMessage("update");
    };
  }
  navigator.serviceWorker.addEventListener("controllerchange", function () {
    if (!asked) return;
    asked = false;
    location.reload();
  });
  navigator.serviceWorker.register("sw.js").then(function (registration) {
    // The first edition installs quietly; a later one waits for the reader.
    if (registration.waiting && navigator.serviceWorker.controller) offer(registration.waiting);
    registration.addEventListener("updatefound", function () {
      var worker = registration.installing;
      worker.addEventListener("statechange", function () {
        if (worker.state === "installed" && navigator.serviceWorker.controller) offer(worker);
      });
    });
    // A reader who keeps the book open for days still hears of a new edition.
    setInterval(function () { registration.update(); }, 6 * 60 * 60 * 1000);
  });
})();
// @license-end
</script>
"""


FONT_NOTICE = (
    f'<p>This app carries its own fonts, <a href="{FONT_LICENCES}" target="_blank" '
    'rel="license">under these licenses</a>.</p>\n'
)


def book_title(page: str) -> str:
    match = _TITLE.search(page)
    return html.unescape(match.group(1)).strip() if match else "Open Siddur"


def app_page(page: str, title: str, fonts: Sequence[AppFont] = ()) -> str:
    """The one-file book, with what makes it an installable app."""
    head = (
        '<link rel="manifest" href="manifest.webmanifest">\n'
        '<link rel="icon" href="icon-192.png" type="image/png">\n'
        '<link rel="apple-touch-icon" href="icon-192.png">\n'
        f'<meta name="theme-color" content="{BACKGROUND}">\n'
        f'<meta name="apple-mobile-web-app-title" content="{html.escape(title)}">\n'
    )
    if fonts:
        rules = "\n".join(font.rule for font in fonts).replace("<", "\\3c ")
        head += f"<style>\n{rules}\n</style>\n"
    at = page.find("</head>")
    end = page.rfind("</body>")
    if at < 0 or end < 0:
        raise ValueError("not an electronic book: no </head> or </body>")
    body = page[at:end]
    about = body.rfind("</footer>")
    if fonts and about >= 0:
        # The end of the book's colophon.
        body = body[:about] + FONT_NOTICE + body[about:]
    return page[:at] + head + body + REGISTER + page[end:]


def manifest(title: str, short_name: str, description: str) -> dict:
    return {
        "name": title,
        "short_name": short_name,
        "description": description,
        "start_url": "./",
        "scope": "./",
        "display": "standalone",
        "background_color": BACKGROUND,
        "theme_color": BACKGROUND,
        "icons": [
            {
                "src": f"icon-{size}.png",
                "sizes": f"{size}x{size}",
                "type": "image/png",
                "purpose": "any maskable",
            }
            for size in (192, 512)
        ],
    }


def icon(size: int) -> Image.Image:
    """An open book on the book's colour, inside the safe zone a maskable icon keeps."""
    image = Image.new("RGB", (size, size), BACKGROUND)
    draw = ImageDraw.Draw(image)
    u = size / 100
    for side in (-1, 1):
        # Each page: from the spine out, its top edge rising to the outer corner.
        spine, outer = 50, 50 + side * 28
        draw.polygon(
            [
                (spine * u, 36 * u),
                (outer * u, 30 * u),
                (outer * u, 66 * u),
                (spine * u, 72 * u),
            ],
            fill=FOREGROUND,
        )
        for line in range(4):
            y = 40 + line * 7
            draw.line(
                [
                    ((spine + side * 6) * u, (y + 0.5) * u),
                    ((outer - side * 5) * u, (y - 4) * u),
                ],
                fill=BACKGROUND,
                width=max(1, round(1.6 * u)),
            )
    draw.line(
        [(50 * u, 36 * u), (50 * u, 72 * u)], fill=BACKGROUND, width=max(1, round(u))
    )
    return image


def write_site(
    book: Path,
    directory: Path,
    edition: str,
    short_name: str | None = None,
    description: str = "",
) -> Path:
    """Write the folder that publishes one book as an app; return its index.html."""
    page = book.read_text(encoding="utf-8")
    title = book_title(page)
    directory.mkdir(parents=True, exist_ok=True)
    fonts = write_fonts(page, directory)
    files = [*FILES, *(font.filename for font in fonts)]
    if fonts:
        files.append(FONT_LICENCES)
    index = directory / "index.html"
    index.write_text(app_page(page, title, fonts), encoding="utf-8")
    (directory / "manifest.webmanifest").write_text(
        json.dumps(
            manifest(title, short_name or title[:30], description),
            ensure_ascii=False,
            indent=1,
        )
        + "\n",
        encoding="utf-8",
    )
    for size in (192, 512):
        icon(size).save(directory / f"icon-{size}.png", optimize=True)
    (directory / "sw.js").write_text(
        SERVICE_WORKER.replace("@@EDITION@@", json.dumps(edition)).replace(
            "@@FILES@@", json.dumps(files)
        ),
        encoding="utf-8",
    )
    return index


@dataclass
class Listed:
    path: str
    name: str
    description: str


INDEX_STYLE = """
:root{color-scheme:light dark;--paper:#fdfbf6;--ink:#1e1c18;--soft:#5d574c;--rule:#ddd5c5;
--panel:#fff;--accent:#1f3a5f;--on-accent:#f4efe3}
@media (prefers-color-scheme:dark){:root{--paper:#191815;--ink:#ece7dc;--soft:#b3ab9b;
--rule:#3b382f;--panel:#23211c;--accent:#a9c4e6;--on-accent:#14202f}}
*{box-sizing:border-box}
body{margin:0;background:var(--paper);color:var(--ink);font:1.0625rem/1.55 system-ui,sans-serif}
main,footer{max-width:46rem;margin:0 auto;padding:0 1.25rem}
header{max-width:46rem;margin:0 auto;padding:2.5rem 1.25rem 1.5rem}
header img{display:block;width:5rem;height:5rem;margin:0 0 1.25rem}
h1{margin:0 0 .5rem;font-size:2rem;line-height:1.2;text-wrap:balance}
h2{margin:2.5rem 0 1rem;font-size:1.35rem;line-height:1.3}
h3{margin:0 0 .35rem;font-size:1.2rem;line-height:1.3}
p{margin:0 0 1rem}
header p{margin:0 0 .5rem;font-size:1.15rem}
a{color:var(--accent)}
.books{list-style:none;margin:0;padding:0;display:grid;gap:1rem}
.books li{display:flex;gap:1.1rem;padding:1.25rem;border:1px solid var(--rule);
border-radius:.75rem;background:var(--panel)}
.books img{flex:none;width:4rem;height:4rem;border-radius:.9rem}
.open{display:inline-block;padding:.6rem 1.25rem;border-radius:.5rem;background:var(--accent);
color:var(--on-accent);font-weight:600;text-decoration:none}
.open:focus-visible{outline:3px solid var(--ink);outline-offset:2px}
dl{margin:0}
dt{font-weight:600}
dd{margin:0 0 1rem;color:var(--soft)}
dd b{color:var(--ink)}
footer{margin-top:2.5rem;padding-top:1.25rem;padding-bottom:3rem;border-top:1px solid var(--rule);
color:var(--soft)}
@media (max-width:30rem){header{padding-top:1.75rem}.books li{flex-direction:column}}
"""

#: How to install a book. The page is for people who want to read a book: it says nothing of
#: how the books are made, and each book is described by its settings file's `description`.
INSTALL = """<h2>Keep a book on your device</h2>
<p>Install a book to open it from its own icon, even with no internet connection. Open the
book first, then:</p>
<dl>
<dt>iPhone or iPad</dt>
<dd>In Safari, tap <b>Share</b> (in some versions it is under the <b>⋯</b> button), then
<b>Add to Home Screen</b>.</dd>
<dt>Android</dt>
<dd>In Chrome, tap the <b>⋮</b> menu, then <b>Add to Home screen</b> or
<b>Install app</b>.</dd>
<dt>Computer</dt>
<dd>In Chrome or Edge, click the install icon at the right of the address bar. In Safari on a
Mac, choose <b>File</b>, then <b>Add to Dock</b>.</dd>
</dl>
<p>Open the book once from its new icon while you are online. After that it works offline.</p>
"""

DOWNLOADS = "https://github.com/opensiddur/opensiddur-projects/blob/main/DOWNLOADS.md"


def _card(book: Listed) -> str:
    path, name = html.escape(book.path), html.escape(book.name)
    description = (
        f"<p>{html.escape(book.description)}</p>\n" if book.description else ""
    )
    return (
        f'<li><img src="{path}icon-192.png" alt="" width="64" height="64">\n'
        f"<div><h3>{name}</h3>\n{description}"
        f'<a class="open" href="{path}" aria-label="Open {name}">Open the book</a></div></li>'
    )


def write_index(site: Path, title: str = "Open Siddur books") -> Path:
    """The landing page of a site, for readers: every book folder under it, by its manifest."""
    books = []
    for found in sorted(site.glob("**/manifest.webmanifest")):
        data = json.loads(found.read_text(encoding="utf-8"))
        books.append(
            Listed(
                found.parent.relative_to(site).as_posix() + "/",
                data.get("name", ""),
                data.get("description", ""),
            )
        )
    with Image.open(OPEN_SIDDUR_LOGO) as logo:
        logo.resize((240, 240)).save(site / "logo.png", optimize=True)
    cards = "\n".join(_card(book) for book in books)
    summary = (
        "Free, adaptive Jewish prayer books to read on your phone, tablet or computer."
    )
    page = f"""<!DOCTYPE html>
<html lang="en">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>{html.escape(title)}</title>
<meta name="description" content="{summary}">
<link rel="icon" href="logo.png" type="image/png">
<style>{INDEX_STYLE}</style>
</head>
<body>
<header>
<img src="logo.png" alt="" width="80" height="80">
<h1>{html.escape(title)}</h1>
<p>{summary}</p>
<p>Set your location, and a book shows the prayers for today, or for any day you choose. No
account is needed.</p>
</header>
<main>
<h2>Choose a book</h2>
<ul class="books">
{cards}
</ul>
{INSTALL}</main>
<footer>
<p>Would you rather print a book or save it as a file? See
<a href="{DOWNLOADS}">all of the books to download</a> from the
<a href="https://opensiddur.org">Open Siddur Project</a>.</p>
</footer>
</body>
</html>
"""
    out = site / "index.html"
    out.write_text(page, encoding="utf-8")
    return out


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(
        description="Publish an electronic book as an installable offline web app."
    )
    parser.add_argument(
        "book", nargs="?", type=Path, help="the electronic book (.html)"
    )
    parser.add_argument("directory", type=Path, help="the folder to write")
    parser.add_argument(
        "--tag", help="the edition (release tag) the offline copy is kept by"
    )
    parser.add_argument("--short-name", help="the name under the home-screen icon")
    parser.add_argument("--description", default="", help="the book's description")
    parser.add_argument(
        "--index",
        action="store_true",
        help="write the landing page of a site folder (DIRECTORY) instead",
    )
    args = parser.parse_args(argv)
    if args.index:
        print(f"Landing page written to: {write_index(args.directory)}")
        return 0
    if args.book is None or not args.tag:
        parser.error("a book and --tag are needed, unless --index")
    index = write_site(
        args.book, args.directory, args.tag, args.short_name, args.description
    )
    print(f"Web app written to: {index.parent}")
    return 0


if __name__ == "__main__":  # pragma: no cover
    sys.exit(main())
