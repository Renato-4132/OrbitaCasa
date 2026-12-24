#!/usr/bin/env python3
# -*- coding: utf-8 -*-

import os
import sys
import time
import json
import shutil
import platform
import subprocess
import threading
import urllib.request
import webbrowser
import datetime
import tkinter as tk
from tkinter import ttk

import requests

LIBRERIE_PIP_INFO = [
    ("pip",          "Gestore pacchetti Python"),
    ("tkcalendar",   "Calendario"),
    ("flask",        "Web Server (flask)"),
    ("requests",     "Richieste HTTP"),
    ("google-genai", "Google Gemini AI"),
    ("Pillow",       "Immagini (PIL)"),
    ("PyMuPDF",      "Visualizzatore PDF"),
    ("pystray",      "System Tray (solo Windows)"),
    ("segno",        "Generatore QR"),
    ("openpyxl",     "Esportazione Excel"),
    ("cryptography", "Crittografia SSL"),
    ("certifi",      "Certificati SSL"),
    ("yfinance",     "Mercati Finanziari"),
    ("tkinterdnd2",  "Drag & Drop documenti"),
    ("webauthn",     "Autenticazione biometrica"),
]

def _user_agent_sync():
    import __main__ as _app
    return f"{_app.NAME}-Sync"


def _imposta_permessi_file(nome_file, nome_tmp):
    if os.name == "nt":
        return
    try:
        if os.path.exists(nome_file):
            shutil.copymode(nome_file, nome_tmp)
        if str(nome_file).endswith((".py", ".pyw")):
            os.chmod(nome_tmp, os.stat(nome_tmp).st_mode | 0o111)
    except Exception as perm_err:
        print(f"[{datetime.datetime.now().strftime('%H:%M:%S')}] Impossibile impostare i permessi su {nome_file}: {perm_err}")

def _dopo(win, fn):
    def _w():
        try:
            fn()
        except tk.TclError:
            pass
    try:
        win.after(0, _w)
    except tk.TclError:
        pass

def _log_errore_aggiornamento(titolo, err):
    try:
        import __main__ as _app
        import traceback
        percorso_log = os.path.join(_app.DB_DIR, "error_log.txt")
        if os.path.exists(percorso_log) and os.path.getsize(percorso_log) > 50 * 1024:
            with open(percorso_log, "w", encoding="utf-8") as f_clear:
                f_clear.write(f"--- LOG RESETTATO PER DIMENSIONI ECCESSIVE ({datetime.datetime.now()}) ---\n")
        with open(percorso_log, "a", encoding="utf-8") as f:
            ora = datetime.datetime.now().strftime("%d-%m-%Y %H:%M:%S")
            f.write(f"⚠️ {titolo} ({ora})\n")
            f.write("".join(traceback.format_exception(type(err), err, err.__traceback__)) + "\n")
            f.write("-" * 50 + "\n\n")
    except Exception:
        pass

def _rimuovi_dir_robusto(percorso):
    if not os.path.exists(percorso):
        return True
    def _sblocca_e_riprova(func, path, *_):
        try:
            os.chmod(path, 0o700)
            func(path)
        except Exception:
            pass
    for _ in range(3):
        if sys.version_info >= (3, 12):
            shutil.rmtree(percorso, onexc=_sblocca_e_riprova)
        else:
            shutil.rmtree(percorso, onerror=_sblocca_e_riprova)
        if not os.path.exists(percorso):
            return True
        time.sleep(0.4)
    return not os.path.exists(percorso)

def _crea_backup_moduli(moduli_dir, moduli_bak_dir):
    import tempfile
    if not os.path.isdir(moduli_dir):
        return
    for vecchio in (moduli_bak_dir + "_new", moduli_bak_dir + "_old"):
        _rimuovi_dir_robusto(vecchio)
    staging = tempfile.mkdtemp(prefix="orbitacasa_bak_")
    try:
        copia = os.path.join(staging, "moduli")
        try:
            shutil.copytree(moduli_dir, copia,
                            ignore=shutil.ignore_patterns("__pycache__", "*.pyc"))
        except shutil.Error as e:
            if any(str(x[0]).endswith(".py") for x in e.args[0]):
                raise
        if not _rimuovi_dir_robusto(moduli_bak_dir):
            raise OSError(
                f"Il vecchio backup '{moduli_bak_dir}' e' bloccato e non si riesce a eliminare "
                f"(OneDrive/antivirus?). Eliminalo a mano e riprova.")
        try:
            os.replace(copia, moduli_bak_dir)
        except OSError:
            shutil.copytree(copia, moduli_bak_dir)
    finally:
        _rimuovi_dir_robusto(staging)

# Controllo Manuale Forzato dell'Aggiornamento Software (conferma utente + riavvio)
def forza_aggiorna(self):
    import __main__ as _app
    GITHUB_FILE_URL = _app.GITHUB_FILE_URL
    NOME_FILE = _app.NOME_FILE
    if getattr(_app, "DISABILITA_SYNC_MODULI_TEST", False):
        self.show_toast("[TEST] Modalità test attiva: aggiornamento forzato disattivato.", duration=3000)
        return
    if not getattr(self, '_lic_ok', False):
        self.show_toast("Nessuna licenza attiva.", duration=3000)
        return
    messaggio_conferma = (
        "Forzare l'aggiornamento del software?\n\n"
        "L'applicazione verrà chiusa e riavviata\n"
    )
    risposta = self.show_custom_askyesno(
        title="Aggiornamento",
        message=messaggio_conferma
    )
    if risposta:
        self.aggiorna(GITHUB_FILE_URL, NOME_FILE)
    else:
        self.show_custom_warning("Annullato", "❌ Aggiornamento forzato annullato dall'utente.")

# Esecuzione dell'Aggiornamento del Software con Backup e Riavvio Automatico
def aggiorna(self, url, nome_file):
    import __main__ as _app
    if getattr(_app, "DISABILITA_SYNC_MODULI_TEST", False):
        print(f"[{datetime.datetime.now().strftime('%H:%M:%S')}] [TEST] Aggiornamento .pyw bloccato")
        return
    APRI_BROWSER = _app.APRI_BROWSER
    URL_QST = _app.URL_QST
    MODULI_DIR = _app.MODULI_DIR
    MODULI_BAK_DIR = _app.MODULI_BAK_DIR
    REPO_OWNER = getattr(_app, "REPO_OWNER", None)
    REPO_NAME = getattr(_app, "REPO_NAME", None)
    BRANCH_PRINCIPALE = getattr(_app, "BRANCH_PRINCIPALE", None)
    _boot_git_blob_sha1 = getattr(_app, "_boot_git_blob_sha1", None)
    import subprocess, sys, os, py_compile
    import time
    self.update()
    nome_backup = f"{nome_file}.bak"
    nome_tmp = f"{nome_file}.tmp"
    try:
        if REPO_OWNER and REPO_NAME and _boot_git_blob_sha1 and os.path.exists(nome_file):
            try:
                contents_url = f"https://api.github.com/repos/{REPO_OWNER}/{REPO_NAME}/contents/{nome_file}"
                params = {"ref": BRANCH_PRINCIPALE} if BRANCH_PRINCIPALE else {}
                resp = requests.get(contents_url, params=params, timeout=5)
                resp.raise_for_status()
                sha_remoto = resp.json().get("sha", "")
                sha_locale = _boot_git_blob_sha1(nome_file)
                if sha_remoto and sha_locale == sha_remoto:
                    self.show_custom_warning("Aggiornamento", "Il file è già allineato all'ultima versione su GitHub.")
                    return
            except Exception as sha_err:
                print(f"[{datetime.datetime.now().strftime('%H:%M:%S')}] Impossibile verificare lo SHA remoto prima dell'aggiornamento: {sha_err}")
        try:
            urllib.request.urlretrieve(url, nome_tmp)
            if nome_file.endswith((".py", ".pyw")):
                py_compile.compile(nome_tmp, doraise=True)
            print(f"[{datetime.datetime.now().strftime('%H:%M:%S')}] Download completato e validato: {nome_file}")
        except Exception as download_err:
            print(f"[{datetime.datetime.now().strftime('%H:%M:%S')}] ERRORE download/validazione: {download_err}")
            if os.path.exists(nome_tmp):
                os.remove(nome_tmp)
            self.show_custom_warning("Attenzione", "❌ Aggiornamento NON completato! \n\n Problema di rete/download o file scaricato non valido. 😕")
            return
        try:
            _crea_backup_moduli(MODULI_DIR, MODULI_BAK_DIR)
        except Exception as moduli_backup_err:
            _log_errore_aggiornamento("ERRORE BACKUP MODULI (aggiornamento)", moduli_backup_err)
            print(f"[{datetime.datetime.now().strftime('%H:%M:%S')}] ERRORE backup moduli: {moduli_backup_err}")
            self.show_custom_warning("Attenzione", f"Impossibile creare il backup dei moduli. Aggiornamento annullato.\n\nMotivo: {moduli_backup_err}")
            os.remove(nome_tmp)
            return
        if os.path.exists(nome_file):
            try:
                shutil.copy2(nome_file, nome_backup)
            except Exception as backup_err:
                print(f"[{datetime.datetime.now().strftime('%H:%M:%S')}] ERRORE backup: {backup_err}")
                self.show_custom_warning("Attenzione", "Impossibile creare il backup. Aggiornamento annullato.")
                os.remove(nome_tmp)
                return
        _imposta_permessi_file(nome_file, nome_tmp)
        os.replace(nome_tmp, nome_file)
        if APRI_BROWSER:
            webbrowser.open(URL_QST) 
            _app.APRI_BROWSER = False
        self.save_db()
        self._on_close_lock() 
        self.show_toast("Riavvio in corso. File aggiornato! ATTENDERE...", duration=2500)
        self.update()
        time.sleep(2)
        script_path = os.path.abspath(sys.argv[0])
        args = [sys.executable, script_path] + sys.argv[1:]
        if os.name == 'nt':
            subprocess.Popen(args, creationflags=0x00000008, shell=False, close_fds=True)
        else:
            subprocess.Popen(args, start_new_session=True, close_fds=True)
        os._exit(0)           
    except Exception as e:
        print(f"[{datetime.datetime.now().strftime('%H:%M:%S')}] ERRORE FATALE nell'aggiornamento: {str(e)}")
        self.show_custom_warning("Errore Grave", "Si è verificato un errore inatteso durante l'aggiornamento.")
        return

# Verifica in background se ci sono librerie pip aggiornabili (mostra bottone se sì)
def _check_librerie_in_background(self):
    import importlib.metadata as metadata
    import urllib.request, json as _json, threading
    LIBRERIE = [pkg for pkg, _ in LIBRERIE_PIP_INFO if pkg != "pip"]
    if platform.system() == "Windows":
        LIBRERIE.append("pywin32")
    LIBRERIE.append("pyopenssl")
    def _check():
        aggiornabili = 0
        falliti = 0
        for pkg in LIBRERIE:
            try:
                ver_inst = metadata.version(pkg)
            except metadata.PackageNotFoundError:
                continue
            try:
                with urllib.request.urlopen(
                    f"https://pypi.org/pypi/{pkg}/json", timeout=5
                ) as resp:
                    ver_pypi = _json.loads(resp.read().decode())["info"]["version"]
                if ver_pypi != ver_inst:
                    aggiornabili += 1
            except Exception:
                falliti += 1
                continue
        def _aggiorna_ui():
            if not self.winfo_exists():
                return
            if aggiornabili > 0:
                self.btn_aggiorna_lib.pack(side=tk.LEFT, padx=(4, 0))
                print(f"[{datetime.datetime.now().strftime('%H:%M:%S')}] "
                      f"{aggiornabili} librer{'ia' if aggiornabili == 1 else 'ie'} aggiornabil{'e' if aggiornabili == 1 else 'i'}")
            elif falliti == len(LIBRERIE):
                print(f"[{datetime.datetime.now().strftime('%H:%M:%S')}] "
                      f"Check librerie fallito (offline?)")
            else:
                self.btn_aggiorna_lib.pack_forget()
                print(f"[{datetime.datetime.now().strftime('%H:%M:%S')}] "
                      f"Librerie tutte aggiornate.")
            _t = getattr(self, "_timer_check_lib", None)
            if _t is not None:
                try:
                    self.after_cancel(_t)
                except Exception:
                    pass
            self._timer_check_lib = self.after(21600000, self._check_librerie_in_background)
        self.after(0, _aggiorna_ui)
    threading.Thread(target=_check, daemon=True).start()

# Controllo automatico in background dei Moduli rispetto al repository GitHub
def _check_moduli_in_background(self):
    import threading
    import __main__ as _app
    if getattr(_app, "DISABILITA_SYNC_MODULI_TEST", False):
        print(f"[{datetime.datetime.now().strftime('%H:%M:%S')}] [TEST] Check moduli in background disattivato")
        return
    MODULI_DIR = _app.MODULI_DIR
    _boot_lista_moduli_remoti = _app._boot_lista_moduli_remoti
    _boot_git_blob_sha1 = _app._boot_git_blob_sha1
    _boot_pyw_allineato = _app._boot_pyw_allineato
    def _check():
        if not _boot_pyw_allineato():
            def _salta():
                if not self.winfo_exists():
                    return
                print(f"[{datetime.datetime.now().strftime('%H:%M:%S')}] "
                      f".pyw non allineato: controllo moduli saltato.")
                self.after(21600000, self._check_moduli_in_background)
            self.after(0, _salta)
            return
        try:
            elenco = _boot_lista_moduli_remoti()
        except Exception:
            elenco = None
        def _aggiorna_ui():
            if not self.winfo_exists():
                return
            if elenco is None:
                print(f"[{datetime.datetime.now().strftime('%H:%M:%S')}] "
                      f"Check moduli fallito (offline?)")
            else:
                diversi = 0
                for voce in elenco:
                    nome = voce.get("name", "?")
                    dest = os.path.join(MODULI_DIR, nome)
                    sha_remoto = voce.get("sha", "")
                    if not os.path.isfile(dest):
                        diversi += 1
                        continue
                    if _boot_git_blob_sha1(dest) != sha_remoto:
                        diversi += 1
                if diversi > 0:
                    self.btn_verifica_moduli.pack(side=tk.LEFT, padx=(4, 0))
                    print(f"[{datetime.datetime.now().strftime('%H:%M:%S')}] "
                          f"{diversi} modul{'o' if diversi == 1 else 'i'} da aggiornare")
                else:
                    print(f"[{datetime.datetime.now().strftime('%H:%M:%S')}] "
                          f"Moduli tutti aggiornati.")
            self.after(21600000, self._check_moduli_in_background)
        self.after(0, _aggiorna_ui)
    threading.Thread(target=_check, daemon=True).start()

# Controllo automatico degli Aggiornamenti Software
def check_aggiornamento_con_api(self):
    import __main__ as _app
    splash_attivo = getattr(self, '_splash_reg', None) and self._splash_reg.winfo_exists()
    test_attivo = getattr(_app, "DISABILITA_SYNC_MODULI_TEST", False)
    if not splash_attivo and not test_attivo and self._licenza_valida():
        threading.Thread(target=self.check_aggiornamento_thread, daemon=True).start()
    self._job_aggiornamento = self.after(43200000, self.check_aggiornamento_con_api)

def check_aggiornamento_thread(self):
    import __main__ as _app
    RIMANDA_FILE = _app.RIMANDA_FILE
    REPO_OWNER = _app.REPO_OWNER
    REPO_NAME = _app.REPO_NAME
    NOME_FILE = _app.NOME_FILE
    BRANCH_PRINCIPALE = _app.BRANCH_PRINCIPALE
    _boot_git_blob_sha1 = _app._boot_git_blob_sha1
    ConnectionError = _app.ConnectionError
    RequestException = _app.RequestException
    import os
    from datetime import datetime, timezone
    try:
        if os.path.exists(RIMANDA_FILE):
            with open(RIMANDA_FILE, "r") as f:
                data = json.load(f)
                rimanda = datetime.strptime(data.get("rimanda_fino", ""), "%Y-%m-%d")
                if datetime.today() < rimanda:
                    data_visiva = rimanda.strftime("%d-%m-%Y")
                    print(f"[{datetime.now().strftime('%H:%M:%S')}] Aggiornamento Rimandato fino al {data_visiva}")
                    return
        api_url = f"https://api.github.com/repos/{REPO_OWNER}/{REPO_NAME}/commits"
        params = {"path": NOME_FILE, "per_page": 1}
        response = requests.get(api_url, params=params, timeout=5)
        response.raise_for_status()
        commits = response.json()
        if not commits:
            self.after(0, lambda: self.show_custom_warning("Controllo Aggiornamento",
                                     "Nessun commit trovato. Impossibile verificare lo stato."))
            return
        commit_date = commits[0]["commit"]["committer"]["date"]
        remote_time = datetime.strptime(commit_date, "%Y-%m-%dT%H:%M:%SZ").replace(microsecond=0)
        sha_locale = None
        sha_diversi = False
        try:
            contents_url = f"https://api.github.com/repos/{REPO_OWNER}/{REPO_NAME}/contents/{NOME_FILE}"
            contents_resp = requests.get(contents_url, params={"ref": BRANCH_PRINCIPALE}, timeout=5)
            contents_resp.raise_for_status()
            sha_remoto = contents_resp.json().get("sha", "")
            sha_locale = _boot_git_blob_sha1(NOME_FILE) if os.path.exists(NOME_FILE) else None
            if sha_locale == sha_remoto:
                print(f"[{datetime.now().strftime('%H:%M:%S')}] Software allineato all'ultimo commit (hash identico).")
                return
            sha_diversi = True
        except Exception as e:
            print(f"[{datetime.now().strftime('%H:%M:%S')}] Impossibile verificare lo SHA remoto, fallback su data: {e}")
        changelog_text = ""
        for commit in commits:
            date_str = commit["commit"]["committer"]["date"]
            commit_dt = datetime.strptime(date_str, "%Y-%m-%dT%H:%M:%SZ")
            message = commit["commit"]["message"].strip().replace('\r', '')
            lines = message.split('\n')
            subject = lines[0]
            body_lines = lines[1:]
            start_index = 0
            while start_index < len(body_lines):
                current_line = body_lines[start_index].strip()
                if not current_line or current_line == subject.strip():
                    start_index += 1
                else:
                    break
            body_lines = body_lines[start_index:]
            changelog_entry = f"▸ [{commit_dt.strftime('%d/%m/%y %H:%M')}] {subject}\n"
            if body_lines:
                for line in body_lines:
                    if line.strip():
                        changelog_entry += f"   → {line}\n"
                    else:
                        changelog_entry += "\n"
            changelog_entry += "\n"
            changelog_text += changelog_entry
        if not os.path.exists(NOME_FILE):
            def _avvisa_mancante():
                if self.state() == 'iconic':
                    self.deiconify()
                    self.lift()
                    self.focus_force()
                self.show_custom_warning(
                    "File mancante",
                    f"File '{NOME_FILE}' non trovato (rinominato o rimosso).\n\n"
                    "Vai in 'Opzioni' -> 'Forza Aggiornamento Software' per ripristinarlo."
                )
            self.after(0, _avvisa_mancante)
            return
        local_time = datetime.fromtimestamp(
            os.path.getmtime(NOME_FILE), timezone.utc
        ).replace(microsecond=0)
        if sha_diversi or remote_time.date() > local_time.date():
            self.after(0, lambda rt=remote_time, lt=local_time, ct=changelog_text:
                       self._mostra_popup_aggiornamento(rt, lt, ct))
        else:
            print(f"[{datetime.now().strftime('%H:%M:%S')}] Software allineato all'ultimo commit.")
    except ConnectionError:
        self.after(0, lambda: self.show_toast("Connessione assente o GitHub non raggiungibile."))
        print(f"[{datetime.now().strftime('%H:%M:%S')}] Connessione assente o GitHub non raggiungibile.")
    except RequestException as e:
        self.after(0, lambda err=e: self.show_toast(f"Limite GitHub superato o Errore API: {err}"))
        print(f"[{datetime.now().strftime('%H:%M:%S')}] Errore HTTP o API: {e}")
    except Exception as e:
        self.after(0, lambda err=e: self.show_toast(f"Errore generico: {err}"))
        print(f"[{datetime.now().strftime('%H:%M:%S')}] Errore generico durante il controllo aggiornamento: {e}")

def _mostra_popup_aggiornamento(self, remote_time, local_time, changelog_text):
    import __main__ as _app
    REPO_OWNER = _app.REPO_OWNER
    REPO_NAME = _app.REPO_NAME
    NOME_FILE = _app.NOME_FILE
    RIMANDA_FILE = _app.RIMANDA_FILE
    MODULI_DIR = _app.MODULI_DIR
    MODULI_BAK_DIR = _app.MODULI_BAK_DIR
    BRANCH_PRINCIPALE = _app.BRANCH_PRINCIPALE
    import time, subprocess, sys, os
    from datetime import datetime, timedelta
    if self.state() == 'iconic':
        self.deiconify()
        self.lift()
        self.focus_force()
    def make_separator(parent):
        tk.Frame(parent, bg=self.COLOR_BACKGROUND, height=1).pack(fill="x")
    def make_label_row(parent, label_text, value_text):
        row = tk.Frame(parent, bg=self.COLOR_WIDGET_BG)
        row.pack(fill="x", pady=3)
        tk.Label(row, text=label_text, bg=self.COLOR_WIDGET_BG, fg=self.TEXT_COLOR,
                 font=("Segoe UI", 8), width=18, anchor="w").pack(side="left")
        tk.Label(row, text=value_text, bg=self.COLOR_WIDGET_BG, fg=self.COLOR_HEADER,
                 font=("Segoe UI", 9), anchor="w").pack(side="left")
    win = tk.Toplevel(self, bg=self.COLOR_BACKGROUND)
    win.withdraw()
    win.title("Aggiornamento Disponibile")
    win.configure(bd=0)
    win.bind('<Escape>', lambda e: win.destroy())
    header = tk.Frame(win, bg=self.COLOR_BACKGROUND, height=42)
    header.pack(fill="x")
    header.pack_propagate(False)
    dot_canvas = tk.Canvas(header, width=10, height=10,
                           bg=self.COLOR_HEADER_BG, highlightthickness=0)
    dot_canvas.create_oval(0, 0, 10, 10, fill=self.COLOR_HIGHLIGHT, outline="")
    dot_canvas.pack(side="left", padx=(16, 8), pady=16)
    tk.Label(header, text="AGGIORNAMENTO DISPONIBILE",
             bg=self.COLOR_BACKGROUND, fg=self.COLOR_HEADER,
             font=("Segoe UI", 8, "bold")).pack(side="left")
    make_separator(win)
    frame_timer = tk.Frame(win, bg=self.COLOR_WIDGET_BG)
    frame_timer.pack(fill="x")
    timer_inner = tk.Frame(frame_timer, bg=self.COLOR_WIDGET_BG)
    timer_inner.pack(fill="x", padx=16, pady=8)
    timer_dot = tk.Canvas(timer_inner, width=8, height=8,
                          bg=self.COLOR_WIDGET_BG, highlightthickness=0)
    timer_dot.create_oval(0, 0, 8, 8, fill=self.COLOR_RED_SMOOTH, outline="")
    timer_dot.pack(side="left", padx=(0, 8))
    label_timer = tk.Label(timer_inner,
                           text="⏱  Chiusura automatica tra 60 secondi",
                           bg=self.COLOR_WIDGET_BG, fg=self.TEXT_COLOR,
                           font=("Segoe UI", 9))
    label_timer.pack(side="left")
    make_separator(win)
    info_outer = tk.Frame(win, bg=self.COLOR_BACKGROUND)
    info_outer.pack(fill="x", padx=16, pady=(14, 0))
    tk.Frame(info_outer, bg=self.COLOR_HIGHLIGHT, width=3).pack(side="left", fill="y")
    info_card = tk.Frame(info_outer, bg=self.COLOR_WIDGET_BG)
    info_card.pack(side="left", fill="both", expand=True)
    inner_pad = tk.Frame(info_card, bg=self.COLOR_WIDGET_BG)
    inner_pad.pack(fill="x", padx=12, pady=10)
    make_label_row(inner_pad, "VERSIONE ONLINE", f"📡  {remote_time.strftime('%d/%m/%Y   %H:%M')}")
    make_label_row(inner_pad, "VERSIONE LOCALE",  f"🖥️  {local_time.strftime('%d/%m/%Y   %H:%M')}")
    cl_header = tk.Frame(win, bg=self.COLOR_BACKGROUND)
    cl_header.pack(fill="x", padx=16, pady=(14, 4))
    tk.Label(cl_header, text="CHANGELOG",
             bg=self.COLOR_BACKGROUND, fg=self.TEXT_COLOR,
             font=("Segoe UI", 8, "bold")).pack(side="left")
    frame_changelog = tk.Frame(win, bg=self.COLOR_WIDGET_BG,
                               highlightbackground=self.COLOR_HEADER_BG,
                               highlightthickness=1)
    frame_changelog.pack(padx=16, pady=(0, 6), fill='both', expand=True)
    scrollbar = ttk.Scrollbar(frame_changelog, style="Vertical.TScrollbar")
    scrollbar.pack(side=tk.RIGHT, fill=tk.Y)
    text_area = tk.Text(
        frame_changelog,
        wrap=tk.WORD,
        yscrollcommand=scrollbar.set,
        height=7, width=60,
        font=("Consolas", 9),
        bg=self.COLOR_WIDGET_BG,
        fg=self.TEXT_COLOR,
        insertbackground=self.COLOR_HIGHLIGHT,
        selectbackground=self.COLOR_HIGHLIGHT,
        selectforeground=self.COLOR_WHITE,
        relief="flat", bd=0,
        padx=10, pady=8
    )
    text_area.insert(tk.END, changelog_text.strip())
    text_area.config(state=tk.DISABLED)
    text_area.pack(side=tk.LEFT, fill='both', expand=True)
    scrollbar.config(command=text_area.yview)
    make_separator(win)
    tk.Label(win,
             text="Vuoi procedere con l'aggiornamento adesso?",
             bg=self.COLOR_BACKGROUND, fg=self.TEXT_COLOR,
             font=("Segoe UI", 9)).pack(pady=(10, 0))
    frame_bottoni = tk.Frame(win, bg=self.COLOR_BACKGROUND)
    frame_bottoni.pack(pady=14)
    def aggiorna_timer(secondi_rimasti):
        try:
            win.attributes('-topmost', True)
        except Exception:
            pass
        if secondi_rimasti > 0:
            label_timer.config(
                text=f"⏱  Chiusura automatica tra {secondi_rimasti} secondi",
                fg=self.COLOR_RED_SMOOTH if secondi_rimasti <= 10 else self.TEXT_COLOR
            )
            win.after(1000, aggiorna_timer, secondi_rimasti - 1)
        else:
            label_timer.config(text="⏱  Chiusura in corso...", fg=self.COLOR_RED_SMOOTH)
            win.destroy()
    timeout_id = win.after(60000, win.destroy)
    aggiorna_timer(60)
    def annulla_timeout():
        win.after_cancel(timeout_id)
    def aggiorna():
        annulla_timeout()
        url = f"https://raw.githubusercontent.com/{REPO_OWNER}/{REPO_NAME}/{BRANCH_PRINCIPALE}/{NOME_FILE.replace(' ', '%20')}"
        nome_backup = f"{NOME_FILE}.bak"
        nome_tmp = f"{NOME_FILE}.tmp"
        backup_creato = False
        try:
            import py_compile
            urllib.request.urlretrieve(url, nome_tmp)
            py_compile.compile(nome_tmp, doraise=True)
            try:
                _crea_backup_moduli(MODULI_DIR, MODULI_BAK_DIR)
            except Exception as moduli_backup_err:
                _log_errore_aggiornamento("ERRORE BACKUP MODULI (aggiornamento)", moduli_backup_err)
                print(f"[{datetime.now().strftime('%H:%M:%S')}] ERRORE backup moduli: {moduli_backup_err}")
                if os.path.exists(nome_tmp):
                    os.remove(nome_tmp)
                self.show_custom_warning("Attenzione", f"Impossibile creare il backup dei moduli. Aggiornamento annullato.\n\nMotivo: {moduli_backup_err}")
                return
            if os.path.exists(NOME_FILE):
                shutil.copy2(NOME_FILE, nome_backup)
                backup_creato = True
            _imposta_permessi_file(NOME_FILE, nome_tmp)
            os.replace(nome_tmp, NOME_FILE)
            print(f"[{datetime.now().strftime('%H:%M:%S')}] Download completato e validato! {NOME_FILE} è stato aggiornato.")
            if os.path.exists(RIMANDA_FILE):
                try:
                    os.remove(RIMANDA_FILE)
                    print(f"[{datetime.now().strftime('%H:%M:%S')}] File rimando eliminato dopo aggiornamento.")
                except Exception as err:
                    print(f"[{datetime.now().strftime('%H:%M:%S')}] Errore durante l'eliminazione del file rimando: {err}")
            self.show_toast("Riavvio in corso. File aggiornato! ATTENDERE...", duration=2000)
            win.destroy()
            self.save_db()
            self._on_close_lock()
            self.update()
            time.sleep(2)
            script_path = os.path.abspath(sys.argv[0])
            args = [sys.executable, script_path] + sys.argv[1:]
            if os.name == 'nt':
                subprocess.Popen(args, creationflags=0x00000008, shell=False, close_fds=True)
            else:
                subprocess.Popen(args, start_new_session=True, close_fds=True)
            os._exit(0)
        except Exception as e:
            if os.path.exists(nome_tmp):
                try:
                    os.remove(nome_tmp)
                except Exception:
                    pass
            if backup_creato and os.path.exists(nome_backup):
                shutil.copy2(nome_backup, NOME_FILE)
                os.remove(nome_backup)
            self.show_custom_warning(
                "Attenzione",
                f"Aggiornamento fallito durante il download/riavvio:\n{e}"
            )
    def chiudi():
        annulla_timeout()
        win.destroy()
    def rimanda():
        annulla_timeout()
        win.destroy()
        nuova_data = datetime.today() + timedelta(days=15)
        with open(RIMANDA_FILE, "w") as f:
            json.dump({"rimanda_fino": nuova_data.strftime("%Y-%m-%d")}, f)
        print(f"[{datetime.now().strftime('%H:%M:%S')}] Aggiornamento Rimandato fino al {nuova_data.date()}")
        data_formattata = nuova_data.date().strftime("%d/%m/%Y")
        self.show_toast(f"Aggiornamento Rimandato fino al {data_formattata}", duration=2500)
    img_aggiorna = self.icone_gui.get("reset_campo")
    btn_aggiorna = ttk.Label(
        frame_bottoni, compound="left", image=img_aggiorna,
        text=" AGGIORNA" if img_aggiorna else "AGGIORNA",
        background=self.COLOR_WIDGET_BG, foreground=self.TEXT_COLOR,
        cursor="hand2", padding=(10, 5)
    )
    btn_aggiorna.image = img_aggiorna
    btn_aggiorna.pack(side="left", padx=5)
    btn_aggiorna.bind("<Button-1>", lambda e: aggiorna())
    img_chiudi_btn = self.icone_gui.get("chiudi")
    btn_chiudi_btn = ttk.Label(
        frame_bottoni, compound="left", image=img_chiudi_btn,
        text=" CHIUDI" if img_chiudi_btn else "CHIUDI",
        background=self.COLOR_WIDGET_BG, foreground=self.TEXT_COLOR,
        cursor="hand2", padding=(10, 5)
    )
    btn_chiudi_btn.image = img_chiudi_btn
    btn_chiudi_btn.pack(side="left", padx=5)
    btn_chiudi_btn.bind("<Button-1>", lambda e: chiudi())
    img_rimanda = self.icone_gui.get("calendario")
    btn_rimanda = ttk.Label(
        frame_bottoni, compound="left", image=img_rimanda,
        text=" RIMANDA" if img_rimanda else "RIMANDA",
        background=self.COLOR_WIDGET_BG, foreground=self.TEXT_COLOR,
        cursor="hand2", padding=(10, 5)
    )
    btn_rimanda.image = img_rimanda
    btn_rimanda.pack(side="left", padx=5)
    btn_rimanda.bind("<Button-1>", lambda e: rimanda())
    win.update()
    min_w = 1000
    w = max(win.winfo_reqwidth(), min_w)
    h = win.winfo_reqheight()
    sy = self.winfo_screenheight()
    h = min(h, sy - 80)
    x = self.winfo_rootx() + (self.winfo_width() // 2) - (w // 2)
    y = self.winfo_rooty() + (self.winfo_height() // 2) - (h // 2)
    y = max(40, min(y, sy - h - 40))
    win.geometry(f"{w}x{h}+{x}+{y}")
    win.resizable(False, False)
    win.deiconify()
    win.focus_set()

# Controllo Manuale Forzato degli Aggiornamenti Software
def forza_check_aggiornamento_con_api(self):
    import __main__ as _app
    RIMANDA_FILE = _app.RIMANDA_FILE
    if not self._licenza_valida():
        self.show_toast("Nessuna licenza attiva.", duration=3000)
        return
    import os
    if os.path.exists(RIMANDA_FILE):
        try:
            os.remove(RIMANDA_FILE)
            print(f"[{datetime.datetime.now().strftime('%H:%M:%S')}] File rimando cancellato per la verifica manuale forzata.")
        except Exception as e:
            print(f"[{datetime.datetime.now().strftime('%H:%M:%S')}] Errore durante la cancellazione del file rimando: {e}")
    threading.Thread(target=self._forza_check_thread, daemon=True).start()

def _forza_check_thread(self):
    import __main__ as _app
    REPO_OWNER = _app.REPO_OWNER
    REPO_NAME = _app.REPO_NAME
    NOME_FILE = _app.NOME_FILE
    BRANCH_PRINCIPALE = _app.BRANCH_PRINCIPALE
    _boot_git_blob_sha1 = _app._boot_git_blob_sha1
    ConnectionError = _app.ConnectionError
    RequestException = _app.RequestException
    import os
    from datetime import datetime, timezone
    try:
        api_url = f"https://api.github.com/repos/{REPO_OWNER}/{REPO_NAME}/commits"
        params = {"path": NOME_FILE, "per_page": 1}
        response = requests.get(api_url, params=params, timeout=5)
        response.raise_for_status()
        commits = response.json()
        if not commits:
            self.after(0, lambda: self.show_custom_warning("Controllo Aggiornamento",
                                     "Nessun commit trovato. Impossibile verificare lo stato."))
            return
        commit_date = commits[0]["commit"]["committer"]["date"]
        remote_time = datetime.strptime(commit_date, "%Y-%m-%dT%H:%M:%SZ").replace(microsecond=0)
        sha_locale = None
        sha_diversi = False
        try:
            contents_url = f"https://api.github.com/repos/{REPO_OWNER}/{REPO_NAME}/contents/{NOME_FILE}"
            contents_resp = requests.get(contents_url, params={"ref": BRANCH_PRINCIPALE}, timeout=5)
            contents_resp.raise_for_status()
            sha_remoto = contents_resp.json().get("sha", "")
            sha_locale = _boot_git_blob_sha1(NOME_FILE) if os.path.exists(NOME_FILE) else None
            if sha_locale == sha_remoto:
                print(f"[{datetime.now().strftime('%H:%M:%S')}] Software allineato all'ultimo commit (hash identico).")
                self.after(0, lambda: self.show_custom_warning(
                    "Controllo Manuale",
                    "Nessun nuovo aggiornamento software disponibile."
                ))
                return
            sha_diversi = True
        except Exception as e:
            print(f"[{datetime.now().strftime('%H:%M:%S')}] Impossibile verificare lo SHA remoto, fallback su data: {e}")
        changelog_text = ""
        for commit in commits:
            date_str = commit["commit"]["committer"]["date"]
            commit_dt = datetime.strptime(date_str, "%Y-%m-%dT%H:%M:%SZ")
            message = commit["commit"]["message"].strip().replace('\r', '')
            lines = message.split('\n')
            subject = lines[0]
            body_lines = lines[1:]
            start_index = 0
            while start_index < len(body_lines):
                current_line = body_lines[start_index].strip()
                if not current_line or current_line == subject.strip():
                    start_index += 1
                else:
                    break
            body_lines = body_lines[start_index:]
            changelog_entry = f"▸ [{commit_dt.strftime('%d/%m/%y %H:%M')}] {subject}\n"
            if body_lines:
                for line in body_lines:
                    if line.strip():
                        changelog_entry += f"   → {line}\n"
                    else:
                        changelog_entry += "\n"
            changelog_entry += "\n"
            changelog_text += changelog_entry
        if not os.path.exists(NOME_FILE):
            def _avvisa():
                if self.state() == 'iconic':
                    self.deiconify()
                    self.lift()
                    self.focus_force()
                self.show_custom_warning(
                    "File mancante",
                    f"File '{NOME_FILE}' non trovato (rinominato o rimosso).\n\n"
                    "Vai in 'Opzioni' -> 'Forza Aggiornamento Software' per ripristinarlo."
                )
            self.after(0, _avvisa)
            return
        local_time = datetime.fromtimestamp(
            os.path.getmtime(NOME_FILE), timezone.utc
        ).replace(microsecond=0)
        if sha_diversi or remote_time.date() > local_time.date():
            self.after(0, lambda rt=remote_time, lt=local_time, ct=changelog_text:
               self._mostra_popup_forza_aggiornamento(rt, lt, ct))
        else:
            self.after(0, lambda: self.show_custom_warning(
                "Controllo Manuale",
                "Nessun nuovo aggiornamento software disponibile."
            ))
    except ConnectionError:
        self.after(0, lambda: self.show_toast("Connessione assente o GitHub non raggiungibile."))
        print(f"[{datetime.now().strftime('%H:%M:%S')}] Connessione assente o GitHub non raggiungibile.")
    except RequestException as e:
        self.after(0, lambda err=e: self.show_toast(f"Limite GitHub superato o Errore API: {err}"))
        print(f"[{datetime.now().strftime('%H:%M:%S')}] Errore HTTP o API: {e}")
    except Exception as e:
        self.after(0, lambda err=e: self.show_toast(f"Errore generico: {err}"))
        print(f"[{datetime.now().strftime('%H:%M:%S')}] Errore generico durante il controllo aggiornamento: {e}")

def _mostra_popup_forza_aggiornamento(self, remote_time, local_time, changelog_text):
    import __main__ as _app
    REPO_OWNER = _app.REPO_OWNER
    REPO_NAME = _app.REPO_NAME
    NOME_FILE = _app.NOME_FILE
    RIMANDA_FILE = _app.RIMANDA_FILE
    BRANCH_PRINCIPALE = _app.BRANCH_PRINCIPALE
    import os
    from datetime import datetime, timedelta
    def make_separator(parent):
        tk.Frame(parent, bg=self.COLOR_BACKGROUND, height=1).pack(fill="x")
    def make_label_row(parent, label_text, value_text):
        row = tk.Frame(parent, bg=self.COLOR_WIDGET_BG)
        row.pack(fill="x", pady=3)
        tk.Label(row, text=label_text, bg=self.COLOR_WIDGET_BG, fg=self.TEXT_COLOR,
                 font=("Segoe UI", 8), width=18, anchor="w").pack(side="left")
        tk.Label(row, text=value_text, bg=self.COLOR_WIDGET_BG, fg=self.COLOR_HEADER,
                 font=("Segoe UI", 9), anchor="w").pack(side="left")
    win = tk.Toplevel(self, bg=self.COLOR_BACKGROUND)
    win.withdraw()
    win.title("Aggiornamento Disponibile")
    win.configure(bd=0)
    win.bind('<Escape>', lambda e: win.destroy())
    header = tk.Frame(win, bg=self.COLOR_BACKGROUND, height=42)
    header.pack(fill="x")
    header.pack_propagate(False)
    dot_canvas = tk.Canvas(header, width=10, height=10,
                           bg=self.COLOR_HEADER_BG, highlightthickness=0)
    dot_canvas.create_oval(0, 0, 10, 10, fill=self.COLOR_HIGHLIGHT, outline="")
    dot_canvas.pack(side="left", padx=(16, 8), pady=16)
    tk.Label(header, text="AGGIORNAMENTO DISPONIBILE",
             bg=self.COLOR_BACKGROUND, fg=self.COLOR_HEADER,
             font=("Segoe UI", 8, "bold")).pack(side="left")
    make_separator(win)
    frame_timer = tk.Frame(win, bg=self.COLOR_WIDGET_BG)
    frame_timer.pack(fill="x")
    timer_inner = tk.Frame(frame_timer, bg=self.COLOR_WIDGET_BG)
    timer_inner.pack(fill="x", padx=16, pady=8)
    timer_dot = tk.Canvas(timer_inner, width=8, height=8,
                          bg=self.COLOR_WIDGET_BG, highlightthickness=0)
    timer_dot.create_oval(0, 0, 8, 8, fill=self.COLOR_RED_SMOOTH, outline="")
    timer_dot.pack(side="left", padx=(0, 8))
    label_timer = tk.Label(timer_inner,
                           text="⏱  Chiusura automatica tra 60 secondi",
                           bg=self.COLOR_WIDGET_BG, fg=self.TEXT_COLOR,
                           font=("Segoe UI", 9))
    label_timer.pack(side="left")
    make_separator(win)
    info_outer = tk.Frame(win, bg=self.COLOR_BACKGROUND)
    info_outer.pack(fill="x", padx=16, pady=(14, 0))
    tk.Frame(info_outer, bg=self.COLOR_HIGHLIGHT, width=3).pack(side="left", fill="y")
    info_card = tk.Frame(info_outer, bg=self.COLOR_WIDGET_BG)
    info_card.pack(side="left", fill="both", expand=True)
    inner_pad = tk.Frame(info_card, bg=self.COLOR_WIDGET_BG)
    inner_pad.pack(fill="x", padx=12, pady=10)
    make_label_row(inner_pad, "VERSIONE ONLINE", f"📡  {remote_time.strftime('%d/%m/%Y   %H:%M')}")
    make_label_row(inner_pad, "VERSIONE LOCALE",  f"🖥️  {local_time.strftime('%d/%m/%Y   %H:%M')}")
    cl_header = tk.Frame(win, bg=self.COLOR_BACKGROUND)
    cl_header.pack(fill="x", padx=16, pady=(14, 4))
    tk.Label(cl_header, text="CHANGELOG",
             bg=self.COLOR_BACKGROUND, fg=self.TEXT_COLOR,
             font=("Segoe UI", 8, "bold")).pack(side="left")
    frame_changelog = tk.Frame(win, bg=self.COLOR_WIDGET_BG,
                               highlightbackground=self.COLOR_HEADER_BG,
                               highlightthickness=1)
    frame_changelog.pack(padx=16, pady=(0, 6), fill='both', expand=True)
    scrollbar = ttk.Scrollbar(frame_changelog, style="Vertical.TScrollbar")
    scrollbar.pack(side=tk.RIGHT, fill=tk.Y)
    text_area = tk.Text(
        frame_changelog,
        wrap=tk.WORD,
        yscrollcommand=scrollbar.set,
        height=7, width=60,
        font=("Consolas", 9),
        bg=self.COLOR_WIDGET_BG,
        fg=self.TEXT_COLOR,
        insertbackground=self.COLOR_HIGHLIGHT,
        selectbackground=self.COLOR_HIGHLIGHT,
        selectforeground=self.COLOR_WHITE,
        relief="flat", bd=0,
        padx=10, pady=8
    )
    text_area.insert(tk.END, changelog_text.strip())
    text_area.config(state=tk.DISABLED)
    text_area.pack(side=tk.LEFT, fill='both', expand=True)
    scrollbar.config(command=text_area.yview)
    make_separator(win)
    tk.Label(win,
             text="Vuoi procedere con l'aggiornamento adesso?",
             bg=self.COLOR_BACKGROUND, fg=self.TEXT_COLOR,
             font=("Segoe UI", 9)).pack(pady=(10, 0))
    frame_bottoni = tk.Frame(win, bg=self.COLOR_BACKGROUND)
    frame_bottoni.pack(pady=14)
    def aggiorna_timer(secondi_rimasti):
        try:
            win.attributes('-topmost', True)
        except Exception:
            pass
        if secondi_rimasti > 0:
            label_timer.config(
                text=f"⏱  Chiusura automatica tra {secondi_rimasti} secondi",
                fg=self.COLOR_RED_SMOOTH if secondi_rimasti <= 10 else self.TEXT_COLOR
            )
            win.after(1000, aggiorna_timer, secondi_rimasti - 1)
        else:
            label_timer.config(text="⏱  Chiusura in corso...", fg=self.COLOR_RED_SMOOTH)
            win.destroy()
    timeout_id = win.after(60000, win.destroy)
    aggiorna_timer(60)
    def annulla_timeout():
        win.after_cancel(timeout_id)
    def aggiorna():
        annulla_timeout()
        url = f"https://raw.githubusercontent.com/{REPO_OWNER}/{REPO_NAME}/{BRANCH_PRINCIPALE}/{NOME_FILE.replace(' ', '%20')}"
        if os.path.exists(RIMANDA_FILE):
            try:
                os.remove(RIMANDA_FILE)
                print(f"[{datetime.now().strftime('%H:%M:%S')}] File rimando eliminato dopo aggiornamento.")
            except Exception as err:
                print(f"[{datetime.now().strftime('%H:%M:%S')}] Errore durante l'eliminazione del file rimando: {err}")
        win.destroy()
        self.aggiorna(url, NOME_FILE)
    def chiudi():
        annulla_timeout()
        win.destroy()
    def rimanda():
        annulla_timeout()
        win.destroy()
        nuova_data = datetime.today() + timedelta(days=15)
        with open(RIMANDA_FILE, "w") as f:
            json.dump({"rimanda_fino": nuova_data.strftime("%Y-%m-%d")}, f)
        print(f"[{datetime.now().strftime('%H:%M:%S')}] Aggiornamento Rimandato fino al {nuova_data.date()}")
        data_formattata = nuova_data.date().strftime("%d/%m/%Y")
        self.show_toast(f"Aggiornamento Rimandato fino al {data_formattata}", duration=2500)
    img_aggiorna = self.icone_gui.get("reset_campo")
    btn_aggiorna = ttk.Label(
        frame_bottoni, compound="left", image=img_aggiorna,
        text=" AGGIORNA" if img_aggiorna else "AGGIORNA",
        background=self.COLOR_WIDGET_BG, foreground=self.TEXT_COLOR,
        cursor="hand2", padding=(10, 5)
    )
    btn_aggiorna.image = img_aggiorna
    btn_aggiorna.pack(side="left", padx=5)
    btn_aggiorna.bind("<Button-1>", lambda e: aggiorna())
    img_chiudi_btn = self.icone_gui.get("chiudi")
    btn_chiudi_btn = ttk.Label(
        frame_bottoni, compound="left", image=img_chiudi_btn,
        text=" CHIUDI" if img_chiudi_btn else "CHIUDI",
        background=self.COLOR_WIDGET_BG, foreground=self.TEXT_COLOR,
        cursor="hand2", padding=(10, 5)
    )
    btn_chiudi_btn.image = img_chiudi_btn
    btn_chiudi_btn.pack(side="left", padx=5)
    btn_chiudi_btn.bind("<Button-1>", lambda e: chiudi())
    img_rimanda = self.icone_gui.get("calendario")
    btn_rimanda = ttk.Label(
        frame_bottoni, compound="left", image=img_rimanda,
        text=" RIMANDA" if img_rimanda else "RIMANDA",
        background=self.COLOR_WIDGET_BG, foreground=self.TEXT_COLOR,
        cursor="hand2", padding=(10, 5)
    )
    btn_rimanda.image = img_rimanda
    btn_rimanda.pack(side="left", padx=5)
    btn_rimanda.bind("<Button-1>", lambda e: rimanda())
    win.update()
    min_w = 1000
    w = max(win.winfo_reqwidth(), min_w)
    h = win.winfo_reqheight()
    sy = self.winfo_screenheight()
    h = min(h, sy - 80)
    x = self.winfo_rootx() + (self.winfo_width() // 2) - (w // 2)
    y = self.winfo_rooty() + (self.winfo_height() // 2) - (h // 2)
    y = max(40, min(y, sy - h - 40))
    win.geometry(f"{w}x{h}+{x}+{y}")
    win.resizable(False, False)
    win.deiconify()
    win.focus_set()

# Gestione Aggiornamento Dipendenze Software (libreria pip)
def aggiorna_librerie_pip(self):
    import subprocess, sys, threading, os, platform, json as _json
    import importlib.metadata as metadata
    import urllib.request
    if getattr(self, "_popup_aggiorna_lib", None) and self._popup_aggiorna_lib.winfo_exists():
        self._popup_aggiorna_lib.lift()
        self._popup_aggiorna_lib.focus_force()
        return
    LIBRERIE = list(LIBRERIE_PIP_INFO)
    if platform.system() == "Windows":
        LIBRERIE.append(("pywin32", "Stampa Windows"))
    try:
        metadata.version("pyopenssl")
        LIBRERIE.append(("pyopenssl", "Supporto SSL (pyOpenSSL)"))
    except metadata.PackageNotFoundError:
        pass
    def _versione_installata(pkg):
        try:
            return metadata.version(pkg)
        except metadata.PackageNotFoundError:
            return None
    def _versione_disponibile(pkg):
        try:
            with urllib.request.urlopen(f"https://pypi.org/pypi/{pkg}/json", timeout=5) as resp:
                data = _json.loads(resp.read().decode("utf-8"))
                return data.get("info", {}).get("version")
        except Exception:
            return None
    def _connessione_pypi_disponibile():
        try:
            req = urllib.request.Request("https://pypi.org", method="HEAD",
                                          headers={"User-Agent": _user_agent_sync()})
            urllib.request.urlopen(req, timeout=4)
            return True
        except Exception:
            return False
    popup = tk.Toplevel(self)
    self._popup_aggiorna_lib = popup
    popup.withdraw()
    popup.title("Aggiornamento Librerie Python")
    popup.configure(bg=self.COLOR_BACKGROUND)
    popup.resizable(False, False)
    popup.transient(self)
    popup.bind("<Escape>", lambda e: (popup.destroy(), self._check_librerie_in_background()))
    w, h = 1200, 620
    sw, sh = popup.winfo_screenwidth(), popup.winfo_screenheight()
    popup.geometry(f"{w}x{h}+{(sw-w)//2}+{(sh-h)//2}")
    header = tk.Frame(popup, bg=self.COLOR_BACKGROUND, height=40)
    header.pack(fill=tk.X)
    header.pack_propagate(False)
    img_h = self.icone_gui.get("sync")
    tk.Label(header, compound="left", image=img_h,
             text="  Aggiornamento Librerie Python",
             bg=self.COLOR_BACKGROUND, fg=self.COLOR_HEADER,
             font=("Segoe UI", 9, "bold")).pack(side=tk.LEFT, padx=14, pady=10)
    body = tk.Frame(popup, bg=self.COLOR_BACKGROUND, padx=20, pady=12)
    body.pack(fill=tk.BOTH, expand=True)

    frame_top = tk.Frame(body, bg=self.COLOR_BACKGROUND)
    frame_top.pack(fill=tk.X, pady=(0, 2))
    tk.Label(frame_top, text="Seleziona le librerie da aggiornare:",
             bg=self.COLOR_BACKGROUND, fg=self.TEXT_COLOR,
             font=("Segoe UI", 9)).pack(side=tk.LEFT)
    var_tutti = tk.BooleanVar(value=False)
    chk_tutti = ttk.Checkbutton(frame_top, variable=var_tutti, style="TCheckbutton", takefocus=0)
    chk_tutti.pack(side=tk.LEFT, padx=(16, 4))
    lbl_tutti = tk.Label(frame_top, text="Tutto / Nessuno",
                         bg=self.COLOR_BACKGROUND, fg=self.TEXT_COLOR,
                         font=("Segoe UI", 8), cursor="hand2")
    lbl_tutti.pack(side=tk.LEFT)
    var_solo_agg = tk.BooleanVar(value=False)
    chk_solo_agg = ttk.Checkbutton(frame_top, variable=var_solo_agg, style="TCheckbutton", takefocus=0)
    chk_solo_agg.pack(side=tk.LEFT, padx=(16, 4))
    lbl_solo_agg = tk.Label(frame_top, text="Solo da aggiornare",
                            bg=self.COLOR_BACKGROUND, fg=self.TEXT_COLOR,
                            font=("Segoe UI", 8), cursor="hand2")
    lbl_solo_agg.pack(side=tk.LEFT)
    lbl_check_ver = tk.Label(frame_top, text="🔄 Verifica versioni PyPI...",
                             bg=self.COLOR_BACKGROUND, fg="gray60",
                             font=("Segoe UI", 8, "italic"))
    lbl_check_ver.pack(side=tk.RIGHT)
    btn_refresh_ver = tk.Label(frame_top, image=self.icone_gui.get("reset"),
                               text="" if self.icone_gui.get("reset") else "🔄",
                               bg=self.COLOR_BACKGROUND, cursor="hand2")
    btn_refresh_ver.pack(side=tk.RIGHT, padx=(0, 10))
    frame_pyver = tk.Frame(body, bg=self.COLOR_BACKGROUND)
    frame_pyver.pack(anchor="w", pady=(0, 8))
    tk.Label(frame_pyver, text=f"Interprete: Python {sys.version.split()[0]}  —  {sys.executable}",
             bg=self.COLOR_BACKGROUND, fg=self.TEXT_COLOR,
             font=("Consolas", 8)).pack(side=tk.LEFT)
    lnk = tk.Label(frame_pyver, text="  🌐 python.org",
                   bg=self.COLOR_BACKGROUND, fg=self.COLOR_HIGHLIGHT,
                   font=("Segoe UI", 9, "bold"), cursor="hand2")
    lnk.pack(side=tk.LEFT)
    lnk.bind("<Button-1>", lambda e: __import__("webbrowser").open("https://www.python.org"))
    lbl_py_stato = tk.Label(frame_pyver, text="  🔄 verifica...",
                            bg=self.COLOR_BACKGROUND, fg="gray60",
                            font=("Consolas", 8, "italic", "bold"))
    lbl_py_stato.pack(side=tk.LEFT)
    def _verifica_python():
        ver_corrente = sys.version_info
        ciclo = f"{ver_corrente.major}.{ver_corrente.minor}"
        ver_installata = sys.version.split()[0]
        try:
            with urllib.request.urlopen("https://endoflife.date/api/python.json", timeout=8) as resp:
                data = _json.loads(resp.read().decode("utf-8"))
            info_ciclo = next((r for r in data if r.get("cycle") == ciclo), None)
            if info_ciclo is None:
                esito = ("  n/d", "gray50")
            else:
                eol = info_ciclo.get("eol")
                ultima = info_ciclo.get("latest")
                eol_scaduto = isinstance(eol, str) and eol < datetime.date.today().isoformat()
                if eol_scaduto:
                    esito = (f"  Python {ciclo} non è più supportato (EOL {eol})", "#C62828")
                elif ultima and ultima != ver_installata:
                    esito = (f"  Disponibile Python {ultima}", "#E65100")
                else:
                    esito = ("  Aggiornato", "#2E7D32")
        except Exception:
            esito = ("  n/d (offline)", "gray50")
        def _aggiorna_py():
            if popup.winfo_exists():
                lbl_py_stato.config(text=esito[0], fg=esito[1])
        _dopo(self, _aggiorna_py)
    threading.Thread(target=_verifica_python, daemon=True).start()
    frame_checks = tk.Frame(body, bg=self.COLOR_WIDGET_BG,
                            highlightbackground=self.COLOR_HEADER_BG, highlightthickness=1)
    frame_checks.pack(fill=tk.X)
    vars_lib = []
    righe_ver = {}
    meta = len(LIBRERIE) // 2 + len(LIBRERIE) % 2
    col_sx = tk.Frame(frame_checks, bg=self.COLOR_WIDGET_BG)
    col_dx = tk.Frame(frame_checks, bg=self.COLOR_WIDGET_BG)
    col_sx.pack(side=tk.LEFT, fill=tk.BOTH, expand=True, padx=10, pady=6)
    col_dx.pack(side=tk.LEFT, fill=tk.BOTH, expand=True, padx=10, pady=6)
    for i, (pkg, desc) in enumerate(LIBRERIE):
        var = tk.BooleanVar(value=False)
        vars_lib.append((pkg, var))
        parent = col_sx if i < meta else col_dx
        row = tk.Frame(parent, bg=self.COLOR_WIDGET_BG)
        row.pack(fill=tk.X, pady=2)
        ttk.Checkbutton(row, variable=var, style="TCheckbutton", takefocus=0).pack(side=tk.LEFT)
        tk.Label(row, text=pkg, bg=self.COLOR_WIDGET_BG,
                 fg=self.COLOR_HIGHLIGHT, font=("Consolas", 8, "bold"),
                 width=18, anchor="w").pack(side=tk.LEFT)
        ver_installata = _versione_installata(pkg)
        lbl_inst = tk.Label(row, text=f"v{ver_installata}" if ver_installata else "n/d",
                            bg=self.COLOR_WIDGET_BG, fg="gray60",
                            font=("Consolas", 7), width=11, anchor="w")
        lbl_inst.pack(side=tk.LEFT)
        tk.Label(row, text="→", bg=self.COLOR_WIDGET_BG, fg="gray50",
                 font=("Consolas", 7), width=2, anchor="center").pack(side=tk.LEFT)
        lbl_disp = tk.Label(row, text="...", bg=self.COLOR_WIDGET_BG, fg="gray60",
                            font=("Consolas", 7, "italic"), width=11, anchor="w")
        lbl_disp.pack(side=tk.LEFT)
        righe_ver[pkg] = (lbl_inst, lbl_disp, ver_installata)
        tk.Label(row, text=f"— {desc}", bg=self.COLOR_WIDGET_BG,
                 fg=self.TEXT_COLOR, font=("Segoe UI", 8)).pack(side=tk.LEFT)
    _guard = {"attivo": False}
    def _imposta_silenzioso(var, valore):
        _guard["attivo"] = True
        var.set(valore)
        _guard["attivo"] = False
    def _toggle_tutti(*_):
        if _guard["attivo"]:
            return
        stato = var_tutti.get()
        for _, v in vars_lib:
            v.set(stato)
        _imposta_silenzioso(var_solo_agg, False)
    var_tutti.trace_add("write", _toggle_tutti)
    lbl_tutti.bind("<Button-1>", lambda e: var_tutti.set(not var_tutti.get()))
    lib_da_aggiornare = {}
    def _seleziona_solo_da_aggiornare(*_):
        if _guard["attivo"]:
            return
        if not var_solo_agg.get():
            for _, v in vars_lib:
                v.set(False)
            return
        if not lib_da_aggiornare:
            _log("⚠️ Verifica versioni non ancora completata, riprova tra poco.")
            _imposta_silenzioso(var_solo_agg, False)
            return
        for pkg, v in vars_lib:
            v.set(lib_da_aggiornare.get(pkg, False))
        _imposta_silenzioso(var_tutti, False)
    var_solo_agg.trace_add("write", _seleziona_solo_da_aggiornare)
    lbl_solo_agg.bind("<Button-1>", lambda e: var_solo_agg.set(not var_solo_agg.get()))
    def _carica_versioni_disponibili():
        for pkg, (lbl_inst, lbl_disp, ver_inst) in righe_ver.items():
            ver_pypi = _versione_disponibile(pkg)
            def _aggiorna_lbl(lbl=lbl_disp, v=ver_pypi, vi=ver_inst, pkg=pkg):
                if not popup.winfo_exists():
                    return
                if v is None:
                    lbl.config(text="n/d", fg="gray50")
                    lib_da_aggiornare[pkg] = False
                elif vi is not None and v != vi:
                    lbl.config(text=f"v{v}", fg="#E65100")
                    lib_da_aggiornare[pkg] = True
                elif vi is not None:
                    lbl.config(text=f"v{v}", fg="#2E7D32")
                    lib_da_aggiornare[pkg] = False
                else:
                    lbl.config(text=f"v{v}", fg="gray60")
                    lib_da_aggiornare[pkg] = True
            _dopo(self, _aggiorna_lbl)
        _dopo(self, lambda: lbl_check_ver.config(text="✓ Versioni verificate") if popup.winfo_exists() else None)
    def _refresh_versioni(e=None):
        if getattr(btn_refresh_ver, "_in_corso", False):
            return
        btn_refresh_ver._in_corso = True
        btn_refresh_ver.config(cursor="X_cursor")
        _imposta_silenzioso(var_tutti, False)
        _imposta_silenzioso(var_solo_agg, False)
        for pkg, v in vars_lib:
            v.set(False)
        lib_da_aggiornare.clear()
        for pkg, (lbl_inst, lbl_disp, ver_inst) in righe_ver.items():
            lbl_disp.config(text="...", fg="gray60")
        lbl_check_ver.config(text="🔄 Verifica versioni PyPI...", fg="gray60")
        def _fine():
            btn_refresh_ver._in_corso = False
            btn_refresh_ver.config(cursor="hand2")
        threading.Thread(target=lambda: (_carica_versioni_disponibili(), _dopo(self, _fine)), daemon=True).start()
    btn_refresh_ver.bind("<Button-1>", _refresh_versioni)
    threading.Thread(target=_carica_versioni_disponibili, daemon=True).start()
    tk.Label(body, text="Output:", bg=self.COLOR_BACKGROUND,
             fg=self.TEXT_COLOR, font=("Segoe UI", 8)).pack(anchor="w", pady=(10, 2))
    frame_txt = tk.Frame(body, bg=self.COLOR_BACKGROUND,
                         highlightbackground=self.COLOR_HEADER_BG,
                         highlightcolor=self.COLOR_HEADER_BG, highlightthickness=1)
    frame_txt.pack(fill=tk.BOTH, expand=True)
    sb = ttk.Scrollbar(frame_txt, style="Vertical.TScrollbar")
    sb.pack(side=tk.RIGHT, fill=tk.Y)
    txt = tk.Text(frame_txt, height=7, bg=self.COLOR_BACKGROUND, fg=self.TEXT_COLOR,
                  font=("Consolas", 8), relief="flat", bd=0, padx=6, pady=4,
                  highlightthickness=0,
                  yscrollcommand=sb.set, state=tk.DISABLED)
    txt.pack(side=tk.LEFT, fill=tk.BOTH, expand=True)
    sb.config(command=txt.yview)
    txt.tag_configure("log_ok", foreground="#2E7D32")
    txt.tag_configure("log_warn", foreground="#E65100")
    txt.tag_configure("log_err", foreground="#C62828")
    txt.tag_configure("log_info", foreground="gray60")
    frame_btn = tk.Frame(popup, bg=self.COLOR_BACKGROUND, pady=10)
    frame_btn.pack(fill=tk.X, padx=20)
    img_avvia   = self.icone_gui.get("sync")
    img_riavvia = self.icone_gui.get("reset")
    img_chiudi  = self.icone_gui.get("chiudi")
    btn_avvia = tk.Label(frame_btn, compound="left", image=img_avvia,
                         text=" Aggiorna", bg=self.COLOR_WIDGET_BG, fg=self.TEXT_COLOR,
                         cursor="hand2", padx=14, pady=7, font=("Arial", 9, "bold"))
    btn_riavvia = tk.Label(frame_btn, compound="left", image=img_riavvia,
                           text=" Riavvia App", bg=self.COLOR_WIDGET_BG, fg=self.TEXT_COLOR,
                           cursor="X_cursor", padx=14, pady=7, font=("Arial", 9, "bold"))
    btn_chiudi_l = tk.Label(frame_btn, compound="left", image=img_chiudi,
                            text=" Chiudi", bg=self.COLOR_WIDGET_BG, fg=self.TEXT_COLOR,
                            cursor="hand2", padx=14, pady=7, font=("Arial", 9, "bold"))
    btn_avvia.pack(side=tk.LEFT, expand=True)
    btn_riavvia.pack(side=tk.LEFT, expand=True)
    btn_chiudi_l.pack(side=tk.LEFT, expand=True)
    def _chiudi_e_ricontrolla(e=None):
        popup.destroy()
        self._check_librerie_in_background()
    btn_chiudi_l.bind("<Button-1>", _chiudi_e_ricontrolla)
    def _log(msg):
        txt.config(state=tk.NORMAL)
        testo = msg.lstrip()
        if testo.startswith("✓") or testo.startswith("✅"):
            tag = "log_ok"
        elif testo.startswith("⚠️"):
            tag = "log_warn"
        elif testo.startswith("❌"):
            tag = "log_err"
        elif testo.startswith("⏳") or testo.startswith("🔄"):
            tag = "log_info"
        else:
            tag = None
        if tag:
            txt.insert(tk.END, msg + "\n", tag)
        else:
            txt.insert(tk.END, msg + "\n")
        txt.see(tk.END)
        txt.config(state=tk.DISABLED)
    def _riavvia(e=None):
        self.show_toast("Riavvio In Corso !", duration=3000)
        def esegui_kill():
            self.save_db()
            self._on_close_lock()
            if popup.winfo_exists():
                popup.destroy()
            script_path = os.path.abspath(sys.argv[0])
            args = [sys.executable, script_path] + sys.argv[1:]
            if os.name == 'nt':
                subprocess.Popen(args, creationflags=0x00000008, shell=False, close_fds=True)
            else:
                subprocess.Popen(args, start_new_session=True, close_fds=True)
            self.destroy()
            os._exit(0)
        self.after(800, esegui_kill)

    def _abilita_riavvia():
        self.btn_aggiorna_lib.pack_forget()
        btn_riavvia.config(cursor="hand2")
        btn_riavvia.bind("<Button-1>", _riavvia)

    def _esegui():
        selezionate = [(pkg, var) for pkg, var in vars_lib if var.get()]
        if not selezionate:
            _dopo(self, lambda: _log("⚠️ Nessuna libreria selezionata."))
            _dopo(self, lambda: btn_avvia.config(cursor="hand2", fg=self.TEXT_COLOR))
            _dopo(self, lambda: btn_avvia.bind("<Button-1>", _avvia_click))
            return
        _dopo(self, lambda: _log(f"Avvio aggiornamento {len(selezionate)} librerie...\n"))
        if not _connessione_pypi_disponibile():
            _dopo(self, lambda: _log("❌ Nessuna connessione a Internet: impossibile contattare PyPI. Aggiornamento annullato."))
            _dopo(self, lambda: btn_avvia.config(cursor="hand2", fg=self.TEXT_COLOR))
            _dopo(self, lambda: btn_avvia.bind("<Button-1>", _avvia_click))
            return
        aggiornati = 0
        errori = 0
        for pkg, _ in selezionate:
            _dopo(self, lambda l=pkg: _log(f"⏳ {l}..."))
            try:
                result = subprocess.run(
                    [sys.executable, "-m", "pip", "install", "-U", pkg, "--break-system-packages"],
                    capture_output=True, text=True, timeout=300
                )
                if result.returncode == 0:
                    aggiornati += 1
                    nuova_ver = _versione_installata(pkg)
                    _dopo(self, lambda l=pkg, v=nuova_ver: _log(f"✓ {l} aggiornato → v{v}" if v else f"✓ {l} aggiornato"))
                    if pkg in righe_ver:
                        lbl_inst_w, lbl_disp_w, _ = righe_ver[pkg]
                        def _aggiorna_riga_lib(lbl_i=lbl_inst_w, lbl_d=lbl_disp_w, v=nuova_ver, p=pkg):
                            lib_da_aggiornare[p] = False
                            lbl_i.config(text=f"v{v}" if v else "n/d", fg="#2E7D32")
                            lbl_d.config(text=f"v{v}" if v else "n/d", fg="#2E7D32")
                        _dopo(self, _aggiorna_riga_lib)
                    for p, v_ in vars_lib:
                        if p == pkg:
                            _dopo(self, lambda vv=v_: vv.set(False))
                            break
                else:
                    errori += 1
                    err = result.stderr.strip().splitlines()[-1] if result.stderr.strip() else "errore"
                    _dopo(self, lambda l=pkg, e=err: _log(f"⚠️ {l}: {e[:80]}"))
            except subprocess.TimeoutExpired:
                errori += 1
                _dopo(self, lambda l=pkg: _log(f"❌ {l}: timeout"))
            except Exception as ex:
                errori += 1
                _dopo(self, lambda l=pkg, e=str(ex): _log(f"❌ {l}: {e}"))
        msg = f"\n✅ Completato. {len(selezionate)-errori} ok, {errori} errori." if errori else "\n✅ Completato. Tutte le librerie aggiornate."
        _dopo(self, lambda: _log(msg))
        if aggiornati:
            _dopo(self, _abilita_riavvia)
        else:
            _dopo(self, lambda: btn_avvia.config(cursor="hand2", fg=self.TEXT_COLOR))
            _dopo(self, lambda: btn_avvia.bind("<Button-1>", _avvia_click))
    def _avvia_click(e=None):
        btn_avvia.config(cursor="X_cursor")
        btn_avvia.unbind("<Button-1>")
        threading.Thread(target=_esegui, daemon=True).start()
    btn_avvia.bind("<Button-1>", _avvia_click)
    popup.deiconify()

# Verifica i moduli locali rispetto al repository GitHub e li aggiorna in automatico
def verifica_moduli_git(self):
    import threading
    if getattr(self, "_popup_verifica_moduli", None) and self._popup_verifica_moduli.winfo_exists():
        self._popup_verifica_moduli.lift()
        self._popup_verifica_moduli.focus_force()
        return
    import __main__ as _app
    MODULI_DIR = _app.MODULI_DIR
    REPO_OWNER = _app.REPO_OWNER
    REPO_NAME = _app.REPO_NAME
    BRANCH_PRINCIPALE = _app.BRANCH_PRINCIPALE
    _boot_lista_moduli_remoti = _app._boot_lista_moduli_remoti
    _boot_git_blob_sha1 = _app._boot_git_blob_sha1
    _boot_pyw_allineato = _app._boot_pyw_allineato
    popup = tk.Toplevel(self)
    self._popup_verifica_moduli = popup
    popup.withdraw()
    popup.title("Verifica Moduli (GitHub)")
    popup.configure(bg=self.COLOR_BACKGROUND)
    popup.resizable(True, True)
    popup.transient(self)
    popup.bind("<Escape>", lambda e: popup.destroy())
    w, h = 1350, 680
    sw, sh = popup.winfo_screenwidth(), popup.winfo_screenheight()
    popup.geometry(f"{w}x{h}+{(sw-w)//2}+{(sh-h)//2}")
    popup.minsize(1350, 660)
    header = tk.Frame(popup, bg=self.COLOR_BACKGROUND, height=40)
    header.pack(fill=tk.X)
    header.pack_propagate(False)
    img_h = self.icone_gui.get("sync")
    tk.Label(header, compound="left", image=img_h,
             text=f"  Verifica Moduli — {REPO_OWNER}/{REPO_NAME} ({BRANCH_PRINCIPALE})",
             bg=self.COLOR_BACKGROUND, fg=self.COLOR_HEADER,
             font=("Segoe UI", 9, "bold")).pack(side=tk.LEFT, padx=14, pady=10)
    body = tk.Frame(popup, bg=self.COLOR_BACKGROUND, padx=20, pady=12)
    body.pack(fill=tk.BOTH, expand=True)
    frame_top = tk.Frame(body, bg=self.COLOR_BACKGROUND)
    frame_top.pack(fill=tk.X, pady=(0, 6))
    tk.Label(frame_top, text="Seleziona i moduli da aggiornare:",
             bg=self.COLOR_BACKGROUND, fg=self.TEXT_COLOR,
             font=("Segoe UI", 9)).pack(side=tk.LEFT)
    var_tutti = tk.BooleanVar(value=False)
    chk_tutti = ttk.Checkbutton(frame_top, variable=var_tutti, style="TCheckbutton", takefocus=0)
    chk_tutti.pack(side=tk.LEFT, padx=(16, 4))
    lbl_tutti = tk.Label(frame_top, text="Tutto / Nessuno",
                         bg=self.COLOR_BACKGROUND, fg=self.TEXT_COLOR,
                         font=("Segoe UI", 8), cursor="hand2")
    lbl_tutti.pack(side=tk.LEFT)
    var_solo_agg = tk.BooleanVar(value=False)
    chk_solo_agg = ttk.Checkbutton(frame_top, variable=var_solo_agg, style="TCheckbutton", takefocus=0)
    chk_solo_agg.pack(side=tk.LEFT, padx=(16, 4))
    lbl_solo_agg = tk.Label(frame_top, text="Solo da aggiornare",
                            bg=self.COLOR_BACKGROUND, fg=self.TEXT_COLOR,
                            font=("Segoe UI", 8), cursor="hand2")
    lbl_solo_agg.pack(side=tk.LEFT)
    lbl_check_stato = tk.Label(frame_top, text="🔄 Recupero elenco dal repository...",
                               bg=self.COLOR_BACKGROUND, fg="gray60",
                               font=("Segoe UI", 8, "italic"))
    lbl_check_stato.pack(side=tk.RIGHT)
    btn_refresh_lista = tk.Label(frame_top, image=self.icone_gui.get("reset"),
                                 text="" if self.icone_gui.get("reset") else "🔄",
                                 bg=self.COLOR_BACKGROUND, cursor="hand2")
    btn_refresh_lista.pack(side=tk.RIGHT, padx=(0, 10))
    frame_lista = tk.Frame(body, bg=self.COLOR_WIDGET_BG,
                           highlightbackground=self.COLOR_HEADER_BG, highlightthickness=1)
    frame_lista.pack(fill=tk.BOTH, expand=True)
    sb_lista = ttk.Scrollbar(frame_lista, style="Vertical.TScrollbar")
    sb_lista.pack(side=tk.RIGHT, fill=tk.Y)
    canvas_lista = tk.Canvas(frame_lista, bg=self.COLOR_WIDGET_BG, highlightthickness=0,
                             yscrollcommand=sb_lista.set)
    canvas_lista.pack(side=tk.LEFT, fill=tk.BOTH, expand=True)
    sb_lista.config(command=canvas_lista.yview)
    frame_checks = tk.Frame(canvas_lista, bg=self.COLOR_WIDGET_BG)
    win_id = canvas_lista.create_window((0, 0), window=frame_checks, anchor="nw")
    frame_checks.bind("<Configure>", lambda e: canvas_lista.configure(scrollregion=canvas_lista.bbox("all")))
    canvas_lista.bind("<Configure>", lambda e: canvas_lista.itemconfig(win_id, width=e.width))
    def _on_mousewheel(event):
        try:
            if event.num == 5 or event.delta < 0:
                canvas_lista.yview_scroll(1, "units")
            elif event.num == 4 or event.delta > 0:
                canvas_lista.yview_scroll(-1, "units")
        except Exception:
            pass
    canvas_lista.bind_all("<MouseWheel>", _on_mousewheel)
    canvas_lista.bind_all("<Button-4>", _on_mousewheel)
    canvas_lista.bind_all("<Button-5>", _on_mousewheel)
    def _rimuovi_binding_scroll(event):
        if event.widget is popup:
            canvas_lista.unbind_all("<MouseWheel>")
            canvas_lista.unbind_all("<Button-4>")
            canvas_lista.unbind_all("<Button-5>")
    popup.bind("<Destroy>", _rimuovi_binding_scroll, add="+")
    col_sx = tk.Frame(frame_checks, bg=self.COLOR_WIDGET_BG)
    col_dx = tk.Frame(frame_checks, bg=self.COLOR_WIDGET_BG)
    col_sx.pack(side=tk.LEFT, fill=tk.BOTH, expand=True, padx=10, pady=6)
    col_dx.pack(side=tk.LEFT, fill=tk.BOTH, expand=True, padx=10, pady=6)
    righe_stato = {}
    vars_moduli = []
    tk.Label(col_sx, text="🔄 Recupero elenco moduli dal repository...",
            bg=self.COLOR_WIDGET_BG, fg="gray60",
            font=("Segoe UI", 8, "italic")).pack(anchor="w", pady=10)
    tk.Label(body, text="Output:", bg=self.COLOR_BACKGROUND,
             fg=self.TEXT_COLOR, font=("Segoe UI", 8)).pack(anchor="w", pady=(10, 2))
    frame_txt = tk.Frame(body, bg=self.COLOR_BACKGROUND,
                         highlightbackground=self.COLOR_HEADER_BG,
                         highlightcolor=self.COLOR_HEADER_BG, highlightthickness=1)
    frame_txt.pack(fill=tk.BOTH, expand=False)
    sb = ttk.Scrollbar(frame_txt, style="Vertical.TScrollbar")
    sb.pack(side=tk.RIGHT, fill=tk.Y)
    txt = tk.Text(frame_txt, height=7, bg=self.COLOR_BACKGROUND, fg=self.TEXT_COLOR,
              font=("Consolas", 8), relief="flat", bd=0, padx=6, pady=4,
              highlightthickness=0,
              yscrollcommand=sb.set, state=tk.DISABLED)
    txt.pack(side=tk.LEFT, fill=tk.BOTH, expand=True)
    sb.config(command=txt.yview)
    txt.tag_configure("log_ok", foreground="#2E7D32")
    txt.tag_configure("log_warn", foreground="#E65100")
    txt.tag_configure("log_err", foreground="#C62828")
    txt.tag_configure("log_info", foreground="gray60")
    frame_btn = tk.Frame(popup, bg=self.COLOR_BACKGROUND, pady=10)
    frame_btn.pack(fill=tk.X, padx=20)
    img_avvia = self.icone_gui.get("sync")
    img_riavvia = self.icone_gui.get("reset")
    img_chiudi = self.icone_gui.get("chiudi")
    btn_avvia = tk.Label(frame_btn, compound="left", image=img_avvia,
                         text=" Verifica e Aggiorna", bg=self.COLOR_WIDGET_BG, fg=self.TEXT_COLOR,
                         cursor="hand2", padx=14, pady=7, font=("Arial", 9, "bold"))
    btn_riavvia = tk.Label(frame_btn, compound="left", image=img_riavvia,
                           text=" Riavvia App", bg=self.COLOR_WIDGET_BG, fg=self.TEXT_COLOR,
                           cursor="X_cursor", padx=14, pady=7, font=("Arial", 9, "bold"))
    btn_chiudi_l = tk.Label(frame_btn, compound="left", image=img_chiudi,
                            text=" Chiudi", bg=self.COLOR_WIDGET_BG, fg=self.TEXT_COLOR,
                            cursor="hand2", padx=14, pady=7, font=("Arial", 9, "bold"))
    btn_avvia.pack(side=tk.LEFT, expand=True)
    btn_riavvia.pack(side=tk.LEFT, expand=True)
    btn_chiudi_l.pack(side=tk.LEFT, expand=True)
    btn_chiudi_l.bind("<Button-1>", lambda e: popup.destroy())
    def _log(msg):
        txt.config(state=tk.NORMAL)
        testo = msg.lstrip()
        if testo.startswith("✓") or testo.startswith("✅"):
            tag = "log_ok"
        elif testo.startswith("⚠️"):
            tag = "log_warn"
        elif testo.startswith("❌"):
            tag = "log_err"
        elif testo.startswith("⏳") or testo.startswith("🔄"):
            tag = "log_info"
        else:
            tag = None
        if tag:
            txt.insert(tk.END, msg + "\n", tag)
        else:
            txt.insert(tk.END, msg + "\n")
        txt.see(tk.END)
        txt.config(state=tk.DISABLED)
    _guard = {"attivo": False}
    def _imposta_silenzioso(var, valore):
        _guard["attivo"] = True
        var.set(valore)
        _guard["attivo"] = False
    def _toggle_tutti(*_):
        if _guard["attivo"]:
            return
        stato = var_tutti.get()
        for _, v in vars_moduli:
            v.set(stato)
        _imposta_silenzioso(var_solo_agg, False)
    var_tutti.trace_add("write", _toggle_tutti)
    lbl_tutti.bind("<Button-1>", lambda e: var_tutti.set(not var_tutti.get()))
    moduli_da_aggiornare = {}
    def _seleziona_solo_da_aggiornare(*_):
        if _guard["attivo"]:
            return
        if not var_solo_agg.get():
            for _, v in vars_moduli:
                v.set(False)
            return
        if not moduli_da_aggiornare:
            _log("⚠️ Elenco moduli non ancora disponibile, riprova tra poco.")
            _imposta_silenzioso(var_solo_agg, False)
            return
        for nome, v in vars_moduli:
            v.set(moduli_da_aggiornare.get(nome, False))
        _imposta_silenzioso(var_tutti, False)
    var_solo_agg.trace_add("write", _seleziona_solo_da_aggiornare)
    lbl_solo_agg.bind("<Button-1>", lambda e: var_solo_agg.set(not var_solo_agg.get()))
    def _aggiungi_riga(parent, nome, stato_testo, colore, data_testo="", size_testo="", da_aggiornare=False):
        var = tk.BooleanVar(value=False)
        vars_moduli.append((nome, var))
        moduli_da_aggiornare[nome] = da_aggiornare
        row = tk.Frame(parent, bg=self.COLOR_WIDGET_BG)
        row.pack(fill=tk.X, pady=2)
        ttk.Checkbutton(row, variable=var, style="TCheckbutton", takefocus=0).pack(side=tk.LEFT)
        tk.Label(row, text=nome, bg=self.COLOR_WIDGET_BG, fg=self.COLOR_HIGHLIGHT,
                 font=("Consolas", 8, "bold"), width=39, anchor="w").pack(side=tk.LEFT)
        lbl_data = tk.Label(row, text=data_testo, bg=self.COLOR_WIDGET_BG, fg="gray60",
                            font=("Consolas", 7), width=12, anchor="w")
        lbl_data.pack(side=tk.LEFT)
        tk.Label(row, text="·", bg=self.COLOR_WIDGET_BG, fg="gray50",
                 font=("Consolas", 7), width=2, anchor="center").pack(side=tk.LEFT)
        lbl_size = tk.Label(row, text=size_testo, bg=self.COLOR_WIDGET_BG, fg="gray60",
                            font=("Consolas", 7, "italic"), width=9, anchor="w")
        lbl_size.pack(side=tk.LEFT)
        lbl_stato = tk.Label(row, text=stato_testo, bg=self.COLOR_WIDGET_BG, fg=colore,
                             font=("Consolas", 8, "bold"), anchor="w")
        lbl_stato.pack(side=tk.LEFT)
        righe_stato[nome] = (lbl_stato, lbl_data, lbl_size)
    elenco_remoto_cache = []
    orfani_set = set()
    pyw_allineato_ref = {"ok": True}
    def _carica_elenco():
        if not _boot_pyw_allineato():
            pyw_allineato_ref["ok"] = False
            def _blocca():
                for w_ in col_sx.winfo_children():
                    w_.destroy()
                tk.Label(col_sx, text="⚠️ Il programma (.pyw) non è aggiornato all'ultima versione.\n"
                                       "I moduli non vengono sincronizzati finché non aggiorni prima il programma.",
                        bg=self.COLOR_WIDGET_BG, fg="#c9a84c", justify="left",
                        font=("Segoe UI", 9, "bold")).pack(anchor="w", padx=10, pady=10)
                lbl_check_stato.config(text="⚠️ .pyw non allineato", fg="#c9a84c")
                btn_avvia.config(cursor="X_cursor")
                btn_avvia.unbind("<Button-1>")
                _log("⚠️ Sincronizzazione moduli bloccata: aggiorna prima il programma (.pyw).")
            _dopo(self, _blocca)
            return
        try:
            elenco = _boot_lista_moduli_remoti()
        except Exception as e:
            msg_err = str(e)
            _dopo(self, lambda m=msg_err: lbl_check_stato.config(text=f"❌ Impossibile contattare GitHub: {m}", fg="#C62828"))
            return
        elenco_remoto_cache[:] = elenco
        def _popola():
            for w_ in col_sx.winfo_children():
                w_.destroy()
            for w_ in col_dx.winfo_children():
                w_.destroy()
            vars_moduli.clear()
            righe_stato.clear()
            moduli_da_aggiornare.clear()
            elenco_ord = sorted(elenco, key=lambda v: v.get("name", ""))
            meta = len(elenco_ord) // 2 + len(elenco_ord) % 2
            diversi = 0
            for i, voce in enumerate(elenco_ord):
                nome = voce.get("name", "?")
                dest = os.path.join(MODULI_DIR, nome)
                sha_remoto = voce.get("sha", "")
                parent = col_sx if i < meta else col_dx
                if not os.path.isfile(dest):
                    _aggiungi_riga(parent, nome, "✖ mancante", "#C62828", "-", "-", da_aggiornare=True)
                    diversi += 1
                    continue
                dimensione_kb = os.path.getsize(dest) / 1024
                data_mod = datetime.datetime.fromtimestamp(os.path.getmtime(dest)).strftime("%d/%m/%Y")
                size_testo = f"{dimensione_kb:.1f} KB"
                sha_locale = _boot_git_blob_sha1(dest)
                if sha_locale == sha_remoto:
                    _aggiungi_riga(parent, nome, "✓ aggiornato", "#2E7D32", data_mod, size_testo, da_aggiornare=False)
                else:
                    _aggiungi_riga(parent, nome, "⟳ da aggiornare", "#E65100", data_mod, size_testo, da_aggiornare=True)
                    diversi += 1
            nomi_remoti = {v.get("name") for v in elenco_ord}
            orfani = sorted(n for n in os.listdir(MODULI_DIR)
                            if n.endswith(".py") and not n.startswith("__")
                            and n not in nomi_remoti
                            and os.path.isfile(os.path.join(MODULI_DIR, n)))
            orfani_set.clear()
            if elenco_ord:
                orfani_set.update(orfani)
            for nome in sorted(orfani_set):
                p_orf = os.path.join(MODULI_DIR, nome)
                _aggiungi_riga(col_dx, nome, "🗑 orfano (non più su GitHub)", "#C62828",
                               datetime.datetime.fromtimestamp(os.path.getmtime(p_orf)).strftime("%d/%m/%Y"),
                               f"{os.path.getsize(p_orf) / 1024:.1f} KB", da_aggiornare=True)
                diversi += 1
            lbl_check_stato.config(text="✓ Elenco verificato")
            _log(f"Verifica completata: {len(elenco_ord)} moduli controllati, {diversi} da aggiornare.")
        _dopo(self, _popola)
    def _refresh_lista(e=None):
        if getattr(btn_refresh_lista, "_in_corso", False):
            return
        btn_refresh_lista._in_corso = True
        btn_refresh_lista.config(cursor="X_cursor")
        _imposta_silenzioso(var_tutti, False)
        _imposta_silenzioso(var_solo_agg, False)
        vars_moduli.clear()
        righe_stato.clear()
        moduli_da_aggiornare.clear()
        elenco_remoto_cache.clear()
        pyw_allineato_ref["ok"] = True
        for w_ in col_sx.winfo_children():
            w_.destroy()
        for w_ in col_dx.winfo_children():
            w_.destroy()
        tk.Label(col_sx, text="🔄 Recupero elenco moduli dal repository...",
                bg=self.COLOR_WIDGET_BG, fg="gray60",
                font=("Segoe UI", 8, "italic")).pack(anchor="w", pady=10)
        lbl_check_stato.config(text="🔄 Recupero elenco dal repository...", fg="gray60")
        btn_avvia.config(cursor="hand2")
        btn_avvia.unbind("<Button-1>")
        btn_avvia.bind("<Button-1>", _avvia_click)
        def _fine():
            btn_refresh_lista._in_corso = False
            btn_refresh_lista.config(cursor="hand2")
        threading.Thread(target=lambda: (_carica_elenco(), _dopo(self, _fine)), daemon=True).start()
    btn_refresh_lista.bind("<Button-1>", _refresh_lista)
    threading.Thread(target=_carica_elenco, daemon=True).start()
    def _esegui():
        if not pyw_allineato_ref["ok"]:
            _dopo(self, lambda: _log("⚠️ Aggiornamento bloccato: il programma (.pyw) non è allineato all'ultima versione."))
            return
        if not elenco_remoto_cache:
            _dopo(self, lambda: _log("⚠️ Elenco remoto non ancora disponibile, riprova tra poco."))
            _dopo(self, lambda: btn_avvia.config(cursor="hand2"))
            _dopo(self, lambda: btn_avvia.bind("<Button-1>", _avvia_click))
            return
        selezionati = {nome for nome, v in vars_moduli if v.get()}
        if not selezionati:
            _dopo(self, lambda: _log("⚠️ Nessun modulo selezionato."))
            _dopo(self, lambda: btn_avvia.config(cursor="hand2"))
            _dopo(self, lambda: btn_avvia.bind("<Button-1>", _avvia_click))
            return
        _dopo(self, lambda: _log(f"Avvio verifica e aggiornamento di {len(selezionati)} moduli...\n"))
        aggiornati = 0
        errori = 0
        for voce in elenco_remoto_cache:
            nome = voce.get("name", "?")
            if nome not in selezionati:
                continue
            dest = os.path.join(MODULI_DIR, nome)
            sha_remoto = voce.get("sha", "")
            sha_locale = _boot_git_blob_sha1(dest) if os.path.isfile(dest) else None
            if sha_locale == sha_remoto:
                continue
            url_raw = voce.get("download_url")
            if not url_raw:
                continue
            dest_tmp = dest + ".tmp"
            try:
                req = urllib.request.Request(url_raw, headers={"User-Agent": _user_agent_sync()})
                with urllib.request.urlopen(req, timeout=20) as resp, open(dest_tmp, "wb") as out:
                    shutil.copyfileobj(resp, out)
                if _boot_git_blob_sha1(dest_tmp) != sha_remoto:
                    os.remove(dest_tmp)
                    raise ValueError("SHA non corrispondente dopo il download (file corrotto o troncato)")
                os.replace(dest_tmp, dest)
                aggiornati += 1
                _dopo(self, lambda n=nome: _log(f"✓ {n} aggiornato"))
                if nome in righe_stato:
                    dimensione_kb = os.path.getsize(dest) / 1024
                    data_mod = datetime.datetime.fromtimestamp(os.path.getmtime(dest)).strftime("%d/%m/%Y")
                    size_testo = f"{dimensione_kb:.1f} KB"
                    def _aggiorna_riga(n=nome, d=data_mod, s=size_testo):
                        lbl_s, lbl_d, lbl_k = righe_stato[n]
                        lbl_s.config(text="✓ aggiornato", fg="#2E7D32")
                        lbl_d.config(text=d)
                        lbl_k.config(text=s)
                        for nm, v in vars_moduli:
                            if nm == n:
                                v.set(False)
                                break
                    _dopo(self, _aggiorna_riga)
            except Exception as e:
                if os.path.exists(dest_tmp):
                    try:
                        os.remove(dest_tmp)
                    except Exception:
                        pass
                errori += 1
                _dopo(self, lambda n=nome, err=e: _log(f"❌ {n}: {err}"))
        eliminati = 0
        for nome in sorted(selezionati & orfani_set):
            try:
                os.remove(os.path.join(MODULI_DIR, nome))
                eliminati += 1
                orfani_set.discard(nome)
                _dopo(self, lambda n=nome: _log(f"✓ {n} eliminato (orfano)"))
                def _riga_eliminata(n=nome):
                    if n in righe_stato:
                        righe_stato[n][0].config(text="✓ eliminato", fg="#2E7D32")
                    for nm, v in vars_moduli:
                        if nm == n:
                            v.set(False)
                            break
                _dopo(self, _riga_eliminata)
            except Exception as e:
                errori += 1
                _dopo(self, lambda n=nome, err=e: _log(f"❌ {n}: {err}"))
        parti = []
        if aggiornati:
            parti.append(f"{aggiornati} moduli aggiornati")
        if eliminati:
            parti.append(f"{eliminati} orfani eliminati")
        if errori:
            parti.append(f"{errori} errori")
        msg = ("\n✅ Completato. " + ", ".join(parti) + ".") if parti else "\n✅ I moduli selezionati erano già aggiornati."
        _dopo(self, lambda: _log(msg))
        if aggiornati:
            _dopo(self, _abilita_riavvia)
            def _chiedi_changelog():
                vedi = self.show_custom_askyesno(
                    title="Moduli aggiornati",
                    message=(f"{aggiornati} modul{'i' if aggiornati != 1 else 'o'} "
                             f"aggiornat{'i' if aggiornati != 1 else 'o'}.\n\n"
                             "Vuoi vedere il changelog?")
                )
                if vedi:
                    self.visualizza_changelog()
            self.after(300, _chiedi_changelog)
        else:
            _dopo(self, lambda: btn_avvia.config(cursor="hand2"))
            _dopo(self, lambda: btn_avvia.bind("<Button-1>", _avvia_click))
    def _riavvia(e=None):
        self.show_toast("Riavvio In Corso !", duration=3000)
        def esegui_kill():
            self.save_db()
            self._on_close_lock()
            if popup.winfo_exists():
                popup.destroy()
            script_path = os.path.abspath(sys.argv[0])
            args = [sys.executable, script_path] + sys.argv[1:]
            if os.name == 'nt':
                subprocess.Popen(args, creationflags=0x00000008, shell=False, close_fds=True)
            else:
                subprocess.Popen(args, start_new_session=True, close_fds=True)
            self.destroy()
            os._exit(0)
        self.after(800, esegui_kill)
    def _abilita_riavvia():
        self.btn_verifica_moduli.pack_forget()
        btn_riavvia.config(cursor="hand2")
        btn_riavvia.bind("<Button-1>", _riavvia)
    def _avvia_click(e=None):
        orf_sel = [n for n, v in vars_moduli if v.get() and n in orfani_set]
        if orf_sel and not self.show_custom_askyesno(
                title="Elimina orfani",
                message=f"Eliminare definitivamente {len(orf_sel)} file non più presenti su GitHub?\n\n" + "\n".join(orf_sel[:10])):
            return
        btn_avvia.config(cursor="X_cursor")
        btn_avvia.unbind("<Button-1>")
        threading.Thread(target=_esegui, daemon=True).start()
    btn_avvia.bind("<Button-1>", _avvia_click)
    popup.deiconify()

# Funzione di Ripristino del Software da Backup Locale con Riavvio
def ripristina_da_backup(self):
    import __main__ as _app
    NOME_FILE = _app.NOME_FILE
    nome_backup = f"{NOME_FILE}.bak"
    if not os.path.exists(nome_backup):
        self.show_custom_info("Non Riuscito", 
                              f"File di backup ({nome_backup}) non trovato. Impossibile procedere al ripristino.")
        return
    conferma = self.show_custom_askyesno(
        title="Ripristino",
        message=f"Sei sicuro di voler ripristinare il file '{NOME_FILE}' dalla copia di backup?\n\n"
                f"Questo annullerà l'ultima modifica/aggiornamento e riavvierà l'applicazione."
    )
    if not conferma:
        self.show_custom_warning("Annullato", "Ripristino annullato dall'utente.")
        return
    try:
        MODULI_DIR = _app.MODULI_DIR
        MODULI_BAK_DIR = getattr(_app, "MODULI_BAK_DIR", None)
        if MODULI_BAK_DIR and os.path.isdir(MODULI_BAK_DIR):
            moduli_tmp = MODULI_DIR + "_new"
            moduli_old = MODULI_DIR + "_old"
            try:
                shutil.rmtree(moduli_tmp, ignore_errors=True)
                shutil.copytree(MODULI_BAK_DIR, moduli_tmp)   # se fallisce, nulla e' stato toccato
                if os.path.isdir(moduli_old):
                    shutil.rmtree(moduli_old, ignore_errors=True)
                os.replace(MODULI_DIR, moduli_old)
                os.replace(moduli_tmp, MODULI_DIR)
                shutil.copy2(nome_backup, NOME_FILE)   # il .pyw viene ripristinato per ultimo
                shutil.rmtree(moduli_old, ignore_errors=True)
                shutil.rmtree(MODULI_BAK_DIR, ignore_errors=True)
            except Exception as e:
                print(f"Errore ripristino moduli: {e}")
                self.show_custom_warning("Errore Grave",
                    f"Ripristino dei moduli non riuscito, il .pyw NON è stato toccato:\n{e}")
                return
        else:
            shutil.copy2(nome_backup, NOME_FILE)
            self.show_custom_warning("Attenzione",
                "Backup dei moduli non trovato: è stato ripristinato solo il file principale.\n"
                "I moduli restano quelli attualmente installati.")
        if os.path.exists(nome_backup):
            os.remove(nome_backup)
        self.save_db()
        self._on_close_lock() 
        self.show_toast("Riavvio in corso. File aggiornato! ATTENDERE...", duration=2500)
        self.update()
        time.sleep(2)
        script_path = os.path.abspath(sys.argv[0])
        args = [sys.executable, script_path] + sys.argv[1:]
        if os.name == 'nt':
            subprocess.Popen(args, creationflags=0x00000008, shell=False, close_fds=True)
        else:
            subprocess.Popen(args, start_new_session=True, close_fds=True)
        os._exit(0)
    except Exception as e:
        self.show_custom_warning("Errore Grave", 
                                 f"Errore critico durante il ripristino del file:\n{e}")
