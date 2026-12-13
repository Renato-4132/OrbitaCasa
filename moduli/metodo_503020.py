#!/usr/bin/env python3
# -*- coding: utf-8 -*-

import datetime
import tkinter as tk
from tkinter import ttk

import __main__ as _app

NOMI = ("Bisogni", "Desideri", "Risparmio")
STANDARD = (50, 30, 20)

def _valide(v):
    return len(v) == 3 and all(0 <= x <= 100 for x in v) and sum(v) == 100

def quote(app):
    try:
        d = app.db["quote_503020"]
        v = [int(d[n]) for n in NOMI]
        if _valide(v):
            return tuple(zip(NOMI, v))
    except (AttributeError, KeyError, ValueError, TypeError):
        pass
    return tuple(zip(NOMI, STANDARD))

def salva_quote(app, valori):
    if not _valide(valori):
        raise ValueError("Le tre percentuali devono sommare 100")
    app.db["quote_503020"] = dict(zip(NOMI, valori))
    app.save_db()

def testo_target(app):
    b, d, r = (v for _n, v in quote(app))
    return f"Bisogni \u2264 {b}% \u00b7 Desideri \u2264 {d}% \u00b7 Risparmio \u2265 {r}%"

def proponi_quote(app, n_mesi=6, passo=2):
    oggi = datetime.date.today()
    anno, mese = oggi.year, oggi.month
    tot_e = tot_b = tot_s = tot_na = 0.0
    usati = 0
    for _i in range(n_mesi):
        mese -= 1
        if mese == 0:
            anno, mese = anno - 1, 12
        entrate, classi, _na = _calcola_503020(app, anno, mese)
        if entrate <= 0:
            continue
        usati += 1
        tot_e += entrate
        tot_b += classi["Bisogni"]
        tot_s += classi["Desideri"] + classi[""]
        tot_na += classi[""]
    if not usati:
        return None
    b = min(100, max(0, round(tot_b / tot_e * 100)))
    d = max(0, round(tot_s / tot_e * 100))
    ora = max(0, 100 - b - d)
    r = min(100, ora + passo)
    b = min(b, 100 - r)
    nota = f"Media di {usati} mesi: oggi ti restano circa {ora}%"
    if tot_na > 0:
        nota += f"\nSpese senza classe contate nei Desideri: {tot_na / tot_e * 100:.0f}%"
    return (b, 100 - b - r, r), nota

def chiedi_quote(app, dopo=None, parent=None):
    bg, fg = app.COLOR_TOPLEVEL, app.TEXT_COLOR
    t = tk.Toplevel(app, bg=bg)
    t.title("Percentuali del metodo")
    t.resizable(False, False)
    t.transient(parent or app.winfo_toplevel())
    f = tk.Frame(t, bg=bg, padx=14, pady=12)
    f.pack(fill=tk.BOTH, expand=True)

    def etichetta(testo, **kw):
        return tk.Label(f, text=testo, bg=bg, fg=fg, **kw)

    campi = []
    for i, (nome, val) in enumerate(quote(app)):
        etichetta(f"{nome} %").grid(row=i, column=0, sticky="w", pady=3)
        var = tk.StringVar(value=str(val))
        ttk.Combobox(f, values=[str(x) for x in range(101)], textvariable=var, width=6,
                     state="readonly", style="Border.TCombobox").grid(row=i, column=1, padx=8)
        campi.append(var)
    errore = etichetta("")
    errore.grid(row=3, column=0, columnspan=2)

    def conferma():
        try:
            salva_quote(app, [int(c.get()) for c in campi])
        except (ValueError, OSError):
            errore.config(text="La somma deve fare 100")
            return
        t.destroy()
        app.aggiorna_barre_503020()
        if dopo:
            dopo()

    def standard():
        for c, v in zip(campi, STANDARD):
            c.set(str(v))

    def automatico():
        p = proponi_quote(app)
        if not p:
            errore.config(text="Nessuna entrata negli ultimi 6 mesi")
            return
        for c, v in zip(campi, p[0]):
            c.set(str(v))
        errore.config(text=p[1])

    def label_tasto(parent, ico, testo, cmd):
        img = app.icone_gui.get(ico)
        b = tk.Label(parent, compound="left", image=img, text=f" {testo}",
                     background=app.COLOR_WIDGET_BG, foreground=fg,
                     cursor="hand2", padx=12, pady=6, font=("Arial", 9, "bold"))
        b.image = img
        b.pack(side=tk.LEFT, padx=4)
        b.bind("<Button-1>", lambda e: cmd())

    riga = tk.Frame(f, bg=bg)
    riga.grid(row=4, column=0, columnspan=2, pady=(10, 0))
    label_tasto(riga, "filtri", "Calcola dalle mie spese", automatico)
    label_tasto(riga, "reset", "50/30/20", standard)
    label_tasto(riga, "salva", "Salva", conferma)
    t.wait_visibility()
    t.grab_set()
MESI = ["Gennaio", "Febbraio", "Marzo", "Aprile", "Maggio", "Giugno",
        "Luglio", "Agosto", "Settembre", "Ottobre", "Novembre", "Dicembre"]

def _fmt_it(v):
    return f"{v:,.2f}".replace(",", "X").replace(".", ",").replace("X", ".")

def _calcola_503020(self, anno, mese, includi_futuri=True, conto=None):
    oggi = datetime.date.today()
    classi_cat = self._classi_categorie()
    netto = {}
    for d, sp in self.spese.items():
        if (anno is not None and d.year != anno) or (mese is not None and d.month != mese):
            continue
        if not includi_futuri and d > oggi:
            continue
        for entry in sp:
            if conto and self._conto_effettivo(entry) != conto:
                continue
            imp = float(entry[2])
            cat = entry[0]
            if str(entry[3]).strip().capitalize() == "Entrata":
                imp = -imp
            netto[cat] = netto.get(cat, 0.0) + imp
    entrate = 0.0
    classi = {"Bisogni": 0.0, "Desideri": 0.0, "Risparmio": 0.0, "": 0.0}
    non_assegnate = {}
    for cat, n in netto.items():
        n = round(n, 2)
        classe = classi_cat.get(cat, "")
        if classe not in ("Bisogni", "Desideri", "Risparmio"):
            classe = ""
        if classe:
            classi[classe] += n
        elif n < 0:
            entrate += -n
        elif n > 0:
            classi[""] += n
            non_assegnate[cat] = n
    return entrate, classi, non_assegnate

def mostra_metodo_503020(self):
    self.analisi_categorie(None, "503020")

ALTEZZA_BARRA = 6
COLORI_CLASSI = {"Bisogni": "#4c8bf5", "Desideri": "#f5a623", "Risparmio": "#2ecc71"}

def crea_barra_503020(self, parent, chiave):
    if not hasattr(self, "_b503020"):
        self._b503020 = {}
    st = {"after": None, "tip": None, "segs": [], "info": None, "corrente": None, "periodo": None}
    self._b503020[chiave] = st
    cv = tk.Canvas(parent, width=1, height=ALTEZZA_BARRA + 2, bg=self.COLOR_WIDGET_BG,
                   highlightthickness=0, cursor="hand2")
    st["cv"] = cv
    cv.bind("<Configure>", lambda e: _ridisegna_debounce(self, chiave))
    cv.bind("<Double-1>", lambda e: self.mostra_metodo_503020())
    cv.bind("<Motion>", lambda e: _hover_barra(self, chiave, e))
    cv.bind("<Leave>", lambda e: _tip_barra_off(self, chiave))
    cv.bind("<Destroy>", lambda e: _chiudi_barra(self, chiave), add="+")
    return cv

def aggiorna_barre_503020(self, chiave=None, anno=None, mese=None):
    barre = getattr(self, "_b503020", {})
    if chiave is not None and chiave in barre and anno is not None:
        barre[chiave]["periodo"] = (anno, mese)
    for k in ([chiave] if chiave in barre else list(barre)):
        _disegna_barra(self, k)

def _chiudi_barra(self, chiave):
    st = getattr(self, "_b503020", {}).get(chiave)
    if not st:
        return
    if st.get("after"):
        try:
            self.after_cancel(st["after"])
        except Exception:
            pass
        st["after"] = None
    _tip_barra_off(self, chiave)

def _ridisegna_debounce(self, chiave):
    st = self._b503020[chiave]
    if st.get("after"):
        self.after_cancel(st["after"])
    st["after"] = self.after(80, lambda: _disegna_barra(self, chiave))

def _disegna_barra(self, chiave):
    st = self._b503020.get(chiave)
    if not st:
        return
    st["after"] = None
    cv = st["cv"]
    if not cv.winfo_exists():
        return
    oggi = datetime.date.today()
    anno, mese = st["periodo"] or ((oggi.year, oggi.month) if chiave == "mese" else (oggi.year, None))
    futuri = bool(getattr(_app, "app_config_globale", {}).get("includi_futuri_analisi", True))
    try:
        entrate, classi, _na = _calcola_503020(self, anno, mese, futuri)
    except Exception:
        return
    if entrate <= 0 or (classi["Bisogni"] + classi["Desideri"] + classi["Risparmio"]) <= 0:
        _tip_barra_off(self, chiave)
        cv.delete("all")
        cv.grid_remove()
        st["info"] = None
        st["segs"] = []
        return
    cv.grid()
    if cv.winfo_width() <= 1:
        return
    cv.delete("all")
    w = max(cv.winfo_width(), 50) - 2
    st["info"] = (entrate, classi, f"{MESI[mese - 1]} {anno}" if mese else str(anno))
    st["segs"] = []
    cv.create_rectangle(1, 1, w, ALTEZZA_BARRA + 1, fill=self.COLOR_WIDGET_BG, outline=self.TEXT_COLOR, width=1)
    x = 1.0
    for nome, quota in quote(self):
        pct = max(0.0, classi[nome]) / entrate * 100
        wseg = (w - 1) * min(pct, 100 - (x - 1) / (w - 1) * 100) / 100
        if wseg > 0:
            ok = pct >= quota if nome == "Risparmio" else pct <= quota
            cv.create_rectangle(x, 1, x + wseg, ALTEZZA_BARRA + 1, fill=COLORI_CLASSI[nome],
                                outline="" if ok else self.COLOR_RED, width=1)
            st["segs"].append((x, x + wseg, nome))
        x += wseg
    b, d = quote(self)[0][1], quote(self)[1][1]
    for t in (b, b + d):
        xt = 1 + (w - 1) * t / 100
        cv.create_line(xt, 0, xt, ALTEZZA_BARRA + 2, fill=self.TEXT_COLOR, width=1)

def _testo_segmento(app, nome, entrate, classi, periodo):
    quota = dict(quote(app))[nome]
    segno = "\u2265" if nome == "Risparmio" else "\u2264"
    valore = classi[nome]
    pct = max(0.0, valore) / entrate * 100 if entrate > 0 else 0.0
    ok = pct >= quota if nome == "Risparmio" else pct <= quota
    righe = [
        ("Periodo", periodo),
        ("Classe", nome),
        ("Target", f"{segno} {quota}%"),
        ("Attuale", f"{pct:.0f}%  ({'ok' if ok else 'fuori target'})"),
        ("Importo", f"\u20ac {_fmt_it(valore)}"),
        ("Entrate", f"\u20ac {_fmt_it(entrate)}"),
    ]
    w = max(len(k) for k, _ in righe)
    testo = "\n".join(f"{k.ljust(w)}  {v}" for k, v in righe)
    titolo = f"Metodo 50/30/20: come ripartisci le entrate\n({testo_target(app)})"
    return titolo + "\n\n" + testo + "\nDoppio click per aprire il dettaglio"

def _hover_barra(self, chiave, event):
    st = self._b503020[chiave]
    info = st.get("info")
    if not info or info[0] <= 0:
        return
    nome = next((n for a, b, n in st["segs"] if a <= event.x < b), None)
    if nome is None:
        _tip_barra_off(self, chiave)
        return
    entrate, classi, periodo = info
    if st["tip"] is None:
        t = tk.Toplevel(self)
        t.wm_overrideredirect(True)
        t.attributes("-topmost", True)
        lbl = tk.Label(t, justify="left", bg=self.COLOR_WIDGET_BG, fg=self.TEXT_COLOR,
                       font=("Courier New", 9), highlightthickness=1,
                       highlightbackground="#378ADD", highlightcolor="#378ADD", padx=6, pady=4)
        lbl.pack()
        st["tip"] = (t, lbl)
    t, lbl = st["tip"]
    if st["corrente"] != nome:
        lbl.config(text=_testo_segmento(self, nome, entrate, classi, periodo))
        st["corrente"] = nome
    t.wm_geometry(f"+{event.x_root + 12}+{event.y_root + 16}")

def _tip_barra_off(self, chiave):
    st = getattr(self, "_b503020", {}).get(chiave)
    if not st:
        return
    if st.get("tip"):
        try:
            st["tip"][0].destroy()
        except Exception:
            pass
        st["tip"] = None
    st["corrente"] = None

