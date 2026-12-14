#!/usr/bin/env python3
"""Build the Notes from the Den section of thegrowthden.com.

Add a new issue by dropping a Markdown file into notes/_src/ named
YYYY-MM-DD-some-slug.md with this front matter:

    ---
    title: The issue title
    date: 2026-09-15
    slug: some-slug            (optional, defaults to the file name minus the date)
    description: One or two plain sentences about the issue.
    ---

then run:  python3 scripts/build_notes.py

It renders notes/<slug>/index.html for every issue, the /notes-from-the-den/
listing (notes plus the Straight answers list), a stub at /notes/ that forwards
to it, the /labs/ page, the
sitemap and the Notes section of llms.txt. No dependencies beyond Python 3
(Pillow, when it is installed, makes the small cover pictures for the Notes listing).

To add a Lab build to /labs/, add a line to LABS below and run the script.
"""
import datetime as dt
import html
import json
import pathlib
import re
from urllib.parse import urlparse

ROOT = pathlib.Path(__file__).resolve().parent.parent
SRC = ROOT / "notes" / "_src"
SITE = "https://thegrowthden.com"
CAL = "https://calendar.app.google/dy8683mNDXyWAkPo9"
SEAT_PAGES = ["fractional-growth-strategy", "fractional-head-of-creative",
              "meta-media-buyer", "marketing-team-builder", "interim-head-of-marketing"]
GTM = """<script>window.dataLayer=window.dataLayer||[];(function(){var done=false;function go(){if(done)return;done=true;window.dataLayer.push({'gtm.start':new Date().getTime(),event:'gtm.js'});var j=document.createElement('script');j.async=true;j.src='https://www.googletagmanager.com/gtm.js?id=GTM-TR4S2MZM';document.head.appendChild(j);}if(document.readyState==='complete'){go();}else{window.addEventListener('load',function(){setTimeout(go,0);});}['scroll','keydown','pointerdown','touchstart'].forEach(function(e){window.addEventListener(e,go,{once:true,passive:true});});})();</script>"""


# ---------- markdown (small, dependency-free) ----------
def inline(text):
    t = html.escape(text, quote=False)
    t = re.sub(r"!\[([^\]]*)\]\(((?:https?://|/)[^)\s]+)\)", r'<img src="\2" alt="\1" loading="lazy" />', t)
    t = re.sub(r"\[([^\]]+)\]\(((?:https?://|/)[^)\s]+)\)", r'<a href="\2">\1</a>', t)
    t = re.sub(r"\*\*(.+?)\*\*", r"<strong>\1</strong>", t)
    t = re.sub(r"(?<![\w*])\*(?!\s)(.+?)(?<!\s)\*(?![\w*])", r"<em>\1</em>", t)
    return t


def md_to_html(md):
    out, para, lst = [], [], None

    def flush():
        nonlocal para, lst
        if para:
            out.append("<p>" + inline(" ".join(para)) + "</p>")
            para = []
        if lst:
            tag = lst[0]
            out.append(f"<{tag}>" + "".join(f"<li>{inline(i)}</li>" for i in lst[1]) + f"</{tag}>")
            lst = None

    fence = None
    for raw in md.splitlines():
        line = raw.rstrip()
        if line.startswith("```"):
            if fence is None:
                flush()
                fence = []
            else:
                out.append('<pre class="prompt"><code>' + html.escape("\n".join(fence).strip("\n"), quote=False) + "</code></pre>")
                fence = None
            continue
        if fence is not None:
            fence.append(raw.rstrip())
            continue
        m = re.match(r"^(#{2,4})\s+(.*)", line)
        if not line.strip():
            flush()
        elif line.startswith(">"):
            flush()
            out.append("<blockquote><p>" + inline(line.lstrip("> ").strip()) + "</p></blockquote>")
        elif m:
            flush()
            lvl = len(m.group(1))
            out.append(f"<h{lvl}>{inline(m.group(2))}</h{lvl}>")
        elif re.match(r"^\s*[-*]\s+", line):
            if para:
                flush()
            if not lst or lst[0] != "ul":
                flush()
                lst = ["ul", []]
            lst[1].append(re.sub(r"^\s*[-*]\s+", "", line))
        elif re.match(r"^\s*\d+[.)]\s+", line):
            if para:
                flush()
            if not lst or lst[0] != "ol":
                flush()
                lst = ["ol", []]
            lst[1].append(re.sub(r"^\s*\d+[.)]\s+", "", line))
        else:
            if lst:
                flush()
            para.append(line.strip())
    flush()
    return "\n".join(out)


# ---------- load issues ----------
def load():
    notes = []
    for f in sorted(SRC.glob("*.md")):
        if f.name.lower().startswith("readme"):
            continue
        text = f.read_text(encoding="utf-8")
        m = re.match(r"^---\n(.*?)\n---\n(.*)$", text, re.S)
        if not m:
            raise SystemExit(f"{f.name}: missing front matter")
        meta = {}
        for line in m.group(1).splitlines():
            if ":" in line:
                k, v = line.split(":", 1)
                meta[k.strip()] = v.strip()
        for k in ("title", "date", "description"):
            if not meta.get(k):
                raise SystemExit(f"{f.name}: front matter needs '{k}'")
        dt.date.fromisoformat(meta["date"])
        meta.setdefault("updated", meta["date"])
        dt.date.fromisoformat(meta["updated"])
        meta.setdefault("slug", re.sub(r"^\d{4}-\d{2}-\d{2}-", "", f.stem))
        meta["body"] = m.group(2).strip()
        meta["file"] = str(f.relative_to(ROOT))
        rendered = meta["body"] if meta.get("format") == "html" else md_to_html(meta["body"])
        cm = re.search(r'<img[^>]*\ssrc="([^"]+)"', rendered)
        meta["cover"] = cm.group(1) if cm else None
        cam = re.search(r'<img[^>]*\salt="([^"]*)"', rendered) if cm else None
        meta["cover_alt"] = html.unescape(cam.group(1)) if cam else ""
        meta["words"] = len(re.findall(r"\w+", re.sub(r"<[^>]+>", " ", meta["body"])))
        notes.append(meta)
    notes.sort(key=lambda n: n["date"], reverse=True)
    return notes


def nice(d):
    x = dt.date.fromisoformat(d)
    return x.strftime("%B ") + str(x.day) + x.strftime(", %Y")


# ---------- page shell ----------
STYLE = """
  @font-face { font-family:'Poppins'; font-style:normal; font-weight:300; font-display:swap; src:url('/assets/fonts/poppins-latin-300-normal.woff2') format('woff2'); unicode-range:U+0000-00FF, U+0131, U+0152-0153, U+02BB-02BC, U+02C6, U+02DA, U+02DC, U+0304, U+0308, U+0329, U+2000-206F, U+20AC, U+2122, U+2191, U+2193, U+2212, U+2215, U+FEFF, U+FFFD; }
  @font-face { font-family:'Poppins'; font-style:normal; font-weight:400; font-display:swap; src:url('/assets/fonts/poppins-latin-400-normal.woff2') format('woff2'); unicode-range:U+0000-00FF, U+0131, U+0152-0153, U+02BB-02BC, U+02C6, U+02DA, U+02DC, U+0304, U+0308, U+0329, U+2000-206F, U+20AC, U+2122, U+2191, U+2193, U+2212, U+2215, U+FEFF, U+FFFD; }
  @font-face { font-family:'Poppins'; font-style:normal; font-weight:500; font-display:swap; src:url('/assets/fonts/poppins-latin-500-normal.woff2') format('woff2'); unicode-range:U+0000-00FF, U+0131, U+0152-0153, U+02BB-02BC, U+02C6, U+02DA, U+02DC, U+0304, U+0308, U+0329, U+2000-206F, U+20AC, U+2122, U+2191, U+2193, U+2212, U+2215, U+FEFF, U+FFFD; }
  @font-face { font-family:'Poppins'; font-style:normal; font-weight:600; font-display:swap; src:url('/assets/fonts/poppins-latin-600-normal.woff2') format('woff2'); unicode-range:U+0000-00FF, U+0131, U+0152-0153, U+02BB-02BC, U+02C6, U+02DA, U+02DC, U+0304, U+0308, U+0329, U+2000-206F, U+20AC, U+2122, U+2191, U+2193, U+2212, U+2215, U+FEFF, U+FFFD; }
  @font-face { font-family:'Poppins'; font-style:normal; font-weight:700; font-display:swap; src:url('/assets/fonts/poppins-latin-700-normal.woff2') format('woff2'); unicode-range:U+0000-00FF, U+0131, U+0152-0153, U+02BB-02BC, U+02C6, U+02DA, U+02DC, U+0304, U+0308, U+0329, U+2000-206F, U+20AC, U+2122, U+2191, U+2193, U+2212, U+2215, U+FEFF, U+FFFD; }
  @font-face { font-family:'Poppins'; font-style:normal; font-weight:800; font-display:swap; src:url('/assets/fonts/poppins-latin-800-normal.woff2') format('woff2'); unicode-range:U+0000-00FF, U+0131, U+0152-0153, U+02BB-02BC, U+02C6, U+02DA, U+02DC, U+0304, U+0308, U+0329, U+2000-206F, U+20AC, U+2122, U+2191, U+2193, U+2212, U+2215, U+FEFF, U+FFFD; }
  @font-face { font-family:'Poppins'; font-style:italic; font-weight:300; font-display:swap; src:url('/assets/fonts/poppins-latin-300-italic.woff2') format('woff2'); unicode-range:U+0000-00FF, U+0131, U+0152-0153, U+02BB-02BC, U+02C6, U+02DA, U+02DC, U+0304, U+0308, U+0329, U+2000-206F, U+20AC, U+2122, U+2191, U+2193, U+2212, U+2215, U+FEFF, U+FFFD; }
  @font-face { font-family:'Poppins'; font-style:italic; font-weight:400; font-display:swap; src:url('/assets/fonts/poppins-latin-400-italic.woff2') format('woff2'); unicode-range:U+0000-00FF, U+0131, U+0152-0153, U+02BB-02BC, U+02C6, U+02DA, U+02DC, U+0304, U+0308, U+0329, U+2000-206F, U+20AC, U+2122, U+2191, U+2193, U+2212, U+2215, U+FEFF, U+FFFD; }
  @font-face { font-family:'Poppins Fallback'; font-weight:100 350; src:local('Arial'), local('Helvetica Neue'), local('Roboto'); size-adjust:110%; ascent-override:95.5%; descent-override:31.8%; line-gap-override:9.1%; }
  @font-face { font-family:'Poppins Fallback'; font-weight:351 650; src:local('Arial'), local('Helvetica Neue'), local('Roboto'); size-adjust:112.7%; ascent-override:93.2%; descent-override:31.1%; line-gap-override:8.9%; }
  @font-face { font-family:'Poppins Fallback'; font-weight:651 900; src:local('Arial Bold'), local('Arial-BoldMT'), local('Helvetica Neue Bold'), local('Roboto Bold'), local('Arial'), local('Roboto'); size-adjust:109.5%; ascent-override:95.9%; descent-override:32.0%; line-gap-override:9.1%; }
  :root { --purple:#341f44; --blue:#256493; --orange:#fe7c2b; --gold:#ffc545; --cream:#fcf3d6; --ink:#1a1025; --muted:#6b5f78; --border:rgba(52,31,68,.12); }
  * { box-sizing:border-box; margin:0; padding:0; }
  body { font-family:'Poppins','Poppins Fallback',sans-serif; font-weight:300; color:var(--ink); background:var(--cream); line-height:1.75; }
  a { color:var(--blue); }
  html { scroll-padding-top:96px; }
  header { background:var(--purple); padding:18px 16px; position:sticky; top:0; z-index:100; box-shadow:0 2px 14px rgba(26,16,37,.25); }
  header .in, main, footer .in { max-width:820px; margin:0 auto; }
  header .in { display:flex; align-items:center; justify-content:space-between; gap:16px; }
  header img { height:40px; display:block; }
  header nav a { color:#fff; font-weight:500; text-decoration:none; font-size:15px; margin-left:18px; }
  header nav a.nav-cta { background:var(--orange); color:#fff; font-weight:600; padding:9px 18px; border-radius:100px; }
  header nav { display:flex; align-items:center; white-space:nowrap; }
  .hamburger { display:none; background:none; border:0; padding:8px; cursor:pointer; width:40px; height:40px; flex-direction:column; justify-content:center; gap:5px; }
  .hamburger span { display:block; height:2px; width:22px; background:#fff; border-radius:2px; transition:transform .2s, opacity .2s; }
  .hamburger[aria-expanded="true"] span:nth-child(1) { transform:translateY(7px) rotate(45deg); }
  .hamburger[aria-expanded="true"] span:nth-child(2) { opacity:0; }
  .hamburger[aria-expanded="true"] span:nth-child(3) { transform:translateY(-7px) rotate(-45deg); }
  .site-menu { display:none; }
  @media (max-width:700px) {
    header img { height:30px; }
    header nav { display:none; }
    .hamburger { display:flex; }
    .site-menu:not([hidden]) { display:flex; flex-direction:column; gap:4px; max-width:820px; margin:14px auto 0; padding-top:10px; border-top:1px solid rgba(255,255,255,.15); }
    .site-menu a { color:#fff; font-weight:500; text-decoration:none; font-size:17px; padding:10px 4px; }
    .site-menu a.nav-cta { background:var(--orange); font-weight:600; padding:12px 18px; border-radius:100px; text-align:center; margin-top:8px; }
  }
  main { padding:56px 16px 72px; }
  .tag { font-size:11px; font-weight:600; letter-spacing:.12em; text-transform:uppercase; color:var(--orange); margin-bottom:12px; }
  h1 { font-size:clamp(30px,5vw,46px); font-weight:700; color:var(--purple); line-height:1.15; margin-bottom:16px; }
  .meta { color:var(--muted); font-size:14px; margin-bottom:36px; }
  .body h2 { font-size:24px; font-weight:600; color:var(--purple); line-height:1.3; margin:44px 0 14px; }
  .body h3 { font-size:19px; font-weight:600; color:var(--purple); margin:32px 0 10px; }
  .body p { margin-bottom:18px; font-size:17px; }
  .body img { display:block; max-width:100%; height:auto; border-radius:12px; margin:8px 0 18px; }
  .body blockquote p { margin:0; }
  .body blockquote { border-left:4px solid var(--orange); padding:4px 0 4px 18px; margin:0 0 18px; font-style:italic; color:var(--purple); }
  .body blockquote cite { display:block; font-style:normal; font-size:14px; color:var(--muted); margin-top:6px; }
  .body blockquote cite a { color:var(--muted); }
  .body ul.evidence { padding-left:0; }
  .body ul.evidence li { background:#fff; border:1px solid var(--border); border-left:5px solid var(--gold); border-radius:12px; padding:12px 16px; list-style:none; margin:0 0 10px; font-size:16px; }
  .body ul.evidence li a { color:var(--blue); }
  .body pre.prompt, .body pre { position:relative; background:#fff; border:1px solid var(--border); border-left:4px solid var(--purple); border-radius:12px; padding:18px 18px 18px 20px; margin:0 0 22px; white-space:pre-wrap; word-wrap:break-word; font-family:'Poppins','Poppins Fallback',sans-serif; font-size:15px; line-height:1.65; color:var(--ink); }
  .body pre code { font-family:inherit; }
  .copy-prompt { position:absolute; top:10px; right:10px; font-family:'Poppins','Poppins Fallback',sans-serif; font-size:12px; font-weight:600; color:var(--purple); background:var(--cream); border:1px solid var(--border); border-radius:100px; padding:5px 12px; cursor:pointer; }
  .copy-prompt:hover { border-color:var(--purple); }
  .body pre.has-copy { padding-top:48px; }
  .body ul, .body ol { padding-left:22px; margin-bottom:18px; }
  .box { background:var(--purple); color:rgba(255,255,255,.85); border-radius:20px; padding:28px; margin-top:48px; }
  .box h2 { color:#fff; font-size:22px; margin-bottom:8px; }
  .box a.cta { display:inline-block; margin-top:14px; background:var(--orange); color:#fff; font-weight:600; padding:12px 26px; border-radius:100px; text-decoration:none; }
  .box a.more { color:var(--gold); margin-left:14px; font-weight:500; }
  .list { list-style:none; padding:0; display:flex; flex-direction:column; gap:14px; }
  .list li { background:#fff; border:1px solid var(--border); border-radius:16px; padding:20px 22px; }
  .list a { color:var(--purple); font-weight:600; font-size:19px; text-decoration:none; }
  .list .d { color:var(--muted); font-size:13px; margin-top:2px; }
  .list p { margin-top:8px; }
  .cards { list-style:none; padding:0; display:grid; grid-template-columns:repeat(auto-fill, minmax(260px, 1fr)); gap:20px; }
  .card a { display:flex; flex-direction:column; height:100%; background:#fff; border:1px solid var(--border); border-radius:18px; overflow:hidden; text-decoration:none; color:var(--ink); transition:transform .18s, box-shadow .18s; }
  .card a:hover { transform:translateY(-2px); box-shadow:0 10px 28px rgba(52,31,68,.12); }
  .card a:focus-visible { outline:3px solid var(--orange); outline-offset:3px; }
  .cover { display:block; width:100%; aspect-ratio:16/9; object-fit:cover; background:var(--purple); }
  .cover-none { background:var(--purple) url("/uploads/Growth_Den__Illustration_Denny.png") center / auto 62% no-repeat; }
  .card-text { display:flex; flex-direction:column; gap:4px; padding:18px 20px 22px; }
  .card-title { color:var(--purple); font-weight:600; font-size:19px; line-height:1.3; }
  .card .d { color:var(--muted); font-size:13px; }
  .card-desc { margin-top:6px; font-size:15px; line-height:1.6; }
  @media (prefers-reduced-motion: reduce) { .card a { transition:none; } .card a:hover { transform:none; } }
  h2.more-h { font-size:20px; color:var(--purple); font-weight:600; margin:48px 0 14px; }
  .meta a { color:var(--purple); font-weight:500; text-decoration:none; border-bottom:1px solid var(--gold); }
  .author { display:flex; gap:16px; align-items:flex-start; background:#fff; border:1px solid var(--border); border-radius:16px; padding:18px 20px; margin-top:40px; }
  .author img { width:72px; height:72px; border-radius:14px; object-fit:cover; flex-shrink:0; display:block; }
  .author p { margin:0; font-size:15px; }
  .author .author-name { font-weight:600; color:var(--purple); margin-bottom:4px; }
  .author .author-name a { color:var(--purple); text-decoration:none; }
  footer { background:var(--purple); color:rgba(255,255,255,.7); padding:28px 16px; font-size:14px; }
  footer a { color:#fff; }
  footer a.li { display:inline-block; vertical-align:-3px; margin-left:10px; color:#fff; opacity:.85; }
  footer a.li:hover { opacity:1; }
  footer a.li svg { width:16px; height:16px; fill:currentColor; display:block; }
"""


# The blue-and-cream look. It sits after the base rules so one block restyles every page that
# uses this shell: notes here, the answer and service pages (build_answers.py imports it), and
# the hand-built About page, which carries a copy. Cream ground, a slim blue bar, yellow for the
# main button and highlights, blue for accents. Purple is the ink, never a block of colour.
SKIN = """
  /* skin:start */
  :root { --ink:#341f44; --paper:#fff9e6; }
  html { scroll-padding-top:76px; }
  body { background:var(--paper); color:var(--purple); }
  header { background:var(--blue); padding:7px 20px; box-shadow:none; }
  header .in { max-width:calc(70rem - 40px); min-height:40px; }
  header img { margin-left:-.3rem; }
  @media (max-width:700px) { header img { height:2rem; } }
  header nav a.nav-cta, .site-menu a.nav-cta { background:var(--gold); color:var(--purple); }
  header nav a.nav-cta { padding:7px 18px; }
  header nav a:not(.nav-cta):hover { text-decoration:underline; text-decoration-color:var(--gold); text-decoration-thickness:3px; text-underline-offset:5px; }
  header a:focus-visible, .hamburger:focus-visible { outline:2px solid #fff; outline-offset:3px; border-radius:6px; }
  .tag { color:var(--blue); }
  h1 { letter-spacing:-.025em; }
  .body blockquote, .calc, .known li { border-left-color:var(--gold); }
  .body pre.prompt, .body pre { border-left-color:var(--blue); }
  .body th { background:var(--blue); }
  .body td[data-label]:not(:first-child)::before { color:var(--blue); }
  .calc input[type=range] { accent-color:var(--blue); }
  .links li a:hover { border-color:var(--blue); }
  .cta, .box a.cta { background:var(--gold); color:var(--purple); }
  .cta:hover, .box a.cta:hover, header nav a.nav-cta:hover { background:#ffd160; }
  .box { background:var(--cream); color:var(--purple); border:1.5px solid var(--border); }
  .box h2 { color:var(--purple); }
  .box a.more, .box p.svc a { color:var(--blue); }
  .cover, .cover-none { background-color:var(--cream); }
  .card a:focus-visible { outline-color:var(--blue); }
  footer { background:none; color:var(--muted); border-top:1px solid var(--border); }
  footer a, footer a.li { color:var(--purple); }
  /* skin:end */
"""
STYLE += SKIN


FALLBACK_IMAGE = "/uploads/og-default.png"


def absolute(src):
    return src if src.startswith("http") else SITE + src


def page(title, desc, url, ld, content, image=None):
    img_meta = ""
    if image:
        img_meta = f'<meta property="og:image" content="{absolute(image)}" />\n<meta name="twitter:card" content="summary_large_image" />\n<meta name="twitter:image" content="{absolute(image)}" />\n'

    return f"""<!DOCTYPE html>
<html lang="en">
<head>
<meta charset="UTF-8" />
<meta name="viewport" content="width=device-width, initial-scale=1.0" />
{GTM}
<title>{html.escape(title)} | The Growth Den</title>
<meta name="description" content="{html.escape(desc)}" />
<link rel="canonical" href="{url}" />
<meta property="og:title" content="{html.escape(title)}" />
<meta property="og:description" content="{html.escape(desc)}" />
<meta property="og:url" content="{url}" />
<meta property="og:type" content="article" />
<meta property="og:site_name" content="The Growth Den" />
{img_meta}
<link rel="icon" href="/favicon.ico" />
<link rel="alternate" type="text/plain" title="llms.txt" href="/llms.txt" />

<script type="application/ld+json">
{json.dumps(ld, indent=1)}
</script>
<style>{STYLE}</style>
</head>
<body>
<header><div class="in"><a href="/"><img src="/uploads/Growth_Den__Logo_Horizontal_White.png" alt="The Growth Den" /></a><nav><a href="/notes-from-the-den/">Notes</a><a href="/labs/">Lab</a><a href="/logan/">About</a><a class="nav-cta" href="https://calendar.app.google/dy8683mNDXyWAkPo9" target="_blank">Let's Talk</a></nav><button class="hamburger" type="button" aria-label="Open menu" aria-expanded="false" aria-controls="site-menu"><span></span><span></span><span></span></button></div><div class="site-menu" id="site-menu" hidden><a href="/notes-from-the-den/">Notes</a><a href="/labs/">Lab</a><a href="/logan/">About</a><a class="nav-cta" href="https://calendar.app.google/dy8683mNDXyWAkPo9" target="_blank">Let's Talk</a></div></header>
<main>
{content}
</main>
<footer><div class="in">© {dt.date.today().year} The Growth Den LLC · Logan Ice, St. Louis, Missouri · <a href="mailto:logan@thegrowthden.com">logan@thegrowthden.com</a><a class="li" href="https://www.linkedin.com/in/loganice" target="_blank" rel="noopener" aria-label="Logan Ice on LinkedIn"><svg viewBox="0 0 24 24" aria-hidden="true" focusable="false"><path d="M20.45 20.45h-3.56v-5.57c0-1.33-.03-3.04-1.85-3.04-1.85 0-2.14 1.45-2.14 2.94v5.67H9.35V9h3.41v1.56h.05c.48-.9 1.64-1.85 3.37-1.85 3.6 0 4.27 2.37 4.27 5.46v6.28zM5.34 7.43a2.06 2.06 0 1 1 0-4.13 2.06 2.06 0 0 1 0 4.13zM7.12 20.45H3.56V9h3.56v11.45zM22.22 0H1.77C.79 0 0 .77 0 1.73v20.54C0 23.23.79 24 1.77 24h20.45c.98 0 1.78-.77 1.78-1.73V1.73C24 .77 23.2 0 22.22 0z"/></svg></a></div></footer>
<script>
document.querySelectorAll(".body pre").forEach(function (pre) {{
  var b = document.createElement("button");
  b.type = "button"; b.className = "copy-prompt"; b.textContent = "Copy prompt";
  b.addEventListener("click", function () {{
    var t = pre.querySelector("code") ? pre.querySelector("code").innerText : pre.innerText;
    var done = function () {{ b.textContent = "Copied"; setTimeout(function () {{ b.textContent = "Copy prompt"; }}, 1800); }};
    if (navigator.clipboard) {{ navigator.clipboard.writeText(t).then(done, function () {{}}); }}
  }});
  pre.classList.add("has-copy"); pre.appendChild(b);
}});
</script>
<script>
(function(){{var b=document.querySelector('.hamburger'),m=document.getElementById('site-menu');if(!b||!m)return;b.addEventListener('click',function(){{var o=b.getAttribute('aria-expanded')==='true';b.setAttribute('aria-expanded',o?'false':'true');b.setAttribute('aria-label',o?'Open menu':'Close menu');m.hidden=o;}});}})();
</script>
<script src="/assets/contact.js" defer></script>
</body>
</html>
"""


ORG = {"@type": "ProfessionalService", "@id": f"{SITE}/#org", "name": "The Growth Den", "url": f"{SITE}/",
       "logo": {"@type": "ImageObject", "url": f"{SITE}/uploads/Growth_Den__Logo_Horizontal_Primary.png"},
       "image": f"{SITE}/uploads/og-default.png",
       "description": "Fractional growth advisory and embedded marketing leadership for growth-stage DTC and e-commerce brands. Strategy and execution from one person, from $7,500 a month.",
       "foundingDate": "2025",
       "founder": {"@id": f"{SITE}/#logan"},
       "address": {"@type": "PostalAddress", "addressLocality": "St. Louis", "addressRegion": "Missouri", "addressCountry": "US"},
       "areaServed": {"@type": "Country", "name": "United States"},
       "email": "logan@thegrowthden.com",
       "priceRange": "From $7,500/month",
       "alternateName": ["Growth Den", "The Growth Den LLC"],
       "disambiguatingDescription": "The Growth Den (thegrowthden.com) is Logan Ice's fractional growth advisory for DTC and e-commerce brands, based in St. Louis, Missouri.",
       "sameAs": ["https://www.linkedin.com/company/107193591/"]}

PERSON = {"@type": "Person", "@id": f"{SITE}/#logan", "name": "Logan Ice", "url": f"{SITE}/logan/",
          "mainEntityOfPage": f"{SITE}/logan/",
          "image": f"{SITE}/uploads/logan-ice-1200.jpg",
          "jobTitle": "Founder and Fractional Growth Advisor",
          "disambiguatingDescription": "Logan Ice the St. Louis growth marketer and founder of The Growth Den, not the professional baseball player of the same name.",
          "description": "St. Louis-based growth advisor for DTC and e-commerce brands. Led growth at Wuffes ($14M to $40M+), Little Passports, Varsity Tutors and P&G.",
          "worksFor": {"@id": f"{SITE}/#org"},
          "address": {"@type": "PostalAddress", "addressLocality": "St. Louis", "addressRegion": "Missouri", "addressCountry": "US"},
          "alumniOf": {"@type": "CollegeOrUniversity", "name": "Washington University in St. Louis"},
          "knowsAbout": ["Direct-to-consumer marketing", "E-commerce growth strategy", "Marketing efficiency ratio (MER)", "Paid social advertising", "Meta Ads", "AI-assisted ad creative", "Marketing team building"],
          "sameAs": ["https://www.linkedin.com/in/loganice/",
                     "https://www.stlbucketlistshow.com/1932300/episodes/19809221-the-growth-den-the-real-difference-between-demand-generation-and-demand-capture",
                     "https://bestmarketingconference.com/agenda/program/detail/44/standing-out-in-a-sea-of-sameness",
                     "https://www.gofractional.com/r/logan-ice"]}

AUTHOR = {"@id": f"{SITE}/#logan"}

# Answer and service pages each note points readers to. Kept here rather than in
# the note's front matter, because import_editor_note.py rewrites front matter.
RELATED = {
    "angle-storm-pack": ["fractional-head-of-creative", "ai-training-for-marketing-teams"],
    "dnd-dialogue-six-years-later": ["marketing-team-builder", "fractional-head-of-growth"],
    "using-the-right-lure": ["fractional-head-of-growth", "agency-vs-fractional"],
    "how-to-earn-trust": ["how-to-evaluate-a-fractional-cmo", "when-to-hire"],
    "ai-is-making-people-worse-at-their-jobs": ["ai-training-for-marketing-teams", "marketing-system-you-own"],
    "infinitely-optimistic-finitely-capable": ["marketing-team-builder", "marketing-system-you-own"],
    "make-the-cow-a-sphere": ["fractional-head-of-growth", "mer-target"],
}


def related_html(slug):
    try:
        from build_answers import load as load_answer
    except ImportError:
        return ""
    items = []
    for r in RELATED.get(slug, []):
        try:
            a = load_answer(r)
        except SystemExit:
            continue
        items.append(f'<li><a href="/{r}/">{html.escape(a["h1"])}</a></li>')
    return ('<h2 class="more-h">Related</h2><ul class="list">' + "".join(items) + "</ul>") if items else ""


def cta_box(n):
    """The closing box, specific to what the note was about when the front matter says so.
    Front matter: cta_title, cta_text, cta_button, cta_more (a path), cta_more_text."""
    title = n.get("cta_title") or "Work with Logan"
    text = n.get("cta_text") or "I'm a fractional growth advisor for growth-stage DTC and e-commerce brands. I handle strategy and take execution off your plate, strategic growth advisory with the execution built in, from $7,500 a month."
    button = n.get("cta_button") or "Let's see if we're a fit"
    more = n.get("cta_more") or "/#services"
    more_text = n.get("cta_more_text") or "See the services"
    return f"""<div class="box">
    <h2>{html.escape(title)}</h2>
    <p>{inline(text)}</p>
    <a class="cta" href="{CAL}" target="_blank">{html.escape(button)}</a><a class="more" href="{more}">{html.escape(more_text)} →</a>
  </div>"""


def eager_hero(body_html):
    """The first image in a note is its hero and sits above the fold: load it eagerly."""
    def fix(m):
        tag = m.group(0).replace(' loading="lazy"', "")
        return tag if "fetchpriority" in tag else tag.replace("<img ", '<img fetchpriority="high" ', 1)
    return re.sub(r"<img[^>]*>", fix, body_html, count=1)


def build_issue(n, notes):
    url = f"{SITE}/notes/{n['slug']}/"
    post = {"@type": "BlogPosting", "@id": url + "#post", "headline": n["title"],
            "description": n["description"], "datePublished": n["date"], "dateModified": n["updated"],
            "url": url, "mainEntityOfPage": url, "wordCount": n["words"], "author": AUTHOR,
            "publisher": {"@id": f"{SITE}/#org"},
            "isPartOf": {"@type": "Blog", "name": "Notes from the Den", "url": f"{SITE}/notes-from-the-den/"}}
    if n["cover"]:
        post["image"] = absolute(n["cover"])
    ld = {"@context": "https://schema.org", "@graph": [post, PERSON, ORG]}
    others = [o for o in notes if o["slug"] != n["slug"]][:3]
    more = ""
    if others:
        more = '<h2 class="more-h">More from Notes from the Den</h2><ul class="list">' + "".join(
            f'<li><a href="/notes/{o["slug"]}/">{html.escape(o["title"])}</a><div class="d">{nice(o["date"])}</div></li>'
            for o in others) + "</ul>"
    related = related_html(n["slug"])
    content = f"""  <div class="tag">Notes from the Den</div>
  <h1>{html.escape(n['title'])}</h1>
  <div class="meta">By <a href="/logan/" rel="author">Logan Ice</a> · Published <time datetime="{n['date']}">{nice(n['date'])}</time> · Last updated <time datetime="{n['updated']}">{nice(n['updated'])}</time></div>
  <article class="body">
{eager_hero(n['body'] if n.get('format') == 'html' else md_to_html(n['body']))}
  </article>
  <aside class="author" aria-label="About the author">
    <a href="/logan/"><img src="/uploads/logan-ice-160.webp" alt="Logan Ice" width="72" height="72" loading="lazy" /></a>
    <div>
      <p class="author-name"><a href="/logan/">Logan Ice</a> · Founder and Fractional Growth Advisor, The Growth Den</p>
      <p>Fractional growth advisor for DTC and e-commerce brands, based in St. Louis. Led growth at Wuffes ($14M to $40M+), ran Little Passports at BEGiN, and was on the Varsity Tutors growth team from Series A through C as it went from three cities to an international brand. Studied physics and psychology at WashU. <a href="/logan/">The longer version</a> · <a href="https://www.linkedin.com/in/loganice/" target="_blank" rel="noopener">LinkedIn</a></p>
    </div>
  </aside>
  {cta_box(n)}
  {related}
  {more}"""
    d = ROOT / "notes" / n["slug"]
    d.mkdir(parents=True, exist_ok=True)
    (d / "index.html").write_text(page(n["title"], n["description"], url, ld, content, n["cover"] or FALLBACK_IMAGE), encoding="utf-8")


def build_index(notes):
    """/notes/ used to be a second listing. It now forwards to /notes-from-the-den/, which also
    carries the Straight answers list. The stub keeps the old address working (GitHub Pages
    can't send a real 301; a canonical plus an instant refresh is what Google treats as one)."""
    to = f"{SITE}/notes-from-the-den/"
    (ROOT / "notes").mkdir(exist_ok=True)
    (ROOT / "notes" / "index.html").write_text(f"""<!DOCTYPE html>
<html lang="en">
<head>
<meta charset="UTF-8" />
<title>Redirecting to {to}</title>
<link rel="canonical" href="{to}" />
<meta http-equiv="refresh" content="0; url={to}" />
<script>location.replace({json.dumps(to)} + location.hash);</script>
</head>
<body><p>This page has moved to <a href="{to}">{to}</a>.</p></body>
</html>
""", encoding="utf-8")


# ---------- the pages the homepage links to: /notes-from-the-den/ and /labs/ ----------
# Same look as the homepage: slim blue bar, cream page, yellow marker on one word.
# Add a Lab build here and run this script; labs/<slug>/ pages themselves are hand-built.
# Each entry: name, link, kind, one line, picture. The picture is a real screenshot of the
# build, 960x600, saved in /uploads/lab/. A link that starts with https:// opens off the site.
LABS = [
    ("Rubber Ducky", "/labs/rubber-ducky/", "Thinking",
     "Tell the duck where you're stuck, and it asks you one question at a time until you find the answer yourself.",
     "/uploads/lab/rubber-ducky.webp"),
    ("The Machine", "/labs/the-machine/", "Advertising",
     "Paste your site, and the machine tells you what Meta sees and what to run instead.",
     "/uploads/lab/the-machine.webp"),
    ("The Auction, In Human Terms", "/labs/the-auction/", "Advertising",
     "How Meta decides who sees your ad, explained with physics and plain words.",
     "/uploads/lab/the-auction.webp"),
    ("Creative Is the Targeting", "/labs/creative-is-the-targeting/", "Advertising",
     "Two thousand dots show why the ad itself finds the people.",
     "/uploads/lab/creative-is-the-targeting.webp"),
    ("MER Target Calculator", "/mer-target/#calc-mer", "Advertising",
     "Put in your contribution margin and get the break-even MER to hold your ads to.",
     "/uploads/lab/mer-target.webp"),
    ("Level Dial Explainer", "/labs/explain/", "Learning",
     "Ask anything, then slide the dial from Child to Advanced.",
     "/uploads/lab/explain.webp"),
    ("Lemonade Economy", "/labs/lemonade-economy/", "Learning",
     "Run a lemonade stand for one summer and secretly learn real economics.",
     "/uploads/lab/lemonade-economy.webp"),
    ("Co-ffee", "https://co-ffee.xyz/", "St. Louis",
     "Co-ffee puts remote workers in St. Louis into four-person coworking pods at local coffee shops.",
     "/uploads/lab/co-ffee.webp"),
]

DEN_STYLE = "".join(re.findall(r"@font-face \{[^}]*\}", STYLE)) + """
:root{--cream:#fcf3d6;--paper:#fff9e6;--purple:#341f44;--blue:#256493;--muted:#6b5f78;--gold:#ffc545;--rule:rgba(52,31,68,.16);color-scheme:light}
*,*::before,*::after{box-sizing:border-box}
html{-webkit-text-size-adjust:100%}
body{margin:0;background:var(--paper);color:var(--purple);font-family:'Poppins','Poppins Fallback',ui-sans-serif,system-ui,-apple-system,'Segoe UI',sans-serif;font-weight:300;font-size:1.06rem;line-height:1.6}
img{max-width:100%;height:auto;display:block}
a{color:inherit}
h1,h2,p,ul{margin:0}
.wrap{max-width:70rem;margin-inline:auto;padding-left:max(20px,env(safe-area-inset-left,0px));padding-right:max(20px,env(safe-area-inset-right,0px))}
:focus-visible{outline:2px solid var(--blue);outline-offset:3px;border-radius:6px}
.bar{background:var(--blue)}
.bar :focus-visible{outline-color:#fff}
.top{display:flex;align-items:center;justify-content:space-between;gap:.5rem 1rem;padding-block:.4rem;min-height:54px}
.top img{height:2.5rem;width:auto;margin-left:-.3rem}
@media (max-width:560px){.top img{height:2rem}}
.back{font-weight:500;font-size:.92rem;text-decoration:none;color:#fff}
.back:hover{text-decoration:underline;text-decoration-color:var(--gold);text-decoration-thickness:3px;text-underline-offset:4px}
h1{font-weight:600;font-size:clamp(2.2rem,7vw,4.4rem);line-height:1.03;letter-spacing:-.04em;margin-top:clamp(1.5rem,6vh,3.5rem)}
h1 mark{display:inline-block;color:inherit;font-weight:700;padding:0 .12em;margin:0 -.04em;transform:rotate(-1.5deg);border-radius:.1em .22em .12em .2em;background:linear-gradient(var(--gold),var(--gold)) no-repeat 0 70%/100% 66%}
.sub{font-weight:400;font-size:1.12rem;margin-top:.9rem;max-width:34rem}
.cards{list-style:none;padding:0;margin-top:2.25rem;display:grid;gap:2.25rem 1.75rem}
.card a{display:grid;gap:.85rem;text-decoration:none;align-content:start}
.pic{display:block;aspect-ratio:var(--ar,16/10);border-radius:14px;overflow:hidden;background:var(--cream);box-shadow:0 0 0 1.5px var(--rule);transition:transform .25s cubic-bezier(.3,.8,.3,1),box-shadow .25s cubic-bezier(.3,.8,.3,1)}
.pic img{width:100%;height:100%;object-fit:cover;object-position:var(--pos,center)}
.card a:hover .pic,.card a:focus-visible .pic{transform:translate(-4px,-4px);box-shadow:0 0 0 1.5px var(--purple),7px 7px 0 var(--gold)}
.txt{display:grid;gap:.2rem}
.card small{color:var(--blue);font-weight:600;font-size:.74rem;letter-spacing:.1em;text-transform:uppercase;font-variant-numeric:tabular-nums}
.card b{font-weight:600;font-size:1.22rem;line-height:1.25;letter-spacing:-.015em}
.card span.line{color:var(--muted);font-size:.96rem;line-height:1.5}
.card a:hover b{text-decoration:underline;text-decoration-color:var(--gold);text-decoration-thickness:3px;text-underline-offset:4px}
.out{font-weight:500;font-size:.86rem;color:var(--blue)}
.cards--notes .pic{--ar:16/9}
.sec{margin-top:3.5rem;padding-top:2.25rem;border-top:1px solid var(--rule);scroll-margin-top:1rem}
.sec h2{font-weight:600;font-size:clamp(1.7rem,4.2vw,2.5rem);line-height:1.08;letter-spacing:-.035em}
.sec>p{margin-top:.7rem;max-width:40rem;font-size:1.02rem}
.rows{list-style:none;padding:0;margin-top:1.4rem;display:grid;gap:0 3rem}
.rows li{border-top:1px solid var(--rule)}
.rows a{display:grid;gap:.3rem;padding:1.05rem 0;text-decoration:none}
.rows b{font-weight:500;font-size:1.1rem;line-height:1.3}
.rows span{color:var(--muted);font-size:.93rem;line-height:1.55}
.rows a:hover b{text-decoration:underline;text-decoration-color:var(--gold);text-decoration-thickness:3px;text-underline-offset:4px}
@media (min-width:52rem){.rows{grid-template-columns:repeat(2,minmax(0,1fr))}}
.other{margin-top:2.5rem;font-size:.98rem}
.other a{text-decoration:underline;text-decoration-color:var(--gold);text-decoration-thickness:3px;text-underline-offset:4px}
.foot{padding-block:2.5rem 2rem;font-size:.8rem;color:var(--muted)}
@media (min-width:40rem){.cards{grid-template-columns:repeat(2,minmax(0,1fr))}
  .cards--notes .card:first-child{grid-column:1/-1}
  .cards--notes .card:first-child a{grid-template-columns:minmax(0,1.25fr) minmax(0,1fr);gap:1.75rem;align-items:center}
  .cards--notes .card:first-child b{font-size:clamp(1.5rem,3vw,2.1rem);line-height:1.15;letter-spacing:-.03em}
  .cards--notes .card:first-child span.line{font-size:1.05rem}}
@media (min-width:64rem){.cards{grid-template-columns:repeat(3,minmax(0,1fr))}}
@media (prefers-reduced-motion:no-preference){h1 mark{animation:sweep .7s .3s cubic-bezier(.3,.8,.3,1) both}@keyframes sweep{from{background-size:0 66%}to{background-size:100% 66%}}}
@media (prefers-reduced-motion:reduce){.pic{transition:none}.card a:hover .pic{transform:none}}
"""


def den_page(title, desc, url, ld, h1, sub, cards, other, image=FALLBACK_IMAGE, kind="", extra=""):
    return f"""<!DOCTYPE html>
<html lang="en">
<head>
<meta charset="UTF-8" />
<meta name="viewport" content="width=device-width, initial-scale=1.0, viewport-fit=cover" />
{GTM}
<title>{html.escape(title)} | The Growth Den</title>
<meta name="description" content="{html.escape(desc)}" />
<link rel="canonical" href="{url}" />
<meta property="og:title" content="{html.escape(title)}" />
<meta property="og:description" content="{html.escape(desc)}" />
<meta property="og:url" content="{url}" />
<meta property="og:type" content="website" />
<meta property="og:site_name" content="The Growth Den" />
<meta property="og:image" content="{absolute(image)}" />
<meta name="twitter:card" content="summary_large_image" />
<meta name="twitter:image" content="{absolute(image)}" />
<link rel="icon" href="/favicon.ico" />
<link rel="alternate" type="text/plain" title="llms.txt" href="/llms.txt" />

<script type="application/ld+json">
{json.dumps(ld, indent=1)}
</script>
<style>{DEN_STYLE}</style>
</head>
<body>
<header class="bar"><div class="top wrap">
  <a href="/" aria-label="The Growth Den home"><img src="/uploads/Growth_Den__Logo_Horizontal_White.png" alt="The Growth Den" width="562" height="150" /></a>
  <a class="back" href="/">Back to the start</a>
</div></header>
<main class="wrap">
  <h1>{h1}</h1>
  <p class="sub">{sub}</p>
  <ul class="cards{kind}">{cards}</ul>{extra}
  <p class="other">{other}</p>
</main>
<footer class="foot wrap">© {dt.date.today().year} The Growth Den LLC · <a href="/logan/">Logan Ice</a>, St. Louis, Missouri · <a href="mailto:logan@thegrowthden.com">logan@thegrowthden.com</a> · <a href="https://www.linkedin.com/in/loganice" target="_blank" rel="noopener">LinkedIn</a></footer>
</body>
</html>
"""


def small_cover(src):
    """A light copy of a note's cover for the listing: 800px wide WebP beside the original.
    It is made once, when Pillow is installed; without Pillow the listing uses the original file."""
    if not src or not src.startswith("/uploads/"):
        return src
    orig = ROOT / src.lstrip("/")
    small = orig.with_name(orig.stem + "-800.webp")
    if not small.exists():
        try:
            from PIL import Image
            im = Image.open(orig).convert("RGB")
            if im.width > 800:
                im = im.resize((800, round(im.height * 800 / im.width)), Image.LANCZOS)
            im.save(small, "WEBP", quality=80, method=6)
        except Exception:
            return src
    return "/" + str(small.relative_to(ROOT))


def build_den_index(notes):
    url = f"{SITE}/notes-from-the-den/"
    desc = "Notes from the Den is Logan Ice's newsletter on growth marketing, running a business with AI in the loop, and the occasional D&D tangent."
    answers = answer_pages()
    ld = {"@context": "https://schema.org", "@graph": [
        {"@type": "CollectionPage", "@id": url + "#page", "name": "Notes from the Den", "url": url,
         "description": desc, "author": AUTHOR, "publisher": {"@id": f"{SITE}/#org"},
         "hasPart": [{"@type": "BlogPosting", "headline": n["title"], "url": f"{SITE}/notes/{n['slug']}/",
                      "datePublished": n["date"]} for n in notes]},
        {"@type": "CollectionPage", "@id": url + "#answers", "name": "Straight answers", "url": url + "#straight-answers",
         "hasPart": [{"@type": "Article", "headline": a["h1"], "url": f"{SITE}/{a['slug']}/"} for a in answers]},
        PERSON, ORG]}
    answers_html = "".join(
        f'<li><a href="/{a["slug"]}/"><b>{html.escape(a["h1"])}</b><span>{html.escape(a["description"])}</span></a></li>' for a in answers)
    extra = f"""
  <section class="sec" id="straight-answers">
    <h2>Straight answers</h2>
    <p>Plain answers to the questions DTC founders and marketing leaders ask before hiring a fractional growth lead: how it compares to an agency, when to hire, how to judge one, and how to measure the work.</p>
    <ul class="rows">{answers_html}</ul>
  </section>""" if answers else ""

    def pic(n, i):
        if not n["cover"]:
            return '<span class="pic"><img src="/uploads/Growth_Den__Illustration_Denny.png" alt="" style="object-fit:contain;padding:8%" loading="lazy" /></span>'
        load = 'fetchpriority="high"' if i == 0 else 'loading="lazy"'
        return f'<span class="pic"><img src="{small_cover(n["cover"])}" alt="{html.escape(n["cover_alt"])}" {load} /></span>'
    cards = "".join(
        f'<li class="card"><a href="/notes/{n["slug"]}/">{pic(n, i)}<span class="txt"><small>{nice(n["date"])}</small>'
        f'<b>{html.escape(n["title"])}</b><span class="line">{html.escape(n.get("hook") or n["description"])}</span></span></a></li>'
        for i, n in enumerate(notes))
    d = ROOT / "notes-from-the-den"
    d.mkdir(exist_ok=True)
    (d / "index.html").write_text(den_page(
        "Notes from the Den", desc, url, ld, "Notes from the <mark>Den</mark>",
        "This is what I'm writing about these days. A new one goes up most weeks.", cards,
        '<a href="/labs/">If you\'d rather see what I\'ve been building, the Lab is here.</a>',
        next((n["cover"] for n in notes if n["cover"]), FALLBACK_IMAGE), " cards--notes", extra), encoding="utf-8")


def build_labs():
    url = f"{SITE}/labs/"
    desc = "The Lab is where Logan Ice keeps the things he builds, from interactive explainers on how Meta advertising works to a lemonade stand that teaches real economics."
    full = lambda path: path if path.startswith("http") else SITE + path
    ld = {"@context": "https://schema.org", "@graph": [
        {"@type": "CollectionPage", "@id": url + "#page", "name": "The Lab", "url": url,
         "description": desc, "author": AUTHOR, "publisher": {"@id": f"{SITE}/#org"},
         "hasPart": [{"@type": "CreativeWork", "name": name, "url": full(path), "description": line}
                     for name, path, kind, line, img in LABS]},
        PERSON, ORG]}

    def card(i, name, path, kind, line, img):
        out = path.startswith("http")
        attrs = ' target="_blank" rel="noopener"' if out else ""
        host = f'<span class="out">{html.escape(urlparse(path).netloc)} &#8599;</span>' if out else ""
        load = 'fetchpriority="high"' if i == 0 else 'loading="lazy"'
        return (f'<li class="card"><a href="{path}"{attrs}><span class="pic"><img src="{img}" alt="A screenshot of {html.escape(name)}" width="960" height="600" {load} /></span>'
                f'<span class="txt"><small>{html.escape(kind)}</small><b>{html.escape(name)}</b>'
                f'<span class="line">{html.escape(line)}</span>{host}</span></a></li>')
    cards = "".join(card(i, *row) for i, row in enumerate(LABS))
    d = ROOT / "labs"
    d.mkdir(exist_ok=True)
    (d / "index.html").write_text(den_page(
        "The Lab", desc, url, ld, "The <mark>Lab</mark>",
        "These are some of the things I've been building. Every one of them is live, so go ahead and play with them.", cards,
        '<a href="/notes-from-the-den/">If you\'d rather read what I\'ve been writing, the Notes are here.</a>'), encoding="utf-8")


def replace_block(text, name, new):
    pat = re.compile(rf"(<!-- {name}:START -->).*?(<!-- {name}:END -->)", re.S)
    if not pat.search(text):
        raise SystemExit(f"marker {name} not found")
    return pat.sub(lambda m: m.group(1) + new + m.group(2), text)


def latest_list(notes, cls):
    def hook(n):
        return f'<span class="notes-hook">{html.escape(n["hook"])}</span>' if n.get("hook") else ""
    return "".join(
        f'<li><a href="/notes/{n["slug"]}/">{html.escape(n["title"])}</a> <span class="{cls}">{nice(n["date"])}</span>{hook(n)}</li>'
        for n in notes[:3])


def update_pages(notes):
    latest = max(n["updated"] for n in notes)
    home = ROOT / "index.html"
    t = home.read_text(encoding="utf-8")
    if "<!-- NOTES:START -->" not in t:
        return  # the homepage links to /notes-from-the-den/ instead of listing the latest notes
    t = replace_block(t, "NOTES", latest_list(notes, "notes-date"))
    home.write_text(t, encoding="utf-8")
    # Service pages are built by build_answers.py (they read the notes list themselves).


def answer_pages():
    """Straight-answer page metadata (built by build_answers.py), for the /notes/ index."""
    try:
        from build_answers import ANSWER_PAGES, load as load_answer
    except ImportError:
        return []
    out = []
    for slug in ANSWER_PAGES:
        try:
            out.append(load_answer(slug))
        except SystemExit:
            continue
    return out


def answer_urls():
    """Straight-answer pages (built by build_answers.py) for the sitemap."""
    try:
        from build_answers import ANSWER_PAGES, load as load_answer
    except ImportError:
        return []
    out = []
    for slug in ANSWER_PAGES:
        try:
            out.append((f"{slug}/", git_lastmod(f"answers/_src/{slug}.md", fallback=load_answer(slug)["updated"]), "0.8"))
        except SystemExit:
            continue
    return out


def service_urls():
    try:
        from build_answers import SERVICE_PAGES as SP, load as load_answer
        return [(f"{s}/", git_lastmod(f"answers/_src/{s}.md", fallback=load_answer(s)["updated"]), "0.8") for s in SP]
    except (ImportError, SystemExit):
        return [(f"{s}/", "2026-10-01", "0.8") for s in SEAT_PAGES]


def git_lastmod(*paths, fallback=None):
    """Date of the last commit that touched any of the given source files, so the
    sitemap's lastmod reflects real edits rather than a hand-maintained field."""
    import subprocess
    try:
        out = subprocess.run(["git", "log", "-1", "--format=%cs", "--", *[str(ROOT / p) for p in paths]],
                             capture_output=True, text=True, cwd=ROOT, check=True).stdout.strip()
    except Exception:
        out = ""
    d = out or fallback or dt.date.today().isoformat()
    return max(d, fallback) if fallback else d


def build_sitemap(notes):
    latest = max(n["updated"] for n in notes)
    home = git_lastmod("index.html", fallback=latest)
    urls = [("", home, "1.0"), ("logan/", git_lastmod("logan/index.html", fallback="2026-10-06"), "0.8")] + \
           service_urls() + answer_urls() + \
           [("notes-from-the-den/", git_lastmod("scripts/build_notes.py", fallback=latest), "0.7")] + \
           [(f"notes/{n['slug']}/", git_lastmod(n["file"], fallback=n["updated"]), "0.6") for n in notes]
    x = '<?xml version="1.0" encoding="UTF-8"?>\n<urlset xmlns="http://www.sitemaps.org/schemas/sitemap/0.9">\n'
    for u, d, pr in urls:
        x += f"  <url>\n    <loc>{SITE}/{u}</loc>\n    <lastmod>{d}</lastmod>\n    <priority>{pr}</priority>\n  </url>\n"
    (ROOT / "sitemap.xml").write_text(x + "</urlset>\n", encoding="utf-8")
    check_published([u.rstrip("/") for u, _, _ in urls])


# Every URL the site has ever published. A page may move (leave a redirect stub
# behind) but its address must keep resolving: each restructure that dropped a
# URL restarted search-engine discovery for it. New sitemap URLs are added here
# automatically; removing a line is a deliberate decision, not a side effect.
PUBLISHED = ROOT / "scripts" / "published_urls.txt"


def check_published(sitemap_paths):
    known = [l.strip() for l in PUBLISHED.read_text(encoding="utf-8").splitlines()
             if l.strip() and not l.startswith("#")] if PUBLISHED.exists() else []
    missing = [u for u in known if not (ROOT / u / "index.html").exists()]
    if missing:
        raise SystemExit("These previously published URLs no longer resolve (add a redirect stub "
                         "in build_answers.REDIRECTS instead of deleting a page):\n  /" + "\n  /".join(missing))
    new = [u for u in sitemap_paths if u not in known]
    if new or not PUBLISHED.exists():
        head = "# Every URL thegrowthden.com has published. See check_published() in build_notes.py.\n"
        PUBLISHED.write_text(head + "".join(f"{u}\n" for u in known + new), encoding="utf-8")


def sync_hand_pages():
    """index.html and logan/index.html are hand-built; keep their #org/#logan nodes
    carrying the same disambiguation fields as the generated pages."""
    keys = ("alternateName", "disambiguatingDescription", "sameAs")
    for f in (ROOT / "index.html", ROOT / "logan" / "index.html"):
        t = f.read_text(encoding="utf-8")

        def fix(m):
            ld = json.loads(m.group(2))
            for node in ld.get("@graph", [ld]):
                src = {f"{SITE}/#org": ORG, f"{SITE}/#logan": PERSON}.get(node.get("@id"))
                if src:
                    for k in keys:
                        if k in src:
                            node[k] = src[k]
            return m.group(1) + json.dumps(ld, indent=1, ensure_ascii=False) + m.group(3)

        t2 = re.sub(r'(<script type="application/ld\+json">\n)(.*?)(\n</script>)', fix, t, flags=re.S)
        if t2 != t:
            f.write_text(t2, encoding="utf-8")


def build_llms(notes):
    p = ROOT / "llms.txt"
    t = p.read_text(encoding="utf-8")
    t = t.split("\n## Notes from the Den")[0].rstrip() + "\n\n## Notes from the Den\n"
    t += "".join(f"- [{n['title']}]({SITE}/notes/{n['slug']}/) ({n['date']}): {n['description']}\n" for n in notes)
    p.write_text(t, encoding="utf-8")


def main():
    notes = load()
    if not notes:
        raise SystemExit("no issues in notes/_src")
    for n in notes:
        build_issue(n, notes)
    build_index(notes)
    build_den_index(notes)
    build_labs()
    update_pages(notes)
    build_sitemap(notes)
    build_llms(notes)
    sync_hand_pages()
    print(f"built {len(notes)} issue(s); latest {notes[0]['slug']} ({notes[0]['date']})")


if __name__ == "__main__":
    main()
