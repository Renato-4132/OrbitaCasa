#!/usr/bin/env python3
# -*- coding: utf-8 -*-

import calendar
import datetime
import json
import tkinter as tk
from tkinter import ttk

from moduli.modello_spesa import SpesaEntry, campo, METODI_PAGAMENTO

FMT = "%d-%m-%Y"
PERIODI = ["Ogni giorno", "Ogni mese", "Ogni anno"]


def _genera_date(inizio, periodo, n):
    date = []
    for i in range(n):
        if periodo == "Ogni giorno":
            date.append(inizio + datetime.timedelta(days=i))
            continue
        if periodo == "Ogni mese":
            mesi = inizio.month - 1 + i
            anno, mese = inizio.year + mesi // 12, mesi % 12 + 1
        else:
            anno, mese = inizio.year + i, inizio.month
        giorno = min(inizio.day, calendar.monthrange(anno, mese)[1])
        date.append(datetime.date(anno, mese, giorno))
    return date


def data_fine_ricorrenza(ric):
    salvate = ric.get("date_list")
    if salvate:
        return salvate[-1]
    try:
        inizio = datetime.datetime.strptime(ric["data_inizio"], FMT).date()
        return _genera_date(inizio, ric["tipo"], int(ric["n"]))[-1].strftime(FMT)
    except (KeyError, ValueError, TypeError, IndexError, OverflowError):
        return ""


def _date_finali(vecchie, generate, solo_future, oggi):
    finali = []
    for i in range(max(len(vecchie), len(generate))):
        if solo_future and i < len(vecchie) and vecchie[i] <= oggi:
            finali.append(vecchie[i])
        elif i < len(generate):
            if solo_future and generate[i] <= oggi:
                if i < len(vecchie):
                    finali.append(vecchie[i])
            else:
                finali.append(generate[i])
    return finali


def applica_modifica(self, ric_id, nuovi, solo_future, oggi=None):
    oggi = oggi or datetime.date.today()
    ric = self.ricorrenze[ric_id]
    vecchie = [datetime.datetime.strptime(s, FMT).date() for s in ric.get("date_list", [])]
    if not vecchie:
        inizio_old = datetime.datetime.strptime(ric["data_inizio"], FMT).date()
        vecchie = _genera_date(inizio_old, ric["tipo"], int(ric["n"]))

    chiavi = {"cat": "categoria", "desc": "descrizione", "imp": "importo", "tipo_voce": "tipo",
              "conto": "conto", "metodo_pagamento": "metodo_pagamento", "hashtag": "hashtag"}
    cambi = {attr: nuovi[k] for k, attr in chiavi.items()
             if nuovi[k] != ric.get(k, [] if k == "hashtag" else "")}
    calendario_cambiato = any(nuovi[k] != ric.get(k) for k in ("tipo", "n", "data_inizio"))

    voci = [(d, v) for d, lista in self.spese.items() for v in lista
            if campo(v, "id_ricorrenza", None) == ric_id]

    date_finali = vecchie
    if calendario_cambiato:
        inizio = datetime.datetime.strptime(nuovi["data_inizio"], FMT).date()
        generate = _genera_date(inizio, nuovi["tipo"], nuovi["n"])
        date_finali = _date_finali(vecchie, generate, solo_future, oggi)
        indice = {d: i for i, d in enumerate(vecchie)}

    for data, voce in voci:
        if solo_future and data <= oggi:
            continue
        for attr, valore in cambi.items():
            setattr(voce, attr, list(valore) if attr == "hashtag" else valore)
        if not calendario_cambiato or data not in indice:
            continue
        i = indice[data]
        nuova_data = None
        if i < nuovi["n"]:
            nuova_data = generate[i]
            if solo_future and nuova_data <= oggi:
                nuova_data = data
        if nuova_data == data:
            continue
        self.spese[data] = [x for x in self.spese[data] if x is not voce]
        if nuova_data:
            self.spese.setdefault(nuova_data, []).append(voce)
        else:
            if hasattr(self, "elimina_piano_per_spesa"):
                self.elimina_piano_per_spesa(voce.id_spesa)
            if hasattr(self, "annulla_azione_gamification"):
                self.annulla_azione_gamification("movimento")

    if calendario_cambiato:
        for d in date_finali[len(vecchie):]:
            self.spese.setdefault(d, []).append(SpesaEntry.nuova(
                nuovi["cat"], nuovi["desc"], nuovi["imp"], nuovi["tipo_voce"],
                id_ricorrenza=ric_id, conto=nuovi["conto"],
                metodo_pagamento=nuovi["metodo_pagamento"], hashtag=list(nuovi["hashtag"])))
        for d in [d for d, lista in self.spese.items() if not lista]:
            del self.spese[d]

    ric.update(nuovi)
    ric["n"] = len(date_finali)
    ric["date_list"] = [d.strftime(FMT) for d in date_finali]


def _date_prolunga(ric, quante, oggi):
    inizio = datetime.datetime.strptime(ric["data_inizio"], FMT).date()
    vecchie = [datetime.datetime.strptime(s, FMT).date() for s in ric.get("date_list", [])]
    if not vecchie:
        vecchie = _genera_date(inizio, ric["tipo"], int(ric["n"]))
    n = len(vecchie)
    nuove = []
    while len(nuove) < quante:
        n += quante
        nuove = [d for d in _genera_date(inizio, ric["tipo"], n) if d > vecchie[-1] and d >= oggi]
    return vecchie, nuove[:quante]


def applica_prolunga(self, ric_id, quante, importo, oggi=None):
    ric = self.ricorrenze[ric_id]
    vecchie, nuove = _date_prolunga(ric, quante, oggi or datetime.date.today())
    voci = [(d, v) for d, lista in self.spese.items() for v in lista
            if campo(v, "id_ricorrenza", None) == ric_id]
    ultima = max(voci, key=lambda x: x[0])[1] if voci else None
    conto = ric.get("conto") or campo(ultima, "conto", "") if ultima is not None else ric.get("conto", "")
    for d in nuove:
        self.spese.setdefault(d, []).append(SpesaEntry.nuova(
            ric.get("cat", ""), ric.get("desc", ""), importo, ric.get("tipo_voce", "Uscita"),
            id_ricorrenza=ric_id, conto=conto,
            metodo_pagamento=ric.get("metodo_pagamento", ""), hashtag=list(ric.get("hashtag", []) or [])))
    ric["imp"] = importo
    ric["date_list"] = [d.strftime(FMT) for d in vecchie + nuove]
    ric["n"] = len(ric["date_list"])


def modifica_ricorrenza(self, ric_id, parent, al_termine=None):
    ric = self.ricorrenze.get(ric_id)
    if not ric:
        return
    try:
        import __main__
        with open(__main__.PORTAFOGLIO_BANCARIO, "r", encoding="utf-8") as f:
            conti = [c.get("nome", "?") for c in json.load(f).get("conti", [])]
    except Exception:
        conti = []

    desc = ric.get("desc", "")
    suffisso = f"ID:{ric_id[:8]}"
    testo = desc.replace("RIC·", "").replace(suffisso, "").strip()

    win = tk.Toplevel(parent, bg=self.COLOR_TOPLEVEL)
    win.title("Modifica Ricorrenza")
    win.transient(parent)
    win.resizable(False, False)
    frame = ttk.LabelFrame(win, text="✏️ Modifica Ricorrenza", style="RedBold.TLabelframe", padding=10)
    frame.pack(padx=10, pady=10, fill="both", expand=True)
    grassetto = ("Arial", 9, "bold")

    def pulsante(padre, icona, testo_btn, comando, lato):
        img = self.icone_gui.get(icona)
        btn = ttk.Label(padre, image=img, text=testo_btn, compound="left", cursor="hand2",
                        background=self.COLOR_WIDGET_BG, font=grassetto)
        btn.image = img
        btn.pack(side=lato, padx=4)
        btn.bind("<Button-1>", lambda e: comando())

    var = {}

    def riga(r, chiave, etichetta, valore, scelte=None, libero=False):
        ttk.Label(frame, text=etichetta, font=grassetto, background=self.COLOR_WIDGET_BG).grid(row=r, column=0, sticky="e", padx=4, pady=3)
        var[chiave] = tk.StringVar(value=valore)
        if scelte is None:
            w = ttk.Entry(frame, textvariable=var[chiave], width=30)
        else:
            w = ttk.Combobox(frame, textvariable=var[chiave], values=scelte, width=28,
                             state="normal" if libero else "readonly",
                             style="Border.TCombobox", font=("Arial", 10, "bold"))
        w.grid(row=r, column=1, sticky="w", pady=3)
        return w

    riga(0, "cat", "Categoria:", ric.get("cat", ""), sorted(self.categorie, key=str.lower))
    riga(1, "testo", "Descrizione:", testo)
    riga(2, "imp", "Importo (€):", f"{ric.get('imp', 0):.2f}".replace(".", ","))
    riga(3, "tipo_voce", "Entrata/Uscita:", ric.get("tipo_voce", "Uscita"), ["Uscita", "Entrata"])
    riga(4, "conto", "Conto:", ric.get("conto", ""), ["", "📂 Portafoglio"] + conti)
    riga(5, "metodo", "Metodo:", ric.get("metodo_pagamento", ""), [""] + METODI_PAGAMENTO)
    riga(6, "tag", "Tag:", " ".join(ric.get("hashtag", []) or []))
    riga(7, "tipo", "Periodicità:", ric.get("tipo", "Ogni mese"), PERIODI)
    campo_n = riga(8, "n", "Ripetizioni (1-365):", str(ric.get("n", 1)))
    data_entry = riga(9, "data", "Data inizio:", ric.get("data_inizio", ""))

    def apri_calendario():
        self.mostra_calendario_popup(data_entry, var["data"])
        cal = getattr(self, "popup_calendario", None)
        if cal and cal.winfo_exists():
            cal.attributes("-topmost", True)
            cal.lift()

    icone_data = ttk.Frame(frame)
    icone_data.grid(row=9, column=2, sticky="w")
    pulsante(icone_data, "calendario", "", apri_calendario, "left")
    pulsante(icone_data, "reset", "", lambda: var["data"].set(ric.get("data_inizio", "")), "left")

    def chiudi_calendario(event):
        cal = getattr(self, "popup_calendario", None)
        if event.widget is win and cal and cal.winfo_exists():
            cal.destroy()
            self.popup_calendario = None

    win.bind("<Destroy>", chiudi_calendario, add="+")

    anche_passato = tk.BooleanVar(value=False)
    ttk.Checkbutton(frame, text="Applica anche alle scadenze passate", variable=anche_passato,
                    style="TCheckbutton", takefocus=0).grid(row=10, column=1, sticky="w", pady=(8, 0))

    riga_n = ttk.Frame(frame)
    riga_n.grid(row=8, column=1, sticky="w", pady=3)
    campo_n.grid_forget()
    campo_n.configure(width=5)
    campo_n.pack(in_=riga_n, side="left")
    campo_n.lift()
    ttk.Label(riga_n, text="Data fine:", font=grassetto,
              background=self.COLOR_WIDGET_BG).pack(side="left", padx=(10, 4))
    data_fine = ttk.Label(riga_n, font=("Arial", 10, "bold"), background=self.COLOR_WIDGET_BG)
    data_fine.pack(side="left")

    def aggiorna_data_fine(*_):
        try:
            n = int(var["n"].get())
            inizio = datetime.datetime.strptime(var["data"].get().strip(), FMT).date()
            if not 1 <= n <= 365:
                raise ValueError
            finali = [datetime.datetime.strptime(d, FMT).date() for d in ric.get("date_list", [])]
            if (var["tipo"].get(), n, inizio.strftime(FMT)) != (
                    ric.get("tipo"), ric.get("n"), ric.get("data_inizio")):
                finali = _date_finali(finali, _genera_date(inizio, var["tipo"].get(), n),
                                      not anche_passato.get(), datetime.date.today())
            data_fine.config(text=finali[-1].strftime(FMT))
        except (ValueError, OverflowError, IndexError):
            data_fine.config(text="N/D")

    for v in (var["tipo"], var["n"], var["data"], anche_passato):
        v.trace_add("write", aggiorna_data_fine)
    aggiorna_data_fine()

    def salva():
        try:
            imp = float(var["imp"].get().strip().replace(",", "."))
            n = int(var["n"].get())
            inizio = datetime.datetime.strptime(var["data"].get().strip(), FMT).date()
            if not (imp > 0 and 1 <= n <= 365):
                raise ValueError
        except ValueError:
            self.show_custom_warning("Errore", "Controlla importo, ripetizioni e data.")
            return
        nuovo_testo = var["testo"].get().strip()
        nuova_desc = desc if nuovo_testo == testo else " ".join(
            p for p in ("RIC·", nuovo_testo, suffisso) if p)
        tag = var["tag"].get().strip()
        nuovi = {
            "cat": var["cat"].get(), "desc": nuova_desc, "imp": imp,
            "tipo_voce": var["tipo_voce"].get(), "conto": var["conto"].get(),
            "metodo_pagamento": var["metodo"].get(),
            "hashtag": self._normalizza_tags(tag) if tag else [],
            "tipo": var["tipo"].get(), "n": n, "data_inizio": inizio.strftime(FMT),
        }
        if not self.show_custom_askyesno("Conferma Modifica", "Applicare le modifiche alla ricorrenza?"):
            return
        applica_modifica(self, ric_id, nuovi, not anche_passato.get())
        concludi()

    def concludi():
        if hasattr(self, "_cache_tutti_tag"):
            del self._cache_tutti_tag
        if hasattr(self, "db"):
            self.db["spese"] = self.spese
            self.db["ricorrenze"] = self.ricorrenze
        self.save_db()
        win.destroy()
        self.refresh_gui()
        if al_termine:
            al_termine()

    def prolunga():
        dlg = tk.Toplevel(win, bg=self.COLOR_TOPLEVEL)
        dlg.title("Prolunga Ricorrenza")
        dlg.transient(win)
        dlg.resizable(False, False)
        box = ttk.LabelFrame(dlg, text="Prolunga", style="RedBold.TLabelframe", padding=10)
        box.pack(padx=10, pady=10, fill="both", expand=True)
        var_q = tk.StringVar(value="12")
        var_i = tk.StringVar(value=f"{ric.get('imp', 0):.2f}".replace(".", ","))
        for r, (etichetta, v) in enumerate((("Scadenze da aggiungere:", var_q), ("Nuovo importo (€):", var_i))):
            ttk.Label(box, text=etichetta, font=grassetto, background=self.COLOR_WIDGET_BG).grid(row=r, column=0, sticky="e", padx=4, pady=3)
            ttk.Entry(box, textvariable=v, width=12).grid(row=r, column=1, sticky="w", pady=3)
        anteprima = ttk.Label(box, font=grassetto, background=self.COLOR_WIDGET_BG)
        anteprima.grid(row=2, column=0, columnspan=2, pady=(6, 0))

        def leggi():
            quante = int(var_q.get())
            if not 1 <= quante <= 365 - int(ric.get("n", 0)):
                raise ValueError
            return quante

        def aggiorna_anteprima(*_):
            try:
                _, nuove = _date_prolunga(ric, leggi(), datetime.date.today())
                anteprima.config(text=f"Dal {nuove[0].strftime(FMT)} al {nuove[-1].strftime(FMT)}")
            except (ValueError, KeyError, OverflowError, IndexError):
                anteprima.config(text="N/D")

        var_q.trace_add("write", aggiorna_anteprima)
        aggiorna_anteprima()

        def conferma():
            try:
                quante = leggi()
                importo = float(var_i.get().strip().replace(",", "."))
                if not importo > 0:
                    raise ValueError
            except ValueError:
                self.show_custom_warning("Errore", "Controlla importo e numero di scadenze (massimo 365 in totale).")
                return
            if not self.show_custom_askyesno("Conferma", f"Aggiungere {quante} scadenze? Quelle esistenti non cambiano."):
                return
            applica_prolunga(self, ric_id, quante, importo)
            dlg.destroy()
            concludi()

        tasti = ttk.Frame(box)
        tasti.grid(row=3, column=0, columnspan=2, pady=(10, 0))
        pulsante(tasti, "salva", " Aggiungi", conferma, "left")
        pulsante(tasti, "chiudi", " Annulla", dlg.destroy, "left")
        dlg.bind("<Escape>", lambda e: (dlg.destroy(), "break")[1])

    barra = ttk.Frame(frame)
    barra.grid(row=11, column=0, columnspan=2, pady=(12, 0))
    pulsante(barra, "salva", " Salva", salva, "left")
    pulsante(barra, "calendario", " Prolunga", prolunga, "left")
    pulsante(barra, "chiudi", " Chiudi", win.destroy, "left")
    win.bind("<Escape>", lambda e: win.destroy())
