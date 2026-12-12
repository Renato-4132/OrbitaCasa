#!/usr/bin/env python3
# -*- coding: utf-8 -*-

import os
import io
import re
import json
import tempfile
import threading
import datetime
import webbrowser
import requests
import tkinter as tk
from tkinter import ttk
from PIL import Image, ImageDraw, ImageTk

import __main__ as _app
from __main__ import NAME, NOME_PROFILO_DEMO

def _avvia_tutorial(self, da_menu=False):
    if not da_menu and hasattr(self, 'spese') and _num_movimenti(self) > 0:
        return
    aperta = getattr(self, "_tutorial_win", None)
    if aperta is not None and aperta.winfo_exists():
        aperta.lift()
        aperta.focus_force()
        return
    ACCENTI = [
        ("#E8F4FD", "#1565C0"),
        ("#E8F5E9", "#2E7D32"),
        ("#F3E5F5", "#6A1B9A"),
        ("#FFF3E0", "#E65100"),
        ("#E0F2F1", "#00695C"),
        ("#FCE4EC", "#880E4F"),
        ("#F9FBE7", "#558B2F"),
        ("#E8EAF6", "#283593"),
    ]
    BASE_URL = f"https://raw.githubusercontent.com/{_app.REPO_OWNER}/{_app.REPO_NAME}/main/screenshots/"
    IMG_W, IMG_H = 390, 210
    passi = [
        {
            "screenshot": None,
            "titolo": f"Benvenuto in {NAME}!",
            "intro": "Il tuo assistente finanziario personale.\nIntelligente, offline, sempre tuo.",
            "punti": [
                "Registra spese ed entrate in pochi secondi",
                "Grafici e statistiche in tempo reale",
                "Intelligenza artificiale integrata",
                "100% locale — i tuoi dati non lasciano mai il PC",
                "Accesso da smartphone via web server",
            ],
            "btn_azione": None,
        },
        {
            "screenshot": "calendario.png",
            "titolo": "Il calendario che capisce i tuoi soldi",
            "intro": "Ogni giorno si colora in base ai movimenti.\nUn colpo d'occhio e sai tutto.\n\nConfigura subito le tue categorie — è il primo passo!",
            "punti": [
                "Verde → giorno con entrate",
                "Rosso → giorno con uscite",
                "Giallo → entrambe nello stesso giorno",
                "SmartCat suggerisce la categoria automaticamente",
                "Doppio clic sul giorno → inserimento rapido",
            ],
            "btn_azione": ("Apri Categorie Suggerite", lambda: self.apri_categorie_suggerite(parent=win)),
        },
        {
            "screenshot": "importa.png",
            "titolo": "L'AI importa tutto al posto tuo",
            "intro": "Trascina un PDF sull'app.\nGemini AI legge, estrae e compila da solo.",
            "punti": [
                "Estratti conto bancari — qualsiasi formato",
                "Scontrini fotografati con lo smartphone",
                "Bollette da Gmail — importate in automatico",
                "Revisione prima del salvataggio ",
                "Basta configurare la API key Gemini una volta sola",
            ],
            "btn_azione": None,
        },
        {
            "screenshot": "grafici.png",
            "titolo": "Grafici che parlano da soli",
            "intro": "Capisci dove vanno i tuoi soldi\ncon un colpo d'occhio.",
            "punti": [
                "Andamento entrate vs uscite mese per mese",
                "Spesa per categoria con drill-down interattivo",
                "Saldo progressivo cumulativo nel tempo",
                "Carosello automatico — si aggiorna da solo",
                "Esporta il bilancio completo in PDF",
            ],
            "btn_azione": None,
        },
        {
            "screenshot": "archivio.png",
            "titolo": "Archivio documenti personali e contabili",
            "intro": "Fatture, ricevute, contratti, referti.\nTutto archiviato, tutto trovabile in secondi.",
            "punti": [
                "Archivio contabile con viewer PDF integrato",
                "Archivio personale fino a 5 profili familiari",
                "Ricerca istantanea su tutti i campi",
                "Backup automatico ",
                "Drag & Drop + AI precompila i metadati",
            ],
            "btn_azione": None,
        },
        {
            "screenshot": "backup.png",
            "titolo": "Tutto si configura da qui",
            "intro": "Backup, sincronizzazione, sicurezza.\nApri il menu Impostazioni quando vuoi per personalizzare tutto.",
            "punti": [
                "Backup automatico copie configurabili",
                "Imposta Gmail e App Password",
                "API Key Gemini per l'importazione automatica",
                "Tema, timeout inattività e notifiche a tuo piacere",
                "Impostazioni  →  icona ⚙️ in basso a sinistra",
            ],
            "btn_azione": None,
        },
        {
            "screenshot": "wifi.png",
            "titolo": "Con te ovunque, da qualsiasi dispositivo",
            "intro": "Il tuo PC diventa un server.\nIl tuo telefono, uno sportello bancario.",
            "punti": [
                "Scansiona il QR code — accedi dal browser",
                "Inserisci movimenti dal divano",
                "Consulta statistiche in mobilità",
                "Carica PDF direttamente dal telefono",
                "Tutto cifrato con SSL — solo tu puoi accedere",
            ],
            "btn_azione": None,
        },
        {
            "screenshot": "proiezione.png",
            "titolo": "Un ecosistema completo",
            "intro": "Molto più di un registro spese.\nUn sistema che cresce con te.",
            "punti": [
                "FairShare — dividi le spese tra coinquilini",
                "ImmoBil — gestisci immobili e affitti",
                "MyBusiness — clienti, fatture, magazzino",
                "Portafoglio — azioni, ETF e crypto live",
                "Dieta & Benessere — calorie, peso, passi",
                "Movimenti Ricorrenti — bollette automatiche",
                "Fondo Risparmio — proiezioni e obiettivi",
                "Analisi Categorie — dettaglio, trend, Time Machine",
                "Confronta Periodi — analizza & confronta",
                "Gestione Utenze — acqua, luce, gas, Storico",
                "Lista Spesa Intelligente — confronto supermercati",
                "Calcolo Mutuo/Prestiti — Ammortamento",
                "Sincronizzazione multi-postazione in rete locale",
            ],
            "btn_azione": None,
        },
        {
            "screenshot": "saldo.png",
            "titolo": "Tutto pronto. Si parte!",
            "intro": f"Setup iniziale: meno di 5 minuti.\nPoi {NAME} lavora per te.\n\nUsa il pulsante qui sotto per scaricare e aprire il manuale PDF completo, una guida dettagliata sempre a portata di mano.",
            "punti": [
                "Crea le tue categorie  →  Ctrl+Shift+T",
                "Imposta il saldo iniziale  →  Ctrl+S",
                "Inserisci il primo movimento dal form in basso",
                "Manuale completo sempre disponibile  →  Ctrl+M",
                "Assistenza:  helporbitacasa@gmail.com",
            ],
            "btn_azione": ("Apri il Manuale Completo", lambda: [win.destroy(), self.scarica_manuale()]),
        },
        {
            "screenshot": None,
            "titolo": "Vuoi provarla con dati di esempio?",
            "intro": f"La Modalità Demo apre {NAME} con movimenti, categorie e conti di esempio, in un profilo separato: i tuoi dati non vengono toccati.\n\nPER USCIRE: premi il pulsante arancione «Esci da Demo» accanto a «Pianifica», in basso a destra.",
            "punti": [
                "Per attivarla: pulsante qui sotto → conferma (serve internet, l'app si riavvia)",
                "Per uscire: pulsante arancione «Esci da Demo» accanto a «Pianifica» (oppure menu «Sistema»)",
                "Oppure scrivi «demo» nella ricerca della barra laterale",
                "Se chiudi l'app senza uscire, alla riapertura sei ancora in Demo",
            ],
            "btn_azione": ("Avvia in Modalità Demo", lambda: [win.destroy(), self.attiva_modalita_demo()]),
        },
        {
            "screenshot": None,
            "titolo": "Ora configuriamo la tua app",
            "intro": "L'ultimo passo: la configurazione guidata ti accompagna con i tuoi dati veri.\n\nPremi «Configura» in basso a destra. Puoi rifarla quando vuoi dal menu «Sistema» → «Tutorial e configurazione».",
            "punti": [
                "Carte e conti con il saldo di oggi",
                "Le categorie che ti servono",
                "Chiave Gemini e importazione dei documenti",
                "Ricorrenze, budget e target (anche più avanti)",
            ],
            "btn_azione": None,
        },
    ]
    stato = {"passo": 0, "imgs": {}}
    try:
        path_logo = os.path.join(_app.DB_DIR, "resources", "info_image.png")
        img_logo = Image.open(path_logo)
        img_logo.thumbnail((IMG_W, IMG_H), Image.LANCZOS)
        stato["imgs"][0] = ImageTk.PhotoImage(img_logo)
    except Exception:
        stato["imgs"][0] = None
    for i, p in enumerate(passi):
        if p["screenshot"] is None:
            stato["imgs"][i] = stato["imgs"][0]
    W, H = 980, 560
    win = tk.Toplevel(self)
    self._tutorial_win = win
    win.title(f"{NAME} — Benvenuto!")
    win.resizable(False, False)
    win.attributes("-topmost", True)
    win.configure(bg=self.COLOR_BACKGROUND)
    win.withdraw()
    win.update_idletasks()
    win.geometry(f"{W}x{H}+{(win.winfo_screenwidth()//2)-(W//2)}+{(win.winfo_screenheight()//2)-(H//2)}")
    win.deiconify()
    accent_bar = tk.Frame(win, height=5)
    accent_bar.pack(fill="x")
    accent_bar.pack_propagate(False)
    frm_main = tk.Frame(win, bg=self.COLOR_BACKGROUND)
    frm_main.pack(fill="both", expand=True)
    frm_sx = tk.Frame(frm_main, bg=self.COLOR_BACKGROUND, width=420)
    frm_sx.pack(side="left", fill="y", padx=(16, 0), pady=12)
    frm_sx.pack_propagate(False)
    lbl_num = tk.Label(frm_sx, text="", font=("Arial", 8), bg=self.COLOR_BACKGROUND, fg="gray60", anchor="w")
    lbl_num.pack(anchor="w", pady=(0, 4))
    lbl_screenshot = tk.Label(frm_sx, bg=self.COLOR_BACKGROUND, anchor="w", text="")
    lbl_screenshot.pack(anchor="w", pady=(0, 10))
    lbl_titolo = tk.Label(frm_sx, text="", font=("Arial", 14, "bold"), bg=self.COLOR_BACKGROUND,
                          fg=self.COLOR_HIGHLIGHT, wraplength=400, justify="left", anchor="w")
    lbl_titolo.pack(anchor="w", pady=(0, 6))
    sep_sx = tk.Frame(frm_sx, height=2, bg=self.COLOR_HIGHLIGHT)
    sep_sx.pack(fill="x", pady=(0, 8))
    lbl_intro = tk.Label(frm_sx, text="", font=("Arial", 9, "italic"), bg=self.COLOR_BACKGROUND,
                         fg=self.TEXT_COLOR, wraplength=400, justify="left", anchor="nw")
    lbl_intro.pack(anchor="nw", fill="x")
    tk.Frame(frm_sx, bg=self.COLOR_BACKGROUND).pack(fill="both", expand=True)
    frm_azione = tk.Frame(frm_sx, bg=self.COLOR_BACKGROUND)
    btn_azione = tk.Label(frm_azione, text="", font=("Arial", 9, "bold"),
                          bg=self.COLOR_BACKGROUND, fg=self.COLOR_HIGHLIGHT, cursor="hand2")
    btn_azione.pack(side="left")
    frm_dx = tk.Frame(frm_main, bg="#E8F4FD", highlightthickness=0, bd=0)
    frm_dx.pack(side="left", fill="both", expand=True, padx=(12, 14), pady=12)
    lbl_dx_head = tk.Label(frm_dx, text="COSA PUOI FARE", font=("Arial", 7, "bold"),
                           bg="#E8F4FD", fg="#555555", anchor="w")
    lbl_dx_head.pack(anchor="w", padx=14, pady=(12, 4))
    sep_dx = tk.Frame(frm_dx, height=1, bg="#BBBBBB")
    sep_dx.pack(fill="x", padx=14, pady=(0, 6))
    frm_scroll_container = tk.Frame(frm_dx, bg="#E8F4FD")
    frm_scroll_container.pack(fill="both", expand=True, padx=(8, 0))
    canvas_punti = tk.Canvas(frm_scroll_container, bg="#E8F4FD", highlightthickness=0, bd=0)
    scroll_punti = ttk.Scrollbar(frm_scroll_container, orient="vertical", command=canvas_punti.yview)
    frm_punti = tk.Frame(canvas_punti, bg="#E8F4FD")
    frm_punti.bind("<Configure>", lambda e: canvas_punti.configure(scrollregion=canvas_punti.bbox("all")))
    canvas_punti.create_window((0, 0), window=frm_punti, anchor="nw")
    canvas_punti.configure(yscrollcommand=scroll_punti.set)
    scroll_punti.pack(side="right", fill="y", padx=(0, 4))
    canvas_punti.pack(side="left", fill="both", expand=True)
    for widget in (canvas_punti, frm_punti):
        widget.bind("<MouseWheel>", lambda e: canvas_punti.yview_scroll(int(-1*(e.delta/120)), "units"))
        widget.bind("<Button-4>",   lambda e: canvas_punti.yview_scroll(-1, "units"))
        widget.bind("<Button-5>",   lambda e: canvas_punti.yview_scroll(1,  "units"))
    MAX_PUNTI = max(len(p["punti"]) for p in passi)
    righe_punti = []
    for _ in range(MAX_PUNTI):
        r = tk.Frame(frm_punti, bg="#E8F4FD")
        r.pack(fill="x", pady=3)
        lb = tk.Label(r, text="▶", font=("Arial", 8, "bold"), bg="#E8F4FD", fg="#1565C0", width=2, anchor="center")
        lb.pack(side="left", padx=(6, 6))
        lt = tk.Label(r, text="", font=("Arial", 10), bg="#E8F4FD", fg="#222222",
                      anchor="w", justify="left", wraplength=300)
        lt.pack(side="left", fill="x", expand=True)
        righe_punti.append((r, lb, lt))
    sep_nav = tk.Frame(win, height=1, bg=self.COLOR_HIGHLIGHT)
    sep_nav.pack(side="bottom", fill="x")
    frm_nav = tk.Frame(win, bg=self.COLOR_BACKGROUND)
    frm_nav.pack(side="bottom", fill="x", padx=20, pady=(6, 8))
    btn_chiudi = tk.Label(frm_nav, text="Salta tutorial", font=("Arial", 8),
                          bg=self.COLOR_BACKGROUND, fg="gray50", cursor="hand2")
    btn_chiudi.pack(side="left")
    btn_config = tk.Label(frm_nav, text="Configurazione guidata  ▶", font=("Arial", 9, "bold"),
                          bg=self.COLOR_BACKGROUND, fg=self.COLOR_HIGHLIGHT, cursor="hand2")
    btn_config.pack(side="left", padx=(18, 0))
    frm_dots = tk.Frame(frm_nav, bg=self.COLOR_BACKGROUND)
    frm_dots.pack(side="left", expand=True)
    dots = []
    for i in range(len(passi)):
        d = tk.Label(frm_dots, text="●", font=("Arial", 8), bg=self.COLOR_BACKGROUND, fg="gray70")
        d.pack(side="left", padx=2)
        dots.append(d)
    frm_btns = tk.Frame(frm_nav, bg=self.COLOR_BACKGROUND)
    frm_btns.pack(side="right")
    btn_prec = tk.Label(frm_btns, text="◀  Indietro", font=("Arial", 9, "bold"),
                        bg=self.COLOR_BACKGROUND, fg=self.TEXT_COLOR, cursor="hand2")
    btn_next = tk.Label(frm_btns, text="Avanti  ▶", font=("Arial", 9, "bold"),
                        bg=self.COLOR_BACKGROUND, fg=self.COLOR_GREEN, cursor="hand2")
    btn_next.pack(side="left", padx=(8, 0))
    def _scarica_immagini():
        for i, p in enumerate(passi):
            if p["screenshot"] is None or i in stato["imgs"]:
                continue
            try:
                resp = requests.get(BASE_URL + p["screenshot"], timeout=8)
                resp.raise_for_status()
                img = Image.open(io.BytesIO(resp.content))
                img.thumbnail((IMG_W, IMG_H), Image.LANCZOS)
                def _crea_photo_e_mostra(pil_img=img, idx=i):
                    if not win.winfo_exists():
                        return
                    photo = ImageTk.PhotoImage(pil_img)
                    stato["imgs"][idx] = photo
                    if stato["passo"] == idx:
                        lbl_screenshot.config(image=photo, text="")
                        lbl_screenshot.image = photo
                win.after(0, _crea_photo_e_mostra)
            except Exception:
                stato["imgs"][i] = None
    threading.Thread(target=_scarica_immagini, daemon=True).start()
    def _aggiorna():
        p = stato["passo"]
        d = passi[p]
        tot = len(passi)
        bg_dx, col_titolo = ACCENTI[p % len(ACCENTI)]
        accent_bar.config(bg=col_titolo)
        frm_dx.config(bg=bg_dx)
        frm_scroll_container.config(bg=bg_dx)
        lbl_dx_head.config(bg=bg_dx)
        sep_dx.config(bg=col_titolo)
        frm_punti.config(bg=bg_dx)
        canvas_punti.config(bg=bg_dx)
        img = stato["imgs"].get(p)
        if img:
            lbl_screenshot.config(image=img, text="")
            lbl_screenshot.image = img
        elif p not in stato["imgs"]:
            lbl_screenshot.config(image="", text="Caricamento...", fg="gray60", font=("Arial", 8, "italic"))
            lbl_screenshot.image = None
        else:
            lbl_screenshot.config(image="", text="")
            lbl_screenshot.image = None
        lbl_num.config(text=f"Passo {p+1} di {tot}")
        lbl_titolo.config(text=d["titolo"], fg=col_titolo)
        sep_sx.config(bg=col_titolo)
        lbl_intro.config(text=d["intro"])
        for i, (r, lb, lt) in enumerate(righe_punti):
            r.config(bg=bg_dx)
            lb.config(bg=bg_dx, fg=col_titolo)
            lt.config(bg=bg_dx)
            if i < len(d["punti"]):
                lt.config(text=d["punti"][i], fg="#222222")
                r.pack(fill="x", pady=3)
            else:
                r.pack_forget()
        canvas_punti.yview_moveto(0)
        for i, dot in enumerate(dots):
            if i == p:
                dot.config(fg=col_titolo, font=("Arial", 12, "bold"))
            else:
                dot.config(fg="gray70", font=("Arial", 8))
        if p == 0:
            btn_prec.pack_forget()
        else:
            btn_prec.pack(side="left", before=btn_next)
        if p < tot - 1:
            btn_next.config(text="Avanti  ▶", fg=self.COLOR_GREEN)
        else:
            btn_next.config(text="  Configura  ✔", fg=self.COLOR_GREEN)
        btn_azione.unbind("<Button-1>")
        if d["btn_azione"]:
            etichetta, cmd = d["btn_azione"]
            btn_azione.config(text=f"▶  {etichetta}", fg=col_titolo)
            btn_azione.bind("<Button-1>", lambda e, c=cmd: c())
            frm_azione.pack(anchor="w", pady=(8, 0))
        else:
            frm_azione.pack_forget()
        win.attributes("-topmost", True)
        win.lift()
    def _avanti():
        if stato["passo"] < len(passi) - 1:
            stato["passo"] += 1
            _aggiorna()
        else:
            _apri_configurazione()
    def _apri_configurazione():
        win.destroy()
        self.configurazione_guidata()
    def _indietro():
        if stato["passo"] > 0:
            stato["passo"] -= 1
            _aggiorna()
    btn_next.bind("<Button-1>",   lambda e: _avanti())
    btn_prec.bind("<Button-1>",   lambda e: _indietro())
    btn_chiudi.bind("<Button-1>", lambda e: win.destroy())
    btn_config.bind("<Button-1>", lambda e: _apri_configurazione())
    win.bind("<Escape>", lambda e: win.destroy())
    win.bind("<Right>",  lambda e: _avanti())
    win.bind("<Left>",   lambda e: _indietro())
    for btn in (btn_next, btn_prec, btn_azione, btn_config):
        btn.bind("<Enter>", lambda e, b=btn: b.config(font=("Arial", 9, "bold", "underline")))
        btn.bind("<Leave>", lambda e, b=btn: b.config(font=("Arial", 9, "bold")))
    btn_chiudi.bind("<Enter>", lambda e: btn_chiudi.config(font=("Arial", 8, "underline")))
    btn_chiudi.bind("<Leave>", lambda e: btn_chiudi.config(font=("Arial", 8)))
    win.focus_force()
    _aggiorna()


PASSI = [
    ("benvenuto", "Benvenuto"),
    ("conti", "Carte e conti"),
    ("categorie", "Categorie"),
    ("movimenti", "Importazione"),
    ("ricorrenze", "Ricorrenze"),
    ("budget", "Budget e target"),
    ("riepilogo", "Riepilogo"),
]

TIPI_CONTO = ["personale", "comune", "figli", "risparmio", "altro"]

IMMAGINI_PASSO = {
    "conti": [("banca.png", (0.0, 0.03, 0.5, 0.34), "Ogni conto è una scheda: nome, tipo e saldo")],
    "categorie": [
        ("categorie.png", (0.02, 0.17, 0.73, 0.55), "Classe 50/30/20, budget e tipo per ogni categoria"),
        ("categorie.png", (0.72, 0.10, 0.99, 0.57), "Dettagli di una categoria"),
    ],
    "movimenti": [("importa.png", (0.0, 0.04, 0.62, 0.40), "Controlli i movimenti letti e assegni conto e categoria a tutti insieme")],
    "ricorrenze": [("ricorrenze.png", (0.0, 0.41, 0.57, 0.85), "Una ricorrenza: importo, conto, ripetizioni e data di inizio")],
    "budget": [("categorie.png", (0.72, 0.10, 0.99, 0.57), "Budget €/mese e €/anno di ogni categoria")],
    "riepilogo": [("demo.png", None, "In Modalità Demo compare il pulsante «Esci da Demo» accanto a «Pianifica»")],
}


def _carica_portafoglio():
    from __main__ import PORTAFOGLIO_BANCARIO
    if os.path.exists(PORTAFOGLIO_BANCARIO):
        try:
            with open(PORTAFOGLIO_BANCARIO, "r", encoding="utf-8") as f:
                return json.load(f)
        except Exception:
            pass
    return {
        "saldo_fisico": 0.0,
        "saldo_data": datetime.date.today().strftime("%d-%m-%Y"),
        "storico_saldo": [],
        "conti": [],
        "trasferimenti": [],
    }


def _salva_portafoglio(db):
    from __main__ import PORTAFOGLIO_BANCARIO
    with open(PORTAFOGLIO_BANCARIO, "w", encoding="utf-8") as f:
        json.dump(db, f, indent=2, ensure_ascii=False)


def _nuovo_id(db):
    ids = {c.get("id", "") for c in db.get("conti", [])}
    i = 1
    while f"c{i}" in ids:
        i += 1
    return f"c{i}"


def _num(testo):
    t = str(testo).strip().replace("€", "").replace(" ", "")
    if not t:
        return 0.0
    if "," in t:
        t = t.replace(".", "").replace(",", ".")
    elif re.fullmatch(r"-?[1-9]\d{0,2}(\.\d{3})+", t):
        t = t.replace(".", "")
    return float(t)


def _fmt(v):
    s = format(float(v), ",.2f")
    return s.replace(",", "\x00").replace(".", ",").replace("\x00", ".")


def _evento_giorno():
    return type("E", (), {"widget": type("W", (), {"cget": lambda s, x: "1"})()})()


def _num_movimenti(self):
    return sum(len(v) for v in self.spese.values())


def _scarica_immagine(nome):
        import __main__ as _app
        cartella = os.path.join(tempfile.gettempdir(), "orbitacasa_cfg_img")
        os.makedirs(cartella, exist_ok=True)
        locale = os.path.join(cartella, nome)
        if not os.path.exists(locale):
                owner = getattr(_app, "REPO_OWNER", "Renato-4132")
                repo = getattr(_app, "REPO_NAME", "OrbitaCasa")
                url = f"https://raw.githubusercontent.com/{owner}/{repo}/main/screenshots/{nome}"
                r = requests.get(url, timeout=8)
                r.raise_for_status()
                with open(locale, "wb") as f:
                        f.write(r.content)
        return locale


def _mostra_immagini(self, parent, chiave, bg, fg):
    voci = IMMAGINI_PASSO.get(chiave)
    if not voci:
        return
    box = tk.Frame(parent, bg=bg)
    box.pack(anchor="w", pady=(10, 0))

    def carica(nome, ritaglio, didascalia):
        try:
            img = Image.open(_scarica_immagine(nome)).convert("RGB")
            if ritaglio:
                w, h = img.size
                l, t, r, b = ritaglio
                img = img.crop((int(w * l), int(h * t), int(w * r), int(h * b)))
            img.thumbnail((520, 170), Image.LANCZOS)
        except Exception:
            return

        def mostra():
            try:
                if not box.winfo_exists():
                    return
                foto = ImageTk.PhotoImage(img)
                col = tk.Frame(box, bg=bg)
                col.pack(side="left", padx=(0, 12))
                lbl = tk.Label(col, image=foto, bg=bg)
                lbl.image = foto
                lbl.pack()
                tk.Label(col, text=didascalia, bg=bg, fg=fg, font=("Arial", 8, "italic"),
                         wraplength=img.size[0], justify="left").pack(anchor="w")
            except Exception:
                pass

        try:
            box.after(0, mostra)
        except Exception:
            pass

    for nome, ritaglio, didascalia in voci:
        threading.Thread(target=carica, args=(nome, ritaglio, didascalia), daemon=True).start()


def _icona_freccia(verso, colore):
    img = Image.new("RGBA", (64, 64), (0, 0, 0, 0))
    punti = [(10, 32), (34, 8), (34, 22), (56, 22), (56, 42), (34, 42), (34, 56)]
    if verso == "avanti":
        punti = [(64 - x, y) for x, y in punti]
    ImageDraw.Draw(img).polygon(punti, fill=colore)
    return ImageTk.PhotoImage(img.resize((16, 16), Image.LANCZOS))


def configurazione_guidata(self, passo=None):
    if hasattr(self, "_cfg_guidata_win") and self._cfg_guidata_win and self._cfg_guidata_win.winfo_exists():
        self._cfg_guidata_win.lift()
        self._cfg_guidata_win.focus_force()
        if passo:
            self._cfg_guidata_vai(passo)
        return

    st = {"passo": "benvenuto", "fatti": [], "saltati": [], "saldi_dichiarati": {}}
    bg = self.COLOR_TOPLEVEL
    fg = self.TEXT_COLOR
    sw, sh = self.winfo_screenwidth(), self.winfo_screenheight()
    mw, mh = self.winfo_width(), self.winfo_height()
    W = min(1000, sw - 40, max(760, mw - 20))
    H = max(520, min(720, sh - 110, mh - 20 if mh > 200 else 720))

    win = tk.Toplevel(self, bg=bg)
    self._cfg_guidata_win = win
    win.title("Configurazione guidata")
    win.withdraw()
    px = max(0, self.winfo_rootx() + (mw - W) // 2) if mw > 200 else (sw - W) // 2
    py = max(0, self.winfo_rooty() + 10) if mh > 200 else max(0, (sh - H) // 2 - 20)
    win.geometry(f"{W}x{H}+{px}+{py}")
    win.minsize(700, 440)
    win.transient(self)
    win.bind("<Escape>", lambda e: win.destroy())

    win.columnconfigure(1, weight=1)
    win.rowconfigure(0, weight=1)

    lato = tk.Frame(win, bg=self.COLOR_WIDGET_BG, width=210)
    lato.grid(row=0, column=0, sticky="ns")
    lato.grid_propagate(False)

    corpo = tk.Frame(win, bg=bg)
    corpo.grid(row=0, column=1, sticky="nsew")
    corpo.columnconfigure(0, weight=1)
    corpo.rowconfigure(1, weight=1)

    titolo = tk.Label(corpo, text="", bg=bg, fg=fg, font=("Arial", 16, "bold"), anchor="w")
    titolo.grid(row=0, column=0, sticky="ew", padx=24, pady=(20, 4))

    cont_area = tk.Frame(corpo, bg=bg)
    cont_area.grid(row=1, column=0, sticky="nsew", padx=(24, 8), pady=(4, 8))
    cv_area = tk.Canvas(cont_area, bg=bg, highlightthickness=0)
    sb_area = ttk.Scrollbar(cont_area, orient="vertical", command=cv_area.yview)
    cv_area.configure(yscrollcommand=sb_area.set)
    sb_area.pack(side="right", fill="y")
    cv_area.pack(side="left", fill="both", expand=True)
    area = tk.Frame(cv_area, bg=bg)
    id_area = cv_area.create_window((0, 0), window=area, anchor="nw")
    area.bind("<Configure>", lambda e: cv_area.configure(scrollregion=cv_area.bbox("all")))
    cv_area.bind("<Configure>", lambda e: cv_area.itemconfig(id_area, width=e.width))

    def rotella(e):
        if getattr(e, "num", None) == 4:
            cv_area.yview_scroll(-3, "units")
        elif getattr(e, "num", None) == 5:
            cv_area.yview_scroll(3, "units")
        elif getattr(e, "delta", 0):
            cv_area.yview_scroll(-1 if e.delta > 0 else 1, "units")

    def lega_rotella(w):
        w.bind("<MouseWheel>", rotella)
        w.bind("<Button-4>", rotella)
        w.bind("<Button-5>", rotella)
        for f in w.winfo_children():
            lega_rotella(f)

    piede = tk.Frame(corpo, bg=bg)
    piede.grid(row=2, column=0, sticky="ew", padx=24, pady=(4, 16))

    voci = {}

    def aggiorna_lato():
        for chiave, lbl in voci.items():
            if chiave == st["passo"]:
                simbolo, colore = "▶", fg
            elif chiave in st["fatti"]:
                simbolo, colore = "✔", "#98C379"
            elif chiave in st["saltati"]:
                simbolo, colore = "–", "gray"
            else:
                simbolo, colore = "○", fg
            nome = dict(PASSI)[chiave]
            lbl.config(text=f" {simbolo}  {nome}", fg=colore,
                       font=("Arial", 10, "bold" if chiave == st["passo"] else "normal"))

    tk.Label(lato, text="Configurazione", bg=self.COLOR_WIDGET_BG, fg=fg,
             font=("Arial", 12, "bold")).pack(anchor="w", padx=14, pady=(18, 12))
    for chiave, nome in PASSI:
        l = tk.Label(lato, text="", bg=self.COLOR_WIDGET_BG, fg=fg, anchor="w", cursor="hand2", pady=6)
        l.pack(fill="x", padx=8)
        l.bind("<Button-1>", lambda e, k=chiave: vai(k))
        voci[chiave] = l

    def pulisci():
        cv_area.yview_moveto(0)
        for w in area.winfo_children():
            w.destroy()
        for w in piede.winfo_children():
            w.destroy()

    def indice():
        return [k for k, _ in PASSI].index(st["passo"])

    def segna_fatto():
        if st["passo"] not in st["fatti"]:
            st["fatti"].append(st["passo"])
        if st["passo"] in st["saltati"]:
            st["saltati"].remove(st["passo"])

    def avanti(salta=False):
        if salta:
            if st["passo"] not in st["fatti"] and st["passo"] not in st["saltati"]:
                st["saltati"].append(st["passo"])
        else:
            segna_fatto()
        i = indice()
        if i < len(PASSI) - 1:
            vai(PASSI[i + 1][0])
        else:
            win.destroy()

    def indietro():
        i = indice()
        if i > 0:
            vai(PASSI[i - 1][0])

    def btn(parent, ico, testo_btn, cmd):
        img = self.icone_gui.get(ico) if ico else None
        if img is None and ico in ("indietro", "avanti"):
            img = _icona_freccia(ico, self.COLOR_HIGHLIGHT)
        b = tk.Label(parent, image=img, text=f" {testo_btn}" if img else testo_btn, compound="left",
                     bg=bg, fg=fg, cursor="hand2", font=("Arial", 9, "bold"), padx=8, pady=4)
        b.bind("<Enter>", lambda e: b.config(fg=self.COLOR_HIGHLIGHT))
        b.bind("<Leave>", lambda e: b.config(fg=fg))
        if img:
            b.image = img
        b.bind("<Button-1>", lambda e: cmd())
        return b

    def etichetta(parent, msg):
        return tk.Label(parent, text=msg, bg=bg, fg=fg, font=("Arial", 9, "bold"))

    def barra_navigazione(testo_avanti="Avanti", puo_saltare=True, azione_avanti=None):
        i = indice()
        if i > 0:
            btn(piede, "indietro", "Indietro", indietro).pack(side="left")
        btn(piede, "chiudi", "Chiudi",
            win.destroy).pack(side="left", padx=10)
        btn(piede, "check", testo_avanti, azione_avanti or avanti).pack(side="right")
        if puo_saltare:
            btn(piede, "avanti", "Salta", lambda: avanti(salta=True)).pack(side="right", padx=8)

    def testo(parent, msg, colore=None, size=10):
        t = tk.Label(parent, text=msg, bg=bg, fg=colore or fg, font=("Arial", size),
                     justify="left", anchor="w", wraplength=min(700, W - 290))
        t.pack(anchor="w", pady=(0, 8))
        return t

    def passo_benvenuto():
        titolo.config(text="Allaccia le cinture!")
        testo(area, "In pochi istanti sei pronto: passi da un'app vuota a un'app pronta all'uso.", size=11)
        testo(area, "Prima di partire, prepara gli estratti conto della banca (CSV o PDF): così importi tutto in un colpo solo.",
              colore="#E5C07B", size=11)
        testo(area, "Non li hai sottomano? Vai avanti lo stesso: quando vuoi riapri la procedura dal menu "
                    "Sistema → Tutorial e configurazione. Ogni passo si può saltare e quello che inserisci si salva subito.")

        centro = tk.Frame(area, bg=bg)
        centro.pack(fill="x", pady=(6, 0))
        elenco = tk.Frame(centro, bg=bg)
        elenco.pack(side="left", anchor="n")
        testo(elenco, "Cosa faremo:", size=11)
        for k, n in PASSI[1:-1]:
            testo(elenco, f"•  {n}")
        try:
            img = Image.open(os.path.join(_app.DB_DIR, "resources", "info_image.png"))
            img.thumbnail((max(260, W - 480), 260), Image.LANCZOS)
            foto = ImageTk.PhotoImage(img, master=win)
            lbl_img = tk.Label(centro, image=foto, bg=bg)
            lbl_img.image = foto
            lbl_img.pack(side="right", anchor="n", padx=(16, 8))
        except Exception:
            pass
        n_mov = _num_movimenti(self)
        if n_mov:
            testo(area, f"\nHai già {n_mov} movimenti: l'assistente non li modifica, aggiunge solo ciò che manca.",
                  colore="#E5C07B")
        barra_navigazione("Iniziamo", puo_saltare=False)

    def passo_conti():
        titolo.config(text="Dove tieni i soldi?")
        testo(area, "Un conto può essere un conto corrente, un conto deposito o una carta di credito o di debito. "
                    "Non è strettamente necessario: puoi saltare il passo e usare l'app senza conti, "
                    "ma con i conti vedi il saldo di ciascuno.")
        testo(area, "Per il saldo scrivi quello di OGGI: dopo l'importazione dei movimenti l'app ricava da sola "
                    "il saldo iniziale, così nulla viene contato due volte.")
        db = _carica_portafoglio()

        tree = ttk.Treeview(area, columns=("nome", "tipo", "saldo", "princ"), show="headings", height=3)
        for c, t, w in (("nome", "Nome", 260), ("tipo", "Tipo", 110), ("saldo", "Saldo di oggi", 120), ("princ", "Principale", 90)):
            tree.heading(c, text=t)
            tree.column(c, width=w, anchor="w")
        tree.pack(fill="x", pady=(0, 10))

        def ricarica():
            tree.delete(*tree.get_children())
            for c in db.get("conti", []):
                dich = st["saldi_dichiarati"].get(c["id"])
                s = dich if dich is not None else c.get("saldo", 0)
                tree.insert("", "end", iid=c["id"], values=(
                    c.get("nome", ""), c.get("tipo", ""), "€ " + _fmt(s), "sì" if c.get("principale") else ""))

        form = tk.Frame(area, bg=bg)
        form.pack(fill="x")
        v_nome, v_tipo, v_saldo, v_princ = tk.StringVar(), tk.StringVar(value="personale"), tk.StringVar(), tk.BooleanVar()
        etichetta(form, "Nome").grid(row=0, column=0, sticky="w")
        etichetta(form, "Tipo").grid(row=0, column=1, sticky="w", padx=8)
        etichetta(form, "Saldo di oggi (€)").grid(row=0, column=2, sticky="w")
        ttk.Entry(form, textvariable=v_nome, width=30).grid(row=1, column=0, sticky="w")
        ttk.Combobox(form, textvariable=v_tipo, values=TIPI_CONTO, state="readonly", width=12, style="Border.TCombobox").grid(row=1, column=1, padx=8)
        vcmd_saldo = (form.register(lambda x: len(x) <= 12 and all(ch in "0123456789,.-" for ch in x)), "%P")
        ttk.Entry(form, textvariable=v_saldo, width=16, validate="key", validatecommand=vcmd_saldo).grid(row=1, column=2, sticky="w")
        etichetta(form, "Principale").grid(row=0, column=3, sticky="w", padx=12)
        ttk.Checkbutton(form, variable=v_princ).grid(row=1, column=3, sticky="w", padx=12)

        def aggiungi():
            nome = v_nome.get().strip()
            if not nome:
                self.show_toast("Scrivi il nome del conto.")
                return
            if len(db["conti"]) >= 10:
                self.show_toast("Limite raggiunto: massimo 10 conti consentiti.")
                return
            if any(c.get("nome", "").lower() == nome.lower() for c in db["conti"]):
                self.show_toast("Esiste già un conto con questo nome.")
                return
            try:
                saldo = _num(v_saldo.get())
            except ValueError:
                self.show_toast("Saldo non valido.")
                return
            principale = v_princ.get() or not db["conti"]
            if principale:
                for c in db["conti"]:
                    c["principale"] = False
            nuovo = {
                "id": _nuovo_id(db), "nome": nome, "tipo": v_tipo.get(), "saldo": saldo,
                "principale": principale, "iban": "", "note": "",
            }
            db["conti"].append(nuovo)
            st["saldi_dichiarati"][nuovo["id"]] = saldo
            _salva_portafoglio(db)
            v_nome.set("")
            v_saldo.set("")
            v_princ.set(False)
            ricarica()
            self.show_toast("Conto aggiunto.")

        def rimuovi():
            sel = tree.selection()
            if not sel:
                return
            db["conti"] = [c for c in db["conti"] if c["id"] != sel[0]]
            if db["conti"] and not any(c.get("principale") for c in db["conti"]):
                db["conti"][0]["principale"] = True
            st["saldi_dichiarati"].pop(sel[0], None)
            _salva_portafoglio(db)
            ricarica()

        bt = tk.Frame(area, bg=bg)
        bt.pack(fill="x", pady=10)
        btn(bt, "aggiungi", "Aggiungi conto", aggiungi).pack(side="left")
        btn(bt, "delete", "Rimuovi selezionato", rimuovi).pack(side="left", padx=8)
        btn(bt, "report", "Gestione completa…", lambda: self.open_saldo_conto()).pack(side="right")
        ricarica()

        def prosegui():
            if not db["conti"]:
                self.show_toast("Aggiungi almeno un conto oppure usa «Salta».")
                return
            try:
                if hasattr(self, "cb_conto_movimento"):
                    self.cb_conto_movimento["values"] = ["(nessuno)", "📂 Portafoglio"] + [c["nome"] for c in db["conti"]]
                    princ = next((c["nome"] for c in db["conti"] if c.get("principale")), "(nessuno)")
                    self.v_conto_movimento.set(princ)
            except Exception:
                pass
            avanti()

        barra_navigazione(azione_avanti=prosegui)

    def passo_categorie():
        titolo.config(text="Quali categorie vuoi usare?")
        testo(area, "Crea le categorie PRIMA di importare i movimenti: se mancano, tutti i movimenti importati "
                    "finiscono nella categoria Generica e dovrai riassegnarli a mano uno per uno.",
              colore="#E5C07B")
        testo(area, "Si apre l'Editor Categorie sulla scheda «Suggerite»: spunta quelle che ti servono e aggiungile. "
                    "Dalla scheda «Categorie» poi modifichi tipo, classe 50/30/20 e budget.")
        testo(area, f"Categorie presenti ora: {len(self.categorie)}", colore="#E5C07B")
        bt = tk.Frame(area, bg=bg)
        bt.pack(anchor="w", pady=6)
        btn(bt, "filtri", "Apri Categorie suggerite", lambda: self.apri_categorie_suggerite()).pack(side="left")
        barra_navigazione()

    def riallinea():
        db = _carica_portafoglio()
        dich = st["saldi_dichiarati"]
        modificati = 0
        for c in db.get("conti", []):
            if c["id"] not in dich:
                continue
            delta = round(float(dich[c["id"]]) - self._saldo_effettivo(c, db), 2)
            if abs(delta) >= 0.01:
                c["saldo"] = round(float(c.get("saldo", 0)) + delta, 2)
                modificati += 1
        if modificati:
            _salva_portafoglio(db)
            self.show_toast("Saldi dei conti riallineati.")

    def importazione_aperta():
        if getattr(self, "_importa_in_corso", False):
            return True
        return any(isinstance(w, tk.Toplevel) and w.title() == "Revisione Movimenti IA Gemini"
                   for w in self.winfo_children())

    def segui_importazione():
        visti = [_num_movimenti(self)]

        def controlla():
            n = _num_movimenti(self)
            if n != visti[0]:
                visti[0] = n
                riallinea()
                if win.winfo_exists() and st["passo"] == "movimenti":
                    vai("movimenti")
            if importazione_aperta():
                self.after(500, controlla)

        controlla()

    def passo_movimenti():
        titolo.config(text="Importa i tuoi movimenti")
        import __main__ as _app
        testo(area, "Importa estratti conto, bollette e altri documenti (CSV, PDF o foto): Gemini legge i movimenti, "
                    "tu controlli conto e categoria prima di salvare. Puoi anche inserire i movimenti man mano.")
        testo(area, "Per l'importazione serve la chiave Gemini, gratuita: premi «Ottieni», creala e incollala qui.",
              colore="#E5C07B")

        self.var_gemini_api_key = tk.StringVar(self, value=getattr(_app, "API_KEY", ""))
        self.var_gemini_model = tk.StringVar(self, value=getattr(_app, "GEMINI", "") or "gemini-2.5-flash")
        form = tk.Frame(area, bg=bg)
        form.pack(anchor="w", pady=(0, 8))
        etichetta(form, "Gemini API Key").grid(row=0, column=0, sticky="w", padx=(0, 8), pady=3)
        ent_chiave = ttk.Entry(form, textvariable=self.var_gemini_api_key, width=56, show="•")
        ent_chiave.grid(row=0, column=1, sticky="w")
        lbl_occhio = tk.Label(form, bg=bg, fg=fg, cursor="hand2", font=("Arial", 11))
        lbl_occhio.grid(row=0, column=2, sticky="w", padx=6)

        def icona_occhio(visibile):
            img = self.icone_gui.get("occhio_chiuso" if visibile else "occhio")
            if img:
                lbl_occhio.config(image=img, text="")
                lbl_occhio.image = img
            else:
                lbl_occhio.config(image="", text="🔒" if visibile else "👁")

        def mostra_nascondi():
            visibile = not str(ent_chiave.cget("show"))
            ent_chiave.config(show="•" if visibile else "")
            icona_occhio(not visibile)

        lbl_occhio.bind("<Button-1>", lambda e: mostra_nascondi())
        icona_occhio(False)
        btn(form, "api_key", "Ottieni",
            lambda: webbrowser.open("https://aistudio.google.com/app/apikey")).grid(row=0, column=3, sticky="w")
        etichetta(form, "Modello Gemini").grid(row=1, column=0, sticky="w", padx=(0, 8), pady=3)
        ttk.Entry(form, textvariable=self.var_gemini_model, width=56).grid(row=1, column=1, sticky="w")
        btn(form, "search", "Scegli", lambda: self.fetch_gemini_models()).grid(row=1, column=3, sticky="w")

        def importa():
            if not salva_chiave():
                return
            if not getattr(_app, "API_KEY", ""):
                self.show_toast("Scrivi prima la chiave Gemini.")
                return
            self.apri_finestra_importa()
            segui_importazione()

        testo(area, f"Movimenti presenti ora: {_num_movimenti(self)}", colore="#E5C07B")
        bt = tk.Frame(area, bg=bg)
        bt.pack(anchor="w", pady=6)
        btn(bt, "documenti", "Importa documenti (estratti conto, PDF…)", importa).pack(side="left")
        btn(bt, "aggiungi", "Inserimento rapido…",
            lambda: self.apri_inserimento_rapido(_evento_giorno())).pack(side="left", padx=8)
        testo(area, "Hai più estratti? Importali uno dopo l'altro, poi premi Avanti.")
        testo(area, "Dopo l'importazione i saldi dei conti si riallineano da soli: oggi ogni conto mostra "
                    "il saldo che hai scritto in «Carte e conti».")
        barra_navigazione(azione_avanti=lambda: salva_chiave() and avanti())

    def salva_chiave():
        import __main__ as _app
        chiave = self.var_gemini_api_key.get().strip()
        modello = self.var_gemini_model.get().strip() or "gemini-2.5-flash"
        if chiave == getattr(_app, "API_KEY", "") and modello == getattr(_app, "GEMINI", ""):
            return True
        if chiave:
            from moduli.gestisci_configurazione import _controlla_gemini
            esito, valore = _controlla_gemini(chiave, modello)
            if esito == "chiave":
                self.show_toast("API Key Gemini non valida. Controllala e riprova.")
                return False
            if esito == "cambiato":
                modello = valore
                self.var_gemini_model.set(valore)
        try:
            cfg = {}
            if os.path.exists(_app.CONFIG_FILE):
                with open(_app.CONFIG_FILE, "r", encoding="utf-8") as f:
                    cfg = json.load(f)
            cfg.update(gemini_api_key=chiave, gemini_model=modello)
            with open(_app.CONFIG_FILE, "w", encoding="utf-8") as f:
                json.dump(cfg, f, indent=4)
        except Exception as ex:
            self.show_toast(f"Chiave non salvata: {ex}", duration=4000)
            return False
        _app.API_KEY, _app.GEMINI = chiave, modello
        self.show_toast("Chiave Gemini salvata.")
        return True

    def passo_ricorrenze():
        titolo.config(text="Entrate e uscite che si ripetono")
        testo(area, "Stipendio, mutuo, bollette, abbonamenti: inseriscili una volta sola e l'app li registra "
                    "alle date giuste. Apri la finestra, compila e salva; puoi ripetere per ogni voce.")
        bt = tk.Frame(area, bg=bg)
        bt.pack(anchor="w", pady=6)
        btn(bt, "aggiungi", "Nuova ricorrenza", lambda: self.mostra_ricorrenza_popup()).pack(side="left")
        btn(bt, "report", "Elenco ricorrenze", lambda: self.mostra_lista_ricorrenze()).pack(side="left", padx=8)
        testo(area, f"Ricorrenze attive: {len(getattr(self, 'ricorrenze', {}))}", colore="#E5C07B")
        barra_navigazione()

    def passo_budget():
        titolo.config(text="Budget e target")
        testo(area, "Si fa tutto dall'Editor Categorie. «Suggerisci tutte» propone i budget delle categorie dallo storico "
                    "(servono almeno 3 mesi chiusi); in «Target di spesa totale» premi «Calcola» e poi «Salva target». "
                    "Per un solo budget scegli la categoria, scrivi l'importo e premi «Salva».")
        testo(area, f"Categorie con budget ora: {len(self.budget_categorie)}", colore="#E5C07B")
        bt = tk.Frame(area, bg=bg)
        bt.pack(anchor="w", pady=6)
        btn(bt, "documenti", "Apri Editor Categorie", lambda: self.apri_gestione_categorie()).pack(side="left")
        barra_navigazione()

    def passo_riepilogo():
        titolo.config(text="Tutto pronto")
        db = _carica_portafoglio()
        righe = [
            ("Carte e conti", f"{len(db.get('conti', []))} configurati"),
            ("Categorie", f"{len(self.categorie)} disponibili"),
            ("Movimenti", f"{_num_movimenti(self)} presenti"),
            ("Ricorrenze", f"{len(getattr(self, 'ricorrenze', {}))} attive"),
            ("Budget", f"{len(self.budget_categorie)} categorie con budget"),
        ]
        for n, t in righe:
            testo(area, f"•  {n}: {t}")
        da_fare = [dict(PASSI)[k] for k in st["saltati"]]
        if da_fare:
            testo(area, "\nPassi saltati: " + ", ".join(da_fare), colore="#E5C07B")
        else:
            testo(area, "\nHai completato tutti i passi.", colore="#98C379")

        if _app.PROFILO_ATTIVO != NOME_PROFILO_DEMO:
            testo(area, "\nVuoi prima provare l'app con dati di esempio?", size=11)
            testo(area, "La Modalità Demo apre l'app con movimenti, categorie e conti di esempio, in un profilo "
                        "separato: i tuoi dati non vengono toccati. Serve internet e l'app si riavvia.")
            testo(area, "Per uscire dalla Demo premi il pulsante arancione «Esci da Demo» che trovi in basso a destra, "
                        "accanto a «Pianifica». In alternativa: menu «Sistema» → «Esci da Modalità Demo».")
            bt_demo = tk.Frame(area, bg=bg)
            bt_demo.pack(anchor="w", pady=4)
            btn(bt_demo, "sync", "Avvia in Modalità Demo",
                lambda: [win.destroy(), self.attiva_modalita_demo()]).pack(side="left")

        barra_navigazione("Fine", puo_saltare=False)

    costruttori = {
        "benvenuto": passo_benvenuto, "conti": passo_conti, "categorie": passo_categorie,
        "movimenti": passo_movimenti, "ricorrenze": passo_ricorrenze, "budget": passo_budget,
        "riepilogo": passo_riepilogo,
    }

    def vai(chiave):
        st["passo"] = chiave
        pulisci()
        aggiorna_lato()
        costruttori[chiave]()
        _mostra_immagini(self, area, chiave, bg, fg)
        lega_rotella(area)

    self._cfg_guidata_vai = vai
    vai(passo if passo in costruttori else "benvenuto")
    win.deiconify()
    win.lift()
    win.focus_force()


def _configurazione_guidata_da_proporre(self):
    return _num_movimenti(self) == 0 and not _carica_portafoglio().get("conti")
