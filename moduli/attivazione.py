#!/usr/bin/env python3
# -*- coding: utf-8 -*-

import os
import hashlib
import platform
import threading
import webbrowser
import datetime
import urllib.parse
import tkinter as tk
from tkinter import ttk

import requests

# True = notifica anche i cambi ai singoli moduli (MODULI_UPDATE_x).
# False = notifica solo i cambi di VERSION (UPGRADE_x_to_y) e le nuove installazioni,

NOTIFICA_CAMBIO_MODULI = True

LICENZA_PUBKEY_B64 = "sxJIY8B7DV4LCyInHnQjZC3ZFVv8ufJKwfs03MLo1yE"

BONUS_GIORNI_MAX = 3650

def _token_master(device_id):
    import hmac
    import __main__ as _app
    return hmac.new(str(_app.SYNC_H).encode(), f"master|{device_id}".encode(), hashlib.sha256).hexdigest()

def _ripristina_binding_registrazione(self):
    self.bind("<Map>", self._gestisci_ripristino_focus)
    fid = getattr(self, "_reg_unmap_fid", None)
    if fid:
        try:
            self.unbind("<Unmap>", fid)
        except Exception:
            pass
        self._reg_unmap_fid = None

def _identita_dispositivo():
    import base64
    import hashlib
    import os
    import __main__ as _app
    from cryptography.hazmat.primitives import serialization
    from cryptography.hazmat.primitives.asymmetric.x25519 import X25519PrivateKey
    path = os.path.join(os.path.dirname(os.path.abspath(_app.REG_FILE)), "identita_dispositivo.key")
    priv = None
    contenuto = None
    try:
        with open(path) as fh:
            contenuto = fh.read().strip()
    except FileNotFoundError:
        contenuto = None
    if contenuto:
        try:
            priv = X25519PrivateKey.from_private_bytes(base64.urlsafe_b64decode(contenuto + "=="))
        except Exception:
            priv = None
            try:
                os.replace(path, path + ".corrotto")
            except OSError:
                pass
    if priv is None:
        priv = X25519PrivateKey.generate()
        raw = priv.private_bytes(serialization.Encoding.Raw, serialization.PrivateFormat.Raw, serialization.NoEncryption())
        with open(path, "w") as fh:
            fh.write(base64.urlsafe_b64encode(raw).decode().rstrip("="))
        try:
            os.chmod(path, 0o600)
        except OSError:
            pass
    pub = priv.public_key().public_bytes(serialization.Encoding.Raw, serialization.PublicFormat.Raw)
    return priv, base64.urlsafe_b64encode(pub).decode().rstrip("="), hashlib.sha256(pub).hexdigest()[:16]

def _decifra_per_dispositivo(blob):
    import base64
    from cryptography.hazmat.primitives import hashes
    from cryptography.hazmat.primitives.asymmetric.x25519 import X25519PublicKey
    from cryptography.hazmat.primitives.ciphers.aead import AESGCM
    from cryptography.hazmat.primitives.kdf.hkdf import HKDF
    priv, _, _ = _identita_dispositivo()
    dati = base64.urlsafe_b64decode(blob + "=" * (-len(blob) % 4))
    eph, nonce, ct = dati[:32], dati[32:44], dati[44:]
    chiave = HKDF(algorithm=hashes.SHA256(), length=32, salt=None, info=b"orbita-msg-v1").derive(
        priv.exchange(X25519PublicKey.from_public_bytes(eph)))
    return AESGCM(chiave).decrypt(nonce, ct, None)

def _decodifica_licenza(key, fernet=None, dati_reg=None):
    import base64
    import datetime
    def _b64(x):
        return base64.urlsafe_b64decode(x + "=" * (-len(x) % 4))
    if not key.startswith("OC2."):
        raise ValueError("Formato licenza non piu' accettato")
    from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PublicKey
    if not LICENZA_PUBKEY_B64:
        raise ValueError("chiave pubblica non impostata in attivazione.py")
    _parti = key.split(".")
    if len(_parti) != 3:
        raise ValueError("Formato licenza non valido")
    _, p, s = _parti
    payload = _b64(p)
    try:
        Ed25519PublicKey.from_public_bytes(_b64(LICENZA_PUBKEY_B64)).verify(_b64(s), payload)
    except Exception:
        raise ValueError("firma non corrisponde alla chiave pubblica dell'app")
    dev, scadenza = payload.decode().split("|")
    try:
        bonus = int((dati_reg or {}).get("bonus_giorni", 0))
    except (TypeError, ValueError):
        bonus = 0
    bonus = max(0, min(bonus, BONUS_GIORNI_MAX))
    if bonus and scadenza != "9999-12-31":
        scadenza = (datetime.date.fromisoformat(scadenza) + datetime.timedelta(days=bonus)).isoformat()
    return dev, scadenza

INVIO_IN_TEST = {
    "NEW_INSTALL":       True,   # nuova installazione
    "UPGRADE":           True,   # aggiornamento versione app
    "MODULI_UPDATE":     False,  # aggiornamento moduli
    "RICHIESTA_LICENZA": True,   # richiesta licenza
    "LICENSED":          True,   # attivazione licenza
}

def _leggi_invio_in_test(path_locale):
    valori = dict(INVIO_IN_TEST)
    try:
        with open(os.path.join(path_locale, "disabilita_sync_moduli.txt"), encoding="utf-8-sig", errors="ignore") as f:
            for riga in f:
                nome, sep, val = riga.split("#")[0].partition("=")
                nome, val = nome.strip().upper(), val.strip()
                if sep and nome in valori and val in ("0", "1"):
                    valori[nome] = val == "1"
    except OSError:
        pass
    return valori

def gestisci_modalita_test(self, event=None):
    import __main__ as _app
    if not getattr(self, "_lic_master", False):
        return "break"
    esistente = getattr(self, "_win_test", None)
    if esistente is not None and esistente.winfo_exists():
        esistente.lift()
        return "break"
    percorso = os.path.join(_app.PATH_LOCALE, "disabilita_sync_moduli.txt")
    attivo = os.path.isfile(percorso)
    valori = _leggi_invio_in_test(_app.PATH_LOCALE)
    bg, fg = self.COLOR_TOPLEVEL, self.TEXT_COLOR
    win = tk.Toplevel(self, bg=bg)
    self._win_test = win
    win.title("Modalità test")
    win.resizable(False, False)
    win.transient(self)
    tk.Label(win, text="Modalità test: " + ("ATTIVA" if attivo else "non attiva"),
             bg=bg, fg=fg, font=("Arial", 11, "bold")).pack(padx=30, pady=(15, 5))
    tk.Label(win, text="Spunta cosa inviare al modulo Google:",
             bg=bg, fg=fg, font=("Arial", 9)).pack(padx=30, pady=(0, 8))
    etichette = {
        "NEW_INSTALL": "Nuova installazione",
        "UPGRADE": "Aggiornamento versione",
        "MODULI_UPDATE": "Aggiornamento moduli",
        "RICHIESTA_LICENZA": "Richiesta licenza",
        "LICENSED": "Attivazione licenza",
    }
    scelte = {}
    for nome, testo in etichette.items():
        scelte[nome] = tk.BooleanVar(win, value=valori[nome])
        ttk.Checkbutton(win, text=testo, variable=scelte[nome]).pack(anchor="w", padx=40, pady=2)

    def _salva():
        try:
            with open(percorso, "w", encoding="utf-8") as f:
                f.write("# 1 = invia al modulo Google, 0 = non inviare\n")
                for nome, var in scelte.items():
                    f.write(f"{nome}={int(var.get())}\n")
        except OSError as e:
            self.show_toast(f"Impossibile salvare: {e}", duration=4000)
            return
        _app.DISABILITA_SYNC_MODULI_TEST = True
        win.destroy()
        self.show_toast("Modalità test attiva.", duration=3000)

    def _elimina():
        try:
            os.remove(percorso)
        except FileNotFoundError:
            pass
        except OSError as e:
            self.show_toast(f"Impossibile eliminare: {e}", duration=4000)
            return
        _app.DISABILITA_SYNC_MODULI_TEST = False
        win.destroy()
        self.show_toast("Modalità test disattivata.", duration=3000)

    barra = tk.Frame(win, bg=bg)
    barra.pack(padx=15, pady=15)
    for icona, emoji, testo, comando in (
        ("salva", "💾", "Salva e attiva", _salva),
        ("cancella", "🗑", "Elimina file", _elimina),
        ("chiudi", "✖", "Annulla", win.destroy),
    ):
        img = self.icone_gui.get(icona)
        lbl = tk.Label(barra, image=img or "", text=(" " if img else emoji + " ") + testo,
                       compound="left", bg=bg, fg=fg, cursor="hand2", font=("Arial", 9, "bold"))
        lbl.pack(side="left", padx=10)
        lbl.bind("<Button-1>", lambda e, c=comando: c())
    win.bind("<Escape>", lambda e: win.destroy())
    win.update_idletasks()
    x = self.winfo_rootx() + (self.winfo_width() - win.winfo_reqwidth()) // 2
    y = self.winfo_rooty() + (self.winfo_height() - win.winfo_reqheight()) // 2
    win.geometry(f"+{max(x, 0)}+{max(y, 0)}")
    win.wait_visibility()
    win.grab_set()
    win.focus_force()
    return "break"

def verify_environment_update(self, tipo_install="UNKNOWN", rating=0, provenienza="", contatto=""):
    import __main__ as _app
    _app._ultimo_errore_invio = ""
    if getattr(_app, "DISABILITA_SYNC_MODULI_TEST", False):
        for prefisso, invia in _leggi_invio_in_test(_app.PATH_LOCALE).items():
            if tipo_install.replace(" ", "_").startswith(prefisso) and not invia:
                _app._ultimo_errore_invio = "Modalità test attiva: invio disattivato"
                print(f"[TEST] Invio al modulo Google bloccato ({tipo_install})")
                return False
    VERSION = _app.VERSION
    _get_device_id = _app._get_device_id
    try:
            u1 = "68747470733a2f2f646f63732e676f6f676c65"
            u2 = "2e636f6d2f666f726d732f642f652f3146414970514c53635849524b7736786b5f503645347366"
            u3 = "49324e5f4342524342766a46426561777664536e7961464163797172646d4f512f666f726d526573706f6e7365"
            f1, f2, f3 = "656e74", "72792e323235", "393234343632"
            target = bytes.fromhex(u1 + u2 + u3).decode()
            f_id = bytes.fromhex(f1 + f2 + f3).decode()
            uid = "ID_" + _get_device_id()
            os_info = f"{platform.system()} {platform.release()}"
            num_mov = sum(len(v) for v in self.spese.values()) if hasattr(self, 'spese') else 0
            ver_str = f" v{VERSION}" if VERSION not in tipo_install else ""
            prov_str = f" - PROV={provenienza}" if provenienza else ""
            cod_str = ""
            try:
                cod_str = f" - COD={_get_device_id()}.{_identita_dispositivo()[1]}"
            except Exception:
                pass
            mail_str = f" - MAIL={str(contatto).strip()[:80]}" if contatto else ""
            data_str = f"{uid} - {tipo_install}{ver_str} - OS={os_info} - MOV={num_mov}{prov_str}{cod_str}{mail_str}"
            payload = {f_id: data_str, "draftResponse": '[]', "pageHistory": "0"}
            _r = requests.post(target, data=payload, timeout=7)
            if not _r.ok:
                _app._ultimo_errore_invio = f"il server ha risposto HTTP {_r.status_code}"
            return bool(_r.ok)
    except Exception as _e_inv:
            _app._ultimo_errore_invio = f"{type(_e_inv).__name__}: {str(_e_inv)[:120]}"
            return False

def _calcola_fingerprint_moduli(path_locale):
    import hashlib
    h = hashlib.sha256()
    cartella_moduli = os.path.join(path_locale, "moduli")
    try:
        for nome_file in sorted(os.listdir(cartella_moduli)):
            if not nome_file.endswith(".py"):
                continue
            percorso = os.path.join(cartella_moduli, nome_file)
            try:
                with open(percorso, "rb") as f:
                    h.update(nome_file.encode("utf-8"))
                    h.update(f.read())
            except Exception:
                pass
    except Exception:
        return ""
    return h.hexdigest()[:16]


def _versione_inferiore(nuova, salvata):
    def _t(v):
        try:
            return tuple(int(x) for x in str(v).strip().split("."))
        except Exception:
            return None
    a, b = _t(nuova), _t(salvata)
    return a is not None and b is not None and a < b


def verify_environment(self):
    import __main__ as _app
    self.bind_all("<Control-Shift-F12>", lambda e: gestisci_modalita_test(self, e))
    DB_DIR = _app.DB_DIR
    VERSION = _app.VERSION
    NAME = _app.NAME
    PATH_LOCALE = _app.PATH_LOCALE
    KEY_REG_FILE = _app.KEY_REG_FILE
    REG_FILE = _app.REG_FILE
    TRIAL_FILE = _app.TRIAL_FILE
    _get_device_id = _app._get_device_id
    get_fernet_licenza = _app.get_fernet_licenza
    from PIL import Image, ImageTk
    flag_versione = KEY_REG_FILE
    ha_licenza = os.path.exists(REG_FILE)
    uid = _get_device_id()
    fingerprint_attuale = _calcola_fingerprint_moduli(PATH_LOCALE)
    if os.path.exists(flag_versione):
        _trial_file_chk = TRIAL_FILE
        _reg_file_chk   = REG_FILE
        ha_files = os.path.exists(_trial_file_chk) or os.path.exists(_reg_file_chk)
        try:
            contenuto = open(flag_versione).read().strip()
            parti = contenuto.split("|")
            flag_migrato = len(parti) > 3
            vecchio_fingerprint = parti[3] if flag_migrato else ""
            cambio_versione = (parti[1] if len(parti) > 1 else "") != VERSION
            if not flag_migrato:
                cambio_moduli = False
                if not cambio_versione:
                    try:
                        with open(flag_versione, "w") as f:
                            f.write(f"{uid}|{VERSION}|UPGRADE|{fingerprint_attuale}")
                    except Exception:
                        pass
            else:
                cambio_moduli = NOTIFICA_CAMBIO_MODULI and bool(fingerprint_attuale) and vecchio_fingerprint != fingerprint_attuale
            if cambio_versione and _versione_inferiore(VERSION, parti[1] if len(parti) > 1 else ""):
                cambio_versione = False
                cambio_moduli = False
            if cambio_versione or cambio_moduli:
                vecchia = parti[1] if len(parti) > 1 else "?"
                if cambio_versione:
                    tipo = f"UPGRADE_{vecchia}_to_{VERSION}"
                else:
                    tipo = f"MODULI_UPDATE_{VERSION}"
                try:
                    with open(flag_versione, "w") as f:
                        f.write(f"{uid}|{VERSION}|UPGRADE|{fingerprint_attuale}")
                except Exception:
                    pass
                threading.Thread(
                    target=lambda: self.verify_environment_update(tipo),
                    daemon=True).start()
        except Exception:
            pass
        if ha_files:
            return
    if ha_licenza:
        try:
            with open(flag_versione, "w") as f:
                f.write(f"{uid}|{VERSION}|NEW INSTALL|{fingerprint_attuale}")
        except Exception:
            pass
        threading.Thread(
            target=lambda: self.verify_environment_update("NEW INSTALL"),
            daemon=True).start()
        return
    _trial_solo = TRIAL_FILE
    if os.path.exists(_trial_solo):
        try:
            with open(flag_versione, "w") as f:
                f.write(f"{uid}|{VERSION}|NEW INSTALL|{fingerprint_attuale}")
        except Exception:
            pass
        self.after(100, self._c_r)
        return
    if getattr(self, '_in_error_state', False):
        return    
    if self.wm_state() == "iconic":
        self.deiconify()
    resources_dir = os.path.join(DB_DIR, "resources")
    logo_path = os.path.join(resources_dir, "info_image.png")
    risposta = [False]
    splash = tk.Toplevel(self)
    self._splash_reg = splash
    splash.overrideredirect(True)
    splash.attributes("-topmost", True)
    w, h = 650, 560
    x = (splash.winfo_screenwidth() // 2) - (w // 2)
    y = (splash.winfo_screenheight() // 2) - (h // 2)
    splash.geometry(f"{w}x{h}+{x}+{y}")
    splash.configure(bg=self.COLOR_BACKGROUND)
    splash.configure(
        highlightthickness=2,
        highlightbackground="#0078D7",
        highlightcolor="#0078D7"
    )
    splash.grab_set()
    if os.path.exists(logo_path):
        try:
            img_logo = Image.open(logo_path).convert("RGBA")
            img_logo = img_logo.resize((200, 100), Image.Resampling.LANCZOS)
            self._reg_logo_img = ImageTk.PhotoImage(img_logo)
            tk.Label(splash, image=self._reg_logo_img,
                     bg=self.COLOR_BACKGROUND, bd=0).pack(pady=(20, 5))
        except Exception as e:
            print(f"Errore rendering logo: {e}")
    _testo_benvenuto = (
        f"Grazie per aver installato {NAME}!\n\n"
        "Spese, documenti, scadenze e fondo risparmio in un'unica app:\n"
        "i tuoi dati contabili e personali restano sul tuo computer, senza account e senza pubblicità.\n\n"
        "L'import automatico con AI riconosce estratti e fatture da solo\n"
        "(solo se lo usi, i documenti analizzati vengono inviati a Google Gemini).\n\n"
        "Hai 10 giorni di prova senza limitazioni.\n\n"
        "Puoi richiedere e registrare la tua licenza gratuita in qualsiasi momento:\n"
        "Usandola guadagni punti e badge.\n"
        "Ogni nuovo livello raggiunto estende la licenza di altri 30 giorni!\n"
        "La licenza scade solo dopo 60 giorni consecutivi di inutilizzo.\n"
    )
    splash.pack_propagate(False)
    toolbar = tk.Frame(splash, bg=self.COLOR_BACKGROUND)
    toolbar.pack(side=tk.BOTTOM, pady=12)
    lbl_benvenuto = tk.Label(
        splash,
        text="",
        font=("Arial", 9, "bold"),
        fg=self.TEXT_COLOR,
        bg=self.COLOR_BACKGROUND,
        justify="center",
        wraplength=580,
        anchor="n",
        height=8
    )
    lbl_benvenuto.pack(padx=20, pady=20, fill="both", expand=True)
    frame_provenienza = tk.Frame(splash, bg=self.COLOR_BACKGROUND)
    frame_provenienza.pack(side=tk.BOTTOM, pady=(0, 4))
    tk.Label(frame_provenienza, text="Dove hai sentito parlare di questa app?",
             font=("Arial", 10, "bold"), fg=self.TEXT_COLOR, bg=self.COLOR_BACKGROUND).pack(side=tk.TOP)
    _opzioni_provenienza = [
        "Reddit",
        "GitHub",
        "YouTube",
        "Facebook",
        "Instagram",
        "Finanza Cafona",
        "Motore di ricerca",
        "Altro sito internet",
        "Passaparola (amico/familiare/collega)",
        "Altro / non ricordo",
    ]
    v_provenienza = tk.StringVar(value="")
    cmb_provenienza = ttk.Combobox(frame_provenienza, textvariable=v_provenienza,
                                    values=_opzioni_provenienza, state="readonly",
                                    font=("Arial", 10, "bold"), width=38, style="Border.TCombobox")
    cmb_provenienza.pack(side=tk.TOP, pady=(2, 0))
    tk.Label(frame_provenienza,
             text=("Informativa: all'installazione, a ogni aggiornamento e quando richiedi o registri la licenza, "
                   "l'app invia a un servizio online l'identificativo del dispositivo, "
                   "la versione, il sistema operativo, un contatore di utilizzo e la risposta qui sopra; "
                   "l'email solo se la inserisci tu. Servono per statistiche d'uso e per inviarti la licenza. "
                   "Non vengono inviati dati contabili né documenti. "
                   "Cliccando «Ok, procedi» ne prendi atto."),
             font=("Arial", 8), fg=self.TEXT_COLOR, bg=self.COLOR_BACKGROUND,
             wraplength=500, justify="center").pack(side=tk.TOP, pady=(8, 0))
    def _abilita_conferma(event=None):
        btn_si.config(fg=self.COLOR_GREEN_SMOOTH, cursor="hand2")
        btn_si.bind("<Button-1>", lambda e: _si())
    cmb_provenienza.bind("<<ComboboxSelected>>", _abilita_conferma)
    def _scrivi_testo(indice=0):
        if indice > len(_testo_benvenuto):
            return
        lbl_benvenuto.config(text=_testo_benvenuto[:indice])
        splash.after(10, lambda: _scrivi_testo(indice + 1))
    splash.after(150, _scrivi_testo)
    def _log_provenienza(risposta_provenienza):
        threading.Thread(
            target=lambda: self.verify_environment_update("NEW INSTALL", provenienza=risposta_provenienza),
            daemon=True).start()
    def _si():
        risposta[0] = True
        splash.grab_release()
        splash.destroy()
        import json
        _f = get_fernet_licenza()
        _trial_file = TRIAL_FILE
        if not os.path.exists(_trial_file):
            primo = datetime.date.today().isoformat()
            json.dump({"primo": _f.encrypt(primo.encode()).decode()}, open(_trial_file, "w"))
        _log_provenienza(v_provenienza.get())
        try:
            with open(flag_versione, "w") as f:
                f.write(f"{uid}|{VERSION}|NEW INSTALL|{fingerprint_attuale}")
        except Exception:
            pass
        self.aggiorna_titolo_finestra()
        self.after(100, self._c_r)
        self.after(800, self._avvia_tutorial)
    def _no():
        risposta[0] = False
        splash.grab_release()
        splash.destroy()
        self.destroy()
    btn_si = tk.Label(toolbar, image=self.icone_gui.get("check"), text=" Ok, procedi",
                      compound="left", fg="#9E9E9E", cursor="arrow",
                      font=("Arial", 9, "bold"), bg=self.COLOR_BACKGROUND)
    btn_si.pack(side=tk.LEFT, padx=10)

    btn_no = tk.Label(toolbar, image=self.icone_gui.get("chiudi"), text=" Non ora",
                      compound="left", fg=self.TEXT_COLOR, cursor="hand2",
                      font=("Arial", 9, "bold"), bg=self.COLOR_BACKGROUND)
    btn_no.pack(side=tk.LEFT, padx=10)
    btn_no.bind("<Button-1>", lambda e: _no())
    self.wait_window(splash)

def apri_registrazione(self):
    import __main__ as _app
    VERSION = _app.VERSION
    SYNC_H = _app.SYNC_H
    PROFILO_ATTIVO = _app.PROFILO_ATTIVO
    REG_FILE = _app.REG_FILE
    TRIAL_FILE = _app.TRIAL_FILE
    SYNC_CHK_FILE = _app.SYNC_CHK_FILE
    _get_device_id = _app._get_device_id
    get_fernet_licenza = _app.get_fernet_licenza
    if hasattr(self, '_win_reg') and self._win_reg.winfo_exists():
        self._win_reg.lift()
        return
    device_id = _get_device_id()
    _bordo_reg = getattr(self, "COLOR_HIGHLIGHT", "#3B82F6")
    win = tk.Toplevel(self, bg=self.COLOR_TOPLEVEL,
                       highlightthickness=2,
                       highlightbackground=_bordo_reg,
                       highlightcolor=_bordo_reg)
    self._win_reg = win
    win.title("Registrazione")
    win.withdraw()
    win.resizable(False, False)
    win.transient(self)
    w, h = 500, 375
    x = self.winfo_rootx() + (self.winfo_width() // 2) - (w // 2)
    y = self.winfo_rooty() + (self.winfo_height() // 2) - (h // 2)
    win.geometry(f"{w}x{h}+{x}+{y}")
    win.deiconify()
    win.wait_visibility()
    win.focus_force()
    win.grab_set()
    _reg_file = REG_FILE
    _colore_scad = self.TEXT_COLOR
    testo_scad = "Licenza attiva"
    if getattr(self, "_lic_master", False):
        testo_scad = "Licenza attiva — illimitata (sessione)"
    elif os.path.exists(_reg_file):
        try:
            import json
            with open(_reg_file) as _fh_reg:
                _d_reg = json.load(_fh_reg)
            raw = _d_reg["key"]
            if raw == "__MASTER__":
                testo_scad = "Licenza master obsoleta: richiedi una key illimitata"
            else:
                _f = get_fernet_licenza()
                dev, scadenza = _decodifica_licenza(raw, _f, _d_reg)
                if scadenza == "9999-12-31":
                    testo_scad = "Licenza attiva — illimitata"
                else:
                    _data_scad = datetime.date.fromisoformat(scadenza)
                    _giorni_scad = (_data_scad - datetime.date.today()).days
                    _data_str = _data_scad.strftime('%d/%m/%Y')
                    if _giorni_scad <= 7:
                        if _giorni_scad == 0:
                            testo_scad = f"Licenza attiva — scade oggi ({_data_str})"
                        else:
                            testo_scad = f"Licenza attiva — scadenza tra {_giorni_scad} giorni ({_data_str})"
                        _colore_scad = "#E53935" if _giorni_scad <= 3 else "#FB8C00"
                    else:
                        testo_scad = f"Licenza attiva — scade il {_data_str}"
        except Exception:
            testo_scad = "Licenza non valida"
    else:
        testo_scad = "Nessuna licenza registrata"
    tk.Label(win, text=testo_scad, bg=self.COLOR_TOPLEVEL, fg=_colore_scad,
             font=("Arial", 10, "italic")).pack(pady=(5,0))
    tk.Label(win, text="Licenza gratuita: decade automaticamente in caso di inattività prolungata.",
             bg=self.COLOR_TOPLEVEL, fg=self.TEXT_COLOR,
             font=("Arial", 8), justify="center").pack(pady=(0,0))
    img_mobile = self.icone_gui.get("mobile")
    tk.Label(win, image=img_mobile, text=" Il tuo Device ID:", compound="left",
             bg=self.COLOR_TOPLEVEL, fg=self.TEXT_COLOR, font=("Arial", 10)).pack(pady=(20, 5))
    img_key = self.icone_gui.get("api_key")
    def _lbl_ico(parent, nome, emoji, testo="", **kw):
        img = self.icone_gui.get(nome)
        if img:
            return tk.Label(parent, image=img, text=(" " + testo) if testo else "", compound="left", **kw)
        return tk.Label(parent, text=emoji + (" " + testo if testo else ""), **kw)
    frame_id = tk.Frame(win, bg=self.COLOR_TOPLEVEL)
    frame_id.pack()
    errore_codice = ""
    tag_messaggi = "?"
    try:
        _ident = _identita_dispositivo()
        codice_dispositivo = f"{device_id}.{_ident[1]}"
        tag_messaggi = _ident[2]
    except Exception as _e_cod:
        codice_dispositivo = device_id
        errore_codice = f"Codice completo non disponibile: {_e_cod}"
    entry_id = ttk.Entry(frame_id, width=30, font=("Arial", 11, "bold"),
                         justify="center")
    entry_id.pack(side="left", padx=5)
    entry_id.insert(0, device_id)
    entry_id.config(state="readonly")
    btn_copia = _lbl_ico(frame_id, "anagrafica", "📋", bg=self.COLOR_TOPLEVEL, fg=self.TEXT_COLOR,
                         cursor="hand2", font=("Arial", 12))
    btn_copia.pack(side="left")
    btn_copia.bind("<Button-1>", lambda e: self.clipboard_clear() or self.clipboard_append(codice_dispositivo))
    tk.Label(win, text=errore_codice or f"Codice completo (da inviare per ricevere la licenza):\n{codice_dispositivo}",
             bg=self.COLOR_TOPLEVEL, fg="red" if errore_codice else self.TEXT_COLOR, font=("Arial", 8),
             wraplength=420, justify="center").pack(pady=(4, 0))
    def _copia_codice():
        self.clipboard_clear()
        self.clipboard_append(codice_dispositivo)
        self.show_toast("Codice copiato negli appunti.", duration=2000)
    lbl_copia_codice = _lbl_ico(win, "anagrafica", "📋", "Copia codice completo", bg=self.COLOR_TOPLEVEL, fg=self.TEXT_COLOR,
                                cursor="hand2", font=("Arial", 9, "bold"))
    lbl_copia_codice.pack(pady=(4, 0))
    lbl_copia_codice.bind("<Button-1>", lambda e: _copia_codice())
    tk.Label(win, text=f"Tag messaggi: {tag_messaggi}", bg=self.COLOR_TOPLEVEL, fg=self.TEXT_COLOR,
             font=("Arial", 8)).pack(pady=(2, 0))
    tk.Label(win, image=img_key, text=" Inserisci la tua KEY:", bg=self.COLOR_TOPLEVEL, fg=self.TEXT_COLOR, compound="left").pack(pady=(15,5))
    entry_key = ttk.Entry(win, width=60, justify="center")
    entry_key.pack(padx=20)
    lbl_msg_blocco = tk.Label(win, text="", bg=self.COLOR_TOPLEVEL, fg="red",
                               font=("Arial", 9, "bold"), wraplength=440, justify="center")
    lbl_msg_blocco.pack(pady=(5, 0))
    def _blocca_form():
        lbl_msg_blocco.config(text="Registrazione non disponibile al momento. Contatta l'assistenza.")
        entry_key.delete(0, "end")
        entry_key.config(state="disabled")
        btn_registra_frame.unbind("<Button-1>")
        for w in btn_registra_frame.winfo_children():
            w.unbind("<Button-1>")
            if isinstance(w, tk.Label):
                w.config(fg="#777777", cursor="")
        btn_registra_frame.config(cursor="")
        btn_incolla.unbind("<Button-1>")
        btn_incolla.config(fg="#777777", cursor="")
    tk.Label(win, text=("Hai già richiesto la licenza? Se arriva tramite i messaggi dell'app si registra da sola "
                       "(controllo all'avvio e ogni ora). Se la ricevi per email, incollala qui sopra."),
             bg=self.COLOR_TOPLEVEL, fg=self.TEXT_COLOR, font=("Arial", 8),
             wraplength=440, justify="center").pack()
    win.after(100, entry_key.focus_set)
    def _sync_iconify(e):
        if self.state() == 'iconic':
            win.withdraw()
        else:
            win.deiconify()
            win.grab_set()
            win.focus_force()
            win.after(100, entry_key.focus_set)
    self.bind("<Map>", _sync_iconify)
    self._reg_unmap_fid = self.bind("<Unmap>", _sync_iconify, add="+")
    frame_key_btn = tk.Frame(win, bg=self.COLOR_TOPLEVEL)
    frame_key_btn.pack(pady=(2,0))
    btn_copia = _lbl_ico(frame_key_btn, "anagrafica", "📋", "Copia", bg=self.COLOR_TOPLEVEL,
                         fg=self.TEXT_COLOR, cursor="hand2", font=("Arial", 9))
    btn_copia.pack(side="left", padx=5)
    btn_copia.bind("<Button-1>", lambda e: self.clipboard_clear() or self.clipboard_append(entry_key.get()))
    btn_incolla = _lbl_ico(frame_key_btn, "promemoria", "📌", "Incolla", bg=self.COLOR_TOPLEVEL,
                           fg=self.TEXT_COLOR, cursor="hand2", font=("Arial", 9))
    btn_incolla.pack(side="left", padx=5)
    def _incolla_key(e=None):
        if str(entry_key.cget("state")) == "disabled":
            return
        try:
            testo = self.clipboard_get()
        except tk.TclError:
            self.show_toast("Appunti vuoti o senza testo.", duration=3000)
            return
        entry_key.delete(0, "end")
        entry_key.insert(0, testo.strip())
    btn_incolla.bind("<Button-1>", _incolla_key)
    ATTESA_ORE = 24
    def _file_richiesta():
        return os.path.join(os.path.dirname(REG_FILE), "richiesta_licenza.json")
    def _cancella_richiesta():
        try:
            os.remove(_file_richiesta())
        except OSError:
            pass
    def _leggi_richiesta(cod):
        import json
        try:
            with open(_file_richiesta()) as fh:
                r = json.load(fh)
            if r.get("codice") != cod:
                return None
            r["_dt"] = datetime.datetime.fromisoformat(r["data"])
            return r
        except Exception:
            return None
    def _salva_richiesta(cod, contatto):
        import json
        try:
            with open(_file_richiesta(), "w") as fh:
                json.dump({"data": datetime.datetime.now().isoformat(timespec="seconds"),
                           "codice": cod, "contatto": contatto}, fh)
        except Exception:
            pass
    def _via_email(cod_mail, contatto=""):
        corpo = (
            f"Salve,\n\nVorrei ottenere/rinnovare la mia licenza {_app.NAME}.\n\n"
            f"Codice dispositivo: {cod_mail}\n"
            + (f"Email: {contatto}\n" if contatto else "")
            + f"Licenza: {self.topic_unico}\n"
            f"Versione: {VERSION}\n"
            f"Utente: {PROFILO_ATTIVO if PROFILO_ATTIVO != 'Principale' else self.current_folder}\n\n"
            f"In attesa di istruzioni.\n\nGrazie"
        )
        url = "mailto:helporbitacasa@gmail.com?subject=" + urllib.parse.quote(f"Licenza {_app.NAME}") + "&body=" + urllib.parse.quote(corpo)
        try:
            return bool(webbrowser.open(url))
        except Exception:
            return False
    def _rinnova():
        import re
        esistente = getattr(win, "_dlg_richiesta", None)
        try:
            if esistente is not None and esistente.winfo_exists():
                esistente.lift()
                esistente.focus_force()
                return
        except Exception:
            pass
        num_mov = sum(len(v) for v in self.spese.values()) if hasattr(self, 'spese') else 0
        giorni_utilizzo = "?"
        try:
            _trial_file_r = TRIAL_FILE
            if os.path.exists(_trial_file_r):
                import json
                _f_r = get_fernet_licenza()
                _primo_r = datetime.date.fromisoformat(_f_r.decrypt(json.load(open(_trial_file_r))["primo"].encode()).decode())
                giorni_utilizzo = (datetime.date.today() - _primo_r).days
        except Exception:
            pass
        try:
            cod = f"{_get_device_id()}.{_identita_dispositivo()[1]}"
        except Exception:
            cod = _get_device_id()
        precedente = _leggi_richiesta(cod)
        d = tk.Toplevel(win)
        win._dlg_richiesta = d
        d.title("Richiesta licenza")
        d.configure(bg=self.COLOR_TOPLEVEL)
        d.transient(win)
        d.resizable(False, False)
        tk.Label(d, text="Richiedi la tua licenza gratuita", bg=self.COLOR_TOPLEVEL, fg=self.TEXT_COLOR,
                 font=("Arial", 11, "bold")).pack(padx=20, pady=(16, 6))
        tk.Label(d, text=(f"Inserisci la tua email: riceverai la licenza gratuita entro {ATTESA_ORE} ore.\n"
                          "Basta una sola richiesta, non serve reinviarla.\n"
                          "L'app controlla da sola: se la licenza arriva tramite i suoi messaggi, si registra automaticamente. "
                          "Se la ricevi per email, incollala nel campo KEY e premi «Registra»."),
                 bg=self.COLOR_TOPLEVEL, fg=self.TEXT_COLOR, font=("Arial", 9), wraplength=440,
                 justify="center").pack(padx=20, pady=(0, 10))
        tk.Label(d, text="La tua email (obbligatoria):", bg=self.COLOR_TOPLEVEL,
                 fg=self.TEXT_COLOR, font=("Arial", 9)).pack()
        var_mail = tk.StringVar(value=(precedente or {}).get("contatto", ""))
        ent_mail = ttk.Entry(d, textvariable=var_mail, width=40, justify="center")
        ent_mail.pack(pady=(2, 4))
        tk.Label(d, text=("L'email, il codice dispositivo e alcuni dati d'uso (versione, sistema operativo, "
                  "giorni di utilizzo e un contatore di utilizzo) vengono inviati a un servizio online "
                  "e usati solo per inviarti la licenza e per statistiche d'uso. "
                  "Inviando la richiesta ne prendi atto."),
                 bg=self.COLOR_TOPLEVEL, fg=self.TEXT_COLOR, font=("Arial", 8), wraplength=440,
                 justify="center").pack(padx=20, pady=(0, 4))
        stato = tk.Label(d, text="", bg=self.COLOR_TOPLEVEL, fg=self.TEXT_COLOR, font=("Arial", 9, "bold"),
                         wraplength=440, justify="center")
        stato.pack(padx=20, pady=(4, 0))
        occupato = {"v": False}
        def _blocco_attivo():
            r = _leggi_richiesta(cod)
            if r:
                fine = r["_dt"] + datetime.timedelta(hours=ATTESA_ORE)
                if datetime.datetime.now() < fine:
                    return r["_dt"], fine
            return None
        def _grigio(frame, grigio):
            for w in frame.winfo_children():
                try:
                    w.config(fg="#777777" if grigio else self.TEXT_COLOR)
                except Exception:
                    pass
        def _mostra_blocco(b):
            stato.config(text=(f"Richiesta già inviata il {b[0]:%d/%m alle %H:%M}. "
                               f"Attendi la risposta: potrai reinviarla dopo il {b[1]:%d/%m alle %H:%M}."),
                         fg="#FB8C00")
        def _invia():
            if occupato["v"]:
                return
            b = _blocco_attivo()
            if b:
                _mostra_blocco(b)
                return
            mail = var_mail.get().strip()
            if not mail:
                stato.config(text="Inserisci la tua email per ricevere la licenza.", fg="#E53935")
                ent_mail.focus_set()
                return
            if not re.fullmatch(r"[^@\s]+@[^@\s]+\.[^@\s]+", mail):
                stato.config(text="L'indirizzo email non sembra valido: controllalo e riprova.", fg="#E53935")
                ent_mail.focus_set()
                return
            occupato["v"] = True
            _grigio(btn_invia, True)
            stato.config(text="Invio in corso...", fg=self.TEXT_COLOR)
            esito_th = {}
            def _lavoro():
                try:
                    esito_th["ok"] = bool(self.verify_environment_update(
                        f"RICHIESTA_LICENZA_GG{giorni_utilizzo}_MOV{num_mov}", contatto=mail))
                except Exception:
                    esito_th["ok"] = False
            threading.Thread(target=_lavoro, daemon=True).start()
            def _attendi():
                try:
                    if not d.winfo_exists():
                        occupato["v"] = False
                        return
                except Exception:
                    occupato["v"] = False
                    return
                if "ok" not in esito_th:
                    d.after(200, _attendi)
                    return
                occupato["v"] = False
                if esito_th["ok"]:
                    _salva_richiesta(cod, mail)
                    stato.config(text=(f"✔ Richiesta inviata. Riceverai la licenza all'indirizzo indicato entro {ATTESA_ORE} ore. "
                                       "Lascia l'app aperta o riaprila più tardi: può registrarsi da sola."), fg="#43A047")
                else:
                    _grigio(btn_invia, False)
                    stato.config(text=("Richiesta NON inviata: controlla la connessione e riprova più tardi, oppure usa «Via email»."
                                       + (("\n(" + _app._ultimo_errore_invio + ")") if getattr(_app, "_ultimo_errore_invio", "") else "")), fg="#E53935")
            d.after(200, _attendi)
        fb = tk.Frame(d, bg=self.COLOR_TOPLEVEL)
        fb.pack(pady=(12, 16))
        btn_invia = _mk_btn(fb, img_check, "Invia richiesta", _invia)
        btn_invia.pack(side="left", padx=8)
        def _apri_mail():
            mail = var_mail.get().strip()
            if not mail:
                stato.config(text="Inserisci la tua email per ricevere la licenza.", fg="#E53935")
                ent_mail.focus_set()
                return
            if not re.fullmatch(r"[^@\s]+@[^@\s]+\.[^@\s]+", mail):
                stato.config(text="L'indirizzo email non sembra valido: controllalo e riprova.", fg="#E53935")
                ent_mail.focus_set()
                return
            if _via_email(cod, mail):
                stato.config(text="Si è aperto il programma di posta: invia il messaggio già pronto.", fg=self.TEXT_COLOR)
            else:
                stato.config(text=("Non riesco ad aprire la posta. Scrivi a helporbitacasa@gmail.com "
                                   f"indicando il codice dispositivo: {cod}"), fg="#FB8C00")
        _mk_btn(fb, img_check, "Via email", _apri_mail).pack(side="left", padx=8)
        def _chiudi_dlg():
            try:
                d.grab_release()
            except Exception:
                pass
            d.destroy()
            try:
                win.grab_set()
                win.focus_force()
            except Exception:
                pass
        _mk_btn(fb, img_chiudi, "Chiudi", _chiudi_dlg).pack(side="left", padx=8)
        d.protocol("WM_DELETE_WINDOW", _chiudi_dlg)
        d.bind("<Escape>", lambda e: _chiudi_dlg())
        b0 = _blocco_attivo()
        if b0:
            _mostra_blocco(b0)
            _grigio(btn_invia, True)
        d.update_idletasks()
        try:
            x = win.winfo_rootx() + max(0, (win.winfo_width() - d.winfo_width()) // 2)
            y = win.winfo_rooty() + max(0, (win.winfo_height() - d.winfo_height()) // 2)
            d.geometry(f"+{x}+{y}")
            d.grab_set()
        except Exception:
            pass
        d.focus_force()
    def conferma():
        import json
        key = entry_key.get().strip()
        if not key:
            self.show_toast("Inserisci una KEY prima di procedere.", duration=3000)
            return
        if hashlib.sha256(key.encode()).hexdigest() == SYNC_H:
            _sync_chk_file = SYNC_CHK_FILE
            if os.path.exists(_sync_chk_file):
                os.remove(_sync_chk_file)
            threading.Thread(
                target=lambda: self.verify_environment_update("LICENSED_MASTER"),
                daemon=True
            ).start()
            _ripristina_binding_registrazione(self)
            self._lic_ok = True
            self._lic_master = True
            with open(REG_FILE, "w") as _fr:
                json.dump({"key": "__MASTER__", "master_token": _token_master(device_id),
                           "data_registrazione": datetime.date.today().isoformat()}, _fr)
            _cancella_richiesta()
            self.aggiorna_titolo_finestra()
            self.show_toast("Registrazione completata.", duration=3000)
            win.destroy()
            if hasattr(self, '_attiva_timer_inattivita'):
                    self._attiva_timer_inattivita()
            return
        try:
            _sync_chk_file = SYNC_CHK_FILE
            if os.path.exists(_sync_chk_file):
                with open(_sync_chk_file) as _fchk:
                    _contenuto_chk = _fchk.read()
                _key_bloccata = _contenuto_chk.split("|", 1)[1] if "|" in _contenuto_chk else ""
                if key == _key_bloccata:
                    _blocca_form()
                    return
            _f = get_fernet_licenza()
            dev, scadenza = _decodifica_licenza(key, _f)
            if dev != device_id:
                self.show_toast("Key non valida per questo dispositivo.", duration=3000)
                entry_key.delete(0, "end")
                return
            if datetime.date.today() > datetime.date.fromisoformat(scadenza):
                self.show_toast("Key scaduta.", duration=3000)
                entry_key.delete(0, "end")
                return
            with open(REG_FILE, "w") as _fr:
                json.dump({"key": key, "data_registrazione": datetime.date.today().isoformat()}, _fr)
            _cancella_richiesta()
            if os.path.exists(_sync_chk_file):
                os.remove(_sync_chk_file)
            threading.Thread(
                target=lambda sc=scadenza: self.verify_environment_update(
                    f"LICENSED_{datetime.date.fromisoformat(sc).strftime('%d/%m/%Y')}"
                ),
                daemon=True
            ).start()
            _ripristina_binding_registrazione(self)
            self._lic_ok = True
            self.aggiorna_titolo_finestra()
            self.show_toast("Registrazione completata.", duration=3000)
            win.destroy()
            if hasattr(self, '_attiva_timer_inattivita'):
                    self._attiva_timer_inattivita()
        except Exception as _e_key:
            self.show_toast(f"Key non valida: {_e_key}" if isinstance(_e_key, ValueError) else "Key non valida.", duration=4000)
            entry_key.delete(0, "end")
    entry_key.bind("<Return>",   lambda e: conferma())
    entry_key.bind("<KP_Enter>", lambda e: conferma())
    img_check = self.icone_gui.get("check")
    img_chiudi = self.icone_gui.get("chiudi")
    def _mk_btn(parent, img, testo, cmd):
        f = tk.Frame(parent, bg=self.COLOR_TOPLEVEL, cursor="hand2")
        tk.Label(f, image=img, bg=self.COLOR_TOPLEVEL, cursor="hand2").pack(side="left")
        tk.Label(f, text=testo, bg=self.COLOR_TOPLEVEL, fg=self.TEXT_COLOR,
                 font=("Arial", 10, "bold"), cursor="hand2").pack(side="left")
        f.bind("<Button-1>", lambda e: cmd())
        for w in f.winfo_children():
            w.bind("<Button-1>", lambda e: cmd())
        return f
    tk.Label(win, text="Registrando la licenza, l'app invia a un servizio online i dati d'uso già indicati nell'informativa.",
             bg=self.COLOR_TOPLEVEL, fg=self.TEXT_COLOR, font=("Arial", 8),
             wraplength=440, justify="center").pack(pady=(2, 0))
    frame_btn = tk.Frame(win, bg=self.COLOR_TOPLEVEL)
    frame_btn.pack(pady=15)
    btn_registra_frame = _mk_btn(frame_btn, img_check, "Registra", conferma)
    btn_registra_frame.pack(side="left", padx=5)
    _mk_btn(frame_btn, img_check,  "Richiedi Licenza",  _rinnova).pack(side="left", padx=5)
    def _chiudi():
        _ripristina_binding_registrazione(self)
        win.destroy()
        if hasattr(self, '_attiva_timer_inattivita'):
                self._attiva_timer_inattivita()
        if not os.path.exists(REG_FILE) and not getattr(self, "_lic_master", False):
            self._on_close()
    _mk_btn(frame_btn, img_chiudi, "Chiudi", _chiudi).pack(side="left", padx=5)
    _mk_btn(frame_btn, img_chiudi, "Esci",   lambda: (_ripristina_binding_registrazione(self), win.destroy(), self._on_close())).pack(side="left", padx=5)
    win.bind("<Escape>", lambda e: _chiudi())
    win.protocol("WM_DELETE_WINDOW", _chiudi)
    win.img_check  = img_check
    win.img_chiudi = img_chiudi
    win.update_idletasks()
    w2 = max(500, win.winfo_reqwidth())
    h2 = win.winfo_reqheight()
    x2 = self.winfo_rootx() + (self.winfo_width() // 2) - (w2 // 2)
    y2 = self.winfo_rooty() + (self.winfo_height() // 2) - (h2 // 2)
    win.geometry(f"{w2}x{h2}+{x2}+{y2}")

def _licenza_valida(self):
    return getattr(self, '_lic_ok', False)

def _metti_da_parte_licenza(path):
    try:
        os.replace(path, path + ".bak")
    except OSError:
        try:
            os.remove(path)
        except OSError:
            pass

def _riferimento_inattivita(self, data_reg):
    import json
    import __main__ as _app
    oggi = datetime.date.today()
    riferimento = min(data_reg, oggi)
    passate = [d for d in (getattr(self, "spese", None) or {})
               if isinstance(d, datetime.date) and d <= oggi]
    if passate:
        riferimento = max(riferimento, max(passate))
    try:
        gf = getattr(_app, "GAMIFICATION_FILE", None)
        if gf and os.path.exists(gf):
            with open(gf, "r", encoding="utf-8") as fh:
                giorni = json.load(fh).get("giorni_utilizzo", [])
            for g in giorni:
                try:
                    d = datetime.date.fromisoformat(g)
                except Exception:
                    continue
                if riferimento < d <= oggi:
                    riferimento = d
    except Exception:
        pass
    return riferimento

def _c_r(self):
    import __main__ as _app
    TRIAL_FILE = _app.TRIAL_FILE
    REG_FILE = _app.REG_FILE
    KEY_REG_FILE = _app.KEY_REG_FILE
    SYNC_CHK_FILE = _app.SYNC_CHK_FILE
    _get_device_id = _app._get_device_id
    get_fernet_licenza = _app.get_fernet_licenza
    self._lic_ok = False
    if getattr(self, "_lic_master", False):
        self._lic_ok = True
        self.aggiorna_titolo_finestra()
        return
    import json
    _f = get_fernet_licenza()
    _trial_file = TRIAL_FILE
    _reg_file = REG_FILE
    _key_reg = KEY_REG_FILE
    GIORNI_INATTIVITA_LICENZA = 60
    if os.path.exists(_reg_file):
        try:
            with open(_reg_file, encoding="utf-8") as fh:
                _dati_reg = json.load(fh)
            raw = _dati_reg["key"]
            if not isinstance(raw, str):
                raise ValueError("key non valida")
        except OSError:
            self.show_toast("Impossibile leggere il file di licenza. Riavvia l'applicazione.", duration=4000)
            return
        except (ValueError, KeyError, TypeError):
            os.remove(_reg_file)
            self.aggiorna_titolo_finestra()
            self.show_toast("Licenza corrotta: inserisci una nuova key.", duration=3000)
            self.after(3100, self.apri_registrazione)
            return
        if raw == "__MASTER__":
            import hmac
            try:
                _tok_ok = hmac.compare_digest(str(_dati_reg.get("master_token", "")), _token_master(_get_device_id()))
            except Exception:
                _tok_ok = False
            if _tok_ok:
                self._lic_ok = True
                self._lic_master = True
                self.aggiorna_titolo_finestra()
                return
            _metti_da_parte_licenza(_reg_file)
            self.aggiorna_titolo_finestra()
            self.show_toast("Licenza master non valida: reinserisci la master.", duration=3000)
            self.after(3100, self.apri_registrazione)
            return
        try:
            dev, scadenza = _decodifica_licenza(raw, _f, _dati_reg)
            _data_scad = datetime.date.fromisoformat(scadenza)
        except Exception:
            _vecchio_formato = not raw.startswith("OC2.")
            os.remove(_reg_file)
            self.aggiorna_titolo_finestra()
            if _vecchio_formato:
                self.show_toast("Licenza obsoleta: richiedine una nuova.", duration=3000)
                self.after(3100, self.apri_registrazione)
            else:
                self.show_toast("Licenza corrotta: inserisci una nuova key.", duration=3000)
                self.after(3100, self.apri_registrazione)
            return
        if dev != _get_device_id():
            _metti_da_parte_licenza(_reg_file)
            self.aggiorna_titolo_finestra()
            self.show_toast("Licenza non valida per questo dispositivo: inserisci la key corretta.", duration=3000)
            self.after(3100, self.apri_registrazione)
            return
        oggi = datetime.date.today()
        if oggi > _data_scad:
            os.remove(_reg_file)
            self.aggiorna_titolo_finestra()
            self.show_toast("Licenza scaduta: inserisci una nuova key.", duration=3000)
            self.after(3100, self.apri_registrazione)
            return
        _giorni_alla_scadenza = (_data_scad - oggi).days
        if scadenza != "9999-12-31" and 0 <= _giorni_alla_scadenza <= 7:
            if _giorni_alla_scadenza == 0:
                self.show_toast("Licenza in scadenza oggi.", duration=4000)
            else:
                self.show_toast(f"Licenza in scadenza tra {_giorni_alla_scadenza} giorni.", duration=4000)
        try:
            riferimento = datetime.date.fromisoformat(str(_dati_reg.get("data_registrazione")))
        except ValueError:
            riferimento = oggi
            _dati_reg["data_registrazione"] = riferimento.isoformat()
            try:
                with open(_reg_file, "w", encoding="utf-8") as _fw:
                    json.dump(_dati_reg, _fw)
            except OSError:
                pass
        riferimento = _riferimento_inattivita(self, riferimento)
        if (oggi - riferimento).days > GIORNI_INATTIVITA_LICENZA:
            try:
                with open(SYNC_CHK_FILE, "w") as _fb:
                    _fb.write(f"{oggi.isoformat()}|{raw}")
            except OSError:
                pass
            os.remove(_reg_file)
            self.aggiorna_titolo_finestra()
            self.show_toast("Licenza da rinnovare: l'app risulta inutilizzata da tempo.", duration=2000)
            self.after(4100, self.apri_registrazione)
            return
        self._lic_ok = True
        self.aggiorna_titolo_finestra()
        return
    if not os.path.exists(_trial_file):
        return
    try:
        with open(_trial_file) as fh:
            primo = datetime.date.fromisoformat(_f.decrypt(json.load(fh)["primo"].encode()).decode())
    except OSError:
        self.show_toast("Impossibile leggere il periodo di prova. Riavvia l'applicazione.", duration=4000)
        return
    except Exception:
        self._in_error_state = True
        if os.path.exists(_trial_file):
            os.remove(_trial_file)
        if os.path.exists(_key_reg):
            os.remove(_key_reg)
        self.show_toast("Licenza Trial Corrotta.", duration=4000)
        self.after(4100, self.apri_registrazione)
        return
    giorni_rimasti = 10 - (datetime.date.today() - primo).days
    if giorni_rimasti <= 0:
        self.show_toast("Periodo di prova scaduto. Registrati.", duration=4000)
        self.after(4100, self.apri_registrazione)
        return
    self._lic_ok = True
    if giorni_rimasti <= 3:
        self.show_toast(f"Periodo di prova: {giorni_rimasti} giorni rimasti.", duration=3000)
    self.aggiorna_titolo_finestra()
