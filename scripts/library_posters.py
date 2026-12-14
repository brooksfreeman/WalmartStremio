"""Cover art and title lookups for the desktop Downloads gallery."""
from concurrent.futures import ThreadPoolExecutor
import io
import json
from pathlib import Path
import re
import tempfile
import time
import urllib.parse

import requests
from PIL import Image, ImageOps
import drive_library as library

CACHE = Path.home() / '.cache/stremio-tv/posters'
CATALOG = 'https://v3-cinemeta.strem.io'


def fetch_title(kind, item):
    cached = CACHE / (item + '.json')
    if cached.is_file():
        return json.loads(cached.read_text())
    r = requests.get(f'{CATALOG}/meta/{kind}/{item}.json', timeout=8)
    r.raise_for_status()
    meta = r.json()['meta']
    value = {'name': meta['name'], 'poster': meta.get('poster') or ''}
    CACHE.mkdir(parents=True, exist_ok=True)
    with tempfile.NamedTemporaryFile(mode='w', dir=CACHE, delete=False) as f:
        json.dump(value, f)
    Path(f.name).replace(cached)
    return value


def cover(item, url):
    cached = CACHE / (item + '.jpg')
    if cached.is_file():
        return cached
    if not url:
        return None
    with requests.get(url, stream=True, timeout=8) as response:
        response.raise_for_status()
        content = bytearray()
        for chunk in response.iter_content(65536):
            content.extend(chunk)
            if len(content) > 8 * 1024**2:
                raise ValueError('Cover image too large')
    with Image.open(io.BytesIO(content)) as image:
        thumb = ImageOps.fit(image.convert('RGB'), (248, 360))
    CACHE.mkdir(parents=True, exist_ok=True)
    with tempfile.NamedTemporaryFile(dir=CACHE, delete=False) as f:
        thumb.save(f, 'JPEG', quality=88)
    Path(f.name).replace(cached)
    return cached


def search_catalog(query):
    hits = []
    for kind in ('series', 'movie'):
        term = urllib.parse.quote(query, safe='')
        response = requests.get(f'{CATALOG}/catalog/{kind}/top/search={term}.json', timeout=8)
        response.raise_for_status()
        for m in response.json().get('metas', [])[:15]:
            if re.fullmatch(r'tt[0-9]+', m.get('id', '')):
                hits.append((kind, m['id'], m['name'], m.get('poster') or ''))
    return hits


def gallery(Gtk, GLib, open_library, open_catalog):
    from gi.repository import GdkPixbuf, Pango

    pool = ThreadPoolExecutor(max_workers=4, thread_name_prefix='library-art')
    outer = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=10)
    bar = Gtk.Box(spacing=8)
    search = Gtk.SearchEntry()
    mode = Gtk.ComboBoxText()
    mode.append('library','My library')
    mode.append('catalog','Movie & TV catalog')
    mode.set_active_id('library')
    bar.pack_start(search, True, True, 0)
    bar.pack_start(mode, False, False, 0)
    outer.pack_start(bar, False, False, 0)
    note = Gtk.Label(xalign=0)
    note.set_no_show_all(True)
    outer.pack_start(note, False, False, 0)
    flow = Gtk.FlowBox(valign=Gtk.Align.START, halign=Gtk.Align.START, homogeneous=True, column_spacing=8, row_spacing=10)
    flow.set_selection_mode(Gtk.SelectionMode.NONE)
    flow.set_min_children_per_line(1)
    flow.set_max_children_per_line(8)
    scroll = Gtk.ScrolledWindow()
    scroll.set_policy(Gtk.PolicyType.NEVER, Gtk.PolicyType.AUTOMATIC)
    scroll.add(flow)
    outer.pack_start(scroll, True, True, 0)
    library_titles = {}
    titles = {}
    fetching = set()
    retry = {}
    catalog = []
    generation = 0
    signature = None
    cards = {}

    def refresh_filter(*_):
        term = search.get_text().strip().casefold()
        catalog_mode = mode.get_active_id() == 'catalog'
        visible = 0
        for key,(button, label, _) in cards.items():
            show = catalog_mode or term in label.get_text().casefold()
            button.get_parent().set_visible(show)
            visible += int(show)
        if not catalog_mode:
            note.set_text('' if visible else ('No matching titles.' if term else 'Your downloaded shows and movies will appear here.'))
        note.set_visible(bool(note.get_text()))

    def update_art(key, name, path):
        card = cards.get(key)
        if card:
            button, label, image = card
            label.set_text(name)
            button.get_accessible().set_name(name)
            button.set_tooltip_text(name)
            if path:
                try:
                    image.set_from_pixbuf(GdkPixbuf.Pixbuf.new_from_file_at_scale(str(path),124,180,True))
                except GLib.Error:
                    pass

    def schedule(key, fallback, url):
        if key in fetching or time.monotonic() < retry.get(key, 0):
            return
        if key in titles and titles[key][1]:
            return
        fetching.add(key)
        def load():
            kind, item = key
            name, path = fallback,None
            try:
                if url is None:
                    meta = fetch_title(kind,item)
                    name, poster = meta['name'], meta['poster']
                else:
                    poster = url
                path = cover(item, poster)
            except (OSError, ValueError, KeyError, requests.RequestException):
                pass
            GLib.idle_add(finish, key, name, path)
        pool.submit(load)

    def finish(key, name, path):
        fetching.discard(key)
        titles[key] = (name,path)
        if not path:
            retry[key] = time.monotonic() + 120
        update_art(key,name,path)
        refresh_filter()
        return False

    def draw():
        nonlocal signature
        is_catalog = mode.get_active_id() == 'catalog'
        entries = catalog if is_catalog else [(k,i,v,None) for (k,i),v in library_titles.items()]
        current = (is_catalog,tuple(entries))
        if current != signature:
            signature = current
            for child in flow.get_children():
                child.destroy()
            cards.clear()
            for kind,item,fallback,url in entries:
                key = (kind,item)
                b = Gtk.Button()
                b.get_style_context().add_class('poster-card')
                pane = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=6, margin=4)
                image = Gtk.Image.new_from_icon_name('video-x-generic',Gtk.IconSize.DIALOG)
                image.set_size_request(124,180)
                label = Gtk.Label()
                label.set_line_wrap(True)
                label.set_line_wrap_mode(Pango.WrapMode.WORD_CHAR)
                label.set_max_width_chars(18)
                label.set_lines(2)
                label.set_ellipsize(Pango.EllipsizeMode.END)
                label.set_justify(Gtk.Justification.CENTER)
                pane.pack_start(image,False,False,0)
                pane.pack_start(label,False,False,0)
                b.add(pane)
                b.connect('clicked', lambda _, k=kind, i=item: open_catalog(k,i) if is_catalog else open_library(i))
                flow.add(b)
                cards[key] = (b,label,image)
                update_art(key,*titles.get(key,(fallback,None)))
            flow.show_all()
        for k,i,name,url in entries:
            schedule((k,i),name,url)
        refresh_filter()

    def update(data):
        library_titles.clear()
        for row in data:
            rec = row['rec']
            kind = 'series' if ':' in row['id'] else 'movie'
            filename = rec.get('fileName') or rec.get('title') or row['group']
            name = re.split(r'[ ._-]+(?:S\d+E\d+|\d+x\d+)',Path(filename).stem,flags=re.I)[0].replace('.',' ')
            library_titles.setdefault((kind,row['group']),name)
        draw()

    def changed(*_):
        nonlocal generation
        generation += 1
        catalog.clear()
        is_catalog = mode.get_active_id() == 'catalog'
        search.set_placeholder_text('Search movies and shows, then press Enter' if is_catalog else 'Search your movies and shows')
        note.set_text('Press Enter to search the catalog.' if is_catalog and search.get_text().strip() else '')
        draw()

    def submit(*_):
        nonlocal generation
        query = search.get_text().strip()
        if mode.get_active_id() != 'catalog' or not query:
            return
        generation += 1
        request = generation
        note.set_text('Searching…')
        note.show()
        def done(hits,message):
            if request == generation:
                catalog[:] = hits
                note.set_text(message)
                draw()
            return False
        def work():
            try:
                hits = search_catalog(query)
                GLib.idle_add(done,hits,'' if hits else 'No matching titles.')
            except (OSError,ValueError,KeyError,requests.RequestException):
                GLib.idle_add(done,[],'Catalog unavailable. Press Enter to retry.')
        pool.submit(work)
    search.connect('changed',changed)
    search.connect('activate',submit)
    mode.connect('changed',changed)
    changed()
    return outer, update
