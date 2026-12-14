"""GTK library view for the PC control panel."""
import os
import subprocess
import shlex
import time

import library_posters
from pathlib import Path

import drive_library as library


def build(app, tabs, Gtk, GLib):
    box = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=10, margin=16)
    tabs.append_page(box, Gtk.Label(label='Downloads'))
    status = app.label('')
    box.pack_start(status, False, False, 0)
    model = Gtk.TreeStore(str, str, str, object)
    tree = Gtk.TreeView(model=model)
    for index, title in enumerate(('Movie, series or episode','Storage','Last activity')):
        tree.append_column(Gtk.TreeViewColumn(title,Gtk.CellRendererText(),text=index))
    scroll = Gtk.ScrolledWindow()
    scroll.add(tree)
    stack = Gtk.Stack()
    stack.set_homogeneous(False)
    box.pack_start(stack,True,True,0)
    details = Gtk.Box(orientation=Gtk.Orientation.VERTICAL,spacing=8)
    back = Gtk.Button(label='‹  All titles',halign=Gtk.Align.START)
    details.pack_start(back,False,False,0)
    details.pack_start(scroll,True,True,0)
    active_group = None

    def open_library(item):
        nonlocal active_group
        active_group = item
        refresh()
        stack.set_visible_child_name('details')
        tree.expand_row(Gtk.TreePath.new_from_string('0'),False)
        tree.get_selection().select_path(Gtk.TreePath.new_from_string('0'))
        select()

    def open_catalog(kind,item):
        try:
            config = dict(v.split('=',1) for v in shlex.split((library.BASE/'service.env').read_text()))
            url = config['PUBLIC_URL'].rstrip('/') + '/#discover/' + kind + '/' + item
            Gtk.show_uri_on_window(app.window,url,Gtk.get_current_event_time())
        except (OSError,ValueError,KeyError,GLib.Error):
            status.set_text('Could not open DownloadLocal for this title.')

    def show_gallery(_):
        nonlocal active_group
        active_group = None
        stack.set_visible_child_name('gallery')
        select()
    gallery, update_gallery = library_posters.gallery(Gtk,GLib,open_library,open_catalog)
    stack.add_named(gallery,'gallery')
    stack.add_named(details,'details')
    back.connect('clicked',show_gallery)
    buttons = Gtk.Box(spacing=8)
    box.pack_start(buttons,False,False,0)
    rows = {}
    previous = None
    def selected():
        if not active_group:
            return []
        _, it = tree.get_selection().get_selected()
        return model[it][3] if it is not None else []
    def button(text, callback):
        b = Gtk.Button(label=text)
        b.connect('clicked',callback)
        buttons.pack_start(b,False,False,0)
        return b
    def action(op):
        items = [i for i in selected() if (rows[i]['local'] if op=='release' else rows[i]['cloud'] and not rows[i]['local'])]
        if not items:
            return
        if op == 'release':
            unbacked = any(not rows[i]['cloud'] for i in items)
            dialog = Gtk.MessageDialog(transient_for=app.window,modal=True,message_type=Gtk.MessageType.WARNING,
                                       buttons=Gtk.ButtonsType.CANCEL,text=f'Remove {len(items)} local file set(s)?')
            dialog.format_secondary_text('Some selected files have no verified Drive backup. Their only copy may be lost.'
                                         if unbacked else 'The Drive copies will be kept.')
            dialog.add_button('Remove local files',Gtk.ResponseType.OK)
            yes = dialog.run() == Gtk.ResponseType.OK
            dialog.destroy()
            if not yes:
                return
            if unbacked:
                # Only bypass verification for the exact unbacked items shown in the confirmation.
                library.enqueue('discard',[i for i in items if not rows[i]['cloud']])
                items = [i for i in items if rows[i]['cloud']]
        if items:
            library.enqueue(op,items)
        library.flag('action','Library action queued.')
        refresh()
    restore = button('Restore from Drive',lambda _: action('restore'))
    remove = button('Remove local files',lambda _: action('release'))
    login = None
    def connect(_):
        nonlocal login
        if login and login.poll() is None:
            return
        log = library.BASE/'drive-connect.log'
        with open(os.open(log, os.O_WRONLY|os.O_CREAT|os.O_TRUNC,0o600),'w') as output:
            cmd = [str(library.RCLONE),'--config',str(library.CONF),'config','create','archive','drive','scope','drive.file']
            login = subprocess.Popen(cmd,stdout=output,stderr=output)
        refresh()
    connect_button = button('Connect Google Drive',connect)
    def select(*_):
        ids = selected()
        restore.set_sensitive(any(rows[i]['cloud'] and not rows[i]['local'] for i in ids if i in rows))
        remove.set_sensitive(any(rows[i]['local'] for i in ids if i in rows))
    tree.get_selection().connect('changed',select)
    def storage(group):
        local = sum(r['local'] for r in group)
        cloud = sum(r['cloud'] for r in group)
        pending = sum(r.get('pending',False) for r in group)
        if pending and len(group)==1:
            return 'Downloading'
        if len(group)==1:
            return 'PC and Drive' if local and cloud else 'On this PC' if local else 'Drive only'
        return f'{local} on PC · {cloud} on Drive' + (f' · {pending} downloading' if pending else '')
    def refresh():
        nonlocal rows,previous
        import time
        try:
            data = library.inventory()
            known = {r['id'] for r in data}
            for item,rec in library.records().items():
                if item not in known and library.ID.fullmatch(item) and rec.get('status') in ('queued','downloading'):
                    data.append(dict(id=item,group=item.split(':')[0],rec=rec,local=False,cloud=False,
                                     pending=True,since=(rec.get('createdAt') or time.time()*1000)/1000))
            update_gallery(data)
            if active_group and not any(r['group']==active_group for r in data):
                show_gallery(None)
            with library.database() as db:
                flags = dict(db.execute('SELECT k,value FROM flags'))
            connecting = login and login.poll() is None
            status.set_text(('Waiting for Google sign-in.' if connecting else flags.get('status','Checking archive…'))+
                            ('  '+flags['action'] if flags.get('action') else ''))
            connect_button.set_sensitive(not connecting and not library.configured())
            data = [r for r in data if r['group'] == active_group]
            key = [(r['id'],r['local'],r['cloud'],r['since'],r['rec'].get('fileName')) for r in data]
            if key == previous:
                return True
            previous = key
            model.clear()
            rows = {r['id']:r for r in data}
            def append(parent,name,group):
                date = time.strftime('%b %d, %Y',time.localtime(max(r['since'] for r in group)))
                return model.append(parent,[name,storage(group),date,[r['id'] for r in group]])
            for _,group in library.retention(data):
                r = group[0]
                filename = Path(r['rec'].get('fileName') or r['rec'].get('title') or r['group']).stem
                if ':' not in r['id']:
                    append(None,filename,group)
                    continue
                import re
                title = re.split(r'[ ._-]+(?:S\d+E\d+|\d+x\d+)',filename,flags=re.I)[0].replace('.',' ')
                parent = append(None,title,group)
                seasons = {}
                for ep in sorted(group,key=lambda x:tuple(map(int,x['id'].split(':')[1:]))):
                    n = int(ep['id'].split(':')[1])
                    seasons.setdefault(n,[]).append(ep)
                for season,eps in seasons.items():
                    branch = append(parent,f'Season {season}',eps)
                    for ep in eps:
                        append(branch,f"Episode {int(ep['id'].split(':')[2])}",[ep])
            select()
        except (OSError,ValueError,KeyError) as e:
            status.set_text(str(e))
        return True
    refresh()
    GLib.timeout_add_seconds(5,refresh)
