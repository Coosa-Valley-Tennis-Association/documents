# documents

Website proposals, design samples, logo concepts and past versions of cvta.us for the Coosa Valley Tennis Association.
Everything under `docs/` is published with GitHub Pages at <http://github.cvta.us/>.

## Layout

| Path | What it holds |
|---|---|
| `docs/index.html` | Homepage: Proposals, Samples, Logo Concepts, Previous Websites, Other Pages |
| `docs/assets/site.css` | Shared styles matching the current cvta.us (blue #049ada, green #61ce70, Josefin Sans + Roboto) |
| `docs/samples/` | Website mockups (`courtbook.html`, `modernized-concept.html`) and their images |
| `docs/logos/` | Logo images, one folder per group |
| `docs/history/` | Homepage screenshots of earlier cvta.us designs |
| `docs/logos.html` | Logo gallery, **generated** from `docs/logos/` |
| `docs/sample1.html`, `docs/sample2.html` | Redirects from the old sample URLs |

## Adding logos

1. Put the image in a group folder under `docs/logos/`, or create a new folder.
   Name it `NN-name` (for example `07-clay-court/01-crest.webp`). The number sets the order and is left out of captions.
2. In a new group, optionally add `_about.txt`: the group title on line 1, then a description.
3. Run `python tools/build_logos.py`. It rewrites `docs/logos.html` and the logo strip on the homepage.

Keep images web-sized (about 1600px on the long side; WebP or PNG).

## Adding samples, proposals or other pages

Put the file in `docs/samples/`, `docs/proposals/` or `docs/pages/`. Then add a card for it to the matching section of `docs/index.html`; copy an existing `.card` block.
For a sample preview image, save a 960px-wide screenshot as `docs/samples/images/<name>-preview.webp`.

## Screenshots of earlier sites

The Wayback Machine is slow and often misses stylesheets when you screenshot it directly.
`tools/wayback_snapshot.py` downloads an archived homepage with its stylesheets and images into a local folder, ready to screenshot:

    python tools/wayback_snapshot.py 20160215210255 out/2016

Find snapshot timestamps with `https://web.archive.org/cdx/search/cdx?url=cvta.us/&fl=timestamp&collapse=timestamp:6`.
