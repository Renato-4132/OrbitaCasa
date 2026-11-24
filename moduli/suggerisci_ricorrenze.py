#!/usr/bin/env python3
# -*- coding: utf-8 -*-

import datetime
import math
import re
try:
    import tkinter as tk
    from tkinter import ttk
except ImportError:
    tk = ttk = None

from moduli.modello_spesa import campo, metodo_con_emoji

MESI_STORICO = 18
MIN_RIPETIZIONI = 3
TOLL_PERC = 0.10
TOLL_MIN = 1.0
TOLL_GIORNI = 5
MAX_RISULTATI = 30
N_DEFAULT = 12


class Sugg:
    __slots__ = ("tipo", "cat", "desc", "imp", "giorno", "prossima",
                 "mesi", "conto", "metodo", "tag")

    def __init__(self, tipo, cat, desc, imp, giorno, prossima, mesi, conto, metodo, tag):
        self.tipo = tipo
        self.cat = cat
        self.desc = desc
        self.imp = imp
        self.giorno = giorno
        self.prossima = prossima
        self.mesi = mesi
        self.conto = conto
        self.metodo = metodo
        self.tag = list(tag or [])

    def __repr__(self):
        return (f"Sugg({self.tipo} {self.cat!r} {self.desc!r} {self.imp:.2f} "
                f"giorno={self.giorno} mesi={self.mesi} prossima={self.prossima})")


def _pulita(d):
    d = (d or "")
    if d.startswith("RIC·"):
        d = d[len("RIC·"):]
    d = d.strip()
    d = re.sub(r"\s*ID:[0-9a-fA-F]{8}$", "", d)
    return d.strip()


def _chiave(d):
    s = _pulita(d).lower()
    s = "".join(c if (c.isalpha() or c == " ") else " " for c in s)
    return re.sub(r"\s+", " ", s).strip()


def _mediana(v):
    s = sorted(v)
    n = len(s)
    return s[n // 2] if n % 2 == 1 else (s[n // 2 - 1] + s[n // 2]) / 2.0


def _arrotonda2(x):
    return math.floor(x * 100.0 + 0.5) / 100.0


def _idx_mese(d):
    return d.year * 12 + (d.month - 1)


def _giorni_nel_mese(anno, mese):
    if mese == 12:
        return 31
    return (datetime.date(anno, mese + 1, 1) - datetime.date(anno, mese, 1)).days


def _data_in_mese(idx, giorno):
    anno, mese = divmod(idx, 12)
    mese += 1
    return datetime.date(anno, mese, min(giorno, _giorni_nel_mese(anno, mese)))


def _meno_mesi(d, n):
    idx = _idx_mese(d) - n
    return _data_in_mese(idx, d.day)


def _parse_data(s):
    try:
        return datetime.datetime.strptime(s, "%d-%m-%Y").date()
    except (ValueError, TypeError):
        return None


def trova_suggerimenti(spese, ricorrenze, oggi=None):
    oggi = oggi or datetime.date.today()
    da = _meno_mesi(oggi, MESI_STORICO)

    gruppi = {}
    for data, voci in spese.items():
        if data > oggi or data < da:
            continue
        for v in voci:
            if campo(v, "id_ricorrenza", None):
                continue
            tipo = campo(v, "tipo", "")
            imp = campo(v, "importo", 0.0)
            if tipo not in ("Uscita", "Entrata") or not imp or imp <= 0:
                continue
            k = (tipo, campo(v, "categoria", ""), _chiave(campo(v, "descrizione", "")))
            gruppi.setdefault(k, []).append((data, v))

    attive = []
    for r in (ricorrenze or {}).values():
        dl = [x for x in (_parse_data(s) for s in r.get("date_list", []) or []) if x]
        fine = max(dl) if dl else None
        attive.append({
            "tipo": r.get("tipo_voce") or "Uscita",
            "cat": r.get("cat", ""),
            "chiave": _chiave(r.get("desc", "")),
            "imp": float(r.get("imp", 0.0) or 0.0),
            "fine": fine,
        })

    idx_oggi = _idx_mese(oggi)
    out = []
    for k, lista in gruppi.items():
        if len(lista) < MIN_RIPETIZIONI:
            continue
        m = _mediana([campo(v, "importo", 0.0) for _, v in lista])
        tol = max(TOLL_MIN, TOLL_PERC * m)
        cl = sorted((x for x in lista if abs(campo(x[1], "importo", 0.0) - m) <= tol),
                    key=lambda x: x[0])
        if len(cl) < MIN_RIPETIZIONI:
            continue
        mesi = [_idx_mese(d) for d, _ in cl]
        if len(set(mesi)) != len(mesi):
            continue
        if mesi[-1] < idx_oggi - 1:
            continue
        corsa = 1
        for i in range(len(mesi) - 1, 0, -1):
            if mesi[i - 1] == mesi[i] - 1:
                corsa += 1
            else:
                break
        if corsa < MIN_RIPETIZIONI:
            continue
        run = cl[-corsa:]
        giorno = int(_mediana([float(d.day) for d, _ in run]))
        if any(abs(d.day - giorno) > TOLL_GIORNI for d, _ in run):
            continue
        imp = _arrotonda2(_mediana([campo(v, "importo", 0.0) for _, v in run]))

        tipo, cat, chiave = k
        bloccata = False
        for r in attive:
            if r["tipo"] != tipo or r["cat"] != cat:
                continue
            if r["fine"] is not None and r["fine"] < oggi:
                continue
            if chiave and r["chiave"] == chiave:
                bloccata = True
                break
            if (not chiave or not r["chiave"]) and abs(r["imp"] - imp) <= max(TOLL_MIN, TOLL_PERC * imp):
                bloccata = True
                break
        if bloccata:
            continue

        idx = _idx_mese(run[-1][0]) + 1
        prossima = _data_in_mese(idx, giorno)
        while prossima <= oggi:
            idx += 1
            prossima = _data_in_mese(idx, giorno)

        d_ult, v_ult = run[-1]
        out.append(Sugg(
            tipo, cat, _pulita(campo(v_ult, "descrizione", "")), imp, giorno, prossima, corsa,
            campo(v_ult, "conto", ""), campo(v_ult, "metodo_pagamento", ""),
            campo(v_ult, "hashtag", []),
        ))
    out.sort(key=lambda s: s.imp, reverse=True)
    return out[:MAX_RISULTATI]


def suggerimenti_a_dict(lista):
    return [{
        "tipo_voce": s.tipo, "cat": s.cat, "desc": s.desc, "imp": s.imp,
        "giorno": s.giorno, "mesi": s.mesi,
        "prossima": s.prossima.strftime("%d-%m-%Y"),
        "conto": s.conto, "metodo": s.metodo, "tag": s.tag,
    } for s in lista]


def _fmt_it(v):
    return format(v, ",.2f").replace(",", "\x00").replace(".", ",").replace("\x00", ".")


def precompila_ricorrenza(self, s):
    self.mostra_ricorrenza_popup()
    p = self.ricorrenza_popup
    p.deiconify()
    p.lift()
    self.ricorrenza_bloccata = True
    self.ricorrenza_imp.set(f"{s.imp:.2f}".replace(".", ","))
    if s.cat in self.categorie:
        self.ricorrenza_cat_sel.set(s.cat)
    self.ricorrenza_tipo_voce.set(s.tipo)
    self.aggiorna_stile_tipo_voce_popup()
    self.ricorrenza_desc.set(s.desc)
    self.ricorrenza_data_inizio.set(s.prossima.strftime("%d-%m-%Y"))
    self.ricorrenza_tipo.set("Ogni mese")
    self.ricorrenza_n.set(N_DEFAULT)
    if hasattr(self, "ricorrenza_metodo"):
        self.ricorrenza_metodo.set(metodo_con_emoji(s.metodo) if s.metodo else "")
    if hasattr(self, "ricorrenza_tag"):
        self.ricorrenza_tag.set(" ".join(s.tag))
    if s.conto and hasattr(self, "v_conto_ricorrenza"):
        self.v_conto_ricorrenza.set(s.conto)
    if hasattr(self, "label_smartcat_ric"):
        self.label_smartcat_ric.config(text="💡 Da suggerimento", foreground="green")
    if hasattr(self, "ric_imp_entry"):
        p.after(100, self.ric_imp_entry.focus_set)


def mostra_suggerisci_ricorrenze(self):
    if hasattr(self, "sugg_ric_window") and self.sugg_ric_window.winfo_exists():
        self.sugg_ric_window.lift()
        self.sugg_ric_window.focus_force()
        return
    sug = trova_suggerimenti(self.spese, self.ricorrenze)
    if not sug:
        self.show_custom_info(
            "Suggerisci ricorrenze",
            "Nessuna possibile ricorrenza trovata.\n\n"
            "Servono almeno 3 mesi consecutivi con importo simile (±10%) "
            "e giorno simile (±5), non già coperti da una ricorrenza attiva.")
        return

    def _chiudi():
        if hasattr(self, "sugg_ric_window") and self.sugg_ric_window.winfo_exists():
            self.sugg_ric_window.destroy()
            delattr(self, "sugg_ric_window")

    win = tk.Toplevel(self, bg=self.COLOR_TOPLEVEL)
    self.sugg_ric_window = win
    win.withdraw()
    self.update_idletasks()
    w, h = 1150, 520
    cx = self.winfo_rootx() + self.winfo_width() // 2 - w // 2
    cy = self.winfo_rooty() + self.winfo_height() // 2 - h // 2
    win.geometry(f"{w}x{h}+{cx}+{cy}")
    win.minsize(w, h)
    win.transient(self)
    win.title("💡 Possibili Ricorrenze Trovate nello Storico")
    win.bind("<Escape>", lambda e: win.after(50, _chiudi))
    win.protocol("WM_DELETE_WINDOW", lambda: win.after(50, _chiudi))

    main_frame = ttk.Frame(win, padding=10)
    main_frame.pack(fill="both", expand=True)

    columns = ("Categoria", "Conto", "Metodo", "Tag", "Tipo", "Descrizione",
               "Importo", "Giorno", "Mesi di fila", "Prossima")
    larghezze = {"Categoria": 130, "Conto": 110, "Metodo": 100, "Tag": 110, "Tipo": 60,
                 "Descrizione": 170, "Importo": 80, "Giorno": 55, "Mesi di fila": 80, "Prossima": 90}
    tree_frame = ttk.Frame(main_frame)
    tree_frame.pack(fill="both", expand=True)
    tree = ttk.Treeview(tree_frame, columns=columns, show="headings", height=12)
    scroll_y = ttk.Scrollbar(tree_frame, orient="vertical", command=tree.yview)
    tree.configure(yscrollcommand=scroll_y.set)
    tree.tag_configure("uscita", foreground="red")
    tree.tag_configure("entrata", foreground="green")
    for col in columns:
        tree.heading(col, text=col, command=lambda _c=col: self.treeview_sort_column(tree, _c, False))
        tree.column(col, width=larghezze[col], anchor="center")
    scroll_y.pack(side="right", fill="y")
    tree.pack(side="left", fill="both", expand=True)

    for i, s in enumerate(sug):
        tree.insert("", "end", iid=str(i), tags=(s.tipo.lower(),), values=(
            s.cat,
            s.conto or "",
            metodo_con_emoji(s.metodo) if s.metodo else "",
            " ".join(s.tag),
            s.tipo,
            s.desc,
            f"{_fmt_it(s.imp)} €",
            s.giorno,
            s.mesi,
            s.prossima.strftime("%d-%m-%Y"),
        ))

    entrate = sum(s.imp for s in sug if s.tipo == "Entrata")
    uscite = sum(s.imp for s in sug if s.tipo == "Uscita")
    bilancio = entrate - uscite
    summary_frame = ttk.Frame(main_frame, padding=(0, 8))
    summary_frame.pack(fill="x")
    ttk.Label(summary_frame, text=f"{len(sug)} possibili ricorrenze (ultimi {MESI_STORICO} mesi) — "
                                  "Impatto Mensile Stimato:", font=("Arial", 10)).pack(side="left")
    ttk.Label(summary_frame, text=f"{_fmt_it(bilancio)} €", font=("Arial", 11, "bold"),
              foreground="green" if bilancio >= 0 else "red").pack(side="left", padx=5)

    def _crea(event=None):
        sel = tree.selection()
        if not sel:
            self.show_toast("Seleziona un suggerimento.")
            return
        s = sug[int(sel[0])]
        _chiudi()
        precompila_ricorrenza(self, s)

    tree.bind("<Double-1>", _crea)
    tree.bind("<Return>", _crea)

    button_frame = ttk.Frame(main_frame, padding=(0, 10))
    button_frame.pack(fill="x", expand=False)
    self.btn_crea_sugg_ric = ttk.Label(
        button_frame, image=self.icone_gui.get("salva"),
        text=" Crea Ricorrenza", compound="left", cursor="hand2",
        background=self.COLOR_WIDGET_BG, font=("Arial", 9, "bold"))
    self.btn_crea_sugg_ric.image = self.icone_gui.get("salva")
    self.btn_crea_sugg_ric.pack(side="left", padx=5)
    self.btn_crea_sugg_ric.bind("<Button-1>", lambda e: _crea())
    self.btn_chiudi_sugg_ric = ttk.Label(
        button_frame, image=self.icone_gui.get("chiudi"),
        text=" Chiudi", compound="left", cursor="hand2",
        background=self.COLOR_WIDGET_BG, font=("Arial", 9, "bold"))
    self.btn_chiudi_sugg_ric.image = self.icone_gui.get("chiudi")
    self.btn_chiudi_sugg_ric.pack(side="right", padx=5)
    self.btn_chiudi_sugg_ric.bind("<Button-1>", lambda e: win.after(50, _chiudi))

    win.deiconify()
    if tree.get_children():
        tree.selection_set(tree.get_children()[0])
        tree.focus_set()
