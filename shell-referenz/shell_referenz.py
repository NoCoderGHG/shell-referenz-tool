#!/usr/bin/env python3
"""
Shell-Referenz-Tool
Kuratiertes Cheatsheet fuer Shell-Befehle (bash, zsh, ksh, fish, dash),
mit Live-man-Page-Anzeige und eigenen Snippets/Notizen.
MIT License - NoCoderGHG
"""

import gi
gi.require_version("Gtk", "3.0")
from gi.repository import Gtk, GLib

import json
import locale
import os
import shutil
import subprocess
import uuid
from pathlib import Path

APP_DIR = Path(__file__).parent
CONFIG_DIR = Path.home() / ".config" / "shell-referenz"
CONFIG_FILE = CONFIG_DIR / "config.json"
SNIPPETS_FILE = CONFIG_DIR / "snippets.json"
I18N_DIR = APP_DIR / "i18n"
DATA_FILE = APP_DIR / "data" / "commands.json"

SHELLS = ["bash", "zsh", "ksh", "fish", "dash"]


def is_shell_installed(shell_name):
    return shutil.which(shell_name) is not None

SUPPORTED_LANGUAGES = {
    "de": "Deutsch",
    "en": "English",
    "fr": "Français",
    "es": "Español",
    "it": "Italiano",
    "pt": "Português",
    "nl": "Nederlands",
    "pl": "Polski",
    "ru": "Русский",
    "tr": "Türkçe",
    "zh": "中文",
    "ja": "日本語",
}

DEFAULT_CONFIG = {"lang": "system", "shell": "bash"}


# ── Config & i18n ─────────────────────────────────────────────────────────────

def load_config():
    CONFIG_DIR.mkdir(parents=True, exist_ok=True)
    if CONFIG_FILE.exists():
        try:
            with open(CONFIG_FILE) as f:
                cfg = json.load(f)
            for k, v in DEFAULT_CONFIG.items():
                cfg.setdefault(k, v)
            return cfg
        except Exception:
            pass
    return dict(DEFAULT_CONFIG)


def save_config(cfg):
    CONFIG_DIR.mkdir(parents=True, exist_ok=True)
    with open(CONFIG_FILE, "w") as f:
        json.dump(cfg, f, indent=2)


def detect_system_lang():
    try:
        loc = locale.getlocale()[0] or ""
    except Exception:
        loc = ""
    if not loc:
        loc = os.environ.get("LANG", "")
    code = loc.lower().split("_")[0].split(".")[0]
    if code in SUPPORTED_LANGUAGES and (I18N_DIR / f"{code}.json").exists():
        return code
    return "de" if code == "de" else "en"


def resolve_lang(setting):
    if setting == "system":
        return detect_system_lang()
    return setting


def load_i18n(lang):
    en = {}
    en_path = I18N_DIR / "en.json"
    if en_path.exists():
        with open(en_path) as f:
            en = json.load(f)
    if lang == "en":
        return en
    path = I18N_DIR / f"{lang}.json"
    if not path.exists():
        return en
    with open(path) as f:
        strings = json.load(f)
    for k, v in en.items():
        strings.setdefault(k, v)
    return strings


def build_lang_options(strings):
    """Liste (code, label) fuer das Sprachmenue. Sprachen ohne eigene
    i18n-Datei werden mit "(EN)" markiert (Fallback auf Englisch)."""
    opts = [("system", t(strings, "lang_system")),
            ("de", t(strings, "lang_de")),
            ("en", t(strings, "lang_en"))]
    for code, name in SUPPORTED_LANGUAGES.items():
        if code in ("de", "en"):
            continue
        label = name if (I18N_DIR / f"{code}.json").exists() else f"{name} (EN)"
        opts.append((code, label))
    return opts


def build_lang_lists(strings):
    """Wie build_lang_options, aber als getrennte Listen (codes, labels)."""
    codes, items = [], []
    for code, label in build_lang_options(strings):
        codes.append(code)
        items.append(label)
    return codes, items


def t(strings, key, **kwargs):
    s = strings.get(key, key)
    for k, v in kwargs.items():
        s = s.replace("{" + k + "}", str(v))
    return s


# ── Befehlsdaten & Snippets ─────────────────────────────────────────────────────

def load_commands():
    if not DATA_FILE.exists():
        return {"categories": []}
    try:
        with open(DATA_FILE) as f:
            return json.load(f)
    except Exception:
        return {"categories": []}


def load_snippets():
    if SNIPPETS_FILE.exists():
        try:
            with open(SNIPPETS_FILE) as f:
                return json.load(f)
        except Exception:
            return []
    return []


def save_snippets(snippets):
    CONFIG_DIR.mkdir(parents=True, exist_ok=True)
    with open(SNIPPETS_FILE, "w") as f:
        json.dump(snippets, f, indent=2, ensure_ascii=False)


def fetch_man_page(name):
    """Liefert den Text einer man-Page oder None, falls nicht vorhanden."""
    if not name:
        return None
    env = dict(os.environ)
    env["MANPAGER"] = "cat"
    env["MANWIDTH"] = "100"
    try:
        result = subprocess.run(
            ["man", name], capture_output=True, text=True, env=env, timeout=5
        )
        if result.returncode == 0 and result.stdout.strip():
            return result.stdout
    except Exception:
        pass
    return None


# ── Snippet-Dialog ───────────────────────────────────────────────────────────────

class SnippetDialog(Gtk.Dialog):
    def __init__(self, parent, strings, snippet=None):
        title = t(strings, "snippet_edit_title") if snippet else t(strings, "snippet_add_title")
        super().__init__(title=title, transient_for=parent, flags=0)
        self.add_buttons(
            t(strings, "btn_cancel"), Gtk.ResponseType.CANCEL,
            t(strings, "btn_save"), Gtk.ResponseType.OK,
        )
        self.set_default_size(440, -1)

        box = self.get_content_area()
        box.set_spacing(6)
        box.set_border_width(12)

        grid = Gtk.Grid(column_spacing=8, row_spacing=6)
        grid.set_hexpand(True)
        box.pack_start(grid, True, True, 0)

        self.entry_name = Gtk.Entry()
        self.entry_syntax = Gtk.Entry()
        self.entry_name.set_hexpand(True)
        self.entry_syntax.set_hexpand(True)

        self.buf_description = Gtk.TextBuffer()
        self.buf_example = Gtk.TextBuffer()

        rows = [
            (t(strings, "lbl_name"), self.entry_name, None),
            (t(strings, "lbl_syntax"), self.entry_syntax, None),
            (t(strings, "lbl_description"), None, self.buf_description),
            (t(strings, "lbl_example"), None, self.buf_example),
        ]

        for row, (label_text, entry, buf) in enumerate(rows):
            lbl = Gtk.Label(label=label_text)
            lbl.set_xalign(0)
            lbl.set_yalign(0)
            grid.attach(lbl, 0, row, 1, 1)
            if entry is not None:
                grid.attach(entry, 1, row, 1, 1)
            else:
                tv = Gtk.TextView(buffer=buf)
                tv.set_wrap_mode(Gtk.WrapMode.WORD)
                sw = Gtk.ScrolledWindow()
                sw.set_size_request(-1, 60)
                sw.set_shadow_type(Gtk.ShadowType.IN)
                sw.add(tv)
                grid.attach(sw, 1, row, 1, 1)

        if snippet:
            self.entry_name.set_text(snippet.get("name", ""))
            self.entry_syntax.set_text(snippet.get("syntax", ""))
            self.buf_description.set_text(snippet.get("description", ""))
            self.buf_example.set_text(snippet.get("example", ""))

        box.show_all()

    def get_values(self):
        desc = self.buf_description.get_text(
            self.buf_description.get_start_iter(), self.buf_description.get_end_iter(), False
        )
        ex = self.buf_example.get_text(
            self.buf_example.get_start_iter(), self.buf_example.get_end_iter(), False
        )
        return {
            "name": self.entry_name.get_text().strip(),
            "syntax": self.entry_syntax.get_text().strip(),
            "description": desc.strip(),
            "example": ex.strip(),
        }


# ── Hauptfenster ─────────────────────────────────────────────────────────────────

class BashRefWindow(Gtk.Window):
    def __init__(self):
        super().__init__()
        self.set_default_size(860, 580)

        self.cfg = load_config()
        self.strings = load_i18n(resolve_lang(self.cfg.get("lang", "system")))
        s = self.strings

        resolved = resolve_lang(self.cfg.get("lang", "system"))
        self.data_lang = resolved if resolved in ("de", "en") else "en"

        self.current_shell = self.cfg.get("shell", "bash")
        if self.current_shell not in SHELLS:
            self.current_shell = "bash"

        self.commands_data = load_commands()
        self.snippets = load_snippets()
        self.all_items = []
        self._search_text = ""
        self._man_cache = {}

        self.set_title(t(s, "app_title"))

        # HeaderBar
        header = Gtk.HeaderBar()
        header.set_show_close_button(True)
        header.props.title = t(s, "app_title")
        self.set_titlebar(header)

        about_btn = Gtk.Button()
        about_btn.set_image(Gtk.Image.new_from_icon_name("help-about-symbolic", Gtk.IconSize.BUTTON))
        about_btn.set_tooltip_text(t(self.strings, "tooltip_about"))
        about_btn.connect("clicked", self._on_about)
        header.pack_end(about_btn)

        self.shell_menu_btn = Gtk.MenuButton()
        self.shell_menu_btn.set_size_request(100, -1)
        self._shell_label = Gtk.Label()
        self.shell_menu_btn.add(self._shell_label)
        shell_menu = Gtk.Menu()
        shell_group = []
        for shell in SHELLS:
            item = Gtk.RadioMenuItem.new_with_label(shell_group, shell)
            shell_group = item.get_group()
            if shell == self.current_shell:
                item.set_active(True)
                self._shell_label.set_text(shell)
            item.connect("activate", self._on_shell_menu_item, shell)
            shell_menu.append(item)
        shell_menu.show_all()
        self.shell_menu_btn.set_popup(shell_menu)
        header.pack_end(self.shell_menu_btn)

        self._lang_options = build_lang_options(self.strings)
        self.lang_menu_btn = Gtk.MenuButton()
        self.lang_menu_btn.set_size_request(170, -1)
        self._lang_label = Gtk.Label()
        self.lang_menu_btn.add(self._lang_label)
        lang_menu = Gtk.Menu()
        group = []
        current_lang = self.cfg.get("lang", "system")
        for code, key in self._lang_options:
            item = Gtk.RadioMenuItem.new_with_label(group, t(s, key))
            group = item.get_group()
            if code == current_lang:
                item.set_active(True)
                self._lang_label.set_text(t(s, key))
            item.connect("activate", self._on_lang_menu_item, code)
            lang_menu.append(item)
        lang_menu.show_all()
        self.lang_menu_btn.set_popup(lang_menu)
        header.pack_end(self.lang_menu_btn)

        # Layout
        hpaned = Gtk.Paned(orientation=Gtk.Orientation.HORIZONTAL)
        hpaned.set_border_width(8)
        hpaned.set_position(280)
        self.add(hpaned)

        # Left: search + tree + add button
        left_box = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=6)
        left_box.set_size_request(260, -1)
        hpaned.pack1(left_box, resize=False, shrink=False)

        self.search_entry = Gtk.SearchEntry()
        self.search_entry.set_placeholder_text(t(s, "search_placeholder"))
        self.search_entry.connect("search-changed", self._on_search_changed)
        left_box.pack_start(self.search_entry, False, False, 0)

        self.shell_status_label = Gtk.Label()
        self.shell_status_label.set_xalign(0)
        self.shell_status_label.get_style_context().add_class("dim-label")
        self.shell_status_label.set_line_wrap(True)
        left_box.pack_start(self.shell_status_label, False, False, 0)
        self._update_shell_status()

        self.tree_store = Gtk.TreeStore(str, str, int)  # label, kind, index
        self.tree_filter = self.tree_store.filter_new()
        self.tree_filter.set_visible_func(self._filter_func)
        self.tree_view = Gtk.TreeView(model=self.tree_filter)
        self.tree_view.set_headers_visible(False)
        renderer = Gtk.CellRendererText()
        column = Gtk.TreeViewColumn("", renderer, text=0)
        self.tree_view.append_column(column)
        self.tree_view.get_selection().connect("changed", self._on_selection_changed)

        tree_scroll = Gtk.ScrolledWindow()
        tree_scroll.set_vexpand(True)
        tree_scroll.set_shadow_type(Gtk.ShadowType.IN)
        tree_scroll.add(self.tree_view)
        left_box.pack_start(tree_scroll, True, True, 0)

        btn_add_snippet = Gtk.Button(label=t(s, "btn_add_snippet"))
        btn_add_snippet.connect("clicked", self._on_add_snippet)
        left_box.pack_start(btn_add_snippet, False, False, 0)

        # Right: details
        right_scroll = Gtk.ScrolledWindow()
        hpaned.pack2(right_scroll, resize=True, shrink=False)

        self.detail_box = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=10)
        self.detail_box.set_border_width(12)
        right_scroll.add(self.detail_box)

        self._rebuild_tree()
        self._show_placeholder()

    # ── Tree / Filter ────────────────────────────────────────────────────────

    def _rebuild_tree(self):
        self.tree_store.clear()
        self.all_items = []
        s = self.strings

        for cat in self.commands_data.get("categories", []):
            cat_label = cat.get(f"name_{self.data_lang}") or cat.get("name_en") or cat.get("id", "")
            cat_iter = self.tree_store.append(None, [cat_label, "category", -1])
            for cmd in cat.get("commands", []):
                desc = cmd.get(f"description_{self.data_lang}") or cmd.get("description_en", "")
                variant = cmd.get("shell_variants", {}).get(self.current_shell, {})
                note = variant.get(f"note_{self.data_lang}") or variant.get("note_en")
                item = {
                    "kind": "command",
                    "name": cmd["name"],
                    "syntax": variant.get("syntax", cmd.get("syntax", cmd["name"])),
                    "description": desc,
                    "example": variant.get("example", cmd.get("example", "")),
                    "man": cmd.get("man", cmd["name"]),
                    "shell_note": note,
                }
                self.all_items.append(item)
                self.tree_store.append(cat_iter, [cmd["name"], "command", len(self.all_items) - 1])

        # Eigene Eintraege
        own_iter = self.tree_store.append(None, [t(s, "category_own"), "category", -1])
        for snip in self.snippets:
            item = dict(snip)
            item["kind"] = "snippet"
            item.setdefault("man", (snip.get("syntax", "").split() or [""])[0])
            self.all_items.append(item)
            self.tree_store.append(own_iter, [snip.get("name", "?"), "snippet", len(self.all_items) - 1])

    def _filter_func(self, model, it, _data):
        if not self._search_text:
            return True
        idx = model[it][2]
        if idx >= 0:
            item = self.all_items[idx]
            haystack = " ".join([
                item.get("name", ""), item.get("syntax", ""), item.get("description", "")
            ]).lower()
            return self._search_text in haystack
        # Kategorie-Zeile: sichtbar, wenn ein Kind sichtbar ist
        child = model.iter_children(it)
        while child:
            if self._filter_func(model, child, _data):
                return True
            child = model.iter_next(child)
        return False

    def _on_search_changed(self, entry):
        self._search_text = entry.get_text().strip().lower()
        self.tree_filter.refilter()
        if self._search_text:
            self.tree_view.expand_all()

    def _on_selection_changed(self, selection):
        model, it = selection.get_selected()
        if it is None:
            return
        idx = model[it][2]
        if idx < 0:
            self._show_placeholder()
            return
        self._show_item(self.all_items[idx])

    # ── Detailansicht ────────────────────────────────────────────────────────

    def _clear_detail(self):
        for child in self.detail_box.get_children():
            self.detail_box.remove(child)

    def _show_placeholder(self):
        self._clear_detail()
        lbl = Gtk.Label(label=t(self.strings, "select_hint"))
        lbl.get_style_context().add_class("dim-label")
        self.detail_box.pack_start(lbl, False, False, 0)
        self.detail_box.show_all()

    def _make_field(self, label_text, value, mono=False):
        box = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=2)
        lbl = Gtk.Label()
        lbl.set_markup(f"<b>{GLib.markup_escape_text(label_text)}</b>")
        lbl.set_xalign(0)
        box.pack_start(lbl, False, False, 0)
        val = Gtk.Label()
        val.set_xalign(0)
        val.set_selectable(True)
        val.set_line_wrap(True)
        escaped = GLib.markup_escape_text(value)
        val.set_markup(f"<tt>{escaped}</tt>" if mono else escaped)
        box.pack_start(val, False, False, 0)
        return box

    def _show_item(self, item):
        self._clear_detail()
        s = self.strings

        name_lbl = Gtk.Label()
        name_lbl.set_markup(
            f"<span size='x-large' weight='bold'>{GLib.markup_escape_text(item.get('name', ''))}</span>"
        )
        name_lbl.set_xalign(0)
        self.detail_box.pack_start(name_lbl, False, False, 0)

        if item.get("syntax"):
            self.detail_box.pack_start(self._make_field(t(s, "lbl_syntax"), item["syntax"], mono=True), False, False, 0)
        if item.get("description"):
            self.detail_box.pack_start(self._make_field(t(s, "lbl_description"), item["description"]), False, False, 0)
        if item.get("example"):
            self.detail_box.pack_start(self._make_field(t(s, "lbl_example"), item["example"], mono=True), False, False, 0)

        if item.get("shell_note"):
            note_lbl = Gtk.Label()
            note_text = t(s, "shell_note_label", shell=self.current_shell) + "\n" + item["shell_note"]
            note_lbl.set_markup(GLib.markup_escape_text(note_text))
            note_lbl.set_xalign(0)
            note_lbl.set_line_wrap(True)
            note_lbl.get_style_context().add_class("dim-label")
            self.detail_box.pack_start(note_lbl, False, False, 0)

        btn_box = Gtk.Box(spacing=6)

        man_target = item.get("man") or item.get("name", "")
        btn_man = Gtk.Button(label=t(s, "btn_show_man"))
        btn_man.connect("clicked", lambda b: self._show_man(man_target))
        btn_box.pack_start(btn_man, False, False, 0)

        if item["kind"] == "snippet":
            btn_edit = Gtk.Button(label=t(s, "btn_edit_snippet"))
            btn_edit.connect("clicked", lambda b: self._on_edit_snippet(item))
            btn_box.pack_start(btn_edit, False, False, 0)

            btn_remove = Gtk.Button(label=t(s, "btn_remove_snippet"))
            btn_remove.get_style_context().add_class("destructive-action")
            btn_remove.connect("clicked", lambda b: self._on_remove_snippet(item))
            btn_box.pack_start(btn_remove, False, False, 0)

        self.detail_box.pack_start(btn_box, False, False, 6)
        self.detail_box.show_all()

    def _update_shell_status(self):
        s = self.strings
        if is_shell_installed(self.current_shell):
            text = t(s, "shell_status_installed", shell=self.current_shell)
        else:
            text = t(s, "shell_status_not_installed", shell=self.current_shell)
        self.shell_status_label.set_text(text)

    def _on_shell_menu_item(self, item, shell):
        if not item.get_active():
            return
        if shell == self.current_shell:
            return
        self.current_shell = shell
        self.cfg["shell"] = shell
        save_config(self.cfg)
        self._shell_label.set_text(shell)
        self._update_shell_status()
        self._rebuild_tree()
        self._show_placeholder()

    # ── man-Page ─────────────────────────────────────────────────────────────

    def _show_man(self, name):
        if name not in self._man_cache:
            self._man_cache[name] = fetch_man_page(name) or ""
        text = self._man_cache[name]

        if not text:
            dlg = Gtk.MessageDialog(
                transient_for=self, modal=True,
                message_type=Gtk.MessageType.INFO,
                buttons=Gtk.ButtonsType.OK,
                text=t(self.strings, "man_not_found", name=name),
            )
            dlg.run()
            dlg.destroy()
            return

        dlg = Gtk.Dialog(title=t(self.strings, "man_dialog_title", name=name), transient_for=self, modal=True)
        dlg.add_button(t(self.strings, "btn_close"), Gtk.ResponseType.CLOSE)
        dlg.set_default_size(700, 500)

        scroll = Gtk.ScrolledWindow()
        scroll.set_shadow_type(Gtk.ShadowType.IN)
        tv = Gtk.TextView()
        tv.set_editable(False)
        tv.set_cursor_visible(False)
        tv.set_monospace(True)
        tv.set_left_margin(6)
        tv.set_right_margin(6)
        tv.get_buffer().set_text(text)
        scroll.add(tv)

        box = dlg.get_content_area()
        box.pack_start(scroll, True, True, 0)
        dlg.show_all()
        dlg.run()
        dlg.destroy()

    # ── Snippets ─────────────────────────────────────────────────────────────

    def _on_add_snippet(self, _btn):
        dlg = SnippetDialog(self, self.strings)
        if dlg.run() == Gtk.ResponseType.OK:
            values = dlg.get_values()
            if values["name"]:
                values["id"] = str(uuid.uuid4())
                self.snippets.append(values)
                save_snippets(self.snippets)
                self._rebuild_tree()
        dlg.destroy()

    def _on_edit_snippet(self, item):
        dlg = SnippetDialog(self, self.strings, snippet=item)
        if dlg.run() == Gtk.ResponseType.OK:
            values = dlg.get_values()
            if values["name"]:
                values["id"] = item.get("id")
                for i, snip in enumerate(self.snippets):
                    if snip.get("id") == item.get("id"):
                        self.snippets[i] = values
                        break
                save_snippets(self.snippets)
                self._rebuild_tree()
                self._show_placeholder()
        dlg.destroy()

    def _on_remove_snippet(self, item):
        dlg = Gtk.MessageDialog(
            transient_for=self, modal=True,
            message_type=Gtk.MessageType.QUESTION,
            buttons=Gtk.ButtonsType.YES_NO,
            text=t(self.strings, "confirm_remove_snippet", name=item.get("name", "")),
        )
        response = dlg.run()
        dlg.destroy()
        if response == Gtk.ResponseType.YES:
            self.snippets = [snip for snip in self.snippets if snip.get("id") != item.get("id")]
            save_snippets(self.snippets)
            self._rebuild_tree()
            self._show_placeholder()

    # ── About / Sprache ──────────────────────────────────────────────────────

    def _on_about(self, _btn):
        dlg = Gtk.AboutDialog(transient_for=self, modal=True)
        dlg.set_program_name(t(self.strings, "app_title"))
        dlg.set_version("1.0")
        dlg.set_comments(t(self.strings, "about_comments"))
        dlg.set_license_type(Gtk.License.MIT_X11)
        dlg.run()
        dlg.destroy()

    def _on_lang_menu_item(self, item, code):
        if not item.get_active():
            return
        if code == self.cfg.get("lang"):
            return
        self.cfg["lang"] = code
        save_config(self.cfg)
        for c, key in self._lang_options:
            if c == code:
                self._lang_label.set_text(t(self.strings, key))
                break
        new_strings = load_i18n(resolve_lang(code))
        dlg = Gtk.MessageDialog(
            transient_for=self, flags=0,
            message_type=Gtk.MessageType.INFO,
            buttons=Gtk.ButtonsType.OK,
            text=t(new_strings, "restart_hint"),
        )
        dlg.run()
        dlg.destroy()


def main():
    win = BashRefWindow()
    win.connect("destroy", Gtk.main_quit)
    win.show_all()
    win._show_placeholder()
    Gtk.main()


if __name__ == "__main__":
    main()
