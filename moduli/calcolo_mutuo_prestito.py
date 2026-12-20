#!/usr/bin/env python3
# -*- coding: utf-8 -*-

import json
import os
import re
import threading
import time
import tkinter as tk
from tkinter import ttk, filedialog

from moduli.modello_spesa import campo
from moduli.tooltip_legenda import esegui_disegno_ricco

def _fmt_it(v, spec=",.2f"):
    s = format(v, spec)
    return s.replace(",", "\x00").replace(".", ",").replace("\x00", ".")

import datetime

from moduli.finanziamenti import (
    _fin_elenco,
    _fin_salva,
    _fin_elimina,
    _fin_var_aggiungi,
    _fin_var_elimina,
    _fin_esporta,
    _fin_smarca,
    _fin_riallinea,
    _fin_elimina_esportate,
    _fin_conti,
    TIPI_VAR,
)

def _it(v, dec=2):
    try:
        s = format(float(v), f",.{dec}f")
    except (TypeError, ValueError):
        return "-"
    return s.replace(",", "\x00").replace(".", ",").replace("\x00", ".")


def _data_iso(testo):
    t = str(testo or "").strip().replace("/", "-")
    for fmt in ("%d-%m-%Y", "%Y-%m-%d"):
        try:
            return datetime.datetime.strptime(t, fmt).date().isoformat()
        except ValueError:
            continue
    return None

def _iso_a_it(iso):
    try:
        return datetime.date.fromisoformat(iso).strftime("%d-%m-%Y")
    except Exception:
        return str(iso or "")

def _durata_it(mesi, con_mesi=True):
    mesi = int(mesi)
    if mesi < 12:
        return f"{mesi} mesi" if mesi != 1 else "1 mese"
    a, m = divmod(mesi, 12)
    t = f"{a} anni" if a != 1 else "1 anno"
    if m:
        t += f" e {m} mesi" if m != 1 else " e 1 mese"
    if con_mesi and m == 0:
        t += f" ({mesi} mesi)"
    return t

def _parse_durata_mesi(testo, nudo="anni", per=1):
    t = str(testo or "").strip().lower().replace(",", ".").replace(" ", "")
    unita = nudo
    for suf, un in (("mesi", "mesi"), ("mese", "mesi"), ("m", "mesi"), ("anni", "anni"), ("anno", "anni"), ("a", "anni")):
        if t.endswith(suf):
            t, unita = t[:-len(suf)], un
            break
    v = float(t)
    if unita == "mesi":
        mesi = v
    elif unita == "anni":
        mesi = v * 12
    else:
        mesi = v * per
    mesi = int(round(mesi))
    if mesi < 1:
        raise ValueError("durata")
    return mesi

def _taeg(netto, pagamento, mesi):
    if netto <= 0 or pagamento <= 0 or mesi <= 0:
        return None
    if pagamento * mesi <= netto:
        return 0.0
    lo, hi = 0.0, 1.0
    for _ in range(100):
        mid = (lo + hi) / 2
        pv = pagamento * (1 - (1 + mid) ** -mesi) / mid
        if pv > netto:
            lo = mid
        else:
            hi = mid
    return ((1 + (lo + hi) / 2) ** 12 - 1) * 100

ETICHETTE_VAR = {
    "extra": "Versamento extra (€)",
    "durata": "Nuova durata residua (mesi)",
    "prolunga": "Prolunga (+) / accorcia (-) di mesi",
    "tasso": "Nuovo tasso annuo (%)",
    "rata": "Nuova rata fissa (€)",
}
STRATEGIE_VAR = {
    "ricalcola": "Ricalcola la rata (durata uguale)",
    "accorcia": "Mantieni la rata (accorcia la durata)",
}
STATI = {"estinto": "Estinto", "non_iniziato": "Non iniziato", "in_corso": "In corso"}

def _pulsante_fin(self, parent, testo, comando, icona=None):
    img = self.icone_gui.get(icona) if icona and getattr(self, "icone_gui", None) else None
    lb = ttk.Label(parent, compound="left", image=img, text=(" " + testo) if img else testo,
                   background=self.COLOR_WIDGET_BG, foreground=self.TEXT_COLOR, cursor="hand2",
                   padding=(10, 5))
    lb.bind("<Button-1>", lambda e: comando())
    return lb

def _disegna_avanzamento(cv, pct, colore, sfondo, testo):
    cv.delete("all")
    w, h = max(cv.winfo_width(), 60), max(cv.winfo_height(), 20)
    cv.create_rectangle(0, 0, w - 1, h - 1, fill=sfondo, outline="#888888")
    if pct is None:
        return
    p = max(0.0, min(100.0, pct))
    if p > 0:
        cv.create_rectangle(1, 1, max(3, 1 + (w - 3) * p / 100), h - 2, fill=colore, outline="")
    cv.create_text(w / 2, h / 2, text=f"{_it(p, 1)} %", fill=testo, font=("Arial", 9, "bold"))

def _contenuto_proiezione(serie, i, titolo, dettagli):
    x, iniziale = serie[i], serie[0]["residuo"] or 1.0
    res = x["residuo"]
    quota = lambda v: min(max(v / iniziale, 0.0), 1.0)
    el = [("titolo", titolo), ("titolo", "Oggi" if i == 0 else f"Anno {x['anno_solare']} (tra {i} ann{'o' if i == 1 else 'i'})"),
          ("sep",),
          ("riga", " ", "Debito residuo", [f"{_it(res)} €"], quota(res), None),
          ("riga", " ", "Rimborsato da oggi", [f"{_it(serie[0]['residuo'] - res)} €"], quota(serie[0]["residuo"] - res), ["ok"]),
          ("riga", " ", "Quota rimborsata", [f"{_it((1 - res / iniziale) * 100, 1)} %"], None, None)]
    if i > 0:
        el += [("sep",), ("nota", "Nei 12 mesi precedenti"),
               ("riga", " ", "Rate pagate", [f"{_it(x['rata'])} €"], None, None),
               ("riga", " ", "di cui capitale", [f"{_it(x['cap'])} €"], None, ["ok"]),
               ("riga", " ", "di cui interessi", [f"{_it(x['int'])} €"], None, ["ko"]),
               ("riga", " ", "Media al mese", [f"{_it(x['rata'] / 12)} €"], None, None),
               ("sep",),
               ("riga", " ", "Interessi da oggi", [f"{_it(sum(a['int'] for a in serie[1:i + 1]))} €"], None, ["ko"]),
               ("riga", " ", "Ancora da pagare", [f"{_it(sum(a['int'] for a in serie[i + 1:]))} €"], None, None),
               ("nota", "(«ancora da pagare» = interessi successivi)")]
    presenti = [(nome, s[i]["residuo"] if i < len(s) else 0.0) for nome, s in dettagli]
    if len(presenti) > 1:
        el += [("sep",), ("nota", "Residuo per finanziamento")]
        el += [("riga", " ", nome, [f"{_it(v)} €"], quota(v), None) for nome, v in presenti]
    return {"elementi": el, "barra": "ko"}

def _contenuto_confronto(risultati, i, tipo):
    r = risultati[i]
    validi = [k for k, x in enumerate(risultati) if x]
    base = validi[0]
    chiave = "rata_mensile_totale" if tipo == "rata" else "costo_totale"
    migliore = min(validi, key=lambda k: risultati[k][chiave])
    eur = lambda v: f"{_it(v)} €"
    pct = lambda v, tot: f"{_it(v / tot * 100, 1)} %" if tot > 0 else "-"

    def riga(etichetta, *valori, colori=None, frac=None, colore=None, simbolo=" "):
        return ("riga", simbolo, etichetta, list(valori), frac, colori, colore)

    def diff(v):
        if abs(v) < 0.005:
            return "=", None
        return ("+" if v > 0 else "-") + eur(abs(v)), ("ko" if v > 0 else "ok")

    mesi, extra, costi = r["mesi"], r["ammortamento_extra"], r["costi_iniziali"]
    t = r["tasso_mensile"]
    finanziato = max(r["capitale"] - extra, 0.0)
    spese_tot = r["spese_mensili"] * mesi
    totale, interessi = r["costo_totale"], r["interessi_totali"]

    el = [("titolo", f"Simulazione {i + 1} - {'Rata mensile' if tipo == 'rata' else 'Costo totale'}"), ("sep",),
          riga("Capitale richiesto", eur(r["capitale"]))]
    if extra > 0:
        el += [riga("Ammortamento extra", eur(extra)), riga("Capitale a rate", eur(finanziato))]
    el.append(riga("Tasso annuo (TAN)", f"{_it(r['tasso_annuo'])} %"))
    if r.get("taeg") is not None:
        el.append(riga("TAEG indicativo", f"{_it(r['taeg'])} %"))
    if mesi:
        oggi = datetime.date.today()
        anno_fine = oggi.year + (oggi.month + mesi - 1) // 12
        el += [riga("Durata", _durata_it(mesi, False)), riga("Numero di rate", str(mesi)),
               riga("Ultima rata", f"{(oggi.month + mesi - 1) % 12 + 1:02d}-{anno_fine}")]
    else:
        el.append(("nota", "Estinto subito con l'ammortamento extra: nessuna rata"))

    if tipo == "rata":
        if mesi:
            rata = r["rata_base"]
            int_prima = finanziato * t
            int_ultima = rata - rata / (1 + t)
            el += [("sep",), ("nota", "Composizione della rata"),
                   riga("Capitale + interessi", eur(rata)),
                   riga("Spese di incasso", eur(r["spese_mensili"])),
                   riga("Rata totale", eur(r["rata_mensile_totale"])),
                   ("sep",), ("nota", "Come cambia nel tempo       1ª / ultima"),
                   riga("Quota capitale", eur(rata - int_prima), eur(rata - int_ultima), colori=["ok", "ok"]),
                   riga("Quota interessi", eur(int_prima), eur(int_ultima), colori=["ko", "ko"]),
                   riga("Peso degli interessi", pct(int_prima, rata), pct(int_ultima, rata)),
                   ("sep",), riga("Esborso in 12 mesi" if mesi >= 12 else "Esborso totale rate",
                                  eur(r["rata_mensile_totale"] * min(mesi, 12)))]
    else:
        parti = [("Capitale", r["capitale"], "#42A5F5", None), ("Interessi", interessi, "#FFA726", "ko"),
                 ("Spese di incasso", spese_tot, "#9E9E9E", None), ("Costi iniziali", costi, "#9E9E9E", None)]
        el += [("sep",), ("nota", "Composizione del costo      importo / peso")]
        if totale > 0:
            el.append(("composizione", [(v, c) for _n, v, c, _k in parti if v > 0]))
        el += [riga(n, eur(v), pct(v, totale), colori=[k, k], colore=c,
                    frac=v / totale if totale > 0 else 0.0) for n, v, c, k in parti]
        el += [riga("Costo totale", eur(totale), pct(totale, totale)),
               ("sep",), riga("Oltre al capitale", eur(totale - r["capitale"]), colori=["ko"])]
        if r["capitale"] > 0:
            el.append(riga("Per ogni euro ricevuto", f"{_it(totale / r['capitale'])} €"))
        if mesi:
            el.append(riga("Interessi medi al mese", eur(interessi / mesi)))

    if len(validi) > 1:
        rif = risultati[base]
        if i != base:
            el += [("sep",), ("nota", f"Differenza rispetto alla Simulazione {base + 1}")]
            for nome, k in (("Rata mensile", "rata_mensile_totale"), ("Interessi totali", "interessi_totali"),
                            ("Costo totale", "costo_totale")):
                testo, col = diff(r[k] - rif[k])
                el.append(riga(nome, testo, colori=[col]))
            d_mesi = mesi - rif["mesi"]
            if d_mesi:
                el.append(riga("Durata", f"{'+' if d_mesi > 0 else '-'}{abs(d_mesi)} mesi"))
        massimo = max(risultati[k][chiave] for k in validi) or 1.0
        el += [("sep",), ("nota", f"Classifica per {'rata' if tipo == 'rata' else 'costo'}       valore / scarto")]
        for posto, k in enumerate(sorted(validi, key=lambda k: risultati[k][chiave]), 1):
            v = risultati[k][chiave]
            testo, col = diff(v - r[chiave])
            el.append(riga(f"{posto}. Simulazione {k + 1}", eur(v), "questa" if k == i else testo,
                           colori=[None, None if k == i else col], frac=v / massimo,
                           simbolo="►" if k == i else " "))
        if abs(r[chiave] - risultati[migliore][chiave]) < 0.005:
            el.append(("nota", "★ È la rata più bassa" if tipo == "rata" else "★ È il costo totale più basso"))
        el.append(("nota", "Scarto: quanto in più (+) o in meno (-) di questa"))
    return {"elementi": el, "barra": "ko"}

def _tooltip_visibile(app):
    try:
        return bool(app.tooltip_win and app.tooltip_win.winfo_exists() and app.tooltip_win.winfo_viewable())
    except tk.TclError:
        return False

def _disegna_proiezione(app, cv, serie, colore, testo, titolo, dettagli=()):
    cv.delete("all")
    w, h = max(cv.winfo_width(), 120), max(cv.winfo_height(), 80)
    cv.create_text(8, 9, text=titolo, anchor="w", fill=testo, font=("Arial", 9, "bold"))
    if not serie or len(serie) < 2:
        cv.create_text(w / 2, h / 2, text="Nessuna proiezione disponibile", fill=testo, font=("Arial", 9, "italic"))
        cv.unbind("<Motion>")
        return
    pl, pr, pt, pb = 10, 10, 26, 22
    n = len(serie)
    massimo = max(x["residuo"] for x in serie) or 1.0
    cw = (w - pl - pr) / n
    cv.create_line(pl, h - pb, w - pr, h - pb, fill="#888888")
    for i, x in enumerate(serie):
        alt = (x["residuo"] / massimo) * (h - pt - pb)
        x0 = pl + i * cw + cw * 0.15
        x1 = x0 + cw * 0.7
        cv.create_rectangle(x0, h - pb - alt, x1, h - pb, fill=colore, outline="", tags=("barra", f"barra{i}"))
        if i == 0:
            et = "oggi"
        elif n > 14 and i % 2:
            et = ""
        else:
            et = "'" + str(x["anno_solare"])[2:]
        if et:
            cv.create_text((x0 + x1) / 2, h - 10, text=et, fill=testo, font=("Arial", 8))
    attuale = {"i": None, "t": 0.0}

    def _chiudi(_e=None):
        if attuale["i"] is None:
            return
        attuale["i"] = None
        cv.itemconfigure("barra", outline="")
        if app.tooltip_win and app.tooltip_win.winfo_exists():
            app.tooltip_win.withdraw()

    def _hover(e):
        i = int((e.x - pl) // cw) if cw > 0 else -1
        if not 0 <= i < n:
            _chiudi()
            return
        if i == attuale["i"] and (_tooltip_visibile(app) or time.monotonic() - attuale["t"] < 0.4):
            return
        _chiudi()
        attuale["i"] = i
        attuale["t"] = time.monotonic()
        cv.itemconfigure(f"barra{i}", outline=testo, width=2)
        x, y = e.x_root, e.y_root

        def _posiziona(lw, lh):
            px = x + 15 if x + 15 + lw <= cv.winfo_screenwidth() else x - lw - 15
            py = y + 10 if y + 10 + lh <= cv.winfo_screenheight() else y - lh - 10
            return max(px, 0), max(py, 0)
        esegui_disegno_ricco(app, _contenuto_proiezione(serie, i, titolo, dettagli), x, y, _posiziona)
    cv.bind("<Motion>", _hover)
    cv.bind("<Leave>", _chiudi)

STRATEGIE_KILLER = {
    "Mantieni Rata": ("Paghi sempre la stessa rata, anche dopo ogni extra.",
                      "L'extra abbatte il capitale e accorcia la durata:",
                      "finisci prima e risparmi più interessi,",
                      "ma la spesa fissa non si alleggerisce."),
    "Ricalcola Rata": ("Dopo ogni extra la rata viene ricalcolata più bassa,",
                       "sulla durata che resta: la spesa fissa si alleggerisce",
                       "un poco alla volta, ma in genere paghi più interessi",
                       "rispetto a mantenere la rata."),
}

def _contenuto_strategie(scelta, confronto):
    el = [("titolo", "Strategia dell'extra"), ("sep",)]
    for nome, righe in STRATEGIE_KILLER.items():
        el.append(("titolo", f"{'▶ ' if nome == scelta else '  '}{nome}"))
        el += [("nota", "  " + r) for r in righe]
    if not confronto:
        return {"elementi": el + [("sep",), ("nota", "Calcola il piano per vedere il confronto in euro.")], "barra": None}
    a, b = confronto["Mantieni Rata"], confronto["Ricalcola Rata"]
    el += [("sep",), ("riga", " ", "Confronto", ["Mantieni", "Ricalcola"], None, None), ("sep",)]
    for etichetta, chiave in (("Fine", "fine"), ("Numero rate", "rate"), ("Ultima rata piena", "rata"),
                              ("Extra versati", "extra"), ("Interessi", "interessi"),
                              ("Risparmio interessi", "risparmio"), ("Totale versato", "versato")):
        va, vb = a[chiave], b[chiave]
        if chiave not in ("fine", "rate"):
            va, vb = f"{_it(va)} €", f"{_it(vb)} €"
        el.append(("riga", " ", etichetta, [str(va), str(vb)], None, None))
    diff = b["interessi"] - a["interessi"]
    if abs(diff) >= 0.01:
        migliore = "Mantieni Rata" if diff > 0 else "Ricalcola Rata"
        el += [("sep",), ("nota", f"{migliore}: {_it(abs(diff))} € di interessi in meno.")]
    return {"elementi": el, "barra": None}

DOMANDE_FIN = (
    ("Estinguere una parte?", "Con la liquidità che ho conviene estinguere una parte del finanziamento? Quanto, "
                              "lasciando un cuscinetto adeguato in banca?"),
    ("+200 € al mese", "Se verso 200 € in più al mese sulla rata, quando finisco di pagare e quanto risparmio di interessi?"),
    ("Quale per primo?", "Se ho più finanziamenti, quale mi conviene estinguere per primo e perché?"),
    ("Chiudere tutto?", "Potrei estinguere tutto il finanziamento adesso? Cosa mi resterebbe in banca e per quanti mesi di spese?"),
)

def _fin_liquidita(self):
    try:
        import __main__ as _app
        pb = getattr(_app, "PORTAFOGLIO_BANCARIO", None)
        if not pb or not os.path.exists(pb):
            return []
        with open(pb, "r", encoding="utf-8") as fh:
            db = json.load(fh)
        out = []
        for c in (db.get("conti") or []) if isinstance(db, dict) else []:
            try:
                s = float(self._saldo_effettivo(c, db))
            except Exception:
                s = float(c.get("saldo", 0.0) or 0.0)
            out.append((c.get("nome", "?"), bool(c.get("principale")), s))
        return out
    except Exception:
        return []

def _fin_blocco_contabile(self, oggi):
    L, mesi = ["CONTI (saldo attuale):"], {}
    conti = _fin_liquidita(self)
    L += [f"   {n}{' (principale)' if p else ''}: {_it(s)} €" for n, p, s in conti] or ["   nessun conto registrato"]
    try:
        for dt, voci in list(self.spese.items()):
            if isinstance(dt, datetime.datetime):
                dt = dt.date()
            if not isinstance(dt, datetime.date):
                continue
            for v in list(voci):
                tipo, imp = campo(v, "tipo", ""), float(campo(v, "importo", 0.0))
                if tipo not in ("Entrata", "Uscita"):
                    continue
                m = mesi.setdefault((dt.year, dt.month), {"E": 0.0, "U": 0.0, "cat": {}})
                m["E" if tipo == "Entrata" else "U"] += imp
                if tipo == "Uscita":
                    c = campo(v, "categoria", "") or "Senza categoria"
                    m["cat"][c] = m["cat"].get(c, 0.0) + imp
    except Exception:
        pass
    corr = (oggi.year, oggi.month)
    chiusi = sorted(k for k in mesi if k < corr)[-12:]
    if chiusi:
        ent = sum(mesi[k]["E"] for k in chiusi) / len(chiusi)
        usc = sum(mesi[k]["U"] for k in chiusi) / len(chiusi)
        L.append(f"MEDIE sugli ultimi {len(chiusi)} mesi completi: entrate {_it(ent)} € al mese, uscite {_it(usc)} € al mese, "
                 f"avanzo {_it(ent - usc)} € al mese.")
        L.append(f"CUSCINETTO: 3 mesi di spese = {_it(3 * usc)} €, 6 mesi = {_it(6 * usc)} €.")
    L.append("ENTRATE E USCITE MESE PER MESE (l'ultimo mese è quello in corso, incompleto):")
    for k in sorted(mesi)[-13:]:
        top = sorted(mesi[k]["cat"].items(), key=lambda x: -x[1])[:5]
        L.append(f"   {k[1]:02d}/{k[0]}: entrate {_it(mesi[k]['E'])} €, uscite {_it(mesi[k]['U'])} €; maggiori spese: "
                 + ", ".join(f"{c} {_it(i, 0)} €" for c, i in top))
    return L

def _fin_sim(f, base, k, eventi):
    from moduli.finanziamenti import _piano_fin, _data_it as _dit
    nuovo, err = _piano_fin(dict(f, variazioni=list(f.get("variazioni") or []) + eventi))
    if err or not nuovo:
        return None
    p = nuovo[0].get("per", 1)
    rate = [r["rata_base"] for r in nuovo[k:] if r["rata_base"] > 0]
    return (rate[0] / p if rate else 0.0, _dit(nuovo[-1]["data"]), (len(base) - len(nuovo)) * p,
            sum(r["int"] for r in base[k:]) - sum(r["int"] for r in nuovo[k:]))

def _sost_da_piani(ids, oggi, stress_on=False, stress_delta=0.0, stress_anno=1):
    from moduli.finanziamenti import _carica_fin, _status_fin, _eventi_validi, _aggiungi_mesi, _piano_fin
    piani, nomi = [], []
    residuo, pesato, mesi_max = 0.0, 0.0, 0
    for f in _carica_fin():
        if f.get("id") not in ids:
            continue
        nome = f.get("nome", "?")
        res, err = _status_fin(f, oggi)
        if err or not res:
            return None, f"{nome}: {err or 'dati non validi'}"
        st, righe, k = res
        if st["stato"] == "estinto":
            continue
        tasso_ora = float(f["tasso"])
        data_stress = _aggiungi_mesi(oggi, (stress_anno - 1) * 12)
        for e in _eventi_validi(f):
            if e["tipo"] == "tasso" and e["data"] <= (data_stress if stress_on else oggi):
                tasso_ora = e["valore"]
        if stress_on:
            var = list(f.get("variazioni") or [])
            var.append({"data": data_stress.isoformat(), "tipo": "tasso", "valore": tasso_ora + stress_delta,
                        "strategia": "ricalcola"})
            righe, err = _piano_fin(dict(f, variazioni=var))
            if err:
                return None, f"{nome}: {err}"
        piani.append((righe, k, st["periodo"]))
        nomi.append(nome)
        residuo += st["residuo"]
        pesato += st["residuo"] * tasso_ora
        if k < len(righe):
            fine = righe[-1]["data"]
            mesi_max = max(mesi_max, (fine.year - oggi.year) * 12 + fine.month - oggi.month)
    if not piani:
        return None, "Nessun finanziamento attivo tra quelli scelti."
    anni = max(1, -(-mesi_max // 12))
    rate = [sum(righe[k]["rata_base"] / p for righe, k, p in piani if k < len(righe))]
    for y in range(1, anni + 1):
        da, a = _aggiungi_mesi(oggi, (y - 1) * 12), _aggiungi_mesi(oggi, y * 12)
        rate.append(sum(r["rata_base"] for righe, k, _ in piani for r in righe[k:] if da < r["data"] <= a) / 12)
    gia_pagate = sum(righe[k]["rata_base"] / p for righe, k, p in piani if 0 < k < len(righe))
    return {"gia_pagate": gia_pagate, "nomi": nomi, "residuo": residuo, "tasso": pesato / residuo if residuo > 0 else 0.0,
            "anni": anni, "rate": rate}, None

def _fin_blocco_finanziamenti(self, oggi):
    from moduli.finanziamenti import _carica_fin, _status_fin, _eventi_validi
    L = ["FINANZIAMENTI:"]
    attivi = []
    for f in _carica_fin():
        try:
            res, err = _status_fin(f, oggi)
        except Exception:
            continue
        if err or not res:
            L.append(f"   {f.get('nome', '?')}: piano non calcolabile ({err})")
            continue
        st, base, k = res
        tasso_ora = float(f["tasso"])
        for e in _eventi_validi(f):
            if e["tipo"] == "tasso" and e["data"] <= oggi:
                tasso_ora = e["valore"]
        st["tasso_ora"] = tasso_ora
        L.append(f"   {f.get('nome', '?')}: capitale {_it(f['capitale'])} €, tasso iniziale {_it(f['tasso'])} %, in vigore {_it(tasso_ora)} %, "
                 f"inizio {_iso_a_it(f.get('data_inizio'))}, rate {'trimestrali' if st['periodo'] == 3 else 'mensili'}, stato {STATI.get(st['stato'], st['stato'])}, rate {st['rate_pagate']}/"
                 f"{st['rate_tot']}, rata {_it(st['rata_periodo'])} €, residuo {_it(st['residuo'])} €, fine {st['fine']}, "
                 f"interessi ancora da pagare {_it(st['int_restanti'])} €")
        for e in _eventi_validi(f):
            L.append(f"      variazione {e['data'].strftime('%d-%m-%Y')}: {e['tipo']} {_it(e['valore'])} ({e['strategia']})")
        if st["stato"] != "estinto":
            attivi.append((f, st, base, k))
    if not attivi:
        return L + ["   nessun finanziamento attivo"]
    L.append("SIMULAZIONI PRECALCOLATE (estinzione parziale OGGI; 'mantieni rata' = finisce prima, 'ricalcola rata' = stessa "
             "fine e rata più bassa; interessi risparmiati rispetto al piano attuale):")
    for f, st, base, k in attivi[:5]:
        L.append(f"   {f.get('nome', '?')} (tasso in vigore {_it(st['tasso_ora'])} %):")
        res_ = st["residuo"]
        for x in sorted({y for y in (500, 1000, 2000, 5000, 10000, 20000, 50000) if y < res_} | {round(res_, 2)}):
            parti = []
            for strat, nome in (("accorcia", "mantieni rata"), ("ricalcola", "ricalcola rata")):
                if x >= res_ - 0.5 and strat == "ricalcola":
                    continue
                s = _fin_sim(f, base, k, [{"data": oggi.isoformat(), "tipo": "extra", "valore": float(x), "strategia": strat}])
                if s:
                    parti.append(f"{nome}: rata {_it(s[0])} €, fine {s[1]}, {s[2]} mesi prima, risparmio interessi {_it(s[3])} €")
            L.append(f"      {_it(x, 0) if x < res_ else 'estinzione totale ' + _it(x)} €: " + " | ".join(parti))
        for m_ in (100, 200, 300, 500):
            ev = [{"data": base[i]["data"].isoformat(), "tipo": "extra", "valore": float(m_) * base[0].get("per", 1), "strategia": "accorcia"}
                  for i in range(k, len(base))]
            s = _fin_sim(f, base, k, ev)
            if s:
                L.append(f"      versando {m_} € in più ogni mese (rata invariata): fine {s[1]}, {s[2]} mesi prima, "
                         f"risparmio interessi {_it(s[3])} €")
    return L


def _fin_salva_pdf(self, parent, testo, nome_file):
    import __main__ as _app
    file = filedialog.asksaveasfilename(
        defaultextension=".pdf", filetypes=[("PDF", "*.pdf")], initialdir=_app.EXPORT_FILES,
        initialfile=os.path.splitext(nome_file)[0] + ".pdf", title="Salva Report in PDF",
        confirmoverwrite=False, parent=parent)
    if not file:
        return
    if os.path.exists(file) and not self.show_custom_askyesno(
            "Sovrascrivere file?", f"Il file '{os.path.basename(file)}' \nesiste già. Vuoi sovrascriverlo?"):
        return
    try:
        import pymupdf as fitz
        righe = testo.split("\n")
        page_w, page_h, margin = 842, 595, 30
        fs = min(7.0, (page_w - 2 * margin) / (0.61 * max(1, max(len(r) for r in righe))))
        doc = fitz.open()
        page = doc.new_page(width=page_w, height=page_h)
        y = margin
        for riga in righe:
            if y > page_h - margin:
                page = doc.new_page(width=page_w, height=page_h)
                y = margin
            page.insert_text((margin, y), riga, fontname="cour", fontsize=fs)
            y += fs + 2
        doc.save(file)
        doc.close()
        self.show_toast("PDF salvato.")
    except Exception as ex:
        self.show_custom_warning("Errore PDF", str(ex))


_RE_IMPORTA = re.compile(r"\b(carica|importa|inserisci|aggiungi|registra|crea)\b.*\b(mutuo|finanziamento|prestito)\b",
                        re.IGNORECASE | re.DOTALL)

_PROMPT_IMPORTA = """Leggi il documento allegato (contratto, piano di ammortamento o proposta di un mutuo o finanziamento) \
ed estrai i dati. Rispondi SOLO con un oggetto JSON, senza testo prima o dopo e senza Markdown, con queste chiavi:
nome: breve descrizione (es. "Mutuo UniCredit" oppure "Prestito auto Findomestic"), stringa
capitale: importo finanziato iniziale in euro, numero
tasso: TAN annuo in percentuale, numero (es. 2.35)
mesi: durata totale in mesi, numero intero
data_inizio: data della prima rata, formato YYYY-MM-DD
rata: importo della rata mensile in euro, numero
spese: spesa mensile accessoria (assicurazione, incasso rata) in euro, numero
Se un dato non è presente nel documento usa null: non inventare e non calcolare."""


_REGOLE_FIN = """REGOLE DI RISPOSTA:
1. NON usare simboli Markdown (*, #, -, `, []).
2. Usa il minuscolo per il corpo del testo. Usa le MAIUSCOLE esclusivamente per i titoli di sezione, se servono.
3. Scrivi tutti gli importi in formato italiano (virgola come separatore decimale, punto per le migliaia), es. 1.234,56€.
4. Rispondi SOLO sulla base dei dati sopra e dell'eventuale documento allegato. Per estinzioni e versamenti extra usa le SIMULAZIONI PRECALCOLATE: non rifare i piani di
   ammortamento. Se l'importo richiesto non c'è, indica che è una stima tra i valori vicini della tabella.
5. Per dire quanto estinguere considera i saldi dei conti, il cuscinetto in mesi di spese e l'avanzo medio mensile.
6. Spiega la differenza tra mantieni la rata (interessi risparmiati maggiori) e ricalcola la rata (più respiro ogni mese).
7. Nessun consiglio di investimento specifico. Ricorda, quando serve, di verificare con la banca: importo esatto di estinzione,
   penali, ratei, detrazione del 19% sugli interessi del mutuo prima casa che si ridurrebbe.
8. Sii diretto e sintetico (massimo 200 parole)."""


def _fin_chat(self, parent, bg, fg, prima_di=None, corrente=None, importa=None):
    import __main__ as _app
    box = tk.LabelFrame(parent, text=" Chiedi all'IA sui tuoi finanziamenti ", bg=bg, fg=fg, padx=6, pady=4)
    box.pack(side=tk.BOTTOM, fill=tk.X, pady=(8, 0), **({"before": prima_di} if prima_di is not None else {}))
    if not hasattr(self, "_fin_chat_storico"):
        self._fin_chat_storico = []
    cont = tk.Frame(box, bg=bg)
    cont.pack(fill=tk.X)
    sb = ttk.Scrollbar(cont, orient="vertical")
    sb.pack(side=tk.RIGHT, fill=tk.Y)
    area = tk.Text(cont, height=6, wrap="word", font=("Arial", 9), padx=6, pady=4, borderwidth=0, highlightthickness=1,
                   highlightbackground=getattr(self, "COLOR_HIGHLIGHT", "#888888"), state="disabled",
                   bg=getattr(self, "COLOR_WHITE", "#ffffff"), fg=getattr(self, "COLOR_BLACK", "#000000"),
                   yscrollcommand=sb.set)
    area.pack(side=tk.LEFT, fill=tk.X, expand=True)
    sb.config(command=area.yview)
    area.tag_configure("tu", font=("Arial", 9, "bold"), foreground=getattr(self, "COLOR_HIGHLIGHT", "#1565c0"))

    def stampa(testo, tag=None):
        area.config(state="normal")
        area.insert("end", testo + "\n", tag) if tag else area.insert("end", testo + "\n")
        area.config(state="disabled")
        area.see("end")
    if self._fin_chat_storico:
        for t, tag in self._fin_chat_storico:
            stampa(t, tag)
    else:
        stampa("Scegli una domanda qui sotto o scrivi la tua: l'IA usa i tuoi conti, le entrate e le uscite e i piani dei finanziamenti.\n"
               "Hai un contratto o un piano della banca? Con Allega (o il tasto Carica finanziamento) l'IA legge il documento e "
               "precompila il nuovo finanziamento: scrivi «carica finanziamento» (vale per mutui, prestiti e finanziamenti).")

    chips = tk.Frame(box, bg=bg)
    chips.pack(fill=tk.X, pady=(6, 2))
    inp_f = tk.Frame(box, bg=bg)
    inp_f.pack(fill=tk.X, pady=(2, 0))
    bt = tk.Frame(inp_f, bg=bg)
    bt.pack(side=tk.RIGHT, padx=(6, 0))
    entry = tk.Text(inp_f, height=2, wrap="word", font=("Arial", 9), padx=6, pady=3, borderwidth=0, highlightthickness=1,
                    highlightbackground=getattr(self, "COLOR_HIGHLIGHT", "#888888"),
                    bg=getattr(self, "COLOR_WHITE", "#ffffff"), fg=getattr(self, "COLOR_BLACK", "#000000"))
    entry.pack(side=tk.LEFT, fill=tk.X, expand=True)
    riga_st = tk.Frame(box, bg=bg)
    riga_st.pack(fill=tk.X)
    lbl_st = tk.Label(riga_st, text="", bg=bg, fg=fg, anchor="e", font=("Arial", 8, "italic"))
    lbl_st.pack(side=tk.RIGHT)
    lbl_all = tk.Label(riga_st, text="", bg=bg, fg=fg, anchor="w", cursor="hand2", font=("Arial", 8))
    st = {"in_corso": False, "allegato": None}

    def _aggiorna_allegato():
        if st["allegato"]:
            nome, dati, _m = st["allegato"]
            lbl_all.config(text=f"Allegato: {nome} ({max(1, len(dati) // 1024)} KB) - clic per rimuovere")
        else:
            lbl_all.config(text="")

    def allega():
        if st["in_corso"]:
            return
        p = filedialog.askopenfilename(
            parent=box.winfo_toplevel(), title="Allega un documento",
            filetypes=[("Documenti e immagini", "*.pdf *.jpg *.jpeg *.png *.webp"), ("Tutti i file", "*.*")])
        if not p:
            return
        mime = {".pdf": "application/pdf", ".jpg": "image/jpeg", ".jpeg": "image/jpeg",
                ".png": "image/png", ".webp": "image/webp"}.get(os.path.splitext(p)[1].lower())
        if not mime:
            self.show_custom_warning("Formato non supportato", "Puoi allegare PDF, JPG, PNG o WEBP.")
            return
        if os.path.getsize(p) > 10 * 1024 * 1024:
            self.show_custom_warning("File troppo grande", "Il documento supera i 10 MB: allega un file più leggero.")
            return
        with open(p, "rb") as fh:
            st["allegato"] = (os.path.basename(p), fh.read(), mime)
        _aggiorna_allegato()

    _pulsante_fin(self, riga_st, "Allega", allega, "aggiungi").pack(side=tk.LEFT)
    lbl_all.pack(side=tk.LEFT, padx=8)
    lbl_all.bind("<Button-1>", lambda e: (st.update(allegato=None), _aggiorna_allegato()))

    def _importa_dati(domanda):
        nome_f, dati, mime = st["allegato"]
        st["in_corso"] = True
        lbl_st.config(text="Gemini legge il documento...")
        etic = f"\nTU: {domanda}  [allegato: {nome_f}]"
        stampa(etic, "tu")
        self._fin_chat_storico.append((etic, "tu"))

        def _num(v):
            try:
                return float(str(v).replace(",", ".")) if v not in (None, "") else None
            except ValueError:
                return None

        def lavora():
            preset, risp = None, ""
            try:
                client = _app.genai_client.Client(api_key=_app.API_KEY)
                part = _app.genai_client.types.Part.from_bytes(data=dati, mime_type=mime)
                resp = client.models.generate_content(model=_app.GEMINI, contents=[part, _PROMPT_IMPORTA])
                testo = (resp.text or "").strip()
                d = json.loads(testo[testo.find("{"): testo.rfind("}") + 1])
                cap, tas, mesi = _num(d.get("capitale")), _num(d.get("tasso")), _num(d.get("mesi"))
                spese, rata = _num(d.get("spese")), _num(d.get("rata"))
                try:
                    di = datetime.date.fromisoformat(str(d.get("data_inizio"))).strftime("%d-%m-%Y")
                except ValueError:
                    di = ""
                nome = str(d.get("nome") or "").strip()
                if not any((cap, tas, mesi)):
                    risp = "GEMINI: nel documento non ho trovato i dati di un finanziamento (capitale, tasso, durata)."
                else:
                    preset = {k: v for k, v in (
                        ("nome", nome), ("capitale", _it(cap) if cap else ""), ("tasso", _it(tas) if tas else ""),
                        ("mesi", str(int(mesi)) if mesi else ""), ("data_inizio", di),
                        ("spese", _it(spese) if spese else "")) if v}
                    righe = ["GEMINI: ho letto il documento e precompilato il form \"Nuovo finanziamento\": "
                             "controlla i dati e premi Salva."]
                    mancanti = [e for k, e in (("nome", "nome"), ("capitale", "capitale"), ("tasso", "tasso"),
                                               ("mesi", "durata"), ("data_inizio", "data prima rata")) if k not in preset]
                    if mancanti:
                        righe.append("Non ho trovato: " + ", ".join(mancanti) + " (compilali a mano).")
                    if rata:
                        righe.append(f"Rata indicata nel documento: {_it(rata)} €. Dopo il salvataggio confrontala con "
                                     "la rata calcolata dall'app: se differisce, il tasso può essere variabile "
                                     "oppure la rata include altre voci.")
                    risp = "\n".join(righe)
            except Exception as err:
                t = str(err)
                if "RESOURCE_EXHAUSTED" in t or "429" in t:
                    risp = ("GEMINI: quota giornaliera gratuita esaurita: riprova domani." if "PerDay" in t
                            else "GEMINI: troppe richieste in poco tempo: attendi qualche secondo e riprova.")
                else:
                    risp = "GEMINI: non sono riuscito a leggere i dati dal documento.\n" + t

            def fine():
                st["in_corso"] = False
                self._fin_chat_storico.append((risp, None))
                if area.winfo_exists():
                    lbl_st.config(text="")
                    stampa(risp)
                    if preset:
                        importa(False, preset)
            try:
                self.after(0, fine)
            except Exception:
                pass
        threading.Thread(target=lavora, daemon=True).start()
        return "break"

    def invia(domanda=None, _e=None):
        domanda = (domanda or entry.get("1.0", "end")).strip()
        if st["in_corso"]:
            self.show_toast("Attendi la risposta precedente...", duration=1500)
            return "break"
        if not domanda:
            return "break"
        if not getattr(_app, "API_KEY", None):
            self.show_custom_warning("Configurazione AI Necessaria",
                                     "Serve una chiave API Gemini (gratuita): vai in Impostazioni e clicca su 'Ottieni'.")
            return "break"
        if importa and _RE_IMPORTA.search(domanda):
            if not st["allegato"]:
                self.show_custom_warning("Nessun documento",
                                         "Allega prima il contratto o il piano di ammortamento con il pulsante Allega, "
                                         "poi scrivi «carica finanziamento».")
                return "break"
            entry.delete("1.0", "end")
            return _importa_dati(domanda)
        entry.delete("1.0", "end")
        st["in_corso"] = True
        lbl_st.config(text="Gemini sta pensando...")
        etic = "\nTU: " + domanda + (f"  [allegato: {st['allegato'][0]}]" if st["allegato"] else "")
        stampa(etic, "tu")
        self._fin_chat_storico.append((etic, "tu"))
        cron = "\n".join(t for t, _ in self._fin_chat_storico[-9:-1])
        sel = corrente() if corrente else None
        focus = (f"FINANZIAMENTO SELEZIONATO DALL'UTENTE NELL'APP: {sel['nome']}\n"
                 "Se la domanda dice 'questo', 'il finanziamento' o non specifica quale, riferisciti a quello selezionato "
                 "tenendo conto anche degli altri. Se la domanda è un confronto o riguarda tutti i finanziamenti "
                 "('quale per primo', 'tutto', 'in totale'), analizzali tutti.\n\n") if sel else ""
        alleg = st["allegato"]
        doc = (f"DOCUMENTO ALLEGATO DALL'UTENTE ({alleg[0]}): è allegato a questa richiesta. Leggilo e usalo insieme ai dati "
               "dell'app; se le cifre del documento non coincidono con quelle dell'app, segnala quali. Se il documento "
               "non è leggibile o non riguarda finanziamenti o conti, dillo.\n\n") if alleg else ""
        def lavora():
            try:
                oggi = datetime.date.today()
                ctx = "\n".join([f"OGGI È: {oggi.strftime('%d/%m/%Y')}"] + _fin_blocco_contabile(self, oggi)
                                + _fin_blocco_finanziamenti(self, oggi))
                prompt = (f"Sei un assistente esperto di finanza personale integrato nell'app {os.path.basename(_app.PATH_LOCALE)}.\n"
                          f"DATI ESPORTATI DALL'APP:\n{ctx}\n\n"
                          + (f"CONVERSAZIONE PRECEDENTE:\n{cron}\n\n" if cron else "")
                          + doc + focus + f"DOMANDA DELL'UTENTE:\n{domanda}\n\n{_REGOLE_FIN}")
                contents = prompt if not alleg else [
                    _app.genai_client.types.Part.from_bytes(data=alleg[1], mime_type=alleg[2]), prompt]
                client = _app.genai_client.Client(api_key=_app.API_KEY)
                resp = client.models.generate_content(model=_app.GEMINI, contents=contents)
                risp = resp.text or "Nessuna risposta generata."
            except Exception as err:
                t = str(err)
                if "RESOURCE_EXHAUSTED" in t or "429" in t:
                    risp = ("quota giornaliera gratuita di gemini esaurita: riprova domani." if "PerDay"
                            in t else "troppe richieste in poco tempo: attendi qualche secondo e riprova.")
                else:
                    risp = f"ERRORE:\n{t}"

            def fine():
                st["in_corso"] = False
                self._fin_chat_storico.append(("GEMINI: " + risp, None))
                if area.winfo_exists():
                    lbl_st.config(text="")
                    stampa("GEMINI: " + risp)
            try:
                self.after(0, fine)
            except Exception:
                pass
        threading.Thread(target=lavora, daemon=True).start()
        return "break"

    def nuova():
        self._fin_chat_storico.clear()
        area.config(state="normal")
        area.delete("1.0", "end")
        area.config(state="disabled")
        st["allegato"] = None
        _aggiorna_allegato()
    for i, (etichetta, domanda) in enumerate(DOMANDE_FIN):
        lb = tk.Label(chips, text=etichetta, bg=getattr(self, "COLOR_WIDGET_BG", bg), fg=fg, cursor="hand2",
                      font=("Arial", 8), padx=6, pady=3)
        lb.grid(row=0, column=i, sticky="ew", padx=2, pady=2)
        lb.bind("<Button-1>", lambda e, q=domanda: invia(q))
    def _chip_importa(_e=None):
        if not st["allegato"]:
            allega()
        if st["allegato"]:
            invia("carica finanziamento")
    lb_imp = tk.Label(chips, text="Carica finanziamento da file", bg=getattr(self, "COLOR_WIDGET_BG", bg), fg=fg, cursor="hand2",
                      font=("Arial", 8, "bold"), padx=6, pady=3)
    lb_imp.grid(row=0, column=len(DOMANDE_FIN), sticky="ew", padx=2, pady=2)
    lb_imp.bind("<Button-1>", _chip_importa)
    chips.columnconfigure(tuple(range(len(DOMANDE_FIN) + 1)), weight=1)
    _pulsante_fin(self, bt, "Chiedi", invia, "info").pack(side=tk.TOP)
    _pulsante_fin(self, bt, "Nuova", nuova, "delete").pack(side=tk.TOP, pady=(2, 0))
    entry.bind("<Return>", lambda e: invia())
    entry.bind("<Shift-Return>", lambda e: None)
    return box

def crea_tab_finanziamenti(self, notebook, indice=None):
    bg = self.COLOR_TOPLEVEL
    fg = self.TEXT_COLOR
    frame = ttk.Frame(notebook, padding=8)
    img = self.icone_gui.get("home") if getattr(self, "icone_gui", None) else None
    kw = {"image": img, "text": "  I miei finanziamenti  ", "compound": "left"} if img \
        else {"text": "I miei finanziamenti"}
    if indice is None:
        notebook.add(frame, **kw)
    else:
        notebook.insert(indice, frame, **kw)

    stato = {"dati": [], "sel": None}

    corpo = tk.Frame(frame, bg=bg)
    corpo.pack(fill=tk.BOTH, expand=True)
    sx = tk.Frame(corpo, bg=bg, width=470)
    sx.pack(side=tk.LEFT, fill=tk.Y, padx=(0, 10))
    sx.pack_propagate(False)
    dx = tk.Frame(corpo, bg=bg)
    dx.pack(side=tk.LEFT, fill=tk.BOTH, expand=True)

    cols = ("nome", "residuo", "rata", "pagate", "fine")
    wrap_tv = tk.Frame(sx, bg=bg)
    wrap_tv.pack(fill=tk.BOTH, expand=True)
    tv = ttk.Treeview(wrap_tv, columns=cols, show="headings", height=10, selectmode="browse")
    for c, t, w, a in (("nome", "Finanziamento", 115, "w"), ("residuo", "Residuo", 90, "e"),
                       ("rata", "Rata", 75, "e"), ("pagate", "Rate", 70, "center"),
                       ("fine", "Fine", 92, "center")):
        tv.heading(c, text=t)
        tv.column(c, width=w, anchor=a, stretch=(c == "nome"))
    tv.tag_configure("estinto", foreground="gray")
    tv.tag_configure("errore", foreground="#c62828")
    sb_tv = ttk.Scrollbar(wrap_tv, orient="vertical", command=tv.yview)
    tv.configure(yscrollcommand=sb_tv.set)
    tv.pack(side=tk.LEFT, fill=tk.BOTH, expand=True)
    sb_tv.pack(side=tk.LEFT, fill=tk.Y)

    lbl_tot = tk.Label(sx, bg=bg, fg=fg, justify="left", anchor="w", font=("Arial", 9, "bold"),
                       wraplength=450)
    lbl_tot.pack(fill=tk.X, pady=(6, 4))
    barra = tk.Frame(sx, bg=bg)
    barra.pack(fill=tk.X)

    nb = ttk.Notebook(dx)
    nb.pack(fill=tk.BOTH, expand=True)

    f_stato = tk.Frame(nb, bg=bg, padx=10, pady=10)
    nb.add(f_stato, text="Stato")
    lbl_stato = tk.Label(f_stato, bg=bg, fg=fg, justify="left", anchor="nw", font=("Arial", 10))
    lbl_stato.pack(fill=tk.BOTH, expand=True)
    cv_prog = tk.Canvas(f_stato, bg=bg, height=22, highlightthickness=0)
    cv_prog.pack(fill=tk.X, before=lbl_stato, pady=(0, 8))

    f_proj = tk.Frame(nb, bg=bg, padx=6, pady=6)
    nb.add(f_proj, text="Proiezione")
    cv_proj_sel = tk.Canvas(f_proj, bg=bg, height=140, highlightthickness=0)
    cv_proj_sel.pack(fill=tk.X, pady=(0, 8))
    cv_proj_tot = tk.Canvas(f_proj, bg=bg, height=140, highlightthickness=0)
    cv_proj_tot.pack(fill=tk.X)
    grafici = {"pct": None, "sel": None}
    BLU, VERDE = "#3d7fd4", "#3a9068"

    def _ridisegna_grafici(*_):
        sfondo = getattr(self, "COLOR_WIDGET_BG", bg)
        _disegna_avanzamento(cv_prog, grafici["pct"], VERDE, sfondo, fg)
        f = _corrente()
        nome = f["nome"] if f else ""
        _disegna_proiezione(self, cv_proj_sel, grafici["sel"], BLU, fg,
                            f"Debito residuo anno per anno - {nome}" if nome else "Debito residuo anno per anno")
        _disegna_proiezione(self, cv_proj_tot, stato.get("serie"), BLU, fg,
                            "Debito totale (tutti i finanziamenti attivi)",
                            [(x["nome"], x["proiezione"]) for x in stato["dati"]
                             if x.get("proiezione") and x["status"]["stato"] != "estinto"])
    for _cv in (cv_prog, cv_proj_sel, cv_proj_tot):
        _cv.bind("<Configure>", _ridisegna_grafici)

    def _tree(parent, colonne):
        wrap = tk.Frame(parent, bg=bg)
        wrap.pack(fill=tk.BOTH, expand=True)
        t = ttk.Treeview(wrap, columns=[c[0] for c in colonne], show="headings")
        for c, tit, w, a in colonne:
            t.heading(c, text=tit)
            t.column(c, width=w, anchor=a)
        sb = ttk.Scrollbar(wrap, orient="vertical", command=t.yview)
        t.configure(yscrollcommand=sb.set)
        t.pack(side=tk.LEFT, fill=tk.BOTH, expand=True)
        sb.pack(side=tk.LEFT, fill=tk.Y)
        return t

    f_piano = tk.Frame(nb, bg=bg, padx=4, pady=4)
    nb.add(f_piano, text="Piano")
    tv_piano = _tree(f_piano, (("n", "N°", 40, "center"), ("data", "Data", 90, "center"),
                               ("rata", "Rata", 90, "e"), ("cap", "Capitale", 90, "e"),
                               ("int", "Interessi", 90, "e"), ("res", "Residuo", 100, "e"),
                               ("esp", "Esportata", 100, "center")))
    tv_piano.tag_configure("pagata", foreground="gray")
    tv_piano.tag_configure("riallinea", foreground="#e65100")
    tv_piano.tag_configure("cambio", background="#fff9c4", foreground="#000000")
    tv_piano.tag_configure("extra", background="#e1f5fe", foreground="#000000")

    barra_sel = tk.Frame(f_piano, bg=bg)
    tk.Label(barra_sel, text="Seleziona:", bg=bg, fg=fg, font=("Arial", 8)).pack(side=tk.LEFT)
    for _t, _cmd in (("tutte", lambda e=None: tv_piano.selection_set(tv_piano.get_children())),
                     ("nessuna", lambda e=None: tv_piano.selection_remove(tv_piano.get_children()))):
        _l = tk.Label(barra_sel, text=_t, bg=bg, fg=fg, cursor="hand2", font=("Arial", 8, "underline"))
        _l.pack(side=tk.LEFT, padx=(6, 0))
        _l.bind("<Button-1>", _cmd)

    barra_piano = tk.Frame(f_piano, bg=bg)
    barra_piano.pack(side=tk.BOTTOM, fill=tk.X, pady=(2, 0), before=tv_piano.master)
    barra_sel.pack(side=tk.BOTTOM, fill=tk.X, pady=(4, 0), before=tv_piano.master)

    f_var = tk.Frame(nb, bg=bg, padx=4, pady=4)
    nb.add(f_var, text="Variazioni")
    tv_var = _tree(f_var, (("data", "Data", 90, "center"), ("tipo", "Variazione", 230, "w"),
                           ("valore", "Valore", 90, "e"), ("strat", "Modalità", 220, "w")))
    barra_var = tk.Frame(f_var, bg=bg)
    barra_var.pack(fill=tk.X, pady=(6, 0))

    f_crono = tk.Frame(nb, bg=bg, padx=4, pady=4)
    nb.add(f_crono, text="Cronostoria")
    tv_crono = _tree(f_crono, (("data", "Data", 90, "center"), ("evento", "Evento", 210, "w"),
                               ("prima", "Rata prima", 85, "e"), ("dopo", "Rata dopo", 85, "e"),
                               ("debito", "Debito", 95, "e"), ("fine", "Nuova fine", 85, "center"),
                               ("int", "Interessi tot.", 95, "e")))

    def _corrente():
        i = stato["sel"]
        return stato["dati"][i] if i is not None and 0 <= i < len(stato["dati"]) else None

    def _msg(titolo, testo):
        self.show_custom_warning(titolo, testo)

    def _svuota_dettaglio():
        lbl_stato.config(text="Seleziona un finanziamento dall'elenco oppure creane uno nuovo.")
        grafici.update(pct=None, sel=None)
        for t in (tv_piano, tv_var, tv_crono):
            t.delete(*t.get_children())

    def _descr_var(e):
        t = e.get("tipo")
        v = e.get("valore", 0)
        if t in ("extra", "rata"):
            val = f"{_it(v)} €"
        elif t == "tasso":
            val = f"{_it(v)} %"
        else:
            val = f"{round(v * 12)} mesi"
        strat = STRATEGIE_VAR.get(e.get("strategia"), "") if t == "extra" else ""
        return ETICHETTE_VAR.get(t, t), val, strat

    def _mostra_dettaglio(*_):
        sel = tv.selection()
        stato["sel"] = tv.index(sel[0]) if sel else None
        f = _corrente()
        if not f:
            _svuota_dettaglio()
            return
        if f.get("errore"):
            _svuota_dettaglio()
            lbl_stato.config(text=f"⚠ {f['errore']}")
        else:
            s = f["status"]
            tipo_rata = "trimestrale" if s.get("periodo") == 3 else "mensile"
            righe = [
                f"{f['nome']}",
                f"Stato: {STATI.get(s['stato'], s['stato'])}  -  Periodicità: {tipo_rata.capitalize()}  -  Rate: {s['rate_tot']} totali, "
                f"{s['rate_pagate']} pagate, {s['rate_rimaste']} da pagare",
                f"Capitale: {_it(f['capitale'])} €   Tasso: {_it(f['tasso'])} %   Inizio: {_iso_a_it(f['data_inizio'])}   "
                f"Fine prevista: {s['fine']}",
                f"Rimborsato: {_it(s['rimborsato'])} € ({_it(s['pct'], 1)} %)   Residuo: {_it(s['residuo'])} €",
                f"Rata {tipo_rata}: {_it(s['rata_periodo'])} €",
                f"Interessi pagati: {_it(s['int_pagati'])} €   restanti: {_it(s['int_restanti'])} €   "
                f"totali: {_it(s['int_totali'])} €",
                f"Costo totale (rate): {_it(s['costo_totale'])} €",
            ]
            if s.get("prossima_data"):
                g = s.get("giorni_prossima")
                quando = "oggi" if g == 0 else (f"tra {g} giorni" if g and g > 0 else f"{abs(g or 0)} giorni fa")
                righe.append(f"Prossima rata: {s['prossima_data']} ({quando}) - {_it(s['prossima_importo'])} €")
            if "risparmio_int" in s:
                m = s["mesi_diff"]
                verso = "in meno" if s["risparmio_int"] >= -0.005 else "in più"
                durata = f"{abs(m)} mesi {'prima' if m > 0 else 'dopo'}" if m else "durata invariata"
                righe.append(f"Effetto delle variazioni: interessi {_it(abs(s['risparmio_int']))} € {verso}, "
                             f"{durata} (senza variazioni: fine {s['base_fine']})")
            lbl_stato.config(text="\n".join(righe))
            grafici.update(pct=s["pct"], sel=f.get("proiezione"))
        tv_piano.delete(*tv_piano.get_children())
        for r in f.get("piano", []):
            tags = ("pagata",) if r["pagata"] else ()
            if r.get("extra"):
                tags = tags + ("extra",)
            elif r.get("cambio"):
                tags = tags + ("cambio",)
            esp_txt = "Sì" if r.get("esportata") else ("No" if r["pagata"] else "-")
            if r.get("riallinea"):
                esp_txt = "Da riallineare"
                tags = tags + ("riallinea",)
            tv_piano.insert("", "end", iid=str(r["n"]), tags=tags,
                            values=(r["n"], r["data"], _it(r["rata"]), _it(r["cap"]),
                                    _it(r["int"]), _it(r["residuo"]), esp_txt))
        tv_var.delete(*tv_var.get_children())
        for i, e in enumerate(f.get("variazioni", [])):
            t, v, st = _descr_var(e)
            tv_var.insert("", "end", iid=str(i), values=(_iso_a_it(e.get("data")), t, v, st))
        tv_crono.delete(*tv_crono.get_children())
        for c in f.get("crono", []):
            d = _descr_var(c)
            ev = "Inizio" if c.get("titolo") == "Inizio" else f"{d[0]}: {d[1]}"
            tv_crono.insert("", "end", values=(c["data"], ev,
                                               _it(c["rata_prima"]) if c.get("rata_prima") is not None else "-",
                                               _it(c["rata_dopo"]), _it(c["debito"]), c["fine"], _it(c["int_totali"])))
        _ridisegna_grafici()

    def aggiorna(seleziona_id=None):
        res = _fin_elenco(self)
        stato["dati"] = res["finanziamenti"]
        stato["serie"] = res["serie"]
        tv.delete(*tv.get_children())
        pos = None
        for i, f in enumerate(stato["dati"]):
            if f.get("errore"):
                tv.insert("", "end", tags=("errore",), values=(f["nome"], "errore", "", "", ""))
            else:
                s = f["status"]
                tv.insert("", "end", tags=("estinto",) if s["stato"] == "estinto" else (),
                          values=(f["nome"], _it(s["residuo"]) + " €", _it(s["rata_periodo"]),
                                  f"{s['rate_pagate']}/{s['rate_tot']}", s["fine"]))
            if seleziona_id and f.get("id") == seleziona_id:
                pos = i
        t = res["totali"]
        testo = (f"Attivi: {t['n_attivi']}   Estinti: {t['n_estinti']}\n"
                 f"Debito residuo: {_it(t['residuo'])} €   Rate al mese: {_it(t['rata_mensile'])} €\n"
                 f"Interessi ancora da pagare: {_it(t['int_restanti'])} €")
        if t.get("pct_entrate") is not None:
            testo += f"\nLe rate pesano il {_it(t['pct_entrate'], 1)} % sulle entrate medie mensili"
        lbl_tot.config(text=testo)
        items = tv.get_children()
        if items:
            tv.selection_set(items[pos if pos is not None else 0])
            tv.focus(items[pos if pos is not None else 0])
        _mostra_dettaglio()

    def _dialogo(titolo, campi, su_ok, dimensioni="380x"):
        win = tk.Toplevel(frame, bg=bg)
        win.title(titolo)
        win.transient(frame.winfo_toplevel())
        win.resizable(False, False)
        vars_ = {}
        griglia = tk.Frame(win, bg=bg, padx=14, pady=12)
        griglia.pack()
        for r, (chiave, etich, tipo, valore, opzioni) in enumerate(campi):
            tk.Label(griglia, text=etich, bg=bg, fg=fg, anchor="w").grid(row=r, column=0, sticky="w", pady=3)
            v = tk.StringVar(value=valore)
            vars_[chiave] = v
            if tipo == "combo":
                w = ttk.Combobox(griglia, textvariable=v, values=opzioni, state="readonly", width=34,
                                 style="Border.TCombobox")
            elif tipo == "data":
                w = tk.Frame(griglia, bg=bg)
                ent = ttk.Entry(w, textvariable=v, width=14)
                ent.pack(side=tk.LEFT)
                img_cal = self.icone_gui.get("calendario")
                b_cal = tk.Label(w, image=img_cal, bg=bg, cursor="hand2", padx=2)
                if img_cal is None:
                    b_cal.config(text="📅")
                else:
                    b_cal.image = img_cal
                b_cal.pack(side=tk.LEFT, padx=(6, 0))

                def _apri_cal(_e=None, ent=ent, v=v):
                    self.mostra_calendario_popup(ent, v)
                    try:
                        pc = getattr(self, "popup_calendario", None)
                        if pc is not None and pc.winfo_exists():
                            pc.attributes("-topmost", True)
                            pc.lift()
                    except tk.TclError:
                        pass
                b_cal.bind("<Button-1>", _apri_cal)
            else:
                w = ttk.Entry(griglia, textvariable=v, width=36)
            w.grid(row=r, column=1, padx=(10, 0), pady=3, sticky="w")
            vars_[chiave + "_w"] = w
        err = tk.Label(win, bg=bg, fg="#c62828", wraplength=380, justify="left")
        err.pack(padx=14)
        bt = tk.Frame(win, bg=bg, pady=10)
        bt.pack()

        def conferma(*_):
            msg = su_ok({k: v.get() for k, v in vars_.items() if not k.endswith("_w")})
            if msg:
                err.config(text=msg)
            else:
                win.destroy()
        _pulsante_fin(self, bt, "Salva", conferma, "salva").pack(side=tk.LEFT, padx=6)
        _pulsante_fin(self, bt, "Annulla", win.destroy, "chiudi").pack(side=tk.LEFT, padx=6)
        win.bind("<Return>", conferma)
        win.bind("<Escape>", lambda e: win.destroy())
        win.update_idletasks()
        top = frame.winfo_toplevel()
        x = top.winfo_rootx() + (top.winfo_width() - win.winfo_width()) // 2
        y = top.winfo_rooty() + (top.winfo_height() - win.winfo_height()) // 2
        win.geometry(f"+{max(x, 0)}+{max(y, 0)}")
        return win

    def nuovo(modifica=False, preset=None):
        f = _corrente() if modifica else None
        if modifica and not f:
            return
        oggi = datetime.date.today().strftime("%d-%m-%Y")
        pre = preset or {}
        campi = [
            ("nome", "Nome", "entry", f["nome"] if f else pre.get("nome", ""), None),
            ("capitale", "Capitale (€)", "entry", _it(f["capitale"]) if f else pre.get("capitale", ""), None),
            ("tasso", "Tasso annuo (%)", "entry", _it(f["tasso"]) if f else pre.get("tasso", ""), None),
            ("mesi", "Durata (mesi)", "entry", str(f["mesi"]) if f else pre.get("mesi", ""), None),
            ("periodo", "Periodicità delle rate", "combo", "Trimestrale" if f and f.get("periodo") == 3 else "Mensile",
             ["Mensile", "Trimestrale"]),
            ("data_inizio", "Data prima rata", "data", _iso_a_it(f["data_inizio"]) if f else pre.get("data_inizio", oggi), None),
            ("rata", "Rata fissa (€ per rata, vuoto = automatica)", "entry",
             _it(f["rata_fissa"]) if f and f.get("rata_fissa") else "", None),
            ("spese", "Spese mensili (€)", "entry", _it(f["spese"]) if f and f.get("spese") else pre.get("spese", ""), None),
            ("conto", "Conto (per esportazione rate)", "combo", (f.get("conto") if f else "") or "(nessuno)",
             ["(nessuno)"] + _fin_conti()),
        ]

        def ok(v):
            iso = _data_iso(v["data_inizio"])
            if not iso:
                return "Data della prima rata non valida."
            d = dict(v, data_inizio=iso, id=f["id"] if f else "")
            esito, codice = _fin_salva(d)
            if codice != 200:
                return esito.get("errore", "Dati non validi.")
            aggiorna(esito["id"])
            return None
        _dialogo("Modifica finanziamento" if f else "Nuovo finanziamento", campi, ok)

    def elimina():
        f = _corrente()
        if not f:
            return
        if not self.show_custom_askyesno("Elimina finanziamento",
                                         f"Eliminare «{f['nome']}» e tutte le sue variazioni?"):
            return
        n_esp = sum(1 for r in f.get("piano", []) if r.get("esportata"))
        if n_esp and self.show_custom_askyesno("Elimina finanziamento",
                f"Eliminare dalle spese anche le {n_esp} rate già esportate?"):
            _fin_elimina_esportate(self, {"id": f["id"]})
        esito, codice = _fin_elimina({"id": f["id"]})
        if codice != 200:
            _msg("Errore", esito.get("errore", "Impossibile eliminare."))
        aggiorna()

    def modifica_variazione():
        sel = tv_var.selection()
        if _corrente() and sel:
            nuova_variazione(int(sel[0]))

    def nuova_variazione(indice=None):
        f = _corrente()
        if not f or f.get("errore"):
            return
        nomi_tipo = [ETICHETTE_VAR[k] for k in TIPI_VAR]
        nomi_strat = list(STRATEGIE_VAR.values())
        campi = [
            ("data", "Data variazione", "data", datetime.date.today().strftime("%d-%m-%Y"), None),
            ("tipo", "Variazione", "combo", nomi_tipo[0], nomi_tipo),
            ("valore", "Valore", "entry", "", None),
            ("strategia", "Dopo il versamento extra", "combo", nomi_strat[0], nomi_strat),
        ]

        if indice is not None:
            e = f["variazioni"][indice]
            valore = float(e["valore"])
            if e["tipo"] in ("durata", "prolunga"):
                testo_valore = str(int(round(valore * 12)))
            else:
                testo_valore = f"{valore:.2f}".replace(".", ",")
            attuali = {"data": _iso_a_it(e["data"]), "tipo": ETICHETTE_VAR[e["tipo"]], "valore": testo_valore,
                       "strategia": STRATEGIE_VAR.get(e.get("strategia"), nomi_strat[0])}
            campi = [(c, et, t, attuali[c], op) for c, et, t, _v, op in campi]

        def ok(v):
            iso = _data_iso(v["data"])
            if not iso:
                return "Data della variazione non valida."
            tipo = next(k for k in TIPI_VAR if ETICHETTE_VAR[k] == v["tipo"])
            strat = next(k for k, t in STRATEGIE_VAR.items() if t == v["strategia"])
            esito, codice = _fin_var_aggiungi({"id": f["id"], "data": iso, "tipo": tipo,
                                                   "valore": v["valore"], "strategia": strat, "indice": indice})
            if codice != 200:
                return esito.get("errore", "Variazione non valida.")
            aggiorna(f["id"])
            nb.select(f_var)
            return None
        _dialogo("Nuova variazione" if indice is None else "Modifica variazione", campi, ok)

    def elimina_variazione():
        f = _corrente()
        sel = tv_var.selection()
        if not f or not sel:
            return
        esito, codice = _fin_var_elimina({"id": f["id"], "indice": sel[0]})
        if codice != 200:
            _msg("Errore", esito.get("errore", "Impossibile eliminare la variazione."))
        aggiorna(f["id"])

    def esporta_rate(tutte):
        f = _corrente()
        if not f or f.get("errore"):
            return
        sel = [int(i) for i in tv_piano.selection()]
        if not tutte and not sel:
            _msg("Esporta rate", "Seleziona almeno una rata nel piano.")
            return
        esito, codice = _fin_esporta(self, {"id": f["id"], "numeri": sel, "tutte": tutte})
        if codice != 200:
            _msg("Esporta rate", esito.get("errore", "Impossibile esportare le rate."))
            return
        aggiorna(f["id"])
        self.show_toast(f"{esito['n']} rate esportate nelle spese ({_it(esito['totale'])} €).")

    def riallinea_rate():
        f = _corrente()
        if not f or f.get("errore"):
            return
        aggiorna(f["id"])
        f = _corrente()
        if not f or f.get("errore"):
            return
        n = sum(1 for r in f.get("piano", []) if r.get("riallinea"))
        if not n and not f.get("orfane"):
            _msg("Riallinea esportate", "Le rate esportate sono già allineate al piano.")
            return
        if n and not self.show_custom_askyesno("Riallinea esportate",
                f"Aggiornare {n} spese già esportate (importo, data, descrizione e conto) in base al piano attuale?"):
            return
        esito, codice = _fin_riallinea(self, {"id": f["id"]})
        if codice != 200:
            _msg("Riallinea esportate", esito.get("errore", "Impossibile riallineare."))
            return
        aggiorna(f["id"])
        if esito["n"]:
            self.show_toast(f"{esito['n']} spese riallineate al piano.")
        if esito["orfane"]:
            _msg("Riallinea esportate",
                 f"{esito['orfane']} rate esportate non esistono più nel piano attuale: "
                 "le relative spese vanno eliminate a mano.")

    def elimina_rate():
        f = _corrente()
        if not f or f.get("errore"):
            return
        aggiorna(f["id"])
        f = _corrente()
        if not f or f.get("errore"):
            return
        sel = [int(i) for i in tv_piano.selection()]
        esportate = [r["n"] for r in f.get("piano", []) if r.get("esportata")]
        scelte = [n for n in sel if n in esportate] if sel else esportate
        if not scelte:
            _msg("Elimina esportate", "Nessuna rata esportata tra quelle scelte.")
            return
        quali = "le rate selezionate" if sel else "tutte le rate esportate"
        if not self.show_custom_askyesno("Elimina esportate",
                f"Eliminare dalle spese {len(scelte)} rate esportate ({quali})?\nL'operazione non si può annullare."):
            return
        esito, codice = _fin_elimina_esportate(self, {"id": f["id"], "numeri": scelte})
        if codice != 200:
            _msg("Elimina esportate", esito.get("errore", "Impossibile eliminare."))
            return
        aggiorna(f["id"])
        self.show_toast(f"{esito['spese']} spese eliminate.")

    def smarca_rate():
        f = _corrente()
        if not f or f.get("errore"):
            return
        sel = [int(i) for i in tv_piano.selection()]
        esito, codice = _fin_smarca(self, {"id": f["id"], "numeri": sel})
        if codice != 200:
            _msg("Smarca esportate", esito.get("errore", "Impossibile smarcare."))
            return
        aggiorna(f["id"])
        self.show_toast(f"{esito['n']} rate smarcate come non esportate.")

    def _bottone(parent, testo, cmd, icona, px=6):
        b = _pulsante_fin(self, parent, testo, cmd, icona)
        b.pack(side=tk.LEFT, padx=(0, px))
        return b

    _bottone(barra, "Nuovo", lambda: nuovo(False), "aggiungi")
    _bottone(barra, "Modifica", lambda: nuovo(True), "modifica")
    _bottone(barra, "Elimina", elimina, "delete")
    _fin_chat(self, dx, bg, fg, prima_di=nb, corrente=_corrente, importa=nuovo)
    _bottone(barra_piano, "Esporta selezionate", lambda: esporta_rate(False), "archivia", 2)
    _bottone(barra_piano, "Esporta pagate", lambda: esporta_rate(True), "archivia", 2)
    _bottone(barra_piano, "Riallinea esportate", riallinea_rate, "sync", 2)
    _bottone(barra_piano, "Smarca esportate", smarca_rate, "reset", 2)
    _bottone(barra_piano, "Elimina esportate", elimina_rate, "delete", 2)
    _bottone(barra_var, "Aggiungi variazione", nuova_variazione, "aggiungi")
    _bottone(barra_var, "Modifica variazione", modifica_variazione, "modifica")
    _bottone(barra_var, "Elimina variazione", elimina_variazione, "delete")

    def testo_report():
        f = _corrente()
        if not f:
            return None
        L = 117
        sep, sep2 = "═" * L, "─" * L
        out = [sep, f"{'REPORT FINANZIARIO - I MIEI FINANZIAMENTI':^{L}}", sep, ""]
        out.append("RIEPILOGO FINANZIAMENTI")
        out.append(sep2)
        out.append(f"{'Finanziamento':<32} | {'Residuo (€)':>14} | {'Rata (€)':>12} | {'Rate':>9} | {'Fine':>10} | Stato")
        out.append(sep2)
        for x in stato["dati"]:
            if x.get("errore"):
                out.append(f"{x['nome'][:32]:<32} | {x['errore']}")
                continue
            s = x["status"]
            out.append(f"{x['nome'][:32]:<32} | {_it(s['residuo']):>14} | {_it(s['rata_periodo']):>12} | "
                       f"{str(s['rate_pagate']) + '/' + str(s['rate_tot']):>9} | {s['fine']:>10} | "
                       f"{STATI.get(s['stato'], s['stato'])}")
        out.append(sep2)
        out.append("")
        out.append(f"DETTAGLIO: {f['nome'].upper()}")
        out.append(sep2)
        if f.get("errore"):
            out.append(f"⚠ {f['errore']}")
            return "\n".join(out) + "\n"
        s = f["status"]
        coppie = [
            ("Capitale", f"{_it(f['capitale'])} €"),
            ("Tasso annuo", f"{_it(f['tasso'])} %"),
            ("Data prima rata", _iso_a_it(f["data_inizio"])),
            ("Fine prevista", s["fine"]),
            ("Periodicità rate", "Trimestrale" if s.get("periodo") == 3 else "Mensile"),
            ("Rate totali", f"{s['rate_tot']}"),
            ("Rate pagate", f"{s['rate_pagate']}"),
            ("Rate da pagare", f"{s['rate_rimaste']}"),
            ("Rimborsato", f"{_it(s['rimborsato'])} € ({_it(s['pct'], 1)} %)"),
            ("Debito residuo", f"{_it(s['residuo'])} €"),
            ("Rata trimestrale" if s.get("periodo") == 3 else "Rata mensile", f"{_it(s['rata_periodo'])} €"),
            ("Interessi pagati", f"{_it(s['int_pagati'])} €"),
            ("Interessi restanti", f"{_it(s['int_restanti'])} €"),
            ("Interessi totali", f"{_it(s['int_totali'])} €"),
            ("Costo totale (rate)", f"{_it(s['costo_totale'])} €"),
        ]
        if s.get("prossima_data"):
            coppie.append(("Prossima rata", f"{s['prossima_data']} - {_it(s['prossima_importo'])} €"))
        if "risparmio_int" in s:
            m = s["mesi_diff"]
            verso = "in meno" if s["risparmio_int"] >= -0.005 else "in più"
            durata = f"{abs(m)} mesi {'prima' if m > 0 else 'dopo'}" if m else "durata invariata"
            coppie.append(("Effetto variazioni", f"interessi {_it(abs(s['risparmio_int']))} € {verso}, {durata}"))
        for k, v in coppie:
            out.append(f" > {k + ':':<26} {v}")
        if f.get("variazioni"):
            out += ["", "VARIAZIONI", sep2]
            for e in f["variazioni"]:
                t, v, st = _descr_var(e)
                out.append(f" {_iso_a_it(e.get('data'))}  {t:<38} {v:>14}  {st}")
        if f.get("crono"):
            out += ["", "CRONOSTORIA", sep2,
                    f"{'Data':<11} | {'Evento':<52} | {'Rata prima':>11} | {'Rata dopo':>11} | {'Debito (€)':>14} | {'Nuova fine':>10}",
                    sep2]
            for cr in f["crono"]:
                d = _descr_var(cr)
                ev = "Inizio" if cr.get("titolo") == "Inizio" else f"{d[0]}: {d[1]}"
                prima = _it(cr["rata_prima"]) if cr.get("rata_prima") is not None else "-"
                out.append(f"{cr['data']:<11} | {ev[:52]:<52} | {prima:>11} | {_it(cr['rata_dopo']):>11} | "
                           f"{_it(cr['debito']):>14} | {cr['fine']:>10}")
        out += ["", "PIANO DI AMMORTAMENTO", sep2,
                f"{'N°':>4} | {'Data':<10} | {'Rata (€)':>12} | {'Capitale (€)':>14} | {'Interessi (€)':>14} | {'Residuo (€)':>15} |",
                sep2]
        for r in f["piano"]:
            segno = "pagata" if r["pagata"] else ("extra" if r.get("extra") else "")
            out.append(f"{r['n']:>4} | {r['data']:<10} | {_it(r['rata']):>12} | {_it(r['cap']):>14} | "
                       f"{_it(r['int']):>14} | {_it(r['residuo']):>15} | {segno}")
        out.append(sep)
        out.append("")
        out.append(f"Report generato il: {datetime.datetime.now().strftime('%d/%m/%Y %H:%M:%S')}")
        return "\n".join(out) + "\n"

    frame.testo_report = testo_report
    tv.bind("<<TreeviewSelect>>", _mostra_dettaglio)
    tv.bind("<Double-1>", lambda e: nuovo(True) if tv.identify_row(e.y) else None)
    tv.bind("<Delete>", lambda e: elimina())
    tv_var.bind("<Double-1>", lambda e: modifica_variazione() if tv_var.identify_row(e.y) else None)
    tv_var.bind("<Delete>", lambda e: elimina_variazione())

    frame.aggiorna = aggiorna
    aggiorna()
    frame.colonna_sx = sx
    return frame

def calcolo_mutuo_prestito(self):
    _w = getattr(self, '_win_finanziamenti', None)
    try:
        if _w is not None and _w.winfo_exists():
            _w.deiconify(); _w.lift(); _w.focus_force()
            return
    except Exception:
        pass
    import __main__ as _app
    EXPORT_FILES = _app.EXPORT_FILES
    def popola_piano(tree_widget, capitale_iniziale, anni, mesi, rata_base, spese_mensili, tasso_mensile, title_label, ammortamento_extra=0, costi_iniziali=0):
        import datetime
        oggi = datetime.date.today()
        if capitale_iniziale is None or anni is None or mesi is None:
            for row in tree_widget.get_children():
                tree_widget.delete(row)
            title_label.config(text="Nessun dato disponibile")
            return
        for row in tree_widget.get_children():
            tree_widget.delete(row)
        debito_res = capitale_iniziale
        if ammortamento_extra > 0:
            debito_res -= ammortamento_extra
            tree_widget.insert("", "end", values=(
                "Ammortamento Extra",
                f"{_fmt_it(ammortamento_extra)} €",
                f"{_fmt_it(ammortamento_extra)} €",
                "0,00 €",
                f"{_fmt_it(debito_res)} €"
            ), tags=('extra_row',))
            tree_widget.tag_configure('extra_row', background='#e1f5fe')
        capitale_res_dopo_extra = debito_res
        try:
            if tasso_mensile > 0:
                rata_base_nuova = capitale_res_dopo_extra * (tasso_mensile * (1 + tasso_mensile) ** mesi) / ((1 + tasso_mensile) ** mesi - 1)
            else:
                rata_base_nuova = capitale_res_dopo_extra / mesi
        except (ZeroDivisionError, OverflowError):
            rata_base_nuova = 0
        totale_capitale = ammortamento_extra
        totale_interessi = 0
        for mese in range(1, mesi + 1):
            m_rata = (oggi.month + mese - 1) % 12 + 1
            a_rata = oggi.year + (oggi.month + mese - 1) // 12
            giorno_rata = min(oggi.day, 28)
            data_str = f"{giorno_rata:02d}-{m_rata:02d}-{a_rata}"
            label_periodo = f"Rata {mese} ({data_str})"
            interessi_rata = debito_res * tasso_mensile
            capitale_rata = rata_base_nuova - interessi_rata
            debito_res -= capitale_rata
            totale_capitale += capitale_rata
            totale_interessi += interessi_rata
            tree_widget.insert("", "end", values=(
               label_periodo,
               f"{_fmt_it(rata_base_nuova + spese_mensili)} €",
               f"{_fmt_it(capitale_rata)} €",
               f"{_fmt_it(interessi_rata)} €",
               f"{_fmt_it(debito_res if debito_res > 0.005 else 0.0)} €"
            ))
        totale_rata_pagata = totale_capitale + totale_interessi + (spese_mensili * mesi)
        taeg_piano = _taeg(capitale_iniziale - ammortamento_extra - costi_iniziali, rata_base_nuova + spese_mensili, mesi)
        riepilogo_text = (
            f"Capitale: {_fmt_it(capitale_iniziale)} €\n"
            f"Durata: {_durata_it(mesi)}\n"
            f"Tasso: {_fmt_it(tasso_mensile * 100 * 12)} %"
            + (f"   -   TAEG indicativo: {_fmt_it(taeg_piano)} %" if taeg_piano is not None else "")
            + "\n"
            f"Metodo: Ammortamento Francese (Rata Costante)\n"
            f"Ammortamento Extra: {_fmt_it(ammortamento_extra)} €\n"
            + (f"Costi iniziali: {_fmt_it(costi_iniziali)} €\n" if costi_iniziali > 0 else "")
            + f"Costo Totale: {_fmt_it(totale_rata_pagata + costi_iniziali)} €\n"
            f"Interessi Totali: {_fmt_it(totale_interessi)} €"
        )
        title_label.config(text=riepilogo_text, wraplength=1000)
        tree_widget.insert("", "end", values=("TOTALE", f"{_fmt_it(totale_rata_pagata)} €", f"{_fmt_it(totale_capitale)} €", f"{_fmt_it(totale_interessi)} €", "-"), tags=('total_row',))
        tree_widget.tag_configure('total_row', font=('Arial', 10, 'bold'))
    def crea_tab_piano_ammortamento(notebook_widget, title):
        frame = ttk.Frame(notebook_widget, padding=10)
        img_tab_piano = self.icone_gui.get("grafico_linea")
        if img_tab_piano:
            notebook_widget.add(frame, image=img_tab_piano, text=f"  {title}  ", compound="left")
        else:
            notebook_widget.add(frame, text=title)
        title_label = ttk.Label(frame, text="Nessun dato disponibile", font=("Arial", 9, "bold"))
        title_label.pack(pady=10, fill=tk.X)
        tree_frame = ttk.Frame(frame)
        tree_frame.pack(fill=tk.BOTH, expand=True, padx=10, pady=10)
        tree = ttk.Treeview(tree_frame, columns=("Rata", "Rata Mensile", "Quota Capitale", "Quota Interessi", "Debito Residuo"), show="headings")
        tree.pack(side=tk.LEFT, fill=tk.BOTH, expand=True)
        scrollbar = ttk.Scrollbar(tree_frame, orient="vertical", command=tree.yview, style="Vertical.TScrollbar")
        scrollbar.pack(side='right', fill='y')
        tree.configure(yscrollcommand=scrollbar.set)
        tree.heading("Rata", text="Rata")
        tree.heading("Rata Mensile", text="Rata Mensile")
        tree.heading("Quota Capitale", text="Quota Capitale")
        tree.heading("Quota Interessi", text="Quota Interessi")
        tree.heading("Debito Residuo", text="Debito Residuo")            
        tree.column("Rata", width=50, anchor="center")
        tree.column("Rata Mensile", width=120, anchor="center")
        tree.column("Quota Capitale", width=120, anchor="center")
        tree.column("Quota Interessi", width=120, anchor="center")
        tree.column("Debito Residuo", width=120, anchor="center")            
        return tree, title_label
    def calcola_scenario_singolo(capitale_iniziale, mesi_simulazione, tasso_annuo, spese_mensili, ammortamento_extra=0, costi_iniziali=0):
        tasso_mensile = tasso_annuo / 100 / 12
        debito_res = capitale_iniziale - ammortamento_extra
        res = {"capitale": capitale_iniziale, "anni": mesi_simulazione / 12, "mesi": mesi_simulazione,
               "spese_mensili": spese_mensili, "tasso_mensile": tasso_mensile, "tasso_annuo": tasso_annuo,
               "ammortamento_extra": ammortamento_extra, "costi_iniziali": costi_iniziali}
        if debito_res <= 0.005:
            tot = ammortamento_extra + costi_iniziali
            res.update(anni=0, mesi=0, rata_mensile_totale=0.0, rata_base=0.0, interessi_totali=0.0,
                       importo_totale=tot, costo_totale=tot, int_cap=0.0, taeg=None)
            return res
        if tasso_mensile > 0:
            rata_base = debito_res * (tasso_mensile * (1 + tasso_mensile) ** mesi_simulazione) / ((1 + tasso_mensile) ** mesi_simulazione - 1)
        else:
            rata_base = debito_res / mesi_simulazione
        interessi = rata_base * mesi_simulazione - debito_res
        costo_totale = capitale_iniziale + interessi + spese_mensili * mesi_simulazione + costi_iniziali
        res.update(rata_mensile_totale=rata_base + spese_mensili, rata_base=rata_base, interessi_totali=interessi,
                   importo_totale=costo_totale, costo_totale=costo_totale,
                   int_cap=100.0 * interessi / capitale_iniziale,
                   taeg=_taeg(debito_res - costi_iniziali, rata_base + spese_mensili, mesi_simulazione))
        return res
    def _lettura_riga(i):
        campi = [e.get().strip() for e in entry_scenari[i]]
        if not (campi[0] and campi[1] and campi[2]):
            return None
        nome = f"Simulazione {i + 1}"
        def num(txt, etichetta):
            try:
                return float(txt.replace(",", ".")) if txt else 0.0
            except ValueError:
                raise ValueError(f"{nome}: «{etichetta}» non è un numero valido.")
        capitale = num(campi[0], "Capitale")
        tasso = num(campi[2], "Tasso")
        spese = num(campi[3], "Spese incasso")
        extra = num(campi[4], "Ammort. extra")
        costi = num(campi[5], "Costi iniziali")
        try:
            mesi = _parse_durata_mesi(campi[1])
        except ValueError:
            raise ValueError(f"{nome}: durata non valida (anni, anche decimali come 7,5, oppure mesi come 90m).")
        if not 0 < capitale <= 2000000:
            raise ValueError(f"{nome}: il capitale deve essere tra 1 e 2.000.000 €.")
        if not 1 <= mesi <= 600:
            raise ValueError(f"{nome}: la durata deve essere da 1 mese a 50 anni.")
        if not 0 <= tasso <= 35:
            raise ValueError(f"{nome}: il tasso deve essere tra 0 e 35 %.")
        if spese < 0 or extra < 0 or costi < 0:
            raise ValueError(f"{nome}: spese, ammortamento extra e costi iniziali non possono essere negativi.")
        if extra > capitale:
            raise ValueError(f"{nome}: l'ammortamento extra non può essere maggiore del capitale.")
        if costi > capitale:
            raise ValueError(f"{nome}: i costi iniziali non possono essere maggiori del capitale.")
        return capitale, mesi, tasso, spese, extra, costi
    def _azzera_riga(i):
        for lbl in lbl_scenari_risultati[i]:
            lbl.config(text="N/A", foreground=self.TEXT_COLOR)
        popola_piano(trees_piani[i], None, None, None, None, None, None, labels_piani[i])
        self.tutti_i_risultati[i] = None
    def _calcola_riga(i):
        try:
            dati = _lettura_riga(i)
        except ValueError as exc:
            _azzera_riga(i)
            lbl_scenari_risultati[i][5].config(text="⚠ dati non validi", foreground="#E53935")
            return str(exc)
        if dati is None:
            _azzera_riga(i)
            return None
        capitale, mesi, tasso, spese, extra, costi = dati
        res = calcola_scenario_singolo(capitale, mesi, tasso, spese, extra, costi)
        self.tutti_i_risultati[i] = res
        popola_piano(trees_piani[i], res["capitale"], res["anni"], res["mesi"], res["rata_base"],
                     res["spese_mensili"], res["tasso_mensile"], labels_piani[i],
                     res["ammortamento_extra"], res["costi_iniziali"])
        return None
    def _aggiorna_etichette():
        risultati = self.tutti_i_risultati
        validi = [i for i, r in enumerate(risultati) if r]
        base = validi[0] if validi else None
        self.sim_base_idx = base
        migliore_costo = migliore_rata = None
        if len(validi) >= 2:
            migliore_costo = min(validi, key=lambda k: risultati[k]["costo_totale"])
            migliore_rata = min(validi, key=lambda k: risultati[k]["rata_mensile_totale"])
        for i in validi:
            r = risultati[i]
            lbl = lbl_scenari_risultati[i]
            lbl[0].config(text=f"{r['mesi']}")
            lbl[1].config(text=f"{_fmt_it(r['rata_mensile_totale'])} €", foreground="green" if i == migliore_rata else self.TEXT_COLOR)
            lbl[2].config(text=f"{_fmt_it(r['int_cap'], ',.1f')} %")
            lbl[3].config(text=f"{_fmt_it(r['interessi_totali'])} €")
            lbl[4].config(text=f"{_fmt_it(r['costo_totale'])} €", foreground="green" if i == migliore_costo else self.TEXT_COLOR)
            if i == base:
                lbl[5].config(text="Base", foreground=self.TEXT_COLOR)
            else:
                risparmio = risultati[base]["interessi_totali"] - r["interessi_totali"]
                lbl[5].config(text=f"{_fmt_it(risparmio)} €",
                              foreground="green" if risparmio > 0 else ("#E53935" if risparmio < 0 else self.TEXT_COLOR))
        lbl_head_risp.config(text=f"Risparmio vs Sim. {base + 1}" if base is not None else "Risparmio")
        if migliore_costo is not None:
            lbl_sim_legenda.config(text=f"Costo totale più basso: Simulazione {migliore_costo + 1}   -   Rata più bassa: Simulazione {migliore_rata + 1}   (in verde)")
        else:
            lbl_sim_legenda.config(text="")
    def aggiorna_tab_analisi(risultati):
        for row in tree_analisi.get_children():
            tree_analisi.delete(row)
        validi = [i for i, r in enumerate(risultati) if r]
        base = validi[0] if validi else None
        migliore = min(validi, key=lambda k: risultati[k]["costo_totale"]) if len(validi) >= 2 else None
        tree_analisi.heading("Risparmio Interessi", text=f"Risp. vs Sim. {base + 1}" if base is not None else "Risparmio")
        for i, res in enumerate(risultati):
            if not res:
                continue
            if i == base:
                risp = "Base"
            else:
                risp = f"{_fmt_it(risultati[base]['interessi_totali'] - res['interessi_totali'])} €"
            taeg_txt = f"{_fmt_it(res['taeg'])} %" if res.get("taeg") is not None else "-"
            tree_analisi.insert("", "end", values=(
                f"Simulazione {i+1}",
                f"{_fmt_it(res['capitale'])} €",
                f"{_durata_it(res['mesi'], False)} ({res['mesi']} rate)",
                f"{_fmt_it(res['tasso_annuo'])} %",
                taeg_txt,
                f"{_fmt_it(res['ammortamento_extra'])} €",
                f"{_fmt_it(res['costi_iniziali'])} €",
                f"{_fmt_it(res['rata_mensile_totale'])} €",
                f"{_fmt_it(res['costo_totale'])} €",
                f"{_fmt_it(res['interessi_totali'])} €",
                risp
            ), tags=("all_rows", "migliore") if i == migliore else ("all_rows",))
        tree_analisi.tag_configure("all_rows", font=("Arial", 10, "bold"))
        tree_analisi.tag_configure("migliore", foreground="green")
    def _disegna_barre(cv, titolo, voci, colori, nomi, contenuto=None):
        w, h = cv.winfo_width(), cv.winfo_height()
        stato = getattr(cv, "_tip", None)
        if stato is None:
            stato = cv._tip = {"k": None, "job": None, "firma": None, "t": 0.0}
        firma = repr((w, h, voci, self.TEXT_COLOR, [contenuto(k) for k in range(len(voci))] if contenuto else None))
        if firma == stato["firma"]:
            return
        stato["firma"] = firma

        def _chiudi():
            if stato["job"]:
                cv.after_cancel(stato["job"])
                stato["job"] = None
            if stato["k"] is None:
                return
            stato["k"] = None
            cv.itemconfigure("contorno", outline="")
            if self.tooltip_win and self.tooltip_win.winfo_exists():
                self.tooltip_win.withdraw()

        _chiudi()
        cv.delete("all")
        cv.unbind("<Motion>")
        aree = []
        testo = self.TEXT_COLOR
        cv.create_text(w / 2, 14, text=titolo, fill=testo, font=("Arial", 10, "bold"))
        if not voci:
            cv.create_text(w / 2, h / 2, text="Nessun dato: calcola le simulazioni", fill=testo)
            return
        if w < 80 or h < 120:
            return
        x0, x1, y0, y1 = 20, w - 20, 60, h - 34
        massimo = max(sum(v) for _, v in voci) or 1.0
        passo = (x1 - x0) / len(voci)
        larg = passo * 0.55
        if nomi:
            x = x0
            for nome, col in zip(nomi, colori):
                cv.create_rectangle(x, 28, x + 10, 38, fill=col, outline=col)
                cv.create_text(x + 14, 33, text=nome, fill=testo, anchor="w", font=("Arial", 8))
                x += 14 + 7 * len(nome) + 14
        cv.create_line(x0, y1, x1, y1, fill=testo)
        for k, (etic, valori) in enumerate(voci):
            xc = x0 + passo * (k + 0.5)
            y_corr = y1
            barra = f"barra{k}"
            for val, col in zip(valori, colori):
                alt = (y1 - y0) * val / massimo
                if alt > 0:
                    cv.create_rectangle(xc - larg / 2, y_corr - alt, xc + larg / 2, y_corr, fill=col, outline=col)
                y_corr -= alt
            cv.create_text(xc, y_corr - 9, text=_fmt_it(sum(valori), ",.0f"), fill=testo, font=("Arial", 8, "bold"))
            cv.create_text(xc, y1 + 14, text=etic, fill=testo, font=("Arial", 9))
            cv.create_rectangle(xc - larg / 2, y_corr, xc + larg / 2, y1, outline="", width=2,
                                tags=("contorno", barra))
            aree.append((xc - larg / 2, y_corr - 18, xc + larg / 2, y1 + 22))
        if not contenuto:
            return
        def _barra_sotto(x, y):
            return next((n for n, (a, b, c, d) in enumerate(aree) if a <= x <= c and b <= y <= d), None)

        def _sorveglia():
            stato["job"] = None
            try:
                px, py = cv.winfo_pointerxy()
                if cv.winfo_viewable() and _barra_sotto(px - cv.winfo_rootx(), py - cv.winfo_rooty()) == stato["k"]:
                    stato["job"] = cv.after(150, _sorveglia)
                else:
                    _chiudi()
            except tk.TclError:
                pass

        def _hover(e):
            k = _barra_sotto(e.x, e.y)
            if k is None:
                return
            if k == stato["k"] and (_tooltip_visibile(self) or time.monotonic() - stato["t"] < 0.4):
                return
            _chiudi()
            stato["k"] = k
            stato["t"] = time.monotonic()
            cv.itemconfigure(f"barra{k}", outline=testo)
            sinistra = cv.winfo_rootx() + int(aree[k][0])
            destra = cv.winfo_rootx() + int(aree[k][2])
            alto = cv.winfo_rooty()

            def _posiziona(lw, lh):
                px = destra + 12 if destra + 12 + lw <= cv.winfo_screenwidth() else sinistra - 12 - lw
                py = min(alto, cv.winfo_screenheight() - lh - 40)
                return max(px, 0), max(py, 0)
            esegui_disegno_ricco(self, contenuto(k), e.x_root, e.y_root, _posiziona)
            stato["job"] = cv.after(150, _sorveglia)
        cv.bind("<Motion>", _hover)
    def _disegna_confronto(event=None):
        try:
            validi = [(i, r) for i, r in enumerate(self.tutti_i_risultati) if r]
            _disegna_barre(cv_conf_rata, "Rata mensile (€)",
                           [(f"S{i + 1}", [r["rata_mensile_totale"]]) for i, r in validi], ["#66BB6A"], None,
                           lambda k: _contenuto_confronto(self.tutti_i_risultati, validi[k][0], "rata"))
            _disegna_barre(cv_conf_costo, "Costo totale (€)",
                           [(f"S{i + 1}", [r["capitale"], r["interessi_totali"],
                                           r["spese_mensili"] * r["mesi"] + r["costi_iniziali"]]) for i, r in validi],
                           ["#42A5F5", "#FFA726", "#9E9E9E"], ["Capitale", "Interessi", "Spese e costi"],
                           lambda k: _contenuto_confronto(self.tutti_i_risultati, validi[k][0], "costo"))
        except tk.TclError:
            pass
    sim_stato = {"firma": None}
    def calcola_tutte_simulazioni(silenzioso=False):
        self.tutti_i_risultati = [None] * 6
        errori = []
        for i in range(6):
            err = _calcola_riga(i)
            if err:
                errori.append(err)
        _aggiorna_etichette()
        aggiorna_tab_analisi(self.tutti_i_risultati)
        _disegna_confronto()
        sim_stato["firma"] = tuple(e.get() for riga in entry_scenari for e in riga)
        if errori and not silenzioso:
            self.show_custom_warning("Controlla i dati", "\n".join(errori))
    def _sim_auto_ricalcolo(event=None):
        try:
            if tuple(e.get() for riga in entry_scenari for e in riga) == sim_stato["firma"]:
                return
            calcola_tutte_simulazioni(silenzioso=True)
        except tk.TclError:
            pass
    def _duplica_riga(i):
        valori = [e.get() for e in entry_scenari[i]]
        if not all(v.strip() for v in valori[:3]):
            self.show_custom_warning("Duplica", f"La Simulazione {i + 1} non è compilata.")
            return
        libera = next((k for k in range(6) if k != i and not any(e.get().strip() for e in entry_scenari[k])), None)
        if libera is None:
            self.show_custom_warning("Duplica", "Tutte le simulazioni sono occupate: svuotane una.")
            return
        for e, v in zip(entry_scenari[libera], valori):
            e.delete(0, tk.END)
            e.insert(0, v)
        entry_scenari[libera][0].focus_set()
        calcola_tutte_simulazioni(silenzioso=True)
    def _sim_carica_finanziamento(f, st):
        oggi = datetime.date.today()
        tasso = float(f["tasso"])
        for ev in sorted(f.get("variazioni") or [], key=lambda x: str(x.get("data"))):
            if ev.get("tipo") == "tasso" and str(ev.get("data")) <= oggi.isoformat():
                tasso = float(ev["valore"])
        per = st["periodo"]
        mesi = max(1, min(600, st["rate_rimaste"] * per))
        spese = float(f.get("spese") or 0.0)
        valori = (f"{st['residuo']:.2f}".replace(".", ","), f"{mesi}m", f"{tasso:g}".replace(".", ","),
                  f"{spese:.2f}".replace(".", ",") if spese else "", "", "")
        for e, v in zip(entry_scenari[0], valori):
            e.delete(0, tk.END)
            e.insert(0, v)
        lbl_sim_fin.config(text=f"Simulazione 1 = {f.get('nome', '?')}  -  residuo {_it(st['residuo'])} €, "
                                f"{st['rate_rimaste']} rate {'trimestrali' if per == 3 else 'mensili'}, fine {st['fine']}"
                                + ("  (calcolata con rate mensili)" if per == 3 else ""))
        calcola_tutte_simulazioni()
    def _sim_scegli_finanziamento():
        from moduli.finanziamenti import _carica_fin, _status_fin
        oggi = datetime.date.today()
        attivi = []
        for f in _carica_fin():
            try:
                res, err = _status_fin(f, oggi)
            except Exception:
                continue
            if res and not err and res[0]["stato"] != "estinto":
                attivi.append((f, res[0]))
        if not attivi:
            self.show_custom_warning("Nessun finanziamento", "Non ci sono finanziamenti attivi: inseriscili in «I miei finanziamenti».")
            return
        if any(e.get().strip() for e in entry_scenari[0]) and not self.show_custom_askyesno(
                "Simulazione 1", "La Simulazione 1 contiene già dei dati. Sostituirli con il finanziamento scelto?"):
            return
        win = tk.Toplevel(root, bg=self.COLOR_TOPLEVEL)
        win.title("Scegli il finanziamento")
        win.transient(root)
        win.bind("<Escape>", lambda e: win.destroy())
        for f, st in attivi:
            b = ttk.Label(win, text=f"{f.get('nome', '?')}  -  residuo {_it(st['residuo'])} €, fine {st['fine']}",
                          background=self.COLOR_WIDGET_BG, foreground=self.TEXT_COLOR, cursor="hand2", padding=(10, 5))
            b.pack(fill=tk.X, padx=12, pady=4)
            b.bind("<Button-1>", lambda e, f=f, st=st: (win.destroy(), _sim_carica_finanziamento(f, st)))
        win.wait_visibility()
        win.grab_set()
    def resetta_tutti_i_campi_simulazione():
        for i in range(6):
            for entry_widget in entry_scenari[i]:
                entry_widget.delete(0, tk.END)
            _azzera_riga(i)
        self.sim_base_idx = None
        lbl_sim_fin.config(text="")
        lbl_sim_legenda.config(text="")
        lbl_head_risp.config(text="Risparmio")
        sim_stato["firma"] = None
        aggiorna_tab_analisi(self.tutti_i_risultati)
        _disegna_confronto()
    def anteprima_testo(contenuto_testo, nome_file):
        preview_window = tk.Toplevel(root, bg=self.COLOR_TOPLEVEL)
        preview_window.title("Report Finanziamenti")
        window_width, window_height = 1100, 630
        preview_window.geometry(f"{window_width}x{window_height}+{int(preview_window.winfo_screenwidth()/2 - window_width/2)}+{int(preview_window.winfo_screenheight()/2 - window_height/2)}")
        preview_window.minsize(window_width, window_height)
        preview_window.bind("<Escape>", lambda e: preview_window.destroy())
        preview_window.transient(root)
        preview_window.focus_set()
        text_frame = ttk.Frame(preview_window, padding=10)
        text_frame.pack(fill=tk.BOTH, expand=True)
        txt_preview = tk.Text(text_frame, wrap=tk.NONE, height=30, width=140, font=('Courier New', 9))
        txt_preview.pack(side=tk.LEFT, fill=tk.BOTH, expand=True)
        v_scroll = ttk.Scrollbar(text_frame, orient="vertical", command=txt_preview.yview, style="Vertical.TScrollbar")
        v_scroll.pack(side=tk.RIGHT, fill='y')
        txt_preview.config(yscrollcommand=v_scroll.set)
        txt_preview.insert(tk.END, contenuto_testo)
        txt_preview.config(state="disabled")
        def salva_effettivamente():
            file = filedialog.asksaveasfilename(defaultextension=".txt", filetypes=[("File di testo", "*.txt")],
                                                initialdir=EXPORT_FILES, initialfile=nome_file,
                                                title="Salva Report Finanziario", confirmoverwrite=False,
                                                parent=preview_window)
            if file:
                if os.path.exists(file):
                    if not self.show_custom_askyesno("Sovrascrivere file?",
                                                     f"Il file '{os.path.basename(file)}' \nesiste già. Vuoi sovrascriverlo?"):
                        return
                try:
                    with open(file, "w", encoding="utf-8") as f:
                        f.write(contenuto_testo)
                    self.show_toast("Report salvato correttamente!")
                except Exception as e:
                    self.show_custom_warning("Errore", f"Impossibile salvare il file: {e}")
        button_frame = tk.Frame(preview_window, bg=self.COLOR_TOPLEVEL, pady=10)
        button_frame.pack()
        for icona, testo, cmd in (("salva", "Salva PDF", lambda: _fin_salva_pdf(self, preview_window, contenuto_testo, nome_file)),
                                  ("salva", "Salva TXT", salva_effettivamente),
                                  ("stampa", "Stampa", lambda: self._stampa_lista_diretta(contenuto_testo, self.show_custom_warning)),
                                  ("chiudi", "Chiudi", preview_window.destroy)):
            _pulsante_fin(self, button_frame, testo, cmd, icona).pack(side=tk.LEFT, padx=5)

    def esporta_dati_con_preview():
        import datetime
        oggi = datetime.date.today()
        try:
            idx_notebook = notebook.index(notebook.select())
        except Exception:
            try:
                idx_notebook = self.notebook.index(self.notebook.select())
            except Exception:
                return
        if notebook.select() == str(fin_frame):
            testo_fin = fin_frame.testo_report()
            if not testo_fin:
                self.show_custom_warning("Esportazione", "Seleziona un finanziamento da esportare.")
                return
            anteprima_testo(testo_fin, f"Analisi_Finanziamenti_{datetime.date.today().strftime('%d-%m-%Y')}.txt")
            return
        has_sim = hasattr(self, 'tutti_i_risultati') and any(self.tutti_i_risultati)
        has_killer = hasattr(self, 'killer_stats') and self.killer_stats
        has_rata_sost = hasattr(self, 'rata_sostenibile_risultato') and self.rata_sostenibile_risultato is not None
        has_sost = hasattr(self, 'sostenibilita_righe') and self.sostenibilita_righe
        idx_rata_sost_tab = notebook.index(rata_sost_frame)
        idx_sost_tab = notebook.index(sost_frame)
        if not has_sim and not has_killer and not has_rata_sost and not has_sost:
            self.show_custom_warning("Dati mancanti", "Esegui una simulazione, un Piano Killer o calcola la Rata Sostenibile per esportare i dati.")
            return
        idx_piano_start = sub_notebook.index(analisi_frame) + 1
        idx_piano_end   = idx_piano_start + 5
        idx_killer_tab  = notebook.index(killer_frame)
        idx_sim_outer_tab = notebook.index(outer_sim_frame)
        idx_sub = sub_notebook.index(sub_notebook.select()) if idx_notebook == idx_sim_outer_tab else None
        if idx_notebook == idx_rata_sost_tab:
                titolo_report = "REPORT FINANZIARIO - CALCOLO RATA SOSTENIBILE"
        elif idx_notebook == idx_sost_tab:
                titolo_report = "REPORT FINANZIARIO - SOSTENIBILITÀ NEL TEMPO"
        elif idx_notebook == idx_killer_tab:
                titolo_report = "REPORT FINANZIARIO - PIANO DI ESTINZIONE STRATEGICA (KILLER)"
        elif idx_sub is not None and idx_piano_start <= idx_sub <= idx_piano_end:
                num_sim = idx_sub - idx_piano_start + 1
                titolo_report = f"REPORT FINANZIARIO - PIANO DI AMMORTAMENTO (SIMULAZIONE {num_sim})"
        else:
                titolo_report = "REPORT FINANZIARIO - RIEPILOGO SIMULAZIONI E PROIEZIONI"
        preview_window = tk.Toplevel(root, bg=self.COLOR_TOPLEVEL)
        preview_window.title("Report di Analisi e Proiezione Finanziaria")
        window_width, window_height = 1100, 630
        preview_window.geometry(f"{window_width}x{window_height}+{int(preview_window.winfo_screenwidth()/2 - window_width/2)}+{int(preview_window.winfo_screenheight()/2 - window_height/2)}")
        preview_window.minsize(window_width, window_height)
        preview_window.bind("<Escape>", lambda e: preview_window.destroy())
        preview_window.transient(root)
        preview_window.focus_set()
        linea_sep = "═" * 117
        contenuto_testo = (
                f"{linea_sep}\n"
                f"{titolo_report:^117}\n"
                f"{linea_sep}\n"
        )
        if has_sim and idx_notebook not in (idx_rata_sost_tab, idx_killer_tab, idx_sost_tab):
            base_idx = self.sim_base_idx if self.sim_base_idx is not None else 0
            sim_data = {
                "Capitale (€)": [], "Durata": [], "N° Rate": [], "Scadenza Prevista": [],
                "Tasso (%)": [], "TAEG indicativo (%)": [], "Spese Incasso (€)": [], "Ammort. Extra (€)": [],
                "Costi Iniziali (€)": [], "Rata Mensile (€)": [], "Interessi Totali (€)": [],
                "Interessi/Capitale (%)": [], "Costo Totale (€)": [], f"Risparmio vs Sim. {base_idx + 1} (€)": []
            }
            chiave_risp = f"Risparmio vs Sim. {base_idx + 1} (€)"
            risultati_principali = self.tutti_i_risultati[base_idx] if self.tutti_i_risultati[base_idx] else None
            for i, res in enumerate(self.tutti_i_risultati):
                if res:
                    mesi_res = int(res['mesi'])
                    target_date = oggi + datetime.timedelta(days=int(mesi_res * 30.44))
                    sim_data["Capitale (€)"].append(f"{_fmt_it(res['capitale'])}")
                    sim_data["Durata"].append((f"{mesi_res // 12}a" + (f" {mesi_res % 12}m" if mesi_res % 12 else "")) if mesi_res >= 12 else f"{mesi_res}m")
                    sim_data["N° Rate"].append(f"{res['mesi']}")
                    sim_data["Scadenza Prevista"].append(target_date.strftime('%m/%Y'))
                    sim_data["Tasso (%)"].append(f"{_fmt_it(res['tasso_annuo'])}")
                    sim_data["TAEG indicativo (%)"].append(f"{_fmt_it(res['taeg'])}" if res.get('taeg') is not None else "-")
                    sim_data["Spese Incasso (€)"].append(f"{_fmt_it(res['spese_mensili'])}")
                    sim_data["Ammort. Extra (€)"].append(f"{_fmt_it(res['ammortamento_extra'])}")
                    sim_data["Costi Iniziali (€)"].append(f"{_fmt_it(res['costi_iniziali'])}")
                    sim_data["Rata Mensile (€)"].append(f"{_fmt_it(res['rata_mensile_totale'])}")
                    sim_data["Interessi Totali (€)"].append(f"{_fmt_it(res['interessi_totali'])}")
                    sim_data["Interessi/Capitale (%)"].append(f"{_fmt_it(res['int_cap'], ',.1f')}")
                    sim_data["Costo Totale (€)"].append(f"{_fmt_it(res['costo_totale'])}")
                    if i == base_idx or not risultati_principali:
                        sim_data[chiave_risp].append("Base")
                    else:
                        sim_data[chiave_risp].append(f"{_fmt_it(risultati_principali['interessi_totali'] - res['interessi_totali'])}")
                else:
                    for key in sim_data:
                        sim_data[key].append("")
            max_len_cat = max(len(cat) for cat in sim_data.keys())
            sep_sopra = "─" * (max_len_cat + 1) + "┼" + "┼".join("─" * 15 for _ in range(6))
            sep_sotto = "─" * (max_len_cat + 1) + "┴" + "┴".join("─" * 15 for _ in range(6))
            contenuto_testo += f"{'Categoria':<{max_len_cat}} | " + " | ".join(f"{'Simulazione ' + str(n):<13}" for n in range(1, 7)) + "\n"
            contenuto_testo += sep_sopra + "\n"
            for cat, values in sim_data.items():
                contenuto_testo += f"{cat:<{max_len_cat}} | " + " | ".join(f"{val:<13}" for val in values) + "\n"
                if cat in ("Costi Iniziali (€)", "Costo Totale (€)", chiave_risp):
                    contenuto_testo += sep_sotto + "\n"
            contenuto_testo += "Costo Totale = capitale + interessi + spese di incasso + costi iniziali. Il TAEG è indicativo.\n"

        idx_piano_start = sub_notebook.index(analisi_frame) + 1
        idx_piano_end   = idx_piano_start + 5
        idx_killer_tab  = notebook.index(killer_frame)
        idx_sim_outer_tab = notebook.index(outer_sim_frame)
        idx_sub = sub_notebook.index(sub_notebook.select()) if idx_notebook == idx_sim_outer_tab else None
        if idx_notebook == idx_rata_sost_tab:
            if has_rata_sost:
                rs = self.rata_sostenibile_risultato
                contenuto_testo += "\n📋 RATA SOSTENIBILE - CAPITALE MASSIMO FINANZIABILE\n"
                linea = "─" * 117
                contenuto_testo += linea + "\n"
                contenuto_testo += (
                    f"{'Rata Sostenibile (€)':<25} | {'Durata':>16} | "
                    f"{'Tasso Annuo (%)':>15} | {'Spese Mensili (€)':>17} | {'Capitale Massimo (€)':>21}\n"
                )
                contenuto_testo += linea + "\n"
                contenuto_testo += (
                    f"{_fmt_it(rs['rata_disp'], '<25,.2f')} | {rs['anni']:>16} | "
                    f"{_fmt_it(rs['tasso'], '>15,.2f')} | {_fmt_it(rs['spese'], '>17,.2f')} | {_fmt_it(rs['capitale_max'], '>21,.2f')}\n"
                )
                if rs.get('rate_in_corso', 0) > 0:
                    contenuto_testo += f"Rate dei finanziamenti in corso: {_fmt_it(rs['rate_in_corso'])} € al mese + nuova rata {_fmt_it(rs['rata_disp'])} € = totale {_fmt_it(rs['rate_in_corso'] + rs['rata_disp'])} € al mese\n"
                contenuto_testo += linea + "\n"
                contenuto_testo += f"{'Periodo':<30} | {'Rata (€)':>12} | {'Cap. (€)':>12} | {'Int. (€)':>12} | {'Residuo (€)':>15}\n"
                contenuto_testo += linea + "\n"
                for item_id in tree_rs_piano.get_children():
                    vals = tree_rs_piano.item(item_id, "values")
                    contenuto_testo += (
                        f"{str(vals[0]):<30} | {str(vals[1]):>12} | "
                        f"{str(vals[2]):>12} | {str(vals[3]):>12} | {str(vals[4]):>15}\n"
                    )
                contenuto_testo += linea + "\n"
        elif idx_notebook == idx_sost_tab:
            if has_sost:
                p = self.sostenibilita_parametri
                righe_sost = self.sostenibilita_righe
                contenuto_testo += "\n📋 SOSTENIBILITÀ NEL TEMPO\n"
                linea = "─" * 117
                contenuto_testo += linea + "\n"
                if p.get('piani'):
                    contenuto_testo += f"Piani inclusi: {', '.join(p['piani'])}   (importo = debito residuo, tasso = media pesata)\n"
                    if p['spese_nette'] < p['spese0']:
                        contenuto_testo += f"Spese fisse al netto delle rate: {_fmt_it(p['spese_nette'])} €\n"
                contenuto_testo += (
                    f"Entrate nette mensili: {_fmt_it(p['entrate0'])} €   |   "
                    f"Spese fisse mensili: {_fmt_it(p['spese0'])} €   |   "
                    f"Finanziamento: {_fmt_it(p['capitale'])} €   |   "
                    f"Tasso: {_fmt_it(p['tasso'])} %\n"
                )
                contenuto_testo += (
                    f"Durata piano: {p['anni']} anni   |   Orizzonte osservato: {p['orizzonte']} anni   |   "
                    f"Inflazione: {_fmt_it(p['inflazione'])} %   |   Crescita reddito: {_fmt_it(p['crescita'])} %\n"
                )
                if p['stress_on']:
                    contenuto_testo += f"Tasso variabile: rialzo di {_fmt_it(p['stress_delta'])} punti % dall'anno {p['stress_anno']}\n"
                contenuto_testo += linea + "\n"
                contenuto_testo += f"{'Anno':<10} | {'Entrate (€)':>13} | {'Spese (€)':>12} | {'Rata (€)':>12} | {'Residuo (€)':>13} | {'Rata/Entrate (%)':>17} | {'Stato':<15}\n"
                contenuto_testo += linea + "\n"
                stato_testo_map = {"g": "Margine sano", "y": "Da monitorare", "r": "A rischio"}
                for r in righe_sost:
                    etichetta_anno = "Oggi" if r["anno"] == 0 else f"Anno {r['anno']}"
                    contenuto_testo += (
                        f"{etichetta_anno:<10} | {_fmt_it(r['entrate'], '>13,.2f')} | {_fmt_it(r['spese'], '>12,.2f')} | "
                        f"{_fmt_it(r['rata'], '>12,.2f')} | {_fmt_it(r['residuo'], '>13,.2f')} | "
                        f"{_fmt_it(r['pct'], '>17,.1f')} | {stato_testo_map[r['stato']]:<15}\n"
                    )
                contenuto_testo += linea + "\n"

        elif idx_sub is not None and idx_piano_start <= idx_sub <= idx_piano_end:
            idx_sim = idx_sub - idx_piano_start
            res_sel = self.tutti_i_risultati[idx_sim]
            if res_sel:
                contenuto_testo += f"\n📋 PIANO AMMORTAMENTO DETTAGLIATO: SIMULAZIONE {idx_sim + 1}\n"
                linea = "─" * 117
                contenuto_testo += linea + "\n"
                contenuto_testo += f"{'Periodo':<30} | {'Rata (€)':>12} | {'Cap. (€)':>12} | {'Int. (€)':>12} | {'Residuo (€)':>15}\n"
                contenuto_testo += linea + "\n"
                res_p = res_sel['capitale'] - res_sel.get('ammortamento_extra', 0)
                tasso_m = res_sel['tasso_mensile']
                rata_tot = res_sel['rata_mensile_totale']
                data_inizio = datetime.date.today()
                for m in range(1, res_sel['mesi'] + 1):
                    mese_rata = (data_inizio.month + m - 1) % 12 + 1
                    anno_rata = data_inizio.year + (data_inizio.month + m - 1) // 12
                    giorno_rata = min(data_inizio.day, 28)
                    data_corrente = f"{giorno_rata:02d}-{mese_rata:02d}-{anno_rata}"
                    q_i = res_p * tasso_m
                    q_c = res_sel['rata_base'] - q_i
                    res_p -= q_c
                    etichetta = f"Rata {m:>3} ({data_corrente})"
                    contenuto_testo += (
                        f"{etichetta:<30} | "
                        f"{_fmt_it(rata_tot, '>12,.2f')} | "
                        f"{_fmt_it(q_c, '>12,.2f')} | "
                        f"{_fmt_it(q_i, '>12,.2f')} | "
                        f"{_fmt_it(max(0, res_p), '>15,.2f')}\n"
                    )
                contenuto_testo += linea + "\n"
                
        elif idx_notebook == idx_killer_tab:
            if has_killer:
                import datetime
                k_tot_per = getattr(self, 'killer_totali', {}).get('periodo', 1)
                try:
                    def get_val_local(entry):
                        val = entry.get().strip().replace(",", ".")
                        return float(val) if val else 0.0
                    capitale_input = get_val_local(ent_k_residuo)
                    mesi_input     = -(-_parse_durata_mesi(ent_k_mesi.get(), "rate", k_tot_per) // k_tot_per)
                    rata_input     = get_val_local(ent_k_rata)
                    tasso_input    = get_val_local(ent_k_tasso)
                    extra_s_input  = get_val_local(ent_k_extra_subito)
                except Exception:
                    capitale_input = rata_input = tasso_input = extra_s_input = 0.0
                    mesi_input = 0
                k_tot = getattr(self, 'killer_totali', {})
                int_senza_k = k_tot.get('interessi_senza_killer', 0.0)
                totale_senza_k = capitale_input + int_senza_k
                risparmio_k = k_tot.get('risparmio', 0.0)
                mesi_risp = int(k_tot.get('mesi_risparmiati', 0))
                strat = k_tot.get('strategia', 'N/D')
                total_int_k = sum(item['quota_int'] for item in self.killer_stats)
                total_vers_k = sum(item['versato'] for item in self.killer_stats)
                per_k = k_tot.get('periodo', 1)
                durata_effettiva = max(0, mesi_input - mesi_risp // per_k)
                oggi = datetime.date.today()
                def get_date_str(m):
                    if m <= 0: return "IMMEDIATA"
                    if k_tot.get('prima_rata'):
                        from moduli.finanziamenti import _aggiungi_mesi
                        return _aggiungi_mesi(k_tot['prima_rata'], m - per_k).strftime('%m/%Y')
                    target = oggi + datetime.timedelta(days=int(m * 30.44))
                    return target.strftime('%m/%Y')
                d_fine_std = get_date_str(mesi_input * per_k)
                d_fine_k   = get_date_str(durata_effettiva * per_k)
                contenuto_testo += "\n\n🎯 " + "═"*45 + " PIANO KILLER " + "═"*55 + "\n"
                contenuto_testo += f"Sintesi: {getattr(self, 'killer_summary', 'Analisi Estinzione Strategica')}\n"
                contenuto_testo += f"{'─'*117}\n"
                contenuto_testo += " SITUAZIONE ATTUALE (DATI INSERITI)\n"
                contenuto_testo += f"{'─'*117}\n"
                contenuto_testo += f"{' > Debito Residuo Iniziale:':<45} {_fmt_it(capitale_input, '>20,.2f')} €\n"
                if extra_s_input > 0:
                    contenuto_testo += f"{' > Abbattimento Immediato:':<45} {_fmt_it(extra_s_input, '>20,.2f')} €\n"
                contenuto_testo += f"{' > Rata ' + ('Trimestrale' if per_k == 3 else 'Mensile') + ' Attuale:':<45} {_fmt_it(rata_input, '>20,.2f')} €\n"
                contenuto_testo += f"{' > Durata Residua Dichiarata:':<45} {mesi_input:>20} rate\n"
                contenuto_testo += f"{' > Tasso Applicato:':<45} {_fmt_it(tasso_input, '>20,.2f')} %\n"
                contenuto_testo += f"{'─'*117}\n"
                contenuto_testo += " PROIEZIONE SENZA INTERVENTO (PIANO ORIGINARIO)\n"
                contenuto_testo += f"{'─'*117}\n"
                contenuto_testo += f"{' > Scadenza Prevista:':<45} {d_fine_std:>20}\n"
                contenuto_testo += f"{' > Interessi Totali Previsti:':<45} {_fmt_it(int_senza_k, '>20,.2f')} €\n"
                contenuto_testo += f"{' > Totale Montante (Cap+Int):':<45} {_fmt_it(totale_senza_k, '>20,.2f')} €\n"
                contenuto_testo += f"{'─'*117}\n"
                contenuto_testo += " RISULTATI DOPO IL PIANO KILLER\n"
                contenuto_testo += f"{'─'*117}\n"
                contenuto_testo += " Metodo: Ricalcolo interessi su debito residuo (Ammortamento Francese)\n"
                contenuto_testo += f"{' > Strategia Selezionata:':<45} {strat.upper():>20}\n"
                for riga in STRATEGIE_KILLER.get(strat, ()):
                    contenuto_testo += f"   {riga}\n"
                confronto = getattr(self, 'killer_confronto', None)
                if confronto:
                    contenuto_testo += f"{'─'*117}\n"
                    contenuto_testo += f"{' CONFRONTO STRATEGIE':<45} {'Mantieni Rata':>20} {'Ricalcola Rata':>20}\n"
                    for etichetta, chiave in (("Fine", "fine"), ("Numero rate", "rate"), ("Ultima rata piena", "rata"),
                                              ("Extra versati", "extra"), ("Interessi", "interessi"),
                                              ("Risparmio interessi", "risparmio"), ("Totale versato", "versato")):
                        va, vb = (confronto[n][chiave] for n in ("Mantieni Rata", "Ricalcola Rata"))
                        if chiave not in ("fine", "rate"):
                            va, vb = f"{_it(va)} €", f"{_it(vb)} €"
                        contenuto_testo += f"{' > ' + etichetta + ':':<45} {va:>20} {vb:>20}\n"
                contenuto_testo += f"{'─'*117}\n"
                contenuto_testo += f"{' > Risparmio Interessi Netto:':<45} {_fmt_it(risparmio_k, '>20,.2f')} €\n"
                contenuto_testo += f"{' > Totale Interessi da Pagare:':<45} {_fmt_it(total_int_k, '>20,.2f')} €\n"
                contenuto_testo += f"{'─'*117}\n"
                contenuto_testo += f"{' > Nuova Scadenza (Killer):':<45} {d_fine_k:>20}\n"
                contenuto_testo += f"{' > Numero Rate Residue:':<45} {durata_effettiva:>20} rate\n"
                contenuto_testo += f"{' > Anticipo su Estinzione:':<45} {mesi_risp:>20} mesi\n"
                contenuto_testo += f"{'─'*117}\n"
                contenuto_testo += f"{' > TOTALE VERSATO FINALE:':<45} {_fmt_it(total_vers_k, '>20,.2f')} €\n"
                contenuto_testo += f"{'═'*117}\n"
                if hasattr(self, 'killer_annuali') and self.killer_annuali:
                    import datetime
                    oggi = datetime.date.today()
                    
                    contenuto_testo += "\n─── Piano di Recupero Cash-Flow Annuale (Auto-Finanziamento) ───\n"
                    contenuto_testo += "─"*117 + "\n"
                    contenuto_testo += f"{'ANNO':<10} | {'ANNO SOLARE':<12} | {'Extra Previsto':>18} | {'Risparmio Rate':>18} | {'Impatto Reale':>20}\n"
                    contenuto_testo += "─"*117 + "\n"
                    anticipo_val = 0.0
                    riga_ant = next((x for x in self.killer_stats if "Anticipo" in str(x['mese'])), None)
                    if riga_ant:
                        anticipo_val = riga_ant['versato']
                        contenuto_testo += (
                            f"{'ANTICIPO':<10} | "
                            f"{oggi.year:<12} | "
                            f"{_fmt_it(anticipo_val, '>18,.2f')} | "
                            f"{_fmt_it(0.0, '>18,.2f')} | "
                            f"{_fmt_it(anticipo_val, '>20,.2f')}\n"
                        )
                    try:
                        val_extra_ricorrente = float(ent_k_extra_annuo.get().replace(",", "."))
                    except Exception:
                        val_extra_ricorrente = 0.0
                    for ann in self.killer_annuali:
                        anno_solare = oggi.year + ann['anno']
                        extra_anno = val_extra_ricorrente
                        risparmio = ann.get('risparmio_rate', 0.0)
                        impatto_reale = extra_anno - risparmio
                        
                        contenuto_testo += (
                            f"Anno {ann['anno']:<5} | "
                            f"{anno_solare:<12} | "
                            f"{_fmt_it(extra_anno, '>18,.2f')} | "
                            f"{_fmt_it(risparmio, '>18,.2f')} | "
                            f"{_fmt_it(impatto_reale, '>20,.2f')}\n"
                        )
                    if self.killer_stats:
                        ultima_r = self.killer_stats[-1]
                        mesi_totali = k_tot.get('rate', 0) * per_k
                        data_fine = oggi + datetime.timedelta(days=int(mesi_totali * 30.44))
                        contenuto_testo += (
                            f"{'CHIUSURA':<10} | "
                            f"{data_fine.year:<12} | "
                            f"{_fmt_it(ultima_r['versato'], '>18,.2f')} | "
                            f"{'---':>18} | "
                            f"{_fmt_it(ultima_r['versato'], '>20,.2f')} (Saldo Finale)\n"
                        )
                    contenuto_testo += "─"*117 + "\n"
                    contenuto_testo += "* ANTICIPO: Versamento una tantum effettuato oggi per abbattere il capitale.\n"
                    contenuto_testo += "* Extra Previsto: Somma degli extra versati nell'anno solare (esclusa la quota capitale della rata).\n"
                    contenuto_testo += "* Impatto Reale: Sforzo finanziario netto (Extra versato - Risparmio generato dalla riduzione della rata).\n"
                contenuto_testo += "\nDettaglio Piano Di Ammortamento Killer:\n"
                contenuto_testo += "─"*117 + "\n"
                contenuto_testo += f"{'Periodo':<21} | {'Rata (€)':>13} | {'Extra (€)':>13} | {'Totale (€)':>13} | {'Quota Cap.':>13} | {'Quota Int.':>13} | {'Residuo (€)':>13}\n"
                contenuto_testo += "─"*117 + "\n"
                for row in self.killer_stats:
                    contenuto_testo += (
                        f"{str(row['mese']):<21} | "
                        f"{_fmt_it(row['rata'], '>13,.2f')} | "
                        f"{_fmt_it(row['extra'], '>13,.2f')} | "
                        f"{_fmt_it(row['versato'], '>13,.2f')} | "
                        f"{_fmt_it(row['quota_cap'], '>13,.2f')} | "
                        f"{_fmt_it(row['quota_int'], '>13,.2f')} | "
                        f"{_fmt_it(row['residuo'], '>13,.2f')}\n"
                    )
                contenuto_testo += "─"*117 + "\n"
                contenuto_testo += f"{'TOTALE':<21} | " + " | ".join(
                    _fmt_it(sum(x[c] for x in self.killer_stats), '>13,.2f')
                    for c in ('rata', 'extra', 'versato', 'quota_cap', 'quota_int')) + "\n"
                contenuto_testo += "═"*117 + "\n"
        contenuto_testo += f"\nReport generato il: {datetime.datetime.now().strftime('%d/%m/%Y %H:%M:%S')}\n"
        text_frame = ttk.Frame(preview_window, padding=10)
        text_frame.pack(fill=tk.BOTH, expand=True)
        txt_preview = tk.Text(text_frame, wrap=tk.NONE, height=30, width=140, font=('Courier New', 9))
        txt_preview.pack(side=tk.LEFT, fill=tk.BOTH, expand=True)
        v_scroll = ttk.Scrollbar(text_frame, orient="vertical", command=txt_preview.yview, style="Vertical.TScrollbar")
        v_scroll.pack(side=tk.RIGHT, fill='y')
        txt_preview.config(yscrollcommand=v_scroll.set)
        txt_preview.insert(tk.END, contenuto_testo)
        txt_preview.config(state="disabled")
        def salva_effettivamente():
            now = datetime.date.today()
            default_filename = f"Analisi_Mutuo_Killer_{now.strftime('%d-%m-%Y')}.txt"
            file = filedialog.asksaveasfilename(
                defaultextension=".txt",
                filetypes=[("File di testo", "*.txt")],
                initialdir=EXPORT_FILES,
                initialfile=default_filename,
                title="Salva Report Finanziario",
                confirmoverwrite=False,
                parent=preview_window
            )
            if file:
                if os.path.exists(file):
                    conferma = self.show_custom_askyesno(
                        "Sovrascrivere file?",
                        f"Il file '{os.path.basename(file)}' \nesiste già. Vuoi sovrascriverlo?"
                    )
                    if not conferma:
                        return
                try:
                    with open(file, "w", encoding="utf-8") as f:
                        f.write(contenuto_testo)
                    self.show_toast("Report salvato correttamente!")
                except Exception as e:
                    self.show_custom_warning("Errore", f"Impossibile salvare il file: {e}")
        button_frame = tk.Frame(preview_window, bg=self.COLOR_TOPLEVEL, pady=10)
        button_frame.pack()
        img_salva_rep = self.icone_gui.get("salva")
        btn_salva_pdf = ttk.Label(button_frame, compound="left", image=img_salva_rep, text=" Salva PDF" if img_salva_rep else "Salva PDF", background=self.COLOR_WIDGET_BG, foreground=self.TEXT_COLOR, cursor="hand2", padding=(10, 5))
        btn_salva_pdf.pack(side=tk.LEFT, padx=5)
        btn_salva_pdf.bind("<Button-1>", lambda e: _fin_salva_pdf(
            self, preview_window, contenuto_testo, f"Analisi_Mutuo_Killer_{datetime.date.today().strftime('%d-%m-%Y')}.txt"))
        btn_salva_rep = ttk.Label(button_frame, compound="left", image=img_salva_rep, text=" Salva TXT" if img_salva_rep else "Salva TXT", background=self.COLOR_WIDGET_BG, foreground=self.TEXT_COLOR, cursor="hand2", padding=(10, 5))
        btn_salva_rep.pack(side=tk.LEFT, padx=5)
        btn_salva_rep.bind("<Button-1>", lambda e: salva_effettivamente())
        img_stampa_rep = self.icone_gui.get("stampa")
        btn_stampa_rep = ttk.Label(button_frame, compound="left", image=img_stampa_rep, text=" Stampa" if img_stampa_rep else "Stampa", background=self.COLOR_WIDGET_BG, foreground=self.TEXT_COLOR, cursor="hand2", padding=(10, 5))
        btn_stampa_rep.pack(side=tk.LEFT, padx=5)
        btn_stampa_rep.bind("<Button-1>", lambda e: self._stampa_lista_diretta(contenuto_testo, self.show_custom_warning))
        img_chiudi_rep = self.icone_gui.get("chiudi")
        btn_chiudi_rep = ttk.Label(button_frame, compound="left", image=img_chiudi_rep, text=" Chiudi" if img_chiudi_rep else "Chiudi", background=self.COLOR_WIDGET_BG, foreground=self.TEXT_COLOR, cursor="hand2", padding=(10, 5))
        btn_chiudi_rep.pack(side=tk.LEFT, padx=5)
        btn_chiudi_rep.bind("<Button-1>", lambda e: preview_window.destroy())

    _k_mesi_auto = [None]

    def _k_n_teorico(debito_k, tasso_k, rata_k, per_k):
        import math
        if debito_k <= 0 or rata_k <= 0 or tasso_k < 0:
            return 0
        i_k = tasso_k / 100 / 12 * per_k
        if rata_k <= debito_k * i_k + 0.01:
            raise ValueError("rata")
        if i_k > 0:
            n_k = -math.log(1 - i_k * debito_k / rata_k) / math.log(1 + i_k)
        else:
            n_k = debito_k / rata_k
        return max(1, int(math.ceil(n_k - 0.02)))

    def calcola_ammortamento_killer():
        try:
            import datetime
            oggi = datetime.date.today()
            self.killer_stats = []
            self.killer_annuali = []
            for row in tree_k_piano.get_children():
                tree_k_piano.delete(row)
            def get_val(entry):
                val = entry.get().strip().replace(",", ".")
                return float(val) if val else 0.0
            per_calc = 3 if combo_k_periodo.get() == "Trimestrale" else 1
            testo_mesi = ent_k_mesi.get().strip()
            if testo_mesi and testo_mesi == _k_mesi_auto[0]:
                testo_mesi = ""
            if not ent_k_residuo.get().strip() or not ent_k_tasso.get().strip() or (not testo_mesi and not ent_k_rata.get().strip()):
                self.show_toast("Compila Debito, Tasso e Rata (oppure le Rate Rimanenti)!")
                return
            residuo_iniziale = get_val(ent_k_residuo)
            tasso_annuo = get_val(ent_k_tasso)
            rata_originale = get_val(ent_k_rata)
            try:
                n_teorico = _k_n_teorico(residuo_iniziale, tasso_annuo, rata_originale, per_calc)
            except ValueError:
                self.show_custom_warning("Errore Calcolo", "La rata è troppo bassa per coprire gli interessi!")
                return
            if testo_mesi:
                mesi_rimanenti = -(-_parse_durata_mesi(testo_mesi, "rate", per_calc) // per_calc)
                if n_teorico and abs(mesi_rimanenti - n_teorico) > max(3, 0.05 * n_teorico):
                    self.show_custom_warning(
                        "Rate e rata non coincidono",
                        f"Hai indicato {mesi_rimanenti} rate, ma con questo debito, tasso e rata ne servono circa {n_teorico}.\n"
                        "Correggi la rata, oppure premi «Calcola rate» (o svuota il campo) per usare il numero giusto.")
                    return
            else:
                mesi_rimanenti = 0
                if n_teorico:
                    mesi_rimanenti = n_teorico
                    ent_k_mesi.delete(0, tk.END)
                    ent_k_mesi.insert(0, str(mesi_rimanenti))
                    _k_mesi_auto[0] = str(mesi_rimanenti)
            extra_annuo = get_val(ent_k_extra_annuo)
            extra_subito = get_val(ent_k_extra_subito)
            if (residuo_iniziale <= 0 or mesi_rimanenti <= 0 or tasso_annuo < 0 or
                residuo_iniziale > 1000000 or mesi_rimanenti > 600 or tasso_annuo > 25):
                msg = ("Controlla i dati inseriti:\n"
                       "- Il debito deve essere tra 1 e 1.000.000 €\n"
                       "- Le rate devono essere tra 1 e 600\n"
                       "- Il tasso deve essere tra 0% e 25%")
                self.show_custom_warning("Dati non validi", msg)
                return
            if extra_subito > residuo_iniziale:
                self.show_custom_warning("Attenzione", "L'Abbattimento Iniziale non può superare il debito residuo.")
                return
            if rata_originale <= (residuo_iniziale * (tasso_annuo/100/12) * (3 if combo_k_periodo.get() == "Trimestrale" else 1)) + 0.01:
                self.show_custom_warning("Errore Calcolo", "La rata è troppo bassa per coprire gli interessi!")
                return
            mese_versamento = int(combo_k_mese.get())
            strategia = combo_k_strategia.get()
            self.killer_strategia_usata = strategia
            per = 3 if combo_k_periodo.get() == "Trimestrale" else 1
            rate_anno = 12 // per
            tasso_mensile = tasso_annuo / 100 / 12 * per
            interessi_teorici_standard = 0.0
            _d = residuo_iniziale
            _n_senza_extra = 0
            while _d > 0.01 and _n_senza_extra < 600:
                _n_senza_extra += 1
                _i = _d * tasso_mensile
                interessi_teorici_standard += _i
                _d -= rata_originale - _i
                if _d < min(5, rata_originale * 0.05):
                    _d = 0
            debito = residuo_iniziale
            tot_versato_killer = 0
            tot_interessi_killer = 0
            risparmio_rate_anno_corrente = 0
            mese_corrente = 0
            rata_corrente = rata_originale
            extra_subito_applicato = (extra_subito <= 0)  # se non c'è anticipo, considera già "applicato"
            oggi = datetime.date.today()
            mese_corrente = 0
            while debito > 0.01 and mese_corrente < 600:
                mese_corrente += 1
                m_rata = (oggi.month + mese_corrente * per - 1) % 12 + 1
                a_rata = oggi.year + (oggi.month + mese_corrente * per - 1) // 12
                mese_extra = (m_rata - mese_versamento) % 12 < per
                giorno_rata = min(oggi.day, 28)
                data_str = f"{giorno_rata:02d}-{m_rata:02d}-{a_rata}"
                if k_sel["data"]:
                    from moduli.finanziamenti import _aggiungi_mesi
                    data_rata = _aggiungi_mesi(k_sel["data"], (mese_corrente - 1) * per)
                    m_rata, data_str = data_rata.month, data_rata.strftime("%d-%m-%Y")
                    mese_extra = (m_rata - mese_versamento) % 12 < per

                interessi_mese = debito * tasso_mensile
                tot_interessi_killer += interessi_mese
                risparmio_rate_anno_corrente += (rata_originale - rata_corrente)
                versamento_extra = extra_annuo if mese_extra else 0
                rata_mese_corrente = rata_corrente
                if versamento_extra > 0 and strategia == "Ricalcola Rata":
                    m_res = mesi_rimanenti - mese_corrente
                    if m_res > 0:
                        dp = debito - (rata_corrente - interessi_mese)
                        dn = max(0, dp - versamento_extra)
                        if dn > 0 and tasso_mensile > 0:
                            rata_corrente = dn * (tasso_mensile * (1 + tasso_mensile) ** m_res) / ((1 + tasso_mensile) ** m_res - 1)
                        elif dn > 0:
                            rata_corrente = dn / m_res
                        else:
                            rata_corrente = 0
                abb_pot = (rata_mese_corrente - interessi_mese) + versamento_extra
                if debito - abb_pot < min(5, rata_mese_corrente * 0.05):
                    versato_reale = debito + interessi_mese
                    abb_eff = debito
                    debito = 0
                else:
                    versato_reale = rata_mese_corrente + versamento_extra
                    abb_eff = abb_pot
                    debito -= abb_eff
                    
                tot_versato_killer += versato_reale
                rata_pagata = min(rata_mese_corrente, versato_reale)
                extra_pagato = versato_reale - rata_pagata
                label_periodo = f"Rata {mese_corrente:>3} ({data_str})"
                tree_k_piano.insert("", "end", values=(
                    label_periodo,
                    f"{_fmt_it(rata_pagata)} €",
                    f"{_fmt_it(extra_pagato)} €",
                    f"{_fmt_it(versato_reale)} €", 
                    f"{_fmt_it(abb_eff)} €", 
                    f"{_fmt_it(interessi_mese)} €", 
                    f"{_fmt_it(max(debito,0))} €"
                ), tags=('extra_row' if versamento_extra > 0 else ''))
                self.killer_stats.append({
                    'mese': label_periodo,
                    'rata': rata_pagata,
                    'extra': extra_pagato,
                    'versato': versato_reale, 
                    'quota_cap': abb_eff, 
                    'quota_int': interessi_mese, 
                    'residuo': max(debito, 0)
                })
                if not extra_subito_applicato and mese_extra and debito > 0:
                    abbattimento = min(extra_subito, debito)
                    debito -= abbattimento
                    tot_versato_killer += abbattimento
                    tree_k_piano.insert("", "end", values=(
                        f"Anticipo ({data_str})",
                        "0,00 €",
                        f"{_fmt_it(abbattimento)} €",
                        f"{_fmt_it(abbattimento)} €",
                        f"{_fmt_it(abbattimento)} €",
                        "0,00 €",
                        f"{_fmt_it(debito)} €"
                    ), tags=('extra_row',))
                    self.killer_stats.append({
                        'mese': f"Anticipo ({data_str})",
                        'rata': 0,
                        'extra': abbattimento,
                        'versato': abbattimento,
                        'quota_cap': abbattimento,
                        'quota_int': 0,
                        'residuo': debito
                    })
                    extra_subito_applicato = True
                    if strategia == "Ricalcola Rata":
                        m_res = mesi_rimanenti - mese_corrente
                        if m_res > 0:
                            if tasso_mensile > 0:
                                rata_corrente = debito * (tasso_mensile * (1 + tasso_mensile) ** m_res) / ((1 + tasso_mensile) ** m_res - 1)
                            else:
                                rata_corrente = debito / m_res

                if mese_corrente % rate_anno == 0 or debito <= 0:
                    self.killer_annuali.append({
                        'anno': (mese_corrente + rate_anno - 1) // rate_anno,
                        'risparmio_rate': risparmio_rate_anno_corrente,
                        'sforzo_netto': extra_annuo - risparmio_rate_anno_corrente if extra_annuo > 0 else 0
                    })
                    risparmio_rate_anno_corrente = 0
                    if debito <= 0: break
            tree_k_piano.insert("", "end", tags=('total_row',), values=(
                "TOTALE",
                *(f"{_fmt_it(sum(x[c] for x in self.killer_stats))} €" for c in ('rata', 'extra', 'versato', 'quota_cap', 'quota_int')),
                "-"
            ))
            tree_k_piano.tag_configure('total_row', font=('Arial', 10, 'bold'))
            oggi = datetime.date.today()
            anno_f = oggi.year + (oggi.month + mese_corrente * per - 1) // 12
            mese_f = (oggi.month + mese_corrente * per - 1) % 12 + 1
            mesi_ita = ["", "Gennaio", "Febbraio", "Marzo", "Aprile", "Maggio", "Giugno", 
                        "Luglio", "Agosto", "Settembre", "Ottobre", "Novembre", "Dicembre"]
            if k_sel["data"]:
                from moduli.finanziamenti import _aggiungi_mesi
                data_fine_k = _aggiungi_mesi(k_sel["data"], (mese_corrente - 1) * per)
                anno_f, mese_f = data_fine_k.year, data_fine_k.month
            freedom_date = f"{mesi_ita[mese_f]} {anno_f}"
            risparmio_interessi = interessi_teorici_standard - tot_interessi_killer
            tree_k_piano.tag_configure('extra_row', background='#e1f5fe')
            self.killer_totali = {
                'tot_versato': tot_versato_killer,
                'tot_interessi': tot_interessi_killer,
                'interessi_senza_killer': interessi_teorici_standard,
                'risparmio': risparmio_interessi,
                'mesi_risparmiati': (_n_senza_extra - mese_corrente) * per,
                'periodo': per,
                'prima_rata': k_sel["data"],
                'rate': mese_corrente,
                'freedom_date': freedom_date,
                'strategia': strategia
            }
            testo_risultato = (
                f"Strategia: {strategia}  📅 Termine: {freedom_date.upper()}\n"
                f"🎯 Estinzione in {mese_corrente} rate {'trimestrali' if per == 3 else 'mensili'} (Risparmiati {self.killer_totali['mesi_risparmiati']} mesi)\n"
                f"💰 Tot. Versato: {_fmt_it(tot_versato_killer)} €  📉 Interessi: {_fmt_it(tot_interessi_killer)} €  🚀 Risparmio: {_fmt_it(max(0, risparmio_interessi))} €\n"
                f"(senza extra: {_n_senza_extra} rate, {_fmt_it(interessi_teorici_standard)} € di interessi)"
            )
            if not extra_subito_applicato:
                testo_risultato += "\n⚠️ Anticipo NON applicato: il prestito si chiude prima di poterlo versare."
                extra_subito = 0
            lbl_k_risultato.config(text=testo_risultato, foreground="#2e7d32")
            dati_per_pop = self.killer_annuali.copy()
            ex_val = extra_annuo
            f_date_pop = freedom_date

            def comando_popup(e, d_pop, ex_s, lista_dati):
                    pop = tk.Toplevel(root)
                    pop.withdraw()
                    pop.title(f"Analisi Impatto - Termine previsto: {d_pop}")
                    pop.transient(root)
                    pop.focus_set()
                    w_pop, h_pop = 650, 520 
                    sw = pop.winfo_screenwidth(); sh = pop.winfo_screenheight()
                    x_c = int((sw/2) - (w_pop/2)); y_c = int((sh/2) - (h_pop/2))
                    pop.geometry(f"{w_pop}x{h_pop}+{x_c}+{y_c}")
                    pop.bind("<Escape>", lambda event: pop.destroy())
                    main_container = ttk.Frame(pop, padding="15")
                    main_container.pack(fill=tk.BOTH, expand=True)
                    ttk.Label(main_container, text="Riepilogo Impatto e Cash-Flow Reale", font=("Arial", 11, "bold")).pack(pady=(0,10))
                    table_frame = ttk.Frame(main_container)
                    table_frame.pack(fill=tk.BOTH, expand=True)
                    tree = ttk.Treeview(table_frame, columns=("a","as","e","r","s"), show="headings", height=12)
                    tree._no_sort = True
                    tree.heading("a", text="Anno"); tree.heading("as", text="Solare")
                    tree.heading("e", text="Extra"); tree.heading("r", text="Risparmio Rate")
                    tree.heading("s", text="Impatto Reale")
                    tree.column("a", width=70, anchor="center"); tree.column("as", width=80, anchor="center")
                    tree.column("e", width=100, anchor="e"); tree.column("r", width=120, anchor="e")
                    tree.column("s", width=140, anchor="e")
                    oggi = datetime.date.today()
                    if ex_s > 0:
                            tree.insert("", "end", values=("ANTICIPO", f"{oggi.year}", f"{_fmt_it(ex_s)} €", "0,00 €", f"{_fmt_it(ex_s)} €"), tags=("evidenza",))
                    for r in lista_dati:
                            data_target = oggi + datetime.timedelta(days=int(r['anno'] * 12 * 30.44))
                            tree.insert("", "end", values=(f"Anno {r['anno']}", f"{data_target.year}", f"{_fmt_it(ex_val)} €", f"{_fmt_it(r['risparmio_rate'])} €", f"{_fmt_it(r['sforzo_netto'])} €"))
                    if self.killer_stats:
                            ultima_riga = self.killer_stats[-1]
                            data_fine = oggi + datetime.timedelta(days=int(self.killer_totali['rate'] * self.killer_totali['periodo'] * 30.44))
                            tree.tag_configure("saldo", background="#D4EDDA", foreground="#155724")
                            tree.tag_configure("evidenza", background="#FFF9C4", foreground="#856404")
                            tree.insert("", "end", values=("ESTINZIONE", f"{data_fine.year}", f"{_fmt_it(ultima_riga['versato'])} €", "---", f"{_fmt_it(ultima_riga['versato'])} €"), tags=("saldo",))
                    sb = ttk.Scrollbar(table_frame, orient="vertical", command=tree.yview)
                    tree.configure(yscrollcommand=sb.set)
                    tree.pack(side=tk.LEFT, fill=tk.BOTH, expand=True)
                    sb.pack(side=tk.RIGHT, fill=tk.Y)
                    img_chiudi_p = self.icone_gui.get("chiudi")
                    btn_chiudi_p = ttk.Label(main_container, compound="left", image=img_chiudi_p, text=" Chiudi" if img_chiudi_p else "❌ Chiudi", background=self.COLOR_WIDGET_BG, foreground=self.TEXT_COLOR, cursor="hand2", padding=(10, 5))
                    btn_chiudi_p.pack(pady=10)
                    btn_chiudi_p.bind("<Button-1>", lambda event: pop.destroy())
                    pop.deiconify()
            btn_vidi_sforzo.config(foreground=self.TEXT_COLOR, cursor="hand2")
            btn_vidi_sforzo.bind("<Button-1>", lambda e: comando_popup(e, f_date_pop, extra_subito, dati_per_pop))
        except Exception as e:
            self.show_custom_warning("Errore", f"Controlla i dati: {str(e)}")
            
    def killer_calcola_rate():
        try:
            if not ent_k_residuo.get().strip() or not ent_k_tasso.get().strip() or not ent_k_rata.get().strip():
                self.show_toast("Compila Debito, Tasso e Rata!")
                return
            valori = [float(e.get().strip().replace(",", ".")) for e in (ent_k_residuo, ent_k_tasso, ent_k_rata)]
            n_rate = _k_n_teorico(valori[0], valori[1], valori[2], 3 if combo_k_periodo.get() == "Trimestrale" else 1)
        except ValueError:
            self.show_custom_warning("Errore Calcolo", "Controlla i dati: la rata deve coprire gli interessi e i valori devono essere numeri.")
            return
        if not n_rate:
            self.show_custom_warning("Dati non validi", "Debito e rata devono essere maggiori di zero e il tasso non negativo.")
            return
        ent_k_mesi.delete(0, tk.END)
        ent_k_mesi.insert(0, str(n_rate))
        _k_mesi_auto[0] = str(n_rate)

    def killer_calcola():
        scelta = combo_k_strategia.get()
        self.killer_confronto = None
        calcola_ammortamento_killer()
        if not self.killer_stats or scelta not in STRATEGIE_KILLER:
            return
        confronto = {}
        for nome in [n for n in STRATEGIE_KILLER if n != scelta] + [scelta]:
            combo_k_strategia.set(nome)
            calcola_ammortamento_killer()
            t, righe = self.killer_totali, self.killer_stats
            confronto[nome] = {"fine": t["freedom_date"], "rate": t["rate"],
                               "rata": ([x["rata"] for x in righe if x["rata"] > 0][-2:] or [0])[0],
                               "extra": sum(x["extra"] for x in righe), "interessi": t["tot_interessi"],
                               "risparmio": t["risparmio"], "versato": t["tot_versato"]}
        self.killer_confronto = confronto
        lbl_k_risultato.config(text=lbl_k_risultato.cget("text") + "\n" + " ".join(STRATEGIE_KILLER[scelta][:2]) + "\n" + " ".join(STRATEGIE_KILLER[scelta][2:]))

    def _k_popup_strategie(e):
        x, y = e.x_root, e.y_root

        def _posiziona(lw, lh):
            px = x + 15 if x + 15 + lw <= root.winfo_screenwidth() else x - lw - 15
            py = y + 10 if y + 10 + lh <= root.winfo_screenheight() else y - lh - 10
            return max(px, 0), max(py, 0)
        esegui_disegno_ricco(self, _contenuto_strategie(combo_k_strategia.get(),
                             getattr(self, "killer_confronto", None)), x, y, _posiziona)

    def _k_popup_chiudi(_e=None):
        if self.tooltip_win and self.tooltip_win.winfo_exists():
            self.tooltip_win.withdraw()

    def reset_killer():
        ent_k_residuo.delete(0, tk.END)
        ent_k_mesi.delete(0, tk.END)
        _k_mesi_auto[0] = None
        ent_k_tasso.delete(0, tk.END)
        ent_k_rata.delete(0, tk.END)
        ent_k_extra_annuo.delete(0, tk.END)
        ent_k_extra_subito.delete(0, tk.END)
        combo_k_mese.set("1")
        combo_k_periodo.set("Mensile")
        k_sel["data"] = None
        lbl_k_piano.config(text="")
        combo_k_strategia.set("Ricalcola Rata")
        for row in tree_k_piano.get_children():
            tree_k_piano.delete(row)
        lbl_k_risultato.config(text="Pronto per il calcolo")
        self.killer_stats = []
        self.killer_annuali = []
        self.killer_confronto = None
        btn_vidi_sforzo.config(foreground="gray", cursor="arrow")
        btn_vidi_sforzo.unbind("<Button-1>")
    self.killer_stats = []
    root = tk.Toplevel(bg=self.COLOR_TOPLEVEL)
    self._win_finanziamenti = root
    root.withdraw()
    root.title("Gestore Finanziario - Calcolo Finanziamento e Simulazioni - Ammortamento Francese")
    root.geometry("1366x660")
    screen_width = root.winfo_screenwidth()
    screen_height = root.winfo_screenheight()
    window_width = 1366
    window_height = 660
    position_top = int(screen_height / 2 - window_height / 2)
    position_right = int(screen_width / 2 - window_width / 2)
    root.geometry(f'{window_width}x{window_height}+{position_right}+{position_top}')
    root.minsize(window_width, window_height)
    root.grid_rowconfigure(0, weight=1)
    root.grid_rowconfigure(1, weight=0)
    root.grid_columnconfigure(0, weight=1)
    root.protocol("WM_DELETE_WINDOW", lambda: (self.after(0, self.imp_entry.focus_set), root.destroy()))
    root.bind("<Escape>", lambda e: (self.after(0, self.imp_entry.focus_set), root.destroy()))
    pass
    self.tutti_i_risultati = [None] * 6
    self.sim_base_idx = None
    self.rata_sostenibile_risultato = None
    notebook = ttk.Notebook(root)
    notebook.grid(row=0, column=0, sticky="nsew", padx=10, pady=10)
    outer_sim_frame = ttk.Frame(notebook, padding=0)
    img_tab_simulazioni = self.icone_gui.get("calcolatrice")
    if img_tab_simulazioni:
        notebook.add(outer_sim_frame, image=img_tab_simulazioni, text="  Simulazioni  ", compound="left")
    else:
        notebook.add(outer_sim_frame, text="Simulazioni")
    sub_notebook = ttk.Notebook(outer_sim_frame)
    sub_notebook.pack(fill=tk.BOTH, expand=True)
    simulazioni_frame = ttk.Frame(sub_notebook, padding=10)
    img_tab_inserimento = self.icone_gui.get("descrizione")
    if img_tab_inserimento:
        sub_notebook.add(simulazioni_frame, image=img_tab_inserimento, text="  Inserimento  ", compound="left")
    else:
        sub_notebook.add(simulazioni_frame, text="Inserimento")
    titoli_simulazioni = ["Scenario", "Capitale (€)", "Durata", "Tasso (%)", "Spese Inc. (€)", "Extra (€)", "Costi Iniz. (€)", "N° Rate", "Rata Mensile", "Int./Cap.", "Interessi Tot.", "Costo Totale", "Risparmio", "Duplica"]
    intestazioni_sim = []
    for i, titolo in enumerate(titoli_simulazioni):
        lbl_t = ttk.Label(simulazioni_frame, text=titolo, font=("Arial", 9, "bold"))
        lbl_t.grid(row=0, column=i, padx=3, pady=5, sticky="w")
        intestazioni_sim.append(lbl_t)
    lbl_head_risp = intestazioni_sim[12]
    entry_scenari, lbl_scenari_risultati = [], []
    for i in range(6):
        entry_row, lbl_row = [], []
        ttk.Label(simulazioni_frame, text=f"Simulazione {i+1}").grid(row=i+1, column=0, pady=5, sticky="w")
        for c, larg in enumerate((9, 7, 5, 7, 8, 8)):
            ent = ttk.Entry(simulazioni_frame, width=larg)
            ent.grid(row=i+1, column=c+1, padx=3)
            ent.bind("<FocusOut>", _sim_auto_ricalcolo, add="+")
            ent.bind("<Return>", _sim_auto_ricalcolo, add="+")
            entry_row.append(ent)
        for c, (larg, grassetto) in enumerate(((5, False), (11, False), (7, False), (11, False), (11, False), (14, True))):
            kw = {"font": ("Arial", 9, "bold")} if grassetto else {}
            lbl = ttk.Label(simulazioni_frame, text="N/A", width=larg, anchor="w", **kw)
            lbl.grid(row=i+1, column=7+c, padx=3)
            lbl_row.append(lbl)
        img_dup = self.icone_gui.get("anagrafica")
        btn_dup = ttk.Label(simulazioni_frame, image=img_dup or "", text="" if img_dup else "⧉",
                            cursor="hand2", anchor="center")
        btn_dup.grid(row=i+1, column=13, padx=3)
        btn_dup.bind("<Button-1>", lambda e, k=i: _duplica_riga(k))
        entry_scenari.append(entry_row)
        lbl_scenari_risultati.append(lbl_row)
    img_simula = self.icone_gui.get("stampa")
    btn_calcola_simulazioni = ttk.Label(simulazioni_frame, compound="left", image=img_simula, text=" Calcola Tutte le Simulazioni" if img_simula else "📄 Calcola Tutte le Simulazioni", background=self.COLOR_WIDGET_BG, foreground=self.TEXT_COLOR, cursor="hand2", padding=(10, 5))
    btn_calcola_simulazioni.grid(row=7, column=0, columnspan=7, pady=10)
    btn_calcola_simulazioni.bind("<Button-1>", lambda e: calcola_tutte_simulazioni())
    img_reset = self.icone_gui.get("reset")
    btn_reset_simulazioni = ttk.Label(simulazioni_frame, compound="left", image=img_reset, text=" Reset" if img_reset else "🔄 Reset", background=self.COLOR_WIDGET_BG, foreground=self.TEXT_COLOR, cursor="hand2", padding=(5, 5))
    btn_reset_simulazioni.grid(row=7, column=7, columnspan=3, pady=10, padx=5)
    btn_reset_simulazioni.bind("<Button-1>", lambda e: resetta_tutti_i_campi_simulazione())
    img_sim_fin = self.icone_gui.get("home")
    btn_sim_fin = ttk.Label(simulazioni_frame, compound="left", image=img_sim_fin,
                            text=" Usa un mio finanziamento…" if img_sim_fin else "🏠 Usa un mio finanziamento…",
                            background=self.COLOR_WIDGET_BG, foreground=self.TEXT_COLOR, cursor="hand2", padding=(10, 5))
    btn_sim_fin.grid(row=8, column=0, columnspan=4, pady=(0, 4))
    btn_sim_fin.bind("<Button-1>", lambda e: _sim_scegli_finanziamento())
    lbl_sim_fin = ttk.Label(simulazioni_frame, text="")
    lbl_sim_fin.grid(row=8, column=4, columnspan=10, sticky="w", padx=5)
    lbl_sim_legenda = ttk.Label(simulazioni_frame, text="", font=("Arial", 9, "bold"), foreground="green")
    lbl_sim_legenda.grid(row=9, column=0, columnspan=14, sticky="w", padx=5, pady=(4, 0))
    ttk.Label(simulazioni_frame, foreground="gray",
              text="Durata: anni (anche decimali, es. 7,5) oppure mesi con la m (es. 90m).   «Duplica» copia la riga nella prima simulazione libera.   "
                   "Il risparmio è calcolato rispetto alla prima simulazione compilata.").grid(row=10, column=0, columnspan=14, sticky="w", padx=5, pady=(2, 0))
    analisi_frame = ttk.Frame(sub_notebook, padding=10)
    img_tab_analisi = self.icone_gui.get("report")
    if img_tab_analisi:
        sub_notebook.add(analisi_frame, image=img_tab_analisi, text="  Riepilogo Analisi  ", compound="left")
    else:
        sub_notebook.add(analisi_frame, text="Riepilogo Analisi")
    tree_analisi = ttk.Treeview(analisi_frame, columns=("Scenario", "Capitale", "Durata", "Tasso", "TAEG indicativo", "Ammortamento Extra", "Costi Iniziali", "Rata Mensile", "Costo Totale", "Interessi Totali", "Risparmio Interessi"), show="headings")
    tree_analisi.pack(fill=tk.BOTH, expand=True, padx=10, pady=10)
    headings = {"Scenario": 105, "Capitale": 105, "Durata": 215, "Tasso": 65, "TAEG indicativo": 85, "Ammortamento Extra": 105, "Costi Iniziali": 95, "Rata Mensile": 100, "Costo Totale": 115, "Interessi Totali": 115, "Risparmio Interessi": 130}
    testi_intest = {"TAEG indicativo": "TAEG ind.", "Ammortamento Extra": "Ammort. extra", "Costi Iniziali": "Costi iniz.",
                    "Risparmio Interessi": "Risparmio"}
    for col, width in headings.items():
        tree_analisi.heading(col, text=testi_intest.get(col, col))
        tree_analisi.column(col, width=width, anchor="center", minwidth=215 if col == "Durata" else 60)
    trees_piani, labels_piani = [], []
    for i in range(6):
        tree, label = crea_tab_piano_ammortamento(sub_notebook, f"Simulazione {i+1}")
        trees_piani.append(tree); labels_piani.append(label)
    confronto_frame = ttk.Frame(sub_notebook, padding=10)
    img_tab_confronto = self.icone_gui.get("grafico_linea")
    if img_tab_confronto:
        sub_notebook.add(confronto_frame, image=img_tab_confronto, text="  Confronto  ", compound="left")
    else:
        sub_notebook.add(confronto_frame, text="Confronto")
    confronto_frame.grid_columnconfigure(0, weight=1)
    confronto_frame.grid_columnconfigure(1, weight=1)
    confronto_frame.grid_rowconfigure(0, weight=1)
    cv_conf_rata = tk.Canvas(confronto_frame, bg=self.COLOR_TOPLEVEL, highlightthickness=0)
    cv_conf_rata.grid(row=0, column=0, sticky="nsew", padx=(0, 5))
    cv_conf_costo = tk.Canvas(confronto_frame, bg=self.COLOR_TOPLEVEL, highlightthickness=0)
    cv_conf_costo.grid(row=0, column=1, sticky="nsew", padx=(5, 0))
    cv_conf_rata.bind("<Configure>", _disegna_confronto)
    cv_conf_costo.bind("<Configure>", _disegna_confronto)
    rata_sost_frame = ttk.Frame(notebook, padding=10)
    img_tab_rata_sost = self.icone_gui.get("calcolatrice")
    if img_tab_rata_sost:
        notebook.add(rata_sost_frame, image=img_tab_rata_sost, text="Rata Sostenibile", compound="left")
    else:
        notebook.add(rata_sost_frame, text="Rata Sostenibile")
    rs_input_frame = ttk.LabelFrame(rata_sost_frame, text=" Parti dalla rata che puoi sostenere ", padding=10)
    rs_input_frame.pack(fill=tk.X, pady=5)
    ttk.Label(rs_input_frame, text="Rata Mensile Sostenibile (€):").grid(row=0, column=0, padx=5, sticky="w")
    ent_rs_rata = ttk.Entry(rs_input_frame, width=12); ent_rs_rata.grid(row=0, column=1, padx=5, pady=2)
    ttk.Label(rs_input_frame, text="Durata:").grid(row=0, column=2, padx=5, sticky="w")
    ttk.Label(rs_input_frame, foreground="gray", font=("Arial", 8),
              text="Durata: scrivi gli anni (25, anche decimali come 7,5) oppure i mesi con la m (90m). Senza unità sono anni."
              ).grid(row=4, column=0, columnspan=8, sticky="w", padx=5)
    ent_rs_anni = ttk.Entry(rs_input_frame, width=8); ent_rs_anni.grid(row=0, column=3, padx=5, pady=2)
    ttk.Label(rs_input_frame, text="Tasso Annuo (%):").grid(row=0, column=4, padx=5, sticky="w")
    ent_rs_tasso = ttk.Entry(rs_input_frame, width=8); ent_rs_tasso.grid(row=0, column=5, padx=5, pady=2)
    ttk.Label(rs_input_frame, text="Spese Mensili incluse nella rata (€):").grid(row=1, column=0, padx=5, sticky="w")
    ent_rs_spese = ttk.Entry(rs_input_frame, width=12); ent_rs_spese.grid(row=1, column=1, padx=5, pady=2)
    var_rs_detrai = tk.BooleanVar(value=True)
    ttk.Checkbutton(rs_input_frame, text="Somma le rate dei miei finanziamenti in corso", variable=var_rs_detrai).grid(row=1, column=2, columnspan=4, padx=5, sticky="w")
    ttk.Label(rs_input_frame, text="Entrate Nette Mensili (€):").grid(row=2, column=0, padx=5, sticky="w")
    ent_rs_entrate = ttk.Entry(rs_input_frame, width=12); ent_rs_entrate.grid(row=2, column=1, padx=5, pady=2)
    ttk.Label(rs_input_frame, text="Spese Fisse Mensili (€):").grid(row=2, column=2, padx=5, sticky="w")
    ent_rs_spese_fisse = ttk.Entry(rs_input_frame, width=12); ent_rs_spese_fisse.grid(row=2, column=3, padx=5, pady=2)
    
    _rs_rata_manuale = [False]

    def _rs_num(testo):
        t = str(testo).replace("€", "").replace(" ", "").strip()
        if not t:
            return 0.0
        if "," in t:
            t = t.replace(".", "").replace(",", ".")
        elif len(t) > 4 and t.replace(".", "").isdigit() and all(len(x) == 3 for x in t.split(".")[1:]):
            t = t.replace(".", "")
        return float(t)

    def _rs_precompila_rata(forza=False):
        if _rs_rata_manuale[0] and not forza:
            return
        try:
            ent = _rs_num(ent_rs_entrate.get())
        except ValueError:
            ent = 0.0
        try:
            spese = _rs_num(ent_rs_spese_fisse.get())
        except ValueError:
            spese = 0.0
        diff = max(0.0, ent - spese)
        ent_rs_rata.delete(0, tk.END)
        ent_rs_rata.insert(0, _fmt_it(diff))

    def _rs_segna_manuale(e=None):
        if e and e.keysym in ("Tab", "Shift_L", "Shift_R", "Return", "KP_Enter", "Escape"):
            return
        _rs_rata_manuale[0] = True

    ent_rs_rata.bind("<KeyPress>", _rs_segna_manuale, add="+")
    def _rs_aggiorna_margine(event=None):
        try:
            ent = _rs_num(ent_rs_entrate.get())
        except ValueError:
            ent = 0.0
        try:
            spese_f = _rs_num(ent_rs_spese_fisse.get())
        except ValueError:
            spese_f = 0.0
        try:
            rata_in = _rs_num(ent_rs_rata.get())
        except ValueError:
            rata_in = 0.0
        marg = ent - spese_f
        testo = f"Margine mese rimanente: {_fmt_it(marg)} €"
        if rata_in > 0:
            testo += f"   ·   dopo la rata di {_fmt_it(rata_in)} €: {_fmt_it(marg - rata_in)} €"
        lbl_rs_verdetto.config(
            text=testo,
            foreground=("red" if marg <= 0 or marg - rata_in < 0 else self.TEXT_COLOR)
        )
        return marg

    _rs_var_entrate = tk.StringVar(master=ent_rs_entrate)
    _rs_var_spese_f = tk.StringVar(master=ent_rs_spese_fisse)
    _rs_var_rata = tk.StringVar(master=ent_rs_rata)
    ent_rs_entrate.config(textvariable=_rs_var_entrate)
    ent_rs_spese_fisse.config(textvariable=_rs_var_spese_f)
    ent_rs_rata.config(textvariable=_rs_var_rata)
    ent_rs_entrate._rs_var = _rs_var_entrate
    ent_rs_spese_fisse._rs_var = _rs_var_spese_f
    ent_rs_rata._rs_var = _rs_var_rata

    def _rs_su_cambio_margine(*_):
        _rs_precompila_rata(False)
        _rs_aggiorna_margine()

    _rs_var_entrate.trace_add("write", _rs_su_cambio_margine)
    _rs_var_spese_f.trace_add("write", _rs_su_cambio_margine)
    _rs_var_rata.trace_add("write", lambda *_: _rs_aggiorna_margine())
    var_rs_detrai.trace_add("write", lambda *_: _rs_aggiorna_margine())
        
    ttk.Label(rs_input_frame, text="(media degli ultimi 12 mesi)", foreground="gray").grid(row=2, column=4, columnspan=2, padx=5, sticky="w")
    img_rs_calcola = self.icone_gui.get("aggiungi")
    btn_rs_calcola = ttk.Label(rs_input_frame, compound="left", image=img_rs_calcola, text=" Calcola Capitale Massimo" if img_rs_calcola else "🏠 Calcola Capitale Massimo", background=self.COLOR_WIDGET_BG, foreground=self.TEXT_COLOR, cursor="hand2", padding=(10, 5))
    btn_rs_calcola.grid(row=3, column=0, columnspan=4, pady=10)
    img_rs_reset = self.icone_gui.get("cancella")
    btn_rs_reset = ttk.Label(rs_input_frame, compound="left", image=img_rs_reset, text=" Reset" if img_rs_reset else "🔄 Reset", background=self.COLOR_WIDGET_BG, foreground=self.TEXT_COLOR, cursor="hand2", padding=(10, 5))
    btn_rs_reset.grid(row=3, column=4, columnspan=2, pady=10, padx=2)
    btn_rs_verifica = ttk.Label(rs_input_frame, compound="left", text="📈 Verifica nel tempo", background=self.COLOR_WIDGET_BG, foreground=self.TEXT_COLOR, cursor="hand2", padding=(10, 5))
    btn_rs_verifica.grid(row=3, column=6, columnspan=2, pady=10, padx=2)
    btn_rs_verifica.bind("<Button-1>", lambda e: _rs_verifica_nel_tempo())
    lbl_rs_risultato = ttk.Label(rata_sost_frame, text="Inserisci i dati e calcola", style="Verde.TLabel")
    lbl_rs_risultato.pack(pady=5)
    lbl_rs_verdetto = ttk.Label(rata_sost_frame, text="", font=("Arial", 10, "bold"))
    lbl_rs_verdetto.pack(pady=(0, 5))
    lbl_rs_dettaglio = ttk.Label(rata_sost_frame, text="", font=("Arial", 9, "bold"))
    lbl_rs_dettaglio.pack(pady=(0,5), fill=tk.X)
    ttk.Label(rata_sost_frame, foreground="gray", font=("Arial", 8), wraplength=1000, justify="center",
              text="Calcolo sul margine di oggi: entrate e spese restano costanti per tutta la durata. "
                   "Per vedere cosa succede con inflazione, crescita del reddito e rialzo dei tassi usa «Verifica nel tempo».").pack(pady=(0, 5))
    tree_rs_frame = ttk.Frame(rata_sost_frame)
    tree_rs_frame.pack(fill=tk.BOTH, expand=True)
    tree_rs_piano = ttk.Treeview(tree_rs_frame, columns=("Rata", "Rata Mensile", "Quota Capitale", "Quota Interessi", "Debito Residuo"), show="headings")
    tree_rs_piano.pack(side=tk.LEFT, fill=tk.BOTH, expand=True)
    for col in tree_rs_piano["columns"]:
        tree_rs_piano.heading(col, text=col)
        tree_rs_piano.column(col, width=120, anchor="center")
    sb_rs = ttk.Scrollbar(tree_rs_frame, orient="vertical", command=tree_rs_piano.yview, style="Vertical.TScrollbar")
    sb_rs.pack(side=tk.RIGHT, fill=tk.Y)
    tree_rs_piano.configure(yscrollcommand=sb_rs.set)
    def calcola_rata_sostenibile():
        try:
            rata_disp = _rs_num(ent_rs_rata.get())
            testo_durata = ent_rs_anni.get().strip()
            mesi_rs = _parse_durata_mesi(testo_durata) if testo_durata else 0
            anni_rs = mesi_rs / 12
            tasso_rs  = float(ent_rs_tasso.get().replace(",", ".").strip() or 0)
            spese_rs  = float(ent_rs_spese.get().replace(",", ".").strip() or 0)
            entrate_rs = _rs_num(ent_rs_entrate.get())
            spese_fisse_rs = _rs_num(ent_rs_spese_fisse.get())
            margine_mese = entrate_rs - spese_fisse_rs
            _rs_aggiorna_margine()

            def _rs_blocca(msg_label, msg_avviso):
                self.rata_sostenibile_risultato = None
                for row in tree_rs_piano.get_children():
                    tree_rs_piano.delete(row)
                lbl_rs_dettaglio.config(text="")
                lbl_rs_risultato.config(text=msg_label)
                self.show_custom_warning("Non si può fare", msg_avviso)

            if margine_mese <= 0:
                _rs_blocca("Non si può fare: il margine mensile è zero o negativo.",
                           "Non si può fare: entrate meno spese fisse è 0 € o inferiore.")
                return
            if rata_disp <= 0 or anni_rs <= 0 or tasso_rs < 0:
                self.show_custom_warning("Attenzione", "Rata, durata e tasso devono essere valori positivi.")
                return
            if rata_disp > margine_mese:
                _rs_blocca("Non si può fare: la rata supera il margine mensile.",
                           f"La rata inserita ({_fmt_it(rata_disp)} €) supera il margine mese rimanente ({_fmt_it(margine_mese)} €).")
                return
            rate_in_corso = 0.0
            if var_rs_detrai.get():
                try:
                    rate_in_corso = float(_fin_elenco(self)["totali"]["rata_mensile"] or 0.0)
                except Exception:
                    rate_in_corso = 0.0
            rata_capitale = rata_disp - spese_rs
            if rata_capitale <= 0:
                _rs_blocca("Non si può fare: la rata non è sostenibile.",
                           "Non si può fare: la rata non copre le spese mensili incluse.")
                return
            tasso_mensile_rs = tasso_rs / 100 / 12
            if tasso_mensile_rs > 0:
                capitale_max = rata_capitale * (1 - (1 + tasso_mensile_rs) ** -mesi_rs) / tasso_mensile_rs
            else:
                capitale_max = rata_capitale * mesi_rs
            if capitale_max > 300000:
                self.show_custom_warning(
                    "Soglia superata",
                    f"Il capitale calcolato ({_fmt_it(capitale_max)} €) supera i 300.000 €."
                )
            lbl_rs_risultato.config(
                text=f"💰 Capitale Massimo Finanziabile: {_fmt_it(capitale_max)} €   "
                     f"(rata {_fmt_it(rata_disp)} € su {_durata_it(mesi_rs, False)} al {_fmt_it(tasso_rs)} %)"
                     + (f"   -   rate in corso {_fmt_it(rate_in_corso)} € + nuova rata {_fmt_it(rata_disp)} € = totale {_fmt_it(rate_in_corso + rata_disp)} € al mese" if rate_in_corso > 0 else "")
            )
            popola_piano(tree_rs_piano, capitale_max, anni_rs, mesi_rs, rata_capitale,
                         spese_rs, tasso_mensile_rs, lbl_rs_dettaglio)
            self.rata_sostenibile_risultato = {
                'rata_disp': rata_disp,
                'rate_in_corso': rate_in_corso,
                'anni': _durata_it(mesi_rs, False),
                'mesi': mesi_rs,
                'tasso': tasso_rs,
                'spese': spese_rs,
                'capitale_max': capitale_max,
            }
        except (ValueError, OverflowError, ZeroDivisionError):
            self.show_custom_warning("Errore", "Controlla i dati inseriti.")
    def reset_rata_sostenibile():
        ent_rs_rata.delete(0, tk.END)
        ent_rs_anni.delete(0, tk.END)
        ent_rs_tasso.delete(0, tk.END)
        ent_rs_spese.delete(0, tk.END)
        _rs_rata_manuale[0] = False
        _rs_precompila_rata(forza=True)
        _rs_aggiorna_margine()
        var_rs_detrai.set(True)
        for row in tree_rs_piano.get_children():
            tree_rs_piano.delete(row)
        lbl_rs_risultato.config(text="Inserisci i dati e calcola")
        lbl_rs_dettaglio.config(text="")
        self.rata_sostenibile_risultato = None
    btn_rs_calcola.bind("<Button-1>", lambda e: calcola_rata_sostenibile())
    btn_rs_reset.bind("<Button-1>", lambda e: reset_rata_sostenibile())
    killer_frame = ttk.Frame(notebook, padding=10)
    img_tab_killer = self.icone_gui.get("tools")
    if img_tab_killer:
        notebook.add(killer_frame, image=img_tab_killer, text="  Piano KILLER  ", compound="left")
    else:
        notebook.add(killer_frame, text="🎯 Piano KILLER")
    k_input_frame = ttk.LabelFrame(killer_frame, text=" Parametri Estinzione Anticipata Strategica ", padding=10)
    k_input_frame.pack(fill=tk.X, pady=5)
    ttk.Label(k_input_frame, text="Debito Residuo (€):").grid(row=0, column=0, padx=5, sticky="w")
    ent_k_residuo = ttk.Entry(k_input_frame, width=12); ent_k_residuo.grid(row=0, column=1, padx=5, pady=2)
    ttk.Label(k_input_frame, text="Rate Rimanenti:").grid(row=0, column=2, padx=5, sticky="w")
    ttk.Label(k_input_frame, foreground="gray", font=("Arial", 8),
              text="Rate Rimanenti è facoltativo: premi «Calcola rate» per ricavarle da debito, tasso e rata (o lascia il campo vuoto). Puoi anche scrivere il numero di rate (219) o una durata (7,5 anni, 90m)."
              ).grid(row=4, column=0, columnspan=8, sticky="w", padx=5)
    ent_k_mesi = ttk.Entry(k_input_frame, width=8); ent_k_mesi.grid(row=0, column=3, padx=5, pady=2)
    ttk.Label(k_input_frame, text="Tasso Annuo (%):").grid(row=0, column=4, padx=5, sticky="w")
    ent_k_tasso = ttk.Entry(k_input_frame, width=8); ent_k_tasso.grid(row=0, column=5, padx=5, pady=2)
    ttk.Label(k_input_frame, text="Rata Attuale (€):").grid(row=0, column=6, padx=5, sticky="w")
    ent_k_rata = ttk.Entry(k_input_frame, width=12); ent_k_rata.grid(row=0, column=7, padx=5, pady=2)
    ttk.Label(k_input_frame, text="Extra Annuale (€):").grid(row=1, column=0, padx=5, sticky="w")
    ent_k_extra_annuo = ttk.Entry(k_input_frame, width=12); ent_k_extra_annuo.grid(row=1, column=1, padx=5, pady=2)
    ttk.Label(k_input_frame, text="Extra Anticipo (€):").grid(row=1, column=2, padx=5, sticky="w")
    ent_k_extra_subito = ttk.Entry(k_input_frame, width=8); ent_k_extra_subito.grid(row=1, column=3, padx=5, pady=2)
    ttk.Label(k_input_frame, text="Mese Versamento:").grid(row=1, column=4, padx=5, sticky="w")
    combo_k_mese = ttk.Combobox(k_input_frame, values=[str(i) for i in range(1, 13)], width=5, style="Border.TCombobox"); combo_k_mese.set("12"); combo_k_mese.grid(row=1, column=5, padx=5, pady=2)
    ttk.Label(k_input_frame, text="Strategia:").grid(row=1, column=6, padx=5, sticky="w")
    combo_k_strategia = ttk.Combobox(k_input_frame, values=["Mantieni Rata", "Ricalcola Rata"], width=15, style="Border.TCombobox"); combo_k_strategia.set("Ricalcola Rata"); combo_k_strategia.grid(row=1, column=7, padx=5, pady=2)
    ttk.Label(k_input_frame, text="Periodicità:").grid(row=2, column=0, padx=5, sticky="w")
    combo_k_periodo = ttk.Combobox(k_input_frame, values=["Mensile", "Trimestrale"], width=11, state="readonly", style="Border.TCombobox"); combo_k_periodo.set("Mensile"); combo_k_periodo.grid(row=2, column=1, padx=5, pady=2)
    img_killer = self.icone_gui.get("aggiungi")
    btn_killer = ttk.Label(k_input_frame, compound="left", image=img_killer, text=" Calcola Piano Killer" if img_killer else "🚀 Calcola Piano Killer", background=self.COLOR_WIDGET_BG, foreground=self.TEXT_COLOR, cursor="hand2", padding=(10, 5))
    btn_killer.grid(row=2, column=2, columnspan=2, pady=10)
    btn_k_rate = ttk.Label(k_input_frame, compound="left", text="🧮 Calcola rate", background=self.COLOR_WIDGET_BG, foreground=self.TEXT_COLOR, cursor="hand2", padding=(10, 5))
    btn_k_rate.grid(row=2, column=4, columnspan=2, pady=10, padx=2)
    btn_k_rate.bind("<Button-1>", lambda e: killer_calcola_rate())
    btn_killer.bind("<Button-1>", lambda e: killer_calcola())
    k_sel = {"data": None}
    img_k_piani = self.icone_gui.get("home")
    btn_k_piani = ttk.Label(k_input_frame, compound="left", image=img_k_piani,
                            text=" Usa un mio finanziamento…" if img_k_piani else "🏠 Usa un mio finanziamento…",
                            background=self.COLOR_WIDGET_BG, foreground=self.TEXT_COLOR, cursor="hand2", padding=(10, 5))
    btn_k_piani.grid(row=3, column=0, columnspan=3, pady=(0, 4))
    lbl_k_piano = ttk.Label(k_input_frame, text="")
    lbl_k_piano.grid(row=3, column=3, columnspan=5, sticky="w", padx=5)

    def _k_carica(f, st):
        oggi = datetime.date.today()
        tasso = float(f["tasso"])
        for ev in sorted(f.get("variazioni") or [], key=lambda x: str(x.get("data"))):
            if ev.get("tipo") == "tasso" and str(ev.get("data")) <= oggi.isoformat():
                tasso = float(ev["valore"])
        per = st["periodo"]
        rata = st["rata_periodo"] - float(f.get("spese") or 0.0) * per
        for ent, val in ((ent_k_residuo, f"{st['residuo']:.2f}"), (ent_k_mesi, str(st["rate_rimaste"])),
                         (ent_k_tasso, f"{tasso:g}"), (ent_k_rata, f"{rata:.2f}")):
            ent.delete(0, tk.END)
            ent.insert(0, val.replace(".", ","))
        combo_k_periodo.set("Trimestrale" if per == 3 else "Mensile")
        k_sel["data"] = datetime.datetime.strptime(st["prossima_data"], "%d-%m-%Y").date()
        lbl_k_piano.config(text=f"{f.get('nome', '?')}  -  prossima rata {st['prossima_data']}")

    def _k_scegli_piano():
        from moduli.finanziamenti import _carica_fin, _status_fin
        oggi = datetime.date.today()
        attivi = []
        for f in _carica_fin():
            try:
                res, err = _status_fin(f, oggi)
            except Exception:
                continue
            if res and not err and res[0]["stato"] != "estinto":
                attivi.append((f, res[0]))
        if not attivi:
            self.show_custom_warning("Nessun finanziamento", "Non ci sono finanziamenti attivi: inseriscili in «I miei finanziamenti».")
            return
        win = tk.Toplevel(root, bg=self.COLOR_TOPLEVEL)
        win.title("Scegli il finanziamento")
        win.transient(root)
        win.bind("<Escape>", lambda e: win.destroy())
        for f, st in attivi:
            b = ttk.Label(win, text=f"{f.get('nome', '?')}  -  residuo {_it(st['residuo'])} €, fine {st['fine']}",
                          background=self.COLOR_WIDGET_BG, foreground=self.TEXT_COLOR, cursor="hand2", padding=(10, 5))
            b.pack(fill=tk.X, padx=12, pady=4)
            b.bind("<Button-1>", lambda e, f=f, st=st: (win.destroy(), _k_carica(f, st), killer_calcola()))
        win.wait_visibility()
        win.grab_set()

    btn_k_piani.bind("<Button-1>", lambda e: _k_scegli_piano())
    img_sforzo = self.icone_gui.get("help")
    btn_vidi_sforzo = ttk.Label(k_input_frame, compound="left", image=img_sforzo, text=" Analisi Esborso" if img_sforzo else "💡 Analisi Esborso", background=self.COLOR_WIDGET_BG, foreground="gray", cursor="arrow", padding=(10, 5))
    btn_vidi_sforzo.grid(row=2, column=4, columnspan=4, pady=10)
    img_reset_k = self.icone_gui.get("cancella")
    btn_reset_k = ttk.Label(k_input_frame, compound="left", image=img_reset_k, text=" Reset" if img_reset_k else "🔄 Reset", background=self.COLOR_WIDGET_BG, foreground=self.TEXT_COLOR, cursor="hand2", padding=(10, 5))
    btn_reset_k.grid(row=2, column=6, columnspan=2, pady=10, padx=2)
    btn_reset_k.bind("<Button-1>", lambda e: reset_killer())
       
    lbl_k_risultato = ttk.Label(killer_frame, text="Pronto per il calcolo", style="Verde.TLabel", justify="center", anchor="center")
    lbl_k_risultato.pack(pady=5)
    for _w in (combo_k_strategia, lbl_k_risultato):
        _w.bind("<Enter>", _k_popup_strategie, add="+")
        _w.bind("<Leave>", _k_popup_chiudi, add="+")
        _w.bind("<Button-1>", _k_popup_chiudi, add="+")
    tree_k_frame = ttk.Frame(killer_frame)
    tree_k_frame.pack(fill=tk.BOTH, expand=True)
    tree_k_piano = ttk.Treeview(tree_k_frame, columns=("Mese", "Rata", "Extra", "Totale", "Quota Capitale", "Quota Interessi", "Debito Residuo"), show="headings")
    tree_k_piano.pack(side=tk.LEFT, fill=tk.BOTH, expand=True)
    for col in tree_k_piano["columns"]:
        tree_k_piano.heading(col, text=col)
        tree_k_piano.column(col, width=120, anchor="center")
    sb_k = ttk.Scrollbar(tree_k_frame, orient="vertical", command=tree_k_piano.yview, style="Vertical.TScrollbar")
    sb_k.pack(side=tk.RIGHT, fill=tk.Y)
    tree_k_piano.configure(yscrollcommand=sb_k.set)

    def _sost_medie_mensili_da_storico():
        entrate_per_mese = {}
        uscite_per_mese = {}
        try:
            for d, voci in self.spese.items():
                key = (d.year, d.month)
                for v in voci:
                    tipo = campo(v, "tipo", "")
                    importo = float(campo(v, "importo", 0.0))
                    if tipo == "Entrata":
                        entrate_per_mese[key] = entrate_per_mese.get(key, 0.0) + importo
                    elif tipo == "Uscita":
                        uscite_per_mese[key] = uscite_per_mese.get(key, 0.0) + importo
        except Exception:
            pass
        import datetime as _dt
        oggi_s = _dt.date.today()
        mese_corr = (oggi_s.year, oggi_s.month)
        mesi_s = sorted(k for k in set(entrate_per_mese) | set(uscite_per_mese) if k < mese_corr)
        if not mesi_s:
            mesi_s = sorted(k for k in set(entrate_per_mese) | set(uscite_per_mese) if k <= mese_corr)
        mesi_s = mesi_s[-12:]
        e_media = sum(entrate_per_mese.get(k, 0.0) for k in mesi_s) / len(mesi_s) if mesi_s else 0.0
        s_media = sum(uscite_per_mese.get(k, 0.0) for k in mesi_s) / len(mesi_s) if mesi_s else 0.0
        return e_media, s_media

    def _sost_rata_mensile(capitale, tasso_annuo_pct, anni):
        n = round(anni * 12)
        r = tasso_annuo_pct / 100 / 12
        if n <= 0:
            return 0.0
        if r == 0:
            return capitale / n
        try:
            return capitale * r * (1 + r) ** n / ((1 + r) ** n - 1)
        except (ZeroDivisionError, OverflowError):
            return 0.0

    def _sost_piano_ammortamento(capitale, tasso_annuo_pct, anni, stress_on, stress_delta_pp, stress_anno):
        n = anni * 12
        piano = []
        debito = capitale
        tasso_corrente = tasso_annuo_pct
        rata = _sost_rata_mensile(debito, tasso_corrente, n / 12)
        for m in range(1, n + 1):
            if stress_on and m == stress_anno * 12 + 1:
                tasso_corrente = tasso_annuo_pct + stress_delta_pp
                mesi_rimanenti = n - m + 1
                rata = _sost_rata_mensile(debito, tasso_corrente, mesi_rimanenti / 12)
            r_mensile = tasso_corrente / 100 / 12
            interessi = debito * r_mensile
            quota_capitale = rata - interessi
            if quota_capitale > debito:
                quota_capitale = debito
            debito = max(0.0, debito - quota_capitale)
            piano.append((rata, tasso_corrente, debito))
        return piano

    def _sost_calcola_righe(entrate0, spese0, capitale, tasso, anni, orizzonte, inflazione, crescita,
                             stress_on, stress_delta, stress_anno, rate_piani=None):
        piano = [] if rate_piani else _sost_piano_ammortamento(capitale, tasso, anni, stress_on, stress_delta, stress_anno)
        righe = []
        for y in range(0, orizzonte + 1):
            entrate = entrate0 * (1 + crescita / 100) ** y
            spese = spese0 * (1 + inflazione / 100) ** y
            if rate_piani:
                rata_anno = rate_piani[y] if y < len(rate_piani) else 0.0
            elif y == 0:
                rata_anno = piano[0][0] if piano else 0.0
            else:
                i0 = (y - 1) * 12
                i1 = min(y * 12, len(piano))
                tratto = piano[i0:i1]
                rata_anno = sum(r for r, _, _ in tratto) / len(tratto) if tratto else 0.0
            disponibile = entrate - spese
            residuo = disponibile - rata_anno
            pct_entrate = (rata_anno / entrate * 100) if entrate > 0 else 0.0
            if residuo < 0 or pct_entrate >= 40:
                stato = "r"
            elif pct_entrate >= 30:
                stato = "y"
            else:
                stato = "g"
            righe.append({
                "anno": y, "entrate": entrate, "spese": spese, "rata": rata_anno,
                "disponibile": disponibile, "residuo": residuo, "pct": pct_entrate, "stato": stato,
            })
        return righe

    self.sostenibilita_righe = None
    self.sostenibilita_parametri = None
    sost_entrate_media, sost_spese_media = _sost_medie_mensili_da_storico()
    sost_entrate_default = str(int(round(sost_entrate_media))) if sost_entrate_media > 0 else "2400"
    sost_spese_default = str(int(round(sost_spese_media))) if sost_spese_media > 0 else "1100"
    ent_rs_entrate.insert(0, sost_entrate_default)
    ent_rs_spese_fisse.insert(0, sost_spese_default)
    _rs_precompila_rata(forza=True)
    _rs_aggiorna_margine()
    sost_frame = ttk.Frame(notebook, padding=10)
    img_tab_sost = self.icone_gui.get("home")
    idx_sost_insert = notebook.index(killer_frame)
    if img_tab_sost:
        notebook.insert(idx_sost_insert, sost_frame, image=img_tab_sost, text="  Sostenibilità nel Tempo  ", compound="left")
    else:
        notebook.insert(idx_sost_insert, sost_frame, text="Sostenibilità nel Tempo")

    sost_corpo = tk.Frame(sost_frame, bg=self.COLOR_TOPLEVEL)
    sost_corpo.pack(fill=tk.BOTH, expand=True)
    sost_col_sx = tk.Frame(sost_corpo, bg=self.COLOR_TOPLEVEL, width=300)
    sost_col_sx.pack(side=tk.LEFT, fill=tk.Y, padx=(0, 15))
    sost_col_sx.pack_propagate(False)

    sost_col_dx = tk.Frame(sost_corpo, bg=self.COLOR_TOPLEVEL)
    sost_col_dx.pack(side=tk.LEFT, fill=tk.BOTH, expand=True)

    sost_grid = tk.Frame(sost_col_sx, bg=self.COLOR_TOPLEVEL)
    sost_grid.pack(fill=tk.X)
    sost_grid.columnconfigure(0, weight=0, minsize=140, uniform="sost_col")
    sost_grid.columnconfigure(1, weight=0, minsize=140, uniform="sost_col")

    def _sost_tooltip(widget, testo, ritardo_ms=1000):
        stato = {"win": None, "job": None}
        def mostra_ora():
            stato["job"] = None
            x = widget.winfo_rootx() + 6
            y = widget.winfo_rooty() + widget.winfo_height() + 4
            win = tk.Toplevel(widget)
            win.wm_overrideredirect(True)
            try:
                win.wm_attributes("-topmost", True)
            except tk.TclError:
                pass
            win.wm_geometry(f"+{x}+{y}")
            tk.Label(win, text=testo, bg="#ffffe0", fg="#000000", font=("Arial", 8),
                     justify="left", wraplength=260, relief="solid", borderwidth=1,
                     padx=6, pady=3).pack()
            stato["win"] = win
        def mostra(event=None):
            if stato["win"] is not None or stato["job"] is not None:
                return
            stato["job"] = widget.after(ritardo_ms, mostra_ora)
        def nascondi(event=None):
            if stato["job"] is not None:
                widget.after_cancel(stato["job"])
                stato["job"] = None
            if stato["win"] is not None:
                stato["win"].destroy()
                stato["win"] = None
        widget.bind("<Enter>", mostra, add="+")
        widget.bind("<Leave>", nascondi, add="+")

    _SOST_ENTRY_CHARS = 12
    _SOST_LBL_WRAP = 132

    def _sost_lbl(parent, testo):
        tk.Label(parent, text=testo, bg=self.COLOR_TOPLEVEL, fg=self.TEXT_COLOR,
                 font=("Arial", 8, "bold"), anchor="w", justify="left",
                 wraplength=_SOST_LBL_WRAP).pack(anchor="w", pady=(0, 1), fill=tk.X)

    def _sost_valida_numero(testo_nuovo):
        if testo_nuovo == "":
            return True
        consentiti = set("0123456789,.")
        if any(c not in consentiti for c in testo_nuovo):
            return False
        if testo_nuovo.count(",") + testo_nuovo.count(".") > 1:
            return False
        return True

    vcmd_sost_numero = (root.register(_sost_valida_numero), "%P")

    def _sost_campo(parent, testo, default, tooltip=None, libero=False):
        cell = tk.Frame(parent, bg=self.COLOR_TOPLEVEL)
        _sost_lbl(cell, testo)
        var = tk.StringVar(value=default)
        ent = ttk.Entry(cell, textvariable=var, font=("Arial", 10), justify="center",
                         width=_SOST_ENTRY_CHARS, **({} if libero else {"validate": "key", "validatecommand": vcmd_sost_numero}))
        ent.pack(fill=tk.X)
        if tooltip:
            _sost_tooltip(ent, tooltip)
        return cell, var, ent

    def _sost_campo_grid(row, col, testo, default, tooltip=None, libero=False):
        cell, var, ent = _sost_campo(sost_grid, testo, default, tooltip, libero)
        cell.grid(row=row, column=col, sticky="new",
                  padx=(0, 6) if col == 0 else (6, 0), pady=(0, 8))
        return var, ent

    var_sost_entrate, ent_sost_entrate = _sost_campo_grid(
        0, 0, "Entrate nette (€)", sost_entrate_default,
        tooltip=f"Entrate nette mensili. Media storica calcolata automaticamente dai movimenti registrati: {_fmt_it(sost_entrate_media)} €. Modificabile.")
    var_sost_spese, ent_sost_spese = _sost_campo_grid(
        0, 1, "Spese fisse (€)", sost_spese_default,
        tooltip=f"Spese fisse mensili, esclusa la rata. Media storica calcolata automaticamente dai movimenti registrati: {_fmt_it(sost_spese_media)} €. Modificabile.")
    var_sost_capitale, ent_sost_capitale = _sost_campo_grid(1, 0, "Finanziamento (€)", "180000",
        tooltip="Importo del finanziamento richiesto.")
    var_sost_tasso, ent_sost_tasso = _sost_campo_grid(1, 1, "Tasso annuo (%)", "3,2",
        tooltip="Tasso d'interesse annuo del finanziamento.")
    var_sost_durata, ent_sost_durata = _sost_campo_grid(2, 0, "Durata", "25",
        tooltip="Durata del piano di ammortamento. Scrivi gli anni (anche decimali, es. 7,5) oppure i mesi con la m (es. 90m). Senza unità sono anni. La simulazione procede per anni interi, quindi la durata viene arrotondata per eccesso: 90m diventa 8 anni.",
        libero=True)
    var_sost_orizzonte, _ = _sost_campo_grid(
        2, 1, "Orizzonte (anni)", "10",
        tooltip="Quanti anni futuri mostrare nella simulazione (non può superare la durata del piano).")
    var_sost_inflazione, _ = _sost_campo_grid(
        3, 0, "Costo vita (%)", "2,0",
        tooltip="Crescita annua stimata del costo della vita (inflazione).")
    var_sost_crescita, _ = _sost_campo_grid(
        3, 1, "Reddito (%)", "1,0",
        tooltip="Crescita annua stimata del reddito.")

    ttk.Separator(sost_grid, orient="horizontal").grid(row=4, column=0, columnspan=2, sticky="ew", pady=8)
    var_sost_stress = tk.BooleanVar(value=False)
    ttk.Checkbutton(sost_grid, text="Tasso variabile — simula un rialzo", variable=var_sost_stress).grid(
        row=5, column=0, columnspan=2, sticky="w", pady=(0, 6))
    var_sost_stress_delta, ent_sost_stress_delta = _sost_campo_grid(
        6, 0, "Rialzo tassi (%)", "2,0",
        tooltip="Rialzo stimato del tasso d'interesse, in punti percentuali, in caso di tasso variabile.")
    var_sost_stress_anno, ent_sost_stress_anno = _sost_campo_grid(
        6, 1, "Dall'anno", "3",
        tooltip="Anno di partenza del rialzo tassi (deve rientrare nella durata del piano).")

    img_sost_calcola = self.icone_gui.get("aggiungi")
    btn_sost_calcola = ttk.Label(sost_grid, compound="left", image=img_sost_calcola,
                                  text=" Calcola" if img_sost_calcola else "➕ Calcola",
                                  background=self.COLOR_WIDGET_BG, foreground=self.TEXT_COLOR,
                                  cursor="hand2", padding=(10, 5), anchor="center")
    btn_sost_calcola.grid(row=7, column=0, sticky="ew", padx=(0, 6), pady=(10, 4))
    img_sost_reset = self.icone_gui.get("reset_campo")
    btn_sost_reset = ttk.Label(sost_grid, compound="left", image=img_sost_reset,
                                text=" Reimposta" if img_sost_reset else "🔄 Reimposta",
                                background=self.COLOR_WIDGET_BG, foreground=self.TEXT_COLOR,
                                cursor="hand2", padding=(10, 5), anchor="center")
    btn_sost_reset.grid(row=7, column=1, sticky="ew", padx=(6, 0), pady=(10, 4))

    sost_sel = {"ids": [], "manuale": None}
    img_sost_piani = self.icone_gui.get("home")
    btn_sost_piani = ttk.Label(sost_grid, compound="left", image=img_sost_piani,
                                text=" Usa i miei finanziamenti…" if img_sost_piani else "🏠 Usa i miei finanziamenti…",
                                background=self.COLOR_WIDGET_BG,
                                foreground=self.TEXT_COLOR, cursor="hand2", padding=(10, 5), anchor="center")
    btn_sost_piani.grid(row=8, column=0, columnspan=2, sticky="ew", pady=(4, 2))
    var_sost_incluse = tk.BooleanVar(value=True)
    chk_sost_incluse = ttk.Checkbutton(sost_grid, text="Spese fisse già con queste rate", variable=var_sost_incluse,
                                       state="disabled", command=lambda: sost_calcola())
    chk_sost_incluse.grid(row=9, column=0, columnspan=2, sticky="w")
    lbl_sost_piani = tk.Label(sost_grid, text="Simulazione manuale", bg=self.COLOR_TOPLEVEL, fg=self.TEXT_COLOR,
                              font=("Arial", 8), anchor="w", justify="left", wraplength=280)
    lbl_sost_piani.grid(row=10, column=0, columnspan=2, sticky="ew")

    def _sost_applica_selezione(ids):
        campi = (var_sost_capitale, var_sost_tasso, var_sost_durata)
        if ids and not sost_sel["ids"]:
            sost_sel["manuale"] = [v.get() for v in campi]
        elif not ids and sost_sel["ids"] and sost_sel["manuale"]:
            for v, val in zip(campi, sost_sel["manuale"]):
                v.set(val)
        sost_sel["ids"] = ids
        for ent in (ent_sost_capitale, ent_sost_tasso, ent_sost_durata):
            ent.config(state="disabled" if ids else "normal")
        chk_sost_incluse.config(state="normal" if ids else "disabled")
        if not ids:
            lbl_sost_piani.config(text="Simulazione manuale")

    def _rs_verifica_nel_tempo():
        ris = getattr(self, "rata_sostenibile_risultato", None)
        if not ris:
            self.show_custom_warning("Verifica nel tempo", "Calcola prima il capitale massimo.")
            return
        _sost_applica_selezione([])
        var_sost_entrate.set(ent_rs_entrate.get().strip())
        var_sost_spese.set(ent_rs_spese_fisse.get().strip())
        var_sost_capitale.set(str(int(round(ris["capitale_max"]))))
        var_sost_tasso.set(f"{ris['tasso']:g}".replace(".", ","))
        var_sost_durata.set(str(max(1, int(round(ris["mesi"] / 12)))))
        notebook.select(sost_frame)
        sost_calcola()

    def _sost_scegli_piani():
        from moduli.finanziamenti import _carica_fin, _status_fin
        oggi = datetime.date.today()
        attivi = []
        for f in _carica_fin():
            try:
                res, err = _status_fin(f, oggi)
            except Exception:
                continue
            if res and not err and res[0]["stato"] != "estinto":
                attivi.append((f, res[0]))
        if not attivi:
            self.show_custom_warning("Nessun finanziamento", "Non ci sono finanziamenti attivi: inseriscili in «I miei finanziamenti».")
            return
        win = tk.Toplevel(root, bg=self.COLOR_TOPLEVEL)
        win.title("Scegli i finanziamenti")
        win.transient(root)
        win.bind("<Escape>", lambda e: win.destroy())
        scelte = []
        for f, st in attivi:
            var = tk.BooleanVar(value=f.get("id") in sost_sel["ids"])
            ttk.Checkbutton(win, variable=var, text=f"{f.get('nome', '?')}  -  residuo {_it(st['residuo'])} €, fine {st['fine']}").pack(anchor="w", padx=12, pady=3)
            scelte.append((f.get("id"), var))
        barra = tk.Frame(win, bg=self.COLOR_TOPLEVEL)
        barra.pack(pady=10, padx=12)

        def conferma(ids):
            win.destroy()
            _sost_applica_selezione(ids)
            sost_calcola()

        for testo, cmd in (("Usa selezionati", lambda: conferma([i for i, v in scelte if v.get()])),
                           ("Simulazione manuale", lambda: conferma([]))):
            b = ttk.Label(barra, text=testo, background=self.COLOR_WIDGET_BG, foreground=self.TEXT_COLOR,
                          cursor="hand2", padding=(10, 5))
            b.pack(side=tk.LEFT, padx=5)
            b.bind("<Button-1>", lambda e, c=cmd: c())
        win.wait_visibility()
        win.grab_set()

    btn_sost_piani.bind("<Button-1>", lambda e: _sost_scegli_piani())

    sost_verdetto_frame = tk.Frame(sost_col_dx, bg=self.COLOR_WIDGET_BG,
                                    highlightbackground=self.TEXT_COLOR, highlightthickness=1)
    sost_verdetto_frame.pack(fill=tk.X, pady=(0, 8))
    lbl_sost_stato = tk.Label(sost_verdetto_frame, text="—", bg=self.COLOR_WIDGET_BG,
                               font=("Arial", 11, "bold"), anchor="w")
    lbl_sost_stato.pack(fill=tk.X, padx=10, pady=(8, 2))
    lbl_sost_verdetto = tk.Label(sost_verdetto_frame, text="", bg=self.COLOR_WIDGET_BG, fg=self.TEXT_COLOR,
                                  font=("Arial", 9), anchor="w", justify="left", wraplength=780)
    lbl_sost_verdetto.pack(fill=tk.X, padx=10, pady=(0, 10))
    _sost_tooltip(sost_verdetto_frame,
        "Margine sano: rata sotto il 30% delle entrate in ogni anno dell'orizzonte.\n"
        "Da monitorare: la rata sale tra il 30% e il 40% delle entrate in almeno un anno.\n"
        "A rischio: la rata supera il 40% delle entrate, oppure il residuo mensile scende sotto zero, in almeno un anno.")

    sost_kpi_frame = tk.Frame(sost_col_dx, bg=self.COLOR_TOPLEVEL)
    sost_kpi_frame.pack(fill=tk.X, pady=(0, 8))

    _sost_kpi_col = [0]

    def _sost_kpi(parent, etichetta, tooltip=None):
        f = tk.Frame(parent, bg=self.COLOR_TOPLEVEL, highlightbackground=self.TEXT_COLOR, highlightthickness=1)
        col = _sost_kpi_col[0]
        _sost_kpi_col[0] += 1
        parent.grid_columnconfigure(col, weight=1, uniform="sost_kpi")
        f.grid(row=0, column=col, sticky="nsew", padx=2)
        tk.Label(f, text=etichetta, bg=self.COLOR_TOPLEVEL, fg=self.TEXT_COLOR,
                 font=("Arial", 8), anchor="w", justify="left").pack(fill=tk.X, padx=6, pady=(5, 0))
        v = tk.Label(f, text="—", bg=self.COLOR_TOPLEVEL, fg=self.COLOR_HEADER,
                     font=("Arial", 12, "bold"), anchor="w")
        v.pack(fill=tk.X, padx=6, pady=(0, 6))
        if tooltip:
            _sost_tooltip(f, tooltip)
        return v

    lbl_sost_rata_oggi = _sost_kpi(sost_kpi_frame, "Rata mensile oggi",
        tooltip="Quanto pagheresti di rata al mese, subito, con l'importo, il tasso e la durata inseriti (ammortamento francese, rata costante).")
    lbl_sost_pct_oggi = _sost_kpi(sost_kpi_frame, "Rata su entrate, oggi",
        tooltip="La rata di oggi come percentuale delle tue entrate nette di oggi (rata ÷ entrate × 100).")
    lbl_sost_pct_orizzonte = _sost_kpi(sost_kpi_frame, "Rata su entrate, a fine orizzonte",
        tooltip="La stessa percentuale, calcolata all'ultimo anno dell'orizzonte impostato, con entrate e spese proiettate secondo i tassi di crescita indicati.")
    lbl_sost_residuo_oggi = _sost_kpi(sost_kpi_frame, "Residuo mensile oggi",
        tooltip="Quanto resta ogni mese, oggi, dopo aver pagato spese fisse e rata (entrate − spese fisse − rata). Se negativo, la rata non è sostenibile subito.")
    lbl_sost_residuo_orizzonte = _sost_kpi(sost_kpi_frame, "Residuo mensile a fine orizzonte",
        tooltip="Lo stesso residuo, proiettato all'ultimo anno dell'orizzonte, con entrate e spese aggiornate secondo le crescite stimate.")

    cv_sost = tk.Canvas(sost_col_dx, bg=self.COLOR_TOPLEVEL, highlightthickness=0, height=150)
    cv_sost.pack(fill=tk.X, pady=(0, 8))

    sost_tree_frame = tk.Frame(sost_col_dx, bg=self.COLOR_TOPLEVEL)
    sost_tree_frame.pack(fill=tk.BOTH, expand=True)
    sost_cols = ("Anno", "Entrate", "Spese fisse", "Rata", "Residuo dopo rata", "Rata / entrate", "Stato")
    tree_sost = ttk.Treeview(sost_tree_frame, columns=sost_cols, show="headings", height=7)
    tree_sost.pack(side=tk.LEFT, fill=tk.BOTH, expand=True)
    for c in sost_cols:
        tree_sost.heading(c, text=c)
        tree_sost.column(c, width=110, anchor="center")
    tree_sost.column("Anno", width=80)
    sb_sost = ttk.Scrollbar(sost_tree_frame, orient="vertical", command=tree_sost.yview, style="Vertical.TScrollbar")
    sb_sost.pack(side=tk.RIGHT, fill=tk.Y)
    tree_sost.configure(yscrollcommand=sb_sost.set)
    tree_sost.tag_configure("g", foreground=self.COLOR_GREEN)
    tree_sost.tag_configure("y", foreground=self.COLOR_ORANGE)
    tree_sost.tag_configure("r", foreground=self.COLOR_RED)

    _sost_col_tips = {
        "Anno": "Anno di riferimento della proiezione (Oggi, Anno 1, Anno 2, ...).",
        "Entrate": "Entrate nette mensili stimate per quell'anno (crescono secondo 'Reddito %').",
        "Spese fisse": "Spese fisse mensili stimate per quell'anno, esclusa la rata (crescono secondo 'Costo vita %', cioè l'inflazione).",
        "Rata": "Rata mensile media di quell'anno (cambia da un certo anno in poi se è attivo il tasso variabile).",
        "Residuo dopo rata": "Quanto resta al mese quell'anno dopo aver pagato spese fisse e rata.",
        "Rata / entrate": "La rata di quell'anno come percentuale delle entrate di quell'anno.",
        "Stato": "Margine sano: rata sotto il 30% delle entrate.\nDa monitorare: rata tra il 30% e il 40%.\nA rischio: rata sopra il 40%, oppure residuo negativo.",
    }
    _sost_tip_tree = {"win": None, "col": None, "job": None, "pending_col": None}

    def _sost_tree_tooltip_nascondi(event=None):
        if _sost_tip_tree["job"] is not None:
            tree_sost.after_cancel(_sost_tip_tree["job"])
            _sost_tip_tree["job"] = None
        _sost_tip_tree["pending_col"] = None
        if _sost_tip_tree["win"] is not None:
            _sost_tip_tree["win"].destroy()
        _sost_tip_tree["win"] = None
        _sost_tip_tree["col"] = None

    def _sost_tree_mostra_ora(nome_col, x, y):
        _sost_tip_tree["job"] = None
        _sost_tip_tree["pending_col"] = None
        testo = _sost_col_tips.get(nome_col)
        if not testo:
            return
        win = tk.Toplevel(tree_sost)
        win.wm_overrideredirect(True)
        try:
            win.wm_attributes("-topmost", True)
        except tk.TclError:
            pass
        win.wm_geometry(f"+{x}+{y}")
        tk.Label(win, text=testo, bg="#ffffe0", fg="#000000", font=("Arial", 8),
                 justify="left", wraplength=260, relief="solid", borderwidth=1,
                 padx=6, pady=3).pack()
        _sost_tip_tree["win"] = win
        _sost_tip_tree["col"] = nome_col

    def _sost_tree_motion(event):
        if tree_sost.identify_region(event.x, event.y) != "heading":
            _sost_tree_tooltip_nascondi()
            return
        col_id = tree_sost.identify_column(event.x)
        try:
            nome_col = sost_cols[int(col_id.replace("#", "")) - 1]
        except (ValueError, IndexError):
            _sost_tree_tooltip_nascondi()
            return
        if nome_col == _sost_tip_tree["col"] or nome_col == _sost_tip_tree["pending_col"]:
            return
        _sost_tree_tooltip_nascondi()
        x = tree_sost.winfo_rootx() + event.x + 10
        y = tree_sost.winfo_rooty() + event.y + 15
        _sost_tip_tree["pending_col"] = nome_col
        _sost_tip_tree["job"] = tree_sost.after(1000, lambda: _sost_tree_mostra_ora(nome_col, x, y))

    tree_sost.bind("<Motion>", _sost_tree_motion)
    tree_sost.bind("<Leave>", _sost_tree_tooltip_nascondi)

    _sost_dati_grafico = [None]

    _sost_tip = {"k": None, "job": None, "t": 0.0, "aree": []}

    def _sost_tip_chiudi():
        if _sost_tip["job"]:
            try:
                cv_sost.after_cancel(_sost_tip["job"])
            except tk.TclError:
                pass
            _sost_tip["job"] = None
        if _sost_tip["k"] is None:
            return
        _sost_tip["k"] = None
        try:
            cv_sost.itemconfigure("contorno", outline="")
            if self.tooltip_win and self.tooltip_win.winfo_exists():
                self.tooltip_win.withdraw()
        except tk.TclError:
            pass

    def _sost_contenuto_barra(r):
        eur = lambda v: f"{_it(v)} €"
        stati = {"g": "Margine sano", "y": "Da monitorare", "r": "A rischio"}
        cls = {"g": "ok", "y": None, "r": "ko"}[r["stato"]]
        el = [("titolo", "Oggi" if r["anno"] == 0 else f"Anno {r['anno']}"), ("sep",),
              ("riga", " ", "Entrate", [eur(r["entrate"])], None, None),
              ("riga", " ", "Spese fisse", [eur(r["spese"])], None, None),
              ("riga", " ", "Rata", [eur(r["rata"])], None, None),
              ("sep",),
              ("riga", " ", "Residuo mensile", [eur(r["residuo"])], None, ["ko" if r["residuo"] < 0 else "ok"]),
              ("riga", " ", "Rata / entrate", [f"{_it(r['pct'], 1)} %"], min(max(r["pct"] / 100, 0.0), 1.0), [cls]),
              ("nota", stati[r["stato"]])]
        return {"elementi": el, "barra": "ko"}

    def _sost_barra_sotto(x, y):
        return next((n for n, (a, b, c, d) in enumerate(_sost_tip["aree"]) if a <= x <= c and b <= y <= d), None)

    def _sost_sorveglia():
        _sost_tip["job"] = None
        try:
            px, py = cv_sost.winfo_pointerxy()
            if cv_sost.winfo_viewable() and _sost_barra_sotto(px - cv_sost.winfo_rootx(), py - cv_sost.winfo_rooty()) == _sost_tip["k"]:
                _sost_tip["job"] = cv_sost.after(150, _sost_sorveglia)
            else:
                _sost_tip_chiudi()
        except tk.TclError:
            pass

    def _sost_hover(e):
        righe = _sost_dati_grafico[0]
        k = _sost_barra_sotto(e.x, e.y)
        if k is None or not righe or k >= len(righe):
            return
        if k == _sost_tip["k"] and (_tooltip_visibile(self) or time.monotonic() - _sost_tip["t"] < 0.4):
            return
        _sost_tip_chiudi()
        _sost_tip["k"] = k
        _sost_tip["t"] = time.monotonic()
        a = _sost_tip["aree"][k]
        cv_sost.itemconfigure(f"barra{k}", outline=self.TEXT_COLOR)
        sinistra = cv_sost.winfo_rootx() + int(a[0])
        destra = cv_sost.winfo_rootx() + int(a[2])
        alto = cv_sost.winfo_rooty()

        def _posiziona(lw, lh):
            px = destra + 12 if destra + 12 + lw <= cv_sost.winfo_screenwidth() else sinistra - 12 - lw
            py = min(alto, cv_sost.winfo_screenheight() - lh - 40)
            return max(px, 0), max(py, 0)
        esegui_disegno_ricco(self, _sost_contenuto_barra(righe[k]), e.x_root, e.y_root, _posiziona)
        _sost_tip["job"] = cv_sost.after(150, _sost_sorveglia)

    def _sost_disegna_grafico(righe):
        _sost_tip_chiudi()
        _sost_tip["aree"] = []
        cv_sost.delete("all")
        cw = cv_sost.winfo_width()
        ch = cv_sost.winfo_height()
        if cw < 10 or ch < 10 or not righe:
            return
        pad_l, pad_r, pad_t, pad_b = 15, 15, 10, 20
        n = len(righe)
        larghezza_col = (cw - pad_l - pad_r) / n
        SOGLIA_CAP = 100.0
        RANGE_COMPRESSO = 25.0

        def _scala_pct(pct):
            if pct <= SOGLIA_CAP:
                return pct
            eccesso = pct - SOGLIA_CAP
            return SOGLIA_CAP + RANGE_COMPRESSO * (eccesso / (eccesso + RANGE_COMPRESSO))

        pct_max_reale = max(r["pct"] for r in righe)
        max_pct = max(50.0, _scala_pct(pct_max_reale)) * 1.15
        colori = {"g": "#2e9e5b", "y": "#d4a017", "r": "#c0392b"}
        for i, r in enumerate(righe):
            x0 = pad_l + i * larghezza_col + larghezza_col * 0.2
            x1 = pad_l + i * larghezza_col + larghezza_col * 0.8
            y1 = ch - pad_b
            pct_disegno = _scala_pct(r["pct"])
            y0 = pad_t + (1 - pct_disegno / max_pct) * (ch - pad_t - pad_b)
            cv_sost.create_rectangle(x0, y0, x1, y1, fill=colori[r["stato"]], outline="")
            cv_sost.create_rectangle(x0, y0, x1, y1, outline="", width=2, tags=("contorno", f"barra{i}"))
            _sost_tip["aree"].append((pad_l + i * larghezza_col, pad_t, pad_l + (i + 1) * larghezza_col, ch))
            if r["pct"] > SOGLIA_CAP:
                cv_sost.create_text((x0 + x1) / 2, y0 - 8, text=f"{_fmt_it(r['pct'], ',.0f')}%",
                                     font=("Arial", 7, "bold"), fill=colori[r["stato"]])
            etichetta = "oggi" if r["anno"] == 0 else f"+{r['anno']}"
            cv_sost.create_text((x0 + x1) / 2, ch - pad_b + 10, text=etichetta, font=("Arial", 7), fill=self.TEXT_COLOR)
        yy40 = pad_t + (1 - 40 / max_pct) * (ch - pad_t - pad_b)
        yy30 = pad_t + (1 - 30 / max_pct) * (ch - pad_t - pad_b)
        if abs(yy30 - yy40) < 11:
            yy_media = (yy30 + yy40) / 2
            cv_sost.create_line(pad_l, yy_media, cw - pad_r, yy_media, fill=self.TEXT_COLOR, dash=(2, 3))
            cv_sost.create_text(cw - pad_r, yy_media - 8, text="30-40%", anchor="e", font=("Arial", 7), fill=self.TEXT_COLOR)
        else:
            cv_sost.create_line(pad_l, yy40, cw - pad_r, yy40, fill=self.TEXT_COLOR, dash=(2, 3))
            cv_sost.create_text(cw - pad_r, yy40 - 7, text="40%", anchor="e", font=("Arial", 7), fill=self.TEXT_COLOR)
            cv_sost.create_line(pad_l, yy30, cw - pad_r, yy30, fill=self.TEXT_COLOR, dash=(2, 3))
            cv_sost.create_text(cw - pad_r, yy30 + 9, text="30%", anchor="e", font=("Arial", 7), fill=self.TEXT_COLOR)

    def _sost_numero(var, default=0.0):
        try:
            testo = var.get().replace("€", "").replace("%", "").strip()
            testo = testo.replace(".", "").replace(",", ".")
            return float(testo)
        except ValueError:
            return default

    def sost_calcola(*_):
        entrate0 = _sost_numero(var_sost_entrate, 0.0)
        spese0 = _sost_numero(var_sost_spese, 0.0)
        capitale = _sost_numero(var_sost_capitale, 0.0)
        tasso = _sost_numero(var_sost_tasso, 0.0)
        try:
            anni = max(1, min(50, -(-_parse_durata_mesi(var_sost_durata.get()) // 12)))
        except ValueError:
            anni = 1
        try:
            orizzonte = max(1, min(50, int(_sost_numero(var_sost_orizzonte, 1))))
        except ValueError:
            orizzonte = 1
        inflazione = _sost_numero(var_sost_inflazione, 0.0)
        crescita = _sost_numero(var_sost_crescita, 0.0)
        stress_on = var_sost_stress.get()
        stress_delta = _sost_numero(var_sost_stress_delta, 0.0)
        try:
            stress_anno = max(1, int(_sost_numero(var_sost_stress_anno, 1)))
        except ValueError:
            stress_anno = 1

        dati_piani = None
        spese_nette = spese0
        if sost_sel["ids"]:
            dati_piani, err = _sost_da_piani(sost_sel["ids"], datetime.date.today(), stress_on,
                                             stress_delta, stress_anno)
            if err:
                self.show_custom_warning("Finanziamenti", err)
                return
            capitale, tasso, anni = dati_piani["residuo"], dati_piani["tasso"], dati_piani["anni"]
            orizzonte = min(orizzonte, anni)
            var_sost_capitale.set(_fmt_it(capitale))
            var_sost_tasso.set(_fmt_it(tasso))
            var_sost_durata.set(str(anni))
            var_sost_orizzonte.set(str(orizzonte))
            if var_sost_incluse.get():
                spese_nette = max(0.0, spese0 - dati_piani["gia_pagate"])
            lbl_sost_piani.config(text="Piani usati: " + ", ".join(dati_piani["nomi"]))

        errori = []
        if not (0 < entrate0 <= 50000):
            errori.append("le entrate nette mensili devono essere tra 1 e 50.000 €")
        if not (0 <= spese0 <= 50000):
            errori.append("le spese fisse mensili devono essere tra 0 e 50.000 €")
        if dati_piani is None and not (0 < capitale <= 2000000):
            errori.append("l'importo del finanziamento deve essere tra 1 e 2.000.000 €")
        if dati_piani is None and not (0 <= tasso <= 30):
            errori.append("il tasso d'interesse annuo deve essere tra 0% e 30%")
        if not (0 <= inflazione <= 30):
            errori.append("la crescita annua del costo della vita deve essere tra 0% e 30%")
        if not (0 <= crescita <= 30):
            errori.append("la crescita annua del reddito deve essere tra 0% e 30%")
        if dati_piani is None and not (1 <= anni <= 35):
            errori.append("la durata del finanziamento deve essere tra 1 e 35 anni")
        if not (1 <= orizzonte <= anni):
            errori.append("l'orizzonte osservato deve essere tra 1 anno e la durata del piano")
        if stress_on:
            if not (0 <= stress_delta <= 20):
                errori.append("il rialzo tassi stimato deve essere tra 0 e 20 punti percentuali")
            if not (1 <= stress_anno < anni):
                errori.append("l'anno di partenza del rialzo tassi deve cadere prima della fine del piano")
        if errori:
            self.show_custom_warning("Valori non validi", "Correggi i seguenti campi:\n- " + "\n- ".join(errori))
            return

        righe = _sost_calcola_righe(entrate0, spese_nette, capitale, tasso, anni, orizzonte, inflazione,
                                     crescita, stress_on, stress_delta, stress_anno,
                                     dati_piani["rate"] if dati_piani else None)
        primo, ultimo = righe[0], righe[-1]

        rank = {"g": 0, "y": 1, "r": 2}
        peggiore = "g"
        for r in righe:
            if rank[r["stato"]] > rank[peggiore]:
                peggiore = r["stato"]

        if peggiore == "g":
            lbl_sost_stato.config(text="✔  Sostenibile", fg=self.COLOR_GREEN)
            testo_verdetto = (
                f"Nell'arco di {orizzonte} anni la rata resta sotto il 30% delle entrate stimate. "
                f"Oggi assorbe {_fmt_it(primo['pct'], ',.1f')}% delle entrate; tra {orizzonte} anni la stima è "
                f"{_fmt_it(ultimo['pct'], ',.1f')}%."
            )
        elif peggiore == "y":
            lbl_sost_stato.config(text="⚠  Da monitorare", fg=self.COLOR_ORANGE)
            testo_verdetto = (
                "In almeno un anno dell'orizzonte la rata sale tra il 30% e il 40% delle entrate. "
                "Non è allarmante, ma conviene costruire un fondo di emergenza più solido."
            )
        else:
            lbl_sost_stato.config(text="✖  A rischio", fg=self.COLOR_RED)
            testo_verdetto = (
                "In almeno un anno dell'orizzonte il residuo dopo la rata scende sotto zero, oppure la rata "
                "supera il 40% delle entrate. Conviene rivedere importo, durata o margine di reddito prima di procedere."
            )
        lbl_sost_verdetto.config(text=testo_verdetto)

        lbl_sost_rata_oggi.config(text=f"{_fmt_it(primo['rata'])} €")
        lbl_sost_pct_oggi.config(text=f"{_fmt_it(primo['pct'], ',.1f')} %")
        lbl_sost_pct_orizzonte.config(text=f"{_fmt_it(ultimo['pct'], ',.1f')} %")
        lbl_sost_residuo_oggi.config(text=f"{_fmt_it(primo['residuo'])} €")
        lbl_sost_residuo_orizzonte.config(text=f"{_fmt_it(ultimo['residuo'])} €")

        for row in tree_sost.get_children():
            tree_sost.delete(row)
        for r in righe:
            etichetta_anno = "Oggi" if r["anno"] == 0 else f"Anno {r['anno']}"
            stato_testo = {"g": "Margine sano", "y": "Da monitorare", "r": "A rischio"}[r["stato"]]
            tree_sost.insert("", "end", values=(
                etichetta_anno, f"{_fmt_it(r['entrate'])} €", f"{_fmt_it(r['spese'])} €", f"{_fmt_it(r['rata'])} €",
                f"{_fmt_it(r['residuo'])} €", f"{_fmt_it(r['pct'], ',.1f')} %", stato_testo
            ), tags=(r["stato"],))

        self.sostenibilita_righe = righe
        self.sostenibilita_parametri = {
            "entrate0": entrate0, "spese0": spese0, "capitale": capitale, "tasso": tasso,
            "anni": anni, "orizzonte": orizzonte, "inflazione": inflazione, "crescita": crescita,
            "stress_on": stress_on, "stress_delta": stress_delta, "stress_anno": stress_anno,
            "peggiore": peggiore,
            "piani": dati_piani["nomi"] if dati_piani else [],
            "spese_nette": spese_nette,
        }
        _sost_dati_grafico[0] = righe
        sost_frame.after(30, lambda: _sost_disegna_grafico(righe))

    def sost_reset():
        _sost_applica_selezione([])
        var_sost_incluse.set(True)
        var_sost_entrate.set(sost_entrate_default)
        var_sost_spese.set(sost_spese_default)
        var_sost_capitale.set("180000")
        var_sost_tasso.set("3,2")
        var_sost_durata.set("25")
        var_sost_orizzonte.set("10")
        var_sost_inflazione.set("2,0")
        var_sost_crescita.set("1,0")
        var_sost_stress.set(False)
        var_sost_stress_delta.set("2,0")
        var_sost_stress_anno.set("3")
        sost_calcola()

    def _sost_toggle_stress(*_):
        stato = "normal" if var_sost_stress.get() else "disabled"
        ent_sost_stress_delta.config(state=stato)
        ent_sost_stress_anno.config(state=stato)

    btn_sost_calcola.bind("<Button-1>", lambda e: sost_calcola())
    btn_sost_reset.bind("<Button-1>", lambda e: sost_reset())
    var_sost_stress.trace_add("write", lambda *_: (_sost_toggle_stress(), sost_calcola()))
    cv_sost.bind("<Motion>", _sost_hover)
    cv_sost.bind("<Configure>", lambda e: (_sost_disegna_grafico(_sost_dati_grafico[0]) if _sost_dati_grafico[0] else None))

    tk.Label(sost_frame, text="Stima indicativa a fini di pianificazione personale, non una valutazione creditizia.",
             bg=self.COLOR_TOPLEVEL, fg=self.TEXT_COLOR, font=("Arial", 8, "italic")).pack(anchor="w", pady=(6, 0))

    _sost_toggle_stress()

    fin_frame = crea_tab_finanziamenti(self, notebook)

    common_button_frame = tk.Frame(root,bg=self.COLOR_TOPLEVEL, padx=10, pady=10)
    common_button_frame.grid(row=1, column=0, sticky="ew")
    img_esp_riep = self.icone_gui.get("stampa")
    btn_esp_riep = ttk.Label(common_button_frame, compound="left", image=img_esp_riep, text=" Esporta Riepilogo" if img_esp_riep else "Esporta Riepilogo", background=self.COLOR_WIDGET_BG, foreground=self.TEXT_COLOR, cursor="hand2", padding=(10, 5))
    btn_esp_riep.pack(side=tk.LEFT, padx=5)
    btn_esp_riep.bind("<Button-1>", lambda e: esporta_dati_con_preview())
    img_chiudi_riep = self.icone_gui.get("chiudi")
    btn_chiudi_riep = ttk.Label(common_button_frame, compound="left", image=img_chiudi_riep, text=" Chiudi" if img_chiudi_riep else "Chiudi", background=self.COLOR_WIDGET_BG, foreground=self.TEXT_COLOR, cursor="hand2", padding=(10, 5))
    btn_chiudi_riep.pack(side=tk.LEFT, padx=5)
    btn_chiudi_riep.bind("<Button-1>", lambda e: (self.after(0, self.imp_entry.focus_set), common_button_frame.winfo_toplevel().destroy()))
    barra_fin = tk.Frame(fin_frame.colonna_sx, bg=self.COLOR_TOPLEVEL)
    barra_fin.pack(side=tk.BOTTOM, fill=tk.X, pady=(6, 0),
                   before=fin_frame.colonna_sx.winfo_children()[0])
    _pulsante_fin(self, barra_fin, "Esporta Riepilogo", esporta_dati_con_preview, "stampa").pack(side=tk.LEFT, padx=(0, 6))
    _pulsante_fin(self, barra_fin, "Chiudi",
                  lambda: (self.after(0, self.imp_entry.focus_set), root.destroy()), "chiudi").pack(side=tk.LEFT)

    def _barra_comune_visibile(event=None):
        if notebook.select() == str(fin_frame):
            common_button_frame.grid_remove()
        else:
            common_button_frame.grid()
    notebook.bind("<<NotebookTabChanged>>", _barra_comune_visibile)
    _barra_comune_visibile()    

    root.deiconify()

