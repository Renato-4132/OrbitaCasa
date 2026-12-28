import os
import json
import sys
import datetime
import calendar
from collections import defaultdict
import tkinter as tk
from tkinter import ttk, filedialog

from moduli.modello_spesa import campo, SpesaEntry, METODI_PAGAMENTO_EMOJI, metodo_pagamento_pulito
from moduli.mappa_conti_trasferimenti import costruisci_mappa_conti_da_trasferimenti, conto_da_mappa
from moduli.community_pool import _pannello_filtri
from moduli.metodo_503020 import quote, _calcola_503020, COLORI_CLASSI
from moduli.analisi_categorie import _movimenti, _fmt_it, _btn, _componi_testo, MESI

COLORI_ANNI = ["#61AFEF", "#E5C07B", "#C678DD", "#98C379", "#E06C75", "#56B6C2",
               "#D19A66", "#ABB2BF", "#FF79C6", "#F1FA8C", "#8BE9FD", "#BD93F9"]
TUTTI = "Tutti"
PIANIFICATA = "PIANIFICATA·"
COLORE_FUTURO = "#E5C07B"
COLORE_PIANIFICATA = "#61AFEF"
COLORE_BUDGET = "#FF8C00"
COLORE_SFORATO = "#C08081"


def _somme(movs, oggi, giorno_limite=31):
    out = defaultdict(lambda: defaultdict(float))
    for d, v in movs:
        if d > oggi or d.day > giorno_limite:
            continue
        out[(d.year, d.month)][campo(v, "categoria", "")] += abs(float(campo(v, "importo", 0.0)))
    return out


def _confronto(movs, anno, mese, oggi):
    parziale = (anno, mese) == (oggi.year, oggi.month) and oggi.day < calendar.monthrange(anno, mese)[1]
    somme = _somme(movs, oggi, oggi.day if parziale else 31)
    date = [d for d, _ in movs if d <= oggi]
    if not date:
        return None
    primo = (min(date).year, min(date).month)
    precedenti = []
    a, m = anno, mese
    for _ in range(12):
        m -= 1
        if m == 0:
            a, m = a - 1, 12
        if (a, m) < primo:
            break
        precedenti.append((a, m))
    if len(precedenti) < 3:
        return None
    attuale = somme.get((anno, mese), {})
    scorso = somme.get((anno - 1, mese), {})
    categorie = set(attuale)
    for k in precedenti:
        categorie |= set(somme.get(k, {}))
    righe = []
    for c in categorie:
        media = sum(somme.get(k, {}).get(c, 0.0) for k in precedenti) / len(precedenti)
        ora = attuale.get(c, 0.0)
        anno_prima = scorso.get(c, 0.0) if (anno - 1, mese) >= primo else None
        righe.append((c, ora, media, ora - media, anno_prima))
    righe.sort(key=lambda r: r[3], reverse=True)
    return righe, len(precedenti), parziale


def _uscite(movs, fino):
    return [(d, v, abs(float(campo(v, "importo", 0.0)))) for d, v in movs
            if d <= fino]


def _riepilogo(movs, anno, mese, oggi):
    tutte = _uscite(movs, oggi)
    del_mese = [x for x in tutte if (x[0].year, x[0].month) == (anno, mese)]
    corrente = (anno, mese) == (oggi.year, oggi.month)
    fine = oggi if corrente else datetime.date(anno, mese, calendar.monthrange(anno, mese)[1])
    da_inizio = sum(i for d, _, i in tutte if d.year == anno and d <= fine)
    try:
        taglio = fine.replace(year=anno - 1)
    except ValueError:
        taglio = fine.replace(year=anno - 1, day=28)
    if corrente is False and mese == 2:
        taglio = datetime.date(anno - 1, 2, calendar.monthrange(anno - 1, 2)[1])
    prima = sum(i for d, _, i in tutte if d.year == anno - 1 and d <= taglio)
    return del_mese, sum(i for _, _, i in del_mese), da_inizio, prima


def _previsione(movs, anno, mese, oggi, n, speso):
    resto = 0.0
    a, m = anno, mese
    tutte = _uscite(movs, oggi)
    for _ in range(n):
        m -= 1
        if m == 0:
            a, m = a - 1, 12
        resto += sum(i for d, _, i in tutte if (d.year, d.month) == (a, m) and d.day > oggi.day)
    return speso + resto / n


def _periodo(movs, anno, mese, oggi):
    tutte = _uscite(movs, oggi)
    scelte = [x for x in tutte if (anno is None or x[0].year == anno) and (mese is None or x[0].month == mese)]
    primo = min((d for d, _, _ in tutte), default=oggi)
    mesi, a, m = 0, primo.year, primo.month
    while (a, m) <= (oggi.year, oggi.month):
        if (anno is None or a == anno) and (mese is None or m == mese):
            mesi += 1
        a, m = (a + 1, 1) if m == 12 else (a, m + 1)
    prima = None
    if anno is not None and mese is None and (primo.year, primo.month) <= (anno - 1, 1):
        if anno == oggi.year:
            giorno = min(oggi.day, calendar.monthrange(anno - 1, oggi.month)[1])
            taglio = datetime.date(anno - 1, oggi.month, giorno)
        else:
            taglio = datetime.date(anno - 1, 12, 31)
        prima = [x for x in tutte if x[0].year == anno - 1 and x[0] <= taglio]
    tot, rif = defaultdict(float), defaultdict(float)
    for _, v, i in scelte:
        tot[campo(v, "categoria", "")] += i
    for _, v, i in prima or []:
        rif[campo(v, "categoria", "")] += i
    righe = []
    for c in set(tot) | set(rif):
        ora = tot.get(c, 0.0)
        r = None if prima is None else rif.get(c, 0.0)
        righe.append((c, ora, r, None if r is None else ora - r, ora / max(1, mesi)))
    righe.sort(key=lambda x: x[1], reverse=True)
    return scelte, righe, max(1, mesi), None if prima is None else sum(rif.values())


def _filtra(self, voci, spec):
    if not spec:
        return list(voci)
    import __main__ as _app
    profilo = getattr(_app, "PROFILO_ATTIVO", "Principale")
    gestore = profilo if profilo != "Principale" else os.path.basename(os.getcwd())
    nomi = [p.get("nome", "") if isinstance(p, dict) else p for p in getattr(self, "nomi_partecipanti", None) or []]
    if spec["partecipante"] and self._gestore_partecipa() and gestore not in nomi:
        nomi.append(gestore)
    cerca_conto = spec["conto"]
    agganci = costruisci_mappa_conti_da_trasferimenti(_app.PORTAFOGLIO_BANCARIO) if cerca_conto else {}
    uso, out = {}, []
    metodo = metodo_pagamento_pulito(spec["metodo"]) if spec["metodo"] else ""
    chi = spec["partecipante"].split("· ", 1)[-1].lower()
    for d, v in sorted(voci, key=lambda x: x[0], reverse=True):
        desc = str(campo(v, "descrizione", "")).lower()
        importo = float(campo(v, "importo", 0.0))
        conto = ""
        if cerca_conto:
            conto = self._conto_effettivo(v) or conto_da_mappa(
                agganci, uso, d.strftime("%d-%m-%Y"), campo(v, "importo", 0.0), campo(v, "tipo", ""))
        owner = next((n for n in nomi if any(f"{i}{n}".lower() in desc or f"{i} {n}".lower() in desc
                                             for i in ("PER·", "CTP·", "CNT·"))), "")
        tags = " ".join(campo(v, "hashtag", []) or []).lower()
        if ((spec["categoria"] and str(campo(v, "categoria", "")).lower() != spec["categoria"].lower())
                or (chi and owner.lower() != chi)
                or (cerca_conto and conto != cerca_conto)
                or (metodo and campo(v, "metodo_pagamento", "") != metodo)
                or any(t not in tags for t in spec["tag"])
                or (spec["testo"] and spec["testo"] not in desc)
                or (spec["imp_da"] is not None and importo < spec["imp_da"])
                or (spec["imp_a"] is not None and importo > spec["imp_a"])
                or (spec["da"] and d < spec["da"]) or (spec["a"] and d > spec["a"])):
            continue
        out.append((d, v))
    out.reverse()
    return out


def _componi_movimenti(self, reali, oggi, ricorrenze, pianificate):
    out = [(d, v) for d, v in reali if ricorrenze or d <= oggi]
    if not pianificate or not hasattr(self, "ottieni_promemoria_mese"):
        return out
    collegate = self.ids_spese_pianificate()
    out = [(d, v) for d, v in out
           if campo(v, "tipo", "") == "Entrata" or campo(v, "id_spesa", None) not in collegate]
    a, m = min((d for d, _ in reali), default=oggi).timetuple()[:2]
    while a <= oggi.year + 1:
        for piano in self.ottieni_promemoria_mese(a, m):
            quota = float(piano.get("quota_mese", piano.get("quota", 0.0)) or 0.0)
            if quota:
                nome = piano.get("nome") or piano.get("categoria", "")
                out.append((datetime.date(a, m, calendar.monthrange(a, m)[1]),
                            SpesaEntry.nuova(piano.get("categoria", ""), f"{PIANIFICATA} {nome}", quota, "Uscita",
                                             conto=piano.get("conto", ""))))
        a, m = (a + 1, 1) if m == 12 else (a, m + 1)
    return out


SPIEGA_503020 = {
    "Bisogni": ("Spese necessarie: casa, bollette,", "spesa alimentare, salute, trasporti."),
    "Desideri": ("Spese a cui potresti rinunciare:", "svago, ristoranti, viaggi, shopping."),
    "Risparmio": ("Quello che metti da parte, nelle", "categorie di classe Risparmio."),
}




def _numero(testo):
    t = str(testo).replace("€", "").replace("%", "").strip()
    try:
        return float(t.replace(".", "").replace(",", "."))
    except ValueError:
        return None


def _serie_grafico(colonne):
    if "Entrate" in colonne:
        return ["Entrate", "Uscite"]
    if "Media" in colonne:
        return ["Mese", "Media"]
    if "Totale" in colonne:
        return ["Totale"]
    return [c for c in colonne if c.isdigit()]


def crea_pdf_vista(file, titolo, testo, colonne, righe):
    import pymupdf as fitz
    for a, b in (("│", "|"), ("┼", "+"), ("┬", "+"), ("┴", "+"), ("─", "-"), ("═", "="), ("…", "...")):
        testo = testo.replace(a, b)
    larghezza, altezza, margine = 842, 595, 40
    doc = fitz.open()
    linee = testo.split("\n")
    corpo_font = min(8, (larghezza - 2 * margine) / (max(len(x) for x in linee) * 0.6))
    pagina, y = doc.new_page(width=larghezza, height=altezza), margine
    for linea in linee:
        if y > altezza - margine:
            pagina, y = doc.new_page(width=larghezza, height=altezza), margine
        pagina.insert_text((margine, y), linea, fontname="cour", fontsize=corpo_font)
        y += corpo_font + 2

    serie = _serie_grafico(colonne)
    dati = [r for r in righe if r[0] != "TOTALE"]
    valori = [[_numero(r[colonne.index(n)]) or 0.0 for n in serie] for r in dati]
    massimo = max((abs(v) for riga in valori for v in riga), default=0)
    if serie and massimo:
        tinte = [tuple(int(c[i:i + 2], 16) / 255 for i in (1, 3, 5)) for c in COLORI_ANNI]
        passo = max(16, len(serie) * 8 + 6)
        spessore = (passo - 6) / len(serie)
        sx, spazio = margine + 140, larghezza - 2 * margine - 220
        y = altezza
        for riga, numeri in zip(dati, valori):
            if y + passo > altezza - margine:
                pagina, y = doc.new_page(width=larghezza, height=altezza), margine
                pagina.insert_text((margine, y), titolo[0], fontname="hebo", fontsize=13)
                for k, nome in enumerate(serie):
                    x = margine + k * 90
                    pagina.draw_rect(fitz.Rect(x, y + 10, x + 10, y + 20), color=None, fill=tinte[k % len(tinte)])
                    pagina.insert_text((x + 14, y + 19), nome, fontname="helv", fontsize=9)
                y += 34
            pagina.insert_text((margine, y + passo / 2), str(riga[0])[:28], fontname="helv", fontsize=8)
            for k, v in enumerate(numeri):
                alto = y + k * spessore
                fine = sx + spazio * abs(v) / massimo
                pagina.draw_rect(fitz.Rect(sx, alto, max(sx + 0.5, fine), alto + spessore), color=None,
                                 fill=tinte[k % len(tinte)])
                pagina.insert_text((fine + 4, alto + spessore - 1), _fmt_it(v), fontname="helv", fontsize=6)
            y += passo
    doc.save(file)
    doc.close()


def crea_excel_vista(file, titolo, colonne, righe, esatte):
    from openpyxl import Workbook
    from openpyxl.chart import BarChart, Reference
    from openpyxl.styles import Font, PatternFill, Alignment
    from openpyxl.utils import get_column_letter
    from openpyxl.cell.cell import ILLEGAL_CHARACTERS_RE

    testuali = ("Data", "Categoria", "Descrizione", "Origine")
    mesi_brevi = [m[:3] for m in MESI]
    wb = Workbook()
    ws = wb.active
    ws.title = "Griglia"
    for i, riga in enumerate(titolo, 1):
        cella = ws.cell(i, 1, riga)
        cella.font = Font(bold=i == 1, size=14 if i == 1 else 10, color="2C3E50")
    testa = len(titolo) + 2
    for j, nome in enumerate(colonne, 1):
        cella = ws.cell(testa, j, nome)
        cella.font = Font(bold=True, color="FFFFFF")
        cella.fill = PatternFill("solid", fgColor="2C3E50")
        cella.alignment = Alignment(horizontal="center")

    dati = [r for r in righe if r[0] != "TOTALE"]
    primo, ultimo = testa + 1, testa + len(dati)
    totale = ultimo + 1
    lettera = {nome: get_column_letter(j) for j, nome in enumerate(colonne, 1)}

    def formula(nome, n):
        def c(x):
            return f"{lettera[x]}{n}"
        if nome == "Saldo":
            return f"={c('Entrate')}-{c('Uscite')}"
        if nome == "Progressivo":
            return f"=SUM({lettera['Saldo']}${primo}:{c('Saldo')})" if n != totale else None
        if nome == "Risparmio":
            return f'=IF({c("Entrate")}=0,"",{c("Saldo")}/{c("Entrate")})'
        if nome == "Differenza" and "Media" in lettera:
            return f"={c('Mese')}-{c('Media')}"
        if nome == "%" and "Media" in lettera:
            return f'=IF(N({c("Media")})=0,"",{c("Differenza")}/{c("Media")})'
        if nome == "Totale" and all(m in lettera for m in mesi_brevi):
            return f"=SUM({lettera[mesi_brevi[0]]}{n}:{lettera[mesi_brevi[-1]]}{n})"
        return None

    for n, riga in enumerate(dati, primo):
        precise = esatte.get(riga[0])
        for j, (nome, valore) in enumerate(zip(colonne, riga), 1):
            cella = ws.cell(n, j)
            numero = None if j == 1 and nome != "Data" or nome in testuali else _numero(valore)
            if nome == "Data":
                cella.value = datetime.datetime.strptime(valore, "%d-%m-%Y").date()
                cella.number_format = "DD-MM-YYYY"
            elif numero is None:
                if valore != "—":
                    cella.value = ILLEGAL_CHARACTERS_RE.sub("", str(valore))
                    cella.data_type = "s"
            else:
                if precise and nome in mesi_brevi:
                    numero = precise[mesi_brevi.index(nome)]
                f = formula(nome, n)
                cella.value = f or (numero / 100 if nome in ("%", "Risparmio") else numero)
                cella.number_format = "0%" if nome in ("%", "Risparmio") else "0" if nome == "N." else "#,##0.00;[Red]-#,##0.00"

    ws.cell(totale, 1, "TOTALE")
    for j, nome in enumerate(colonne, 1):
        cella = ws.cell(totale, j)
        cella.font = Font(bold=True)
        cella.fill = PatternFill("solid", fgColor="D9E1F2")
        if j == 1 or nome in testuali:
            continue
        col = lettera[nome]
        cella.value = formula(nome, totale) if nome in ("Saldo", "Risparmio", "%") else (
            None if nome == "Progressivo" else f"=SUM({col}{primo}:{col}{ultimo})")
        cella.number_format = "0%" if nome in ("%", "Risparmio") else "0" if nome == "N." else "#,##0.00;[Red]-#,##0.00"

    ws.freeze_panes = ws.cell(primo, 2)
    ws.auto_filter.ref = f"A{testa}:{get_column_letter(len(colonne))}{ultimo}"
    for j, nome in enumerate(colonne, 1):
        ws.column_dimensions[get_column_letter(j)].width = 45 if nome == "Descrizione" else 24 if j == 1 else 14

    serie = _serie_grafico(colonne)
    if serie and dati:
        grafico = BarChart()
        grafico.title = titolo[0]
        grafico.width, grafico.height = 24, 10
        grafico.x_axis.delete = grafico.y_axis.delete = False
        for nome in serie:
            j = colonne.index(nome) + 1
            grafico.add_data(Reference(ws, min_col=j, min_row=testa, max_row=ultimo), titles_from_data=True)
        grafico.set_categories(Reference(ws, min_col=1, min_row=primo, max_row=ultimo))
        ws.add_chart(grafico, f"A{totale + 3}")
    wb.save(file)


def apri_griglia(self):
    if getattr(self, "griglia_popup", None) is not None and self.griglia_popup.winfo_exists():
        self.griglia_popup.deiconify()
        self.griglia_popup.lift()
        self.griglia_popup.focus_force()
        return
    oggi = datetime.date.today()
    reali = _movimenti(self, filtrati=False)
    base = _componi_movimenti(self, reali, oggi, False, False)
    tutti = list(base)
    movs = [x for x in tutti if campo(x[1], "tipo", "") == "Uscita"]
    anni = sorted({d.year for d, _ in reali} | {oggi.year}, reverse=True)
    bg = self.COLOR_WIDGET_BG

    win = tk.Toplevel(self)
    self.griglia_popup = win
    win.title("Griglia Statistiche")
    win.configure(bg=bg)
    w, h = 1366, 633
    win.geometry(f"{w}x{h}+{max(0, (win.winfo_screenwidth() - w) // 2)}+{max(0, (win.winfo_screenheight() - h) // 2)}")
    win.minsize(w, h)
    win.bind("<Escape>", lambda e: win.destroy())

    anno_var = tk.StringVar(value=str(oggi.year))
    mese_var = tk.StringVar(value=MESI[oggi.month - 1])
    vista = tk.StringVar(value="cat")

    barra = tk.Frame(win, bg=bg)
    barra.pack(fill="x", padx=14, pady=(10, 6))
    for nome, var, valori, larg in (("Mese", mese_var, [TUTTI] + list(MESI), 11),
                                    ("Anno", anno_var, [TUTTI] + [str(a) for a in anni], 7)):
        tk.Label(barra, text=nome, bg=bg, fg=self.COLOR_TEXT).pack(side="left", padx=(0, 4))
        cb = ttk.Combobox(barra, textvariable=var, values=valori, width=larg, state="readonly", style="Border.TCombobox")
        cb.pack(side="left", padx=(0, 8))
        cb.bind("<<ComboboxSelected>>", lambda e: aggiorna())

    tipo_var = tk.StringVar(value="Uscita")
    tipi = {}

    def scegli_tipo(tipo):
        tipo_var.set(tipo)
        movs[:] = [x for x in tutti if campo(x[1], "tipo", "") == tipo]
        aggiorna()

    for tipo, testo in (("Uscita", "Uscite"), ("Entrata", "Entrate")):
        tipi[tipo] = _btn(self, barra, "report", testo, lambda t=tipo: scegli_tipo(t), side="left")

    ric_var, pian_var = tk.BooleanVar(value=False), tk.BooleanVar(value=False)

    def fino():
        if not (ric_var.get() or pian_var.get()):
            return oggi
        scelto = oggi.year if anno_var.get() == TUTTI else int(anno_var.get())
        return datetime.date(max(oggi.year, scelto), 12, 31)

    def bene(diff):
        return diff > 0.005 if tipo_var.get() == "Entrata" else diff <= 0.005

    def nome_tipo():
        return "Entrate" if tipo_var.get() == "Entrata" else "Uscite"

    def n_mesi(anno, mese):
        return 1 if anno and mese else _periodo(movs, anno, mese, fino())[2]

    def budget_categorie(anno, mese):
        spec = pann["spec"]()
        altri = spec and any(v not in (None, "", []) for k, v in spec.items() if k != "categoria")
        if tipo_var.get() != "Uscita" or altri:
            return {}

        def puliti(raw):
            out = {}
            for k, v in (raw or {}).items():
                try:
                    if float(v) > 0:
                        out[str(k).strip().title()] = float(v)
                except (TypeError, ValueError):
                    pass
            return out

        mensili = puliti(getattr(self, "budget_categorie", {}))
        annuali = puliti(getattr(self, "budget_annuale_categorie", {}))
        quanti = n_mesi(anno, mese)
        out = {c: v * quanti for c, v in mensili.items()}
        if anno and not mese:
            out.update(annuali)
        return out

    def disegna_503020():
        if not barra_503020.winfo_manager():
            return
        barra_503020.delete("all")
        anno = None if anno_var.get() == TUTTI else int(anno_var.get())
        mese = None if mese_var.get() == TUTTI else MESI.index(mese_var.get()) + 1
        config = getattr(sys.modules.get("__main__"), "app_config_globale", {})
        entrate, classi, _na = _calcola_503020(self, anno, mese, bool(config.get("includi_futuri_analisi", True)))
        w = max(barra_503020.winfo_width(), 300)
        if entrate <= 0 or not any(classi[n] for n, _q in quote(self)):
            testo = "nessuna entrata nel periodo" if entrate <= 0 else "nessuna categoria con classe"
            barra_503020.create_text(w / 2, 11, text=f"{'/'.join(str(q) for _n, q in quote(self))}: {testo}", fill=self.TEXT_COLOR, font=("Arial", 9))
            return
        terzo = w / 3
        for i, (nome, quota) in enumerate(quote(self)):
            pct = max(0.0, classi[nome]) / entrate * 100
            risparmio = nome == "Risparmio"
            ok = pct >= quota if risparmio else pct <= quota
            x0, x1 = i * terzo + 4, (i + 1) * terzo - 4
            barra_503020.create_text(
                (x0 + x1) / 2, 9, font=("Arial", 9, "bold"),
                fill=self.TEXT_COLOR if ok else self.COLOR_RED_SMOOTH,
                text=f"{nome} {classi[nome] / entrate * 100:.0f}% ({'min' if risparmio else 'max'} {quota}%)  {euro(classi[nome])}")
            barra_503020.create_rectangle(x0, 19, x1, 23, outline="", fill=self.COLOR_WIDGET_BG)
            barra_503020.create_rectangle(x0, 19, x0 + (x1 - x0) * min(pct, 100) / 100, 23, outline="",
                                          fill=COLORI_CLASSI[nome])
            segno = x0 + (x1 - x0) * quota / 100
            barra_503020.create_line(segno, 17, segno, 25, fill=self.TEXT_COLOR)

    def tip_503020(i):
        anno = None if anno_var.get() == TUTTI else int(anno_var.get())
        mese = None if mese_var.get() == TUTTI else MESI.index(mese_var.get()) + 1
        config = getattr(sys.modules.get("__main__"), "app_config_globale", {})
        futuri = bool(config.get("includi_futuri_analisi", True))
        entrate, classi, senza = _calcola_503020(self, anno, mese, futuri)
        nome, quota = quote(self)[i]
        risparmio = nome == "Risparmio"
        el = [("titolo", f"{nome} – {'almeno' if risparmio else 'al massimo'} il {quota}% delle entrate"), ("sep",)]
        el += [("nota", testo) for testo in SPIEGA_503020[nome]]
        if entrate <= 0:
            el += [("sep",), ("nota", "Nessuna entrata nel periodo")]
            return el
        valore = classi[nome]
        limite = entrate * quota / 100
        pct = max(0.0, valore) / entrate * 100
        ok = pct >= quota if risparmio else pct <= quota
        el += [("sep",), ("nota", f"Sei al {pct:.0f}%: {'in regola' if ok else 'fuori target'}"),
               t_riga("Entrate", entrate), t_riga("Obiettivo" if risparmio else "Limite", limite),
               t_riga(nome, valore)]
        if risparmio:
            el.append(t_riga("In più", valore - limite, "▲") if valore >= limite else t_riga("Mancano", limite - valore, "▼"))
        else:
            el.append(t_riga("Restano", limite - valore, "▼") if valore <= limite else t_riga("Sforato di", valore - limite, "▲"))
        classi_cat = self._classi_categorie()
        netto = defaultdict(float)
        for d, voci in self.spese.items():
            if (anno and d.year != anno) or (mese and d.month != mese) or (not futuri and d > oggi):
                continue
            for voce in voci:
                if classi_cat.get(voce[0], "") == nome:
                    importo = float(voce[2])
                    netto[voce[0]] += -importo if str(voce[3]).strip().capitalize() == "Entrata" else importo
        top = sorted(((c, v) for c, v in netto.items() if round(v, 2)), key=lambda x: x[1], reverse=True)[:6]
        el.append(("sep",))
        if top:
            alto = max(top[0][1], 1)
            el.append(("nota", "Categorie principali"))
            el += [t_riga(str(c), v, " ", max(v, 0) / alto, self.COLOR_HIGHLIGHT) for c, v in top]
        else:
            el.append(("nota", "Nessuna categoria con questa classe nel periodo"))
        if senza:
            el += [("sep",), t_riga("Spese senza classe", sum(senza.values()))]
        el.append(("nota", "Doppio clic per il dettaglio"))
        return el

    def muovi_503020(e):
        i = min(2, max(0, int(e.x * 3 // max(barra_503020.winfo_width(), 1))))
        tip_su(("503020", i), lambda: tip_503020(i))

    def aggiorna_503020():
        if pann["spec"]():
            barra_503020.pack_forget()
            return
        barra_503020.pack(fill="x", padx=10, pady=(0, 8), before=riquadri)
        disegna_503020()

    def aggiorna_conti():
        anno = None if anno_var.get() == TUTTI else int(anno_var.get())
        mese = None if mese_var.get() == TUTTI else MESI.index(mese_var.get()) + 1
        somma = {"Entrata": 0.0, "Uscita": 0.0}
        for d, v in tutti:
            tipo = campo(v, "tipo", "")
            if tipo in somma and d <= fino() and (anno is None or d.year == anno) and (mese is None or d.month == mese):
                somma[tipo] += abs(float(campo(v, "importo", 0.0)))
        saldo = somma["Entrata"] - somma["Uscita"]
        totali["Entrata"][1].config(text=euro(somma["Entrata"]), fg=self.COLOR_GREEN_SMOOTH)
        totali["Uscita"][1].config(text=euro(somma["Uscita"]), fg=self.COLOR_RED_SMOOTH)
        totali["saldo"][1].config(text=euro(saldo, True),
                                  fg=self.COLOR_GREEN_SMOOTH if saldo >= 0 else self.COLOR_RED_SMOOTH)
        if any(somma.values()):
            self.avvia_animazione_meteo(meteo, "sole" if round(saldo, 2) >= 0 else "temporale")
        else:
            self.ferma_animazione_meteo(meteo)
            meteo.config(image="")
            meteo.image = None
        righe_target, resti = [], []
        if anno and not pann["spec"]():
            del_mese = mese or (oggi.month if anno == oggi.year else None)
            for nome, attr, m_sel in (("Target Mese", "budget_mensile", del_mese), ("Target Anno", "budget_annuale", 0)):
                if m_sel is None:
                    continue
                target = float(getattr(self, attr, 0) or 0)
                if target <= 0:
                    righe_target.append(f"{nome}: N/D")
                    continue
                resto = target
                for d, v in tutti:
                    if d.year == anno and d <= fino() and (not m_sel or d.month == m_sel):
                        tipo = campo(v, "tipo", "")
                        if tipo == "Uscita":
                            resto -= abs(float(campo(v, "importo", 0.0)))
                resti.append(resto)
                righe_target.append(f"{nome}: {euro(target)}  ·  {'resta' if resto >= 0 else 'sforato'} {euro(abs(resto))}")
        aggiorna_503020()
        for i, lbl in enumerate(lbl_target):
            testo = righe_target[i] if i < len(righe_target) else ""
            colore_t = self.COLOR_TEXT
            if testo and not testo.endswith("N/D"):
                resto = resti.pop(0)
                colore_t = self.COLOR_GREEN_SMOOTH if resto >= 0 else self.COLOR_RED_SMOOTH
            lbl.config(text=testo, fg=colore_t)
        for tipo in somma:
            totali[tipo][0].config(highlightbackground=self.COLOR_HIGHLIGHT if tipo == tipo_var.get()
                                   else self.COLOR_BUTTON_BG)

    fine_filtro = {"a": None}

    def futuro_cambiato():
        base[:] = _componi_movimenti(self, reali, oggi, ric_var.get(), pian_var.get())
        filtri_cambiati()

    def filtri_cambiati():
        spec = pann["spec"]()
        fine_filtro["a"] = spec["a"] if spec else None
        if spec and (spec["da"] or spec["a"]):
            anno_var.set(TUTTI)
            mese_var.set(TUTTI)
        tutti[:] = _filtra(self, base, spec)
        movs[:] = [x for x in tutti if campo(x[1], "tipo", "") == tipo_var.get()]
        aggiorna()

    import __main__ as _app
    conti_nomi = [""]
    try:
        with open(_app.PORTAFOGLIO_BANCARIO, "r", encoding="utf-8") as fp:
            conti_nomi += [c.get("nome", "?") for c in json.load(fp).get("conti", [])]
    except Exception:
        pass
    persone = getattr(self, "nomi_partecipanti", None) or []
    profilo = getattr(_app, "PROFILO_ATTIVO", "Principale")
    gestore = profilo if profilo != "Principale" else os.path.basename(os.getcwd())
    partecipanti = [""]
    if self._gestore_partecipa() and gestore not in [p["nome"] for p in persone]:
        partecipanti.append(f"PER· {gestore}")
    partecipanti += [{"personale": "CTP", "contenitore": "CNT"}.get(p.get("tipo"), "PER") + f"· {p['nome']}"
                     for p in sorted(persone, key=lambda p: p["nome"].lower())]
    pann = _pannello_filtri(
        self, win, bg,
        [[("categoria", "combo", "Categoria:", [""] + sorted(self.categorie_tipi.keys()), 18),
          ("partecipante", "combo", "Partecipanti:", partecipanti, 18),
          ("conto", "combo", "Conto:", conti_nomi, 16),
          ("metodo", "combo", "Metodo Pag.:", [""] + list(METODI_PAGAMENTO_EMOJI), 20)],
         [("tag", "entry", "Hashtag:", None, 14),
          ("testo", "entry", "Descrizione contiene:", None, 20),
          ("imp_da", "entry", "Importo da:", None, 9),
          ("imp_a", "entry", "a:", None, 9)],
         [("da", "data", "Dal:", None, 11),
          ("a", "data", "Al:", None, 11)]],
        su_cambio=filtri_cambiati, prima_di=lambda: conti)
    riga_date = pann["combo"]["categoria"].master.master.winfo_children()[-1]
    _btn(self, riga_date, "chiudi", "Azzera filtri", lambda: pann["reset"](), side="right")

    etichette = {}

    def scegli(nome):
        vista.set(nome)
        aggiorna()


    def cerca_tabella(w):
        for figlio in w.winfo_children():
            trovata = figlio if isinstance(figlio, ttk.Treeview) else cerca_tabella(figlio)
            if trovata is not None:
                return trovata
        return None

    def esporta():
        tip_via()
        albero = cerca_tabella(corpo)
        if albero is not None:
            colonne = [str(albero.heading(c, "text")) for c in albero["columns"]]
            righe = [[str(x) for x in albero.item(i, "values")] for i in albero.get_children()]
        else:
            colonne, righe = mostrata.get("colonne", []), mostrata.get("righe", [])
        if not righe:
            self.show_toast("Nulla da esportare.")
            return
        anno, mese = periodo_scelto()
        vista_nome = {"cat": "Categorie", "mov": "Più alti", "mesi": "Confronto mesi", "anni": "Confronto anni",
                      "saldo": "Saldo mensile"}[vista.get()]
        periodo = " ".join(x for x in (MESI[mese - 1] if mese else "", str(anno) if anno else "") if x) or "tutto lo storico"
        titolo = [f"GRIGLIA MOVIMENTI - {vista_nome}", f"Periodo: {periodo}"]
        if vista.get() != "saldo":
            titolo.append("Tipo: " + ("Entrate" if tipo_var.get() == "Entrata" else "Uscite"))
        incluse = [n for n, var in (("ricorrenze future", ric_var), ("pianificate", pian_var)) if var.get()]
        if incluse:
            titolo.append("Include: " + ", ".join(incluse))
        if pann["spec"]():
            titolo.append("Con filtri attivi")
        formato = [(c, "l" if c in ("Data", "Categoria", "Descrizione", "Mese", "Anno") else "r",
                    40 if c == "Descrizione" else 22 if c == "Categoria" else 16) for c in colonne]
        base = f"Griglia_{vista_nome}_{periodo}".replace(" ", "_").replace("ù", "u")
        esatte = dict(mostrata.get("esatte", {}))

        def salva_excel(parent):
            try:
                import openpyxl
            except ImportError:
                self.show_custom_warning("Griglia Statistiche Excel",
                    "Manca la libreria openpyxl.\nInstallala con:  pip install openpyxl")
                return
            import __main__ as _app
            file = filedialog.asksaveasfilename(
                defaultextension=".xlsx", filetypes=[("File Excel", "*.xlsx")], initialdir=_app.EXPORT_FILES,
                initialfile=base + ".xlsx", title="Salva Griglia Statistiche", confirmoverwrite=False, parent=parent)
            if not file:
                return
            if os.path.exists(file) and not self.show_custom_askyesno(
                    "Sovrascrivere file?",
                    f"Il file '{os.path.basename(file)}' \nesiste già. Vuoi sovrascriverlo?"):
                return
            try:
                crea_excel_vista(file, titolo, colonne, righe, esatte)
                self.show_custom_info("Successo", f"Excel creato correttamente:\n{os.path.basename(file)}")
            except Exception as e:
                self.show_custom_warning("Errore", f"Impossibile creare il file Excel: {e}")

        testo = _componi_testo(titolo, formato, righe)

        def salva_pdf(parent):
            import __main__ as _app
            file = filedialog.asksaveasfilename(
                defaultextension=".pdf", filetypes=[("Documento PDF", "*.pdf")], initialdir=_app.EXPORT_FILES,
                initialfile=base + ".pdf", title="Salva come PDF", confirmoverwrite=False, parent=parent)
            if not file:
                return
            if os.path.exists(file) and not self.show_custom_askyesno(
                    "Sovrascrivere file?",
                    f"Il file '{os.path.basename(file)}' \nesiste già. Vuoi sovrascriverlo?"):
                return
            try:
                crea_pdf_vista(file, titolo, testo, colonne, righe)
                self.show_custom_info("Successo", f"PDF creato correttamente:\n{os.path.basename(file)}")
            except Exception as e:
                self.show_custom_warning("Errore", f"Impossibile creare il PDF: {e}")

        vecchia = getattr(self, "_export_preview_win", None)
        if vecchia is not None and vecchia.winfo_exists():
            vecchia.destroy()
            self._export_preview_win = None
        self.show_export_preview(testo, base + ".txt")
        anteprima = self._export_preview_win
        for figlio in anteprima.winfo_children():
            if any(isinstance(x, tk.Label) for x in figlio.winfo_children()):
                for tasto in figlio.winfo_children():
                    if isinstance(tasto, tk.Label) and str(tasto.cget("text")).strip() == "Salva PDF":
                        tasto.bind("<Button-1>", lambda e: salva_pdf(anteprima))
                b = tk.Label(figlio, image=self.icone_gui.get("salva"), text="  Salva Excel ", compound="left",
                             bg=self.COLOR_TOPLEVEL, fg=self.TEXT_COLOR, cursor="hand2", font=("Arial", 10, "bold"))
                b.pack(side="left", padx=20)
                b.bind("<Button-1>", lambda e: salva_excel(anteprima))

    _btn(self, barra, "chiudi", "Chiudi", win.destroy, side="right")
    _btn(self, barra, "salva", "Esporta", esporta, side="right")
    for nome, ico, testo in (("saldo", "calendario", "Saldo mensile"), ("anni", "calendario", "Confronto anni"),
                             ("mesi", "calendario", "Confronto mesi"), ("mov", "report", "Più alti"),
                             ("cat", "grafico_linea", "Categorie")):
        etichette[nome] = _btn(self, barra, ico, testo, lambda n=nome: scegli(n), side="right")
    for figlio in barra.winfo_children():
        if isinstance(figlio, tk.Label) and figlio.cget("cursor") == "hand2":
            figlio.config(padx=4)
            figlio.pack_configure(padx=2)

    conti = tk.Frame(win, bg=bg)
    conti.pack(fill="x", padx=10, pady=(0, 8))
    totali = {}
    for i, (chiave, titolo) in enumerate((("Entrata", "Entrate"), ("Uscita", "Uscite"), ("saldo", "Saldo"))):
        conti.columnconfigure(i, weight=3 if chiave == "saldo" else 2, uniform="conti")
        f = tk.Frame(conti, bg=bg, highlightthickness=1, highlightbackground=self.COLOR_BUTTON_BG)
        f.grid(row=0, column=i, padx=4, sticky="nsew")
        t = tk.Label(f, text=titolo, bg=bg, fg=self.COLOR_TEXT, font=("Arial", 9))
        t.pack(side="left", padx=(12, 8), pady=5)
        v = tk.Label(f, bg=bg, font=("Arial", 18, "bold"))
        v.pack(side="right", padx=12)
        totali[chiave] = (f, v)
        if chiave == "saldo":
            meteo = tk.Label(f, bg=bg)
            meteo.pack(side="right")
            righe_t = tk.Frame(f, bg=bg)
            righe_t.pack(side="left", padx=4)
            lbl_target = [tk.Label(righe_t, bg=bg, font=("Arial", 8, "bold")) for _ in range(2)]
            for lbl in lbl_target:
                lbl.pack(anchor="w")
        if chiave != "saldo":
            for w in (f, t, v):
                w.config(cursor="hand2")
                w.bind("<Button-1>", lambda e, c=chiave: scegli_tipo(c))

    interruttori = tk.Frame(conti, bg=bg)
    interruttori.grid(row=0, column=3, padx=4, sticky="ns")
    for testo, var in (("Ricorrenze future", ric_var), ("Pianificate", pian_var)):
        ttk.Checkbutton(interruttori, text=testo, variable=var, command=futuro_cambiato).pack(anchor="w")

    riquadri = tk.Frame(win, bg=bg)
    riquadri.pack(fill="x", padx=10)
    barra_503020 = tk.Canvas(riquadri.master, width=1, height=26, bg=bg, highlightthickness=0, cursor="hand2")
    barra_503020.bind("<Configure>", lambda e: disegna_503020())
    barra_503020.bind("<Enter>", lambda e: disegna_503020())
    barra_503020.bind("<Motion>", muovi_503020)
    barra_503020.bind("<Leave>", lambda e: tip_via())
    barra_503020.bind("<Button-1>", lambda e: tip_via())
    barra_503020.bind("<Double-1>", lambda e: self.mostra_metodo_503020())
    kpi = []
    for i in range(5):
        riquadri.columnconfigure(i, weight=1, uniform="kpi")
        f = tk.Frame(riquadri, bg=bg, highlightthickness=1, highlightbackground=self.COLOR_BUTTON_BG)
        f.grid(row=0, column=i, padx=4, sticky="nsew")
        t = tk.Label(f, bg=bg, fg=self.COLOR_TEXT, font=("Arial", 9))
        t.pack(pady=(8, 0))
        v = tk.Label(f, bg=bg, fg=self.TEXT_COLOR, font=("Arial", 18, "bold"))
        v.pack()
        n = tk.Label(f, bg=bg, fg=self.COLOR_TEXT, font=("Arial", 8))
        n.pack(pady=(0, 8))
        kpi.append((t, v, n))

    mostrata = {}
    corpo = tk.Frame(win, bg=bg)
    corpo.pack(fill="both", expand=True, padx=14, pady=10)

    def metti(i, titolo, valore, nota="", colore=None):
        t, v, n = kpi[i]
        t.config(text=titolo)
        v.config(text=valore, fg=colore or self.TEXT_COLOR)
        n.config(text=nota)

    def euro(v, segno=False):
        return ("+" if segno and v > 0 else "") + _fmt_it(v) + " €"

    def colore(d):
        if d is None:
            return self.COLOR_HIGHLIGHT
        return self.COLOR_GREEN_SMOOTH if bene(d) else self.COLOR_RED_SMOOTH

    def tabella(parent, colonne, larghezze, altezza=None):
        f = tk.Frame(parent, bg=bg)
        t = ttk.Treeview(f, columns=colonne, show="headings")
        if altezza:
            t.configure(height=altezza)
        for i, c in enumerate(colonne):
            t.heading(c, text=c)
            t.column(c, width=larghezze[i], anchor="w" if larghezze[i] >= 140 else "e")
        sb = ttk.Scrollbar(f, orient="vertical", command=t.yview)
        t.configure(yscrollcommand=sb.set)
        sb.pack(side="right", fill="y")
        t.pack(side="left", fill="both", expand=True)
        return f, t

    def origine(d, v):
        desc = str(campo(v, "descrizione", ""))
        collegate = self.ids_spese_pianificate() if hasattr(self, "ids_spese_pianificate") else set()
        if desc.startswith(PIANIFICATA) or (campo(v, "id_spesa", None) in collegate and campo(v, "id_spesa", None)):
            nome = "Pianificata"
        elif campo(v, "id_ricorrenza", None) or desc.startswith("RIC·"):
            nome = "Ricorrente"
        else:
            nome = ""
        if d > oggi:
            return f"{nome} (futura)" if nome else "Futura"
        return nome

    def elenco(t, voci):
        for d, v, i in voci:
            tipo_riga = origine(d, v)
            if tipo_riga.startswith("Pianificata"):
                tag = "promemoria"
            elif d > oggi:
                tag = "futuro"
            else:
                tag = "entrata" if campo(v, "tipo", "") == "Entrata" else "uscita"
            t.insert("", "end", values=(d.strftime("%d-%m-%Y"), campo(v, "categoria", ""),
                                        campo(v, "descrizione", ""), tipo_riga, _fmt_it(i)), tags=(tag,))
        t.tag_configure("entrata", foreground="green")
        t.tag_configure("uscita", foreground="red")
        t.tag_configure("futuro", foreground=COLORE_FUTURO, font=("Arial", 9, "italic"))
        t.tag_configure("promemoria", foreground=COLORE_PIANIFICATA, font=("Arial", 9, "italic"))

    colonne_mov = ("Data", "Categoria", "Descrizione", "Origine", "Importo")
    larghezze_mov = (100, 180, 420, 160, 120)

    def periodo_scelto():
        return (None if anno_var.get() == TUTTI else int(anno_var.get()),
                None if mese_var.get() == TUTTI else MESI.index(mese_var.get()) + 1)

    def dettaglio(anno, mese, cat=None, tipo=None):
        tip_via()
        tipo = tipo or tipo_var.get()
        chiavi = {(d.strftime("%d-%m-%Y"), round(float(campo(v, "importo", 0.0)), 2), tipo)
                  for d, v in tutti if campo(v, "tipo", "") == tipo and d <= fino() and (anno is None or d.year == anno)
                  and not str(campo(v, "descrizione", "")).startswith(PIANIFICATA)
                  and (mese is None or d.month == mese)
                  and (cat is None or campo(v, "categoria", "") == cat)}
        if not chiavi:
            self.show_toast("Nessun movimento registrato da mostrare.")
            return
        quando = " ".join(x for x in (MESI[mese - 1] if mese else "", str(anno) if anno else "") if x) or "tutto lo storico"
        filtro = {"anno": str(anno) if anno else TUTTI, "mese": str(mese) if mese else TUTTI,
                  "tipo": tipo, "categorie": [] if cat is None else [cat]}
        prima = {str(w) for w in self.winfo_children() if isinstance(w, tk.Toplevel)}
        self.mostra_transazioni_popup(filtro, f"{cat or ('Entrate' if tipo == 'Entrata' else 'Uscite')} – {quando}", chiavi_filtro=chiavi)

        def alla_chiusura(e, w):
            if e.widget is not w or not getattr(self, "_popup_da_doppio_click", False):
                return
            self._popup_da_doppio_click = False
            if win.winfo_exists():
                self.after(60, win.destroy)

        for w in self.winfo_children():
            if isinstance(w, tk.Toplevel) and str(w) not in prima and w is not win:
                w.bind("<Destroy>", lambda e, w=w: alla_chiusura(e, w), add="+")

    def doppio_su_riga(t):
        def apri(e):
            iid = t.identify_row(e.y)
            if iid:
                anno, mese = periodo_scelto()
                dettaglio(anno, mese, str(t.item(iid, "values")[1]))
        t.bind("<Double-1>", apri)

    tip = {"job": None, "chiave": None}

    def tip_via(e=None):
        if tip["job"]:
            win.after_cancel(tip["job"])
        tip["job"] = tip["chiave"] = None
        if self.tooltip_win and self.tooltip_win.winfo_exists():
            self.tooltip_win.withdraw()

    def tip_su(chiave, elementi_fn):
        if chiave == tip["chiave"]:
            return
        tip_via()
        if chiave is None:
            return
        tip["chiave"] = chiave

        def mostra():
            tip["job"] = None
            x, y = win.winfo_pointerxy()

            def posiziona(w, h):
                sin, alto = win.winfo_rootx(), win.winfo_rooty()
                px = x + 16 if x + 16 + w <= sin + win.winfo_width() else x - w - 16
                py = min(y + 12, alto + win.winfo_height() - h)
                return max(0, px), max(0, py)

            self.esegui_disegno_ricco({"elementi": elementi_fn(), "barra": "ok"}, x, y, posiziona=posiziona)

        tip["job"] = win.after(300, mostra)

    win.bind("<Destroy>", lambda e: tip_via() if e.widget is win else None)

    def t_riga(etichetta, valore, simbolo=" ", frazione=None, colore_barra=None):
        return ("riga", simbolo, etichetta, [euro(valore)], frazione, None, colore_barra)

    def t_scarto(diff, rif):
        perc = f" ({'+' if diff > 0 else ''}{diff / rif * 100:.0f}%)" if rif >= 0.005 else ""
        return ("riga", "▲" if bene(diff) else "▼", "Differenza" + perc, [euro(diff, True)], None, None)

    def chiuso(a, m):
        al = fino()
        return (a, m) < (oggi.year, oggi.month) or (al > oggi and (a, m) <= (al.year, al.month))

    def tip_categoria(riga, voci, periodo):
        cat, ora = riga[0], riga[1]
        el = [("titolo", str(cat)), ("sep",)]
        if periodo:
            rif, diff, al_mese = riga[2], riga[3], riga[4]
            el.append(t_riga("Totale", ora))
            if rif is not None:
                el += [t_riga("Anno prima", rif), t_scarto(diff, rif)]
            el.append(t_riga("Media al mese", al_mese))
        elif riga[2] is None:
            el.append(t_riga("Mese scelto", ora))
        else:
            media, diff, prima = riga[2], riga[3], riga[4]
            el += [t_riga("Mese scelto", ora), t_riga("La tua media", media), t_scarto(diff, media)]
            if prima is not None:
                el.append(t_riga("Stesso mese anno prima", prima))
            a, m = int(anno_var.get()), MESI.index(mese_var.get()) + 1
            al = fino()
            taglio = al.day if (a, m) == (al.year, al.month) else 31
            somme = _somme(movs, al, taglio)
            storia = []
            for _ in range(6):
                storia.append((a, m, somme.get((a, m), {}).get(cat, 0.0)))
                a, m = (a - 1, 12) if m == 1 else (a, m - 1)
            alto = max(max(x[2] for x in storia), media) or 1
            el += [("sep",), ("nota", "Ultimi 6 mesi" + (f" (primi {taglio} giorni)" if taglio < 31 else ""))]
            el += [t_riga(f"{MESI[m - 1][:3]} {a}", v, " ", (v / alto, media / alto),
                          colore(v - media)) for a, m, v in reversed(storia)]
        budget = budget_categorie(*periodo_scelto()).get(str(cat).strip().title())
        if budget:
            el += [("sep",), t_riga("Budget", budget),
                   t_riga("Restano", budget - ora, "▼") if ora <= budget else t_riga("Sforato di", ora - budget, "▲")]
        mie = sorted((x for x in voci if campo(x[1], "categoria", "") == cat), key=lambda x: x[2], reverse=True)
        el += [("sep",), ("nota", f"Importi più alti (movimenti: {len(mie)})")]
        el += [t_riga(f"{d:%d/%m/%y} {campo(v, 'descrizione', '')}", i, " ", i / (mie[0][2] or 1),
                      self.COLOR_HIGHLIGHT) for d, v, i in mie[:5]]
        if not mie:
            el.append(("nota", "Nessun movimento nel periodo"))
        return el

    def tip_colonna(anno, mese, somme):
        cats = somme.get((anno, mese), {})
        totale = sum(cats.values())
        el = [("titolo", f"{MESI[mese - 1]} {anno}"), ("sep",), t_riga("Totale", totale)]
        if (anno - 1, mese) in somme and chiuso(anno, mese):
            prima = sum(somme[(anno - 1, mese)].values())
            el += [t_riga(f"{MESI[mese - 1]} {anno - 1}", prima), t_scarto(totale - prima, prima)]
        top = sorted(cats.items(), key=lambda x: x[1], reverse=True)[:6]
        el += [("sep",), ("nota", "Categorie principali")]
        el += [t_riga(str(c), v, " ", v / (top[0][1] or 1), self.COLOR_HIGHLIGHT) for c, v in top]
        return el

    def vista_categorie(righe, del_mese, periodo=False):
        testa = tk.Canvas(corpo, bg=bg, height=24, highlightthickness=0)
        testa.pack(fill="x")
        area = tk.Frame(corpo, bg=bg)
        area.pack(fill="both", expand=True)
        cv = tk.Canvas(area, bg=bg, highlightthickness=0)
        sb = ttk.Scrollbar(area, orient="vertical", command=cv.yview)
        cv.configure(yscrollcommand=sb.set)
        sb.pack(side="right", fill="y")
        cv.pack(side="left", fill="both", expand=True)
        for ev, verso in (("<Button-4>", -1), ("<Button-5>", 1)):
            cv.bind(ev, lambda e, s=verso: cv.yview_scroll(s, "units"))
        cv.bind("<MouseWheel>", lambda e: cv.yview_scroll(-1 if e.delta > 0 else 1, "units"))
        righe = [r for r in righe if r[1] > 0 or (r[2] or 0) >= 1]
        conta = defaultdict(int)
        for _, v, _i in del_mese:
            conta[campo(v, "categoria", "")] += 1

        def muovi(e):
            passo = max(28, min(48, cv.winfo_height() / max(1, len(righe))))
            i = int(cv.canvasy(e.y) // passo)
            if 0 <= i < len(righe):
                tip_su(("cat", i), lambda: tip_categoria(righe[i], del_mese, periodo))
            else:
                tip_via()

        cv.bind("<Motion>", muovi)
        cv.bind("<Leave>", tip_via)
        cv.bind("<Button-1>", tip_via)

        def apri(e):
            passo = max(28, min(48, cv.winfo_height() / max(1, len(righe))))
            i = int(cv.canvasy(e.y) // passo)
            if 0 <= i < len(righe):
                dettaglio(*periodo_scelto(), righe[i][0])

        cv.bind("<Double-1>", apri)
        cv.bind("<MouseWheel>", tip_via, add="+")

        budget = budget_categorie(*periodo_scelto())

        def budget_di(cat):
            return budget.get(str(cat).strip().title())

        con_budget = any(budget_di(r[0]) for r in righe)

        nomi = (("Categoria", "Totale", "Anno prima", "Differenza", "%", "Media/mese", "N.") if periodo
                else ("Categoria", "Mese", "Media", "Differenza", "%", "Anno prima", "N."))
        if con_budget:
            nomi = nomi[:-1] + ("Budget",) + nomi[-1:]

        righe_testo = []
        for cat, ora, media, diff, prima in righe:
            if diff is None:
                perc, scarto = "—", "—"
            else:
                perc = "nuova" if media < 0.005 else f"{'+' if diff > 0 else ''}{diff / media * 100:.0f}%"
                scarto = ("+" if diff > 0 else "") + _fmt_it(diff)
            tetto = budget_di(cat)
            righe_testo.append([str(cat), _fmt_it(ora), "—" if media is None else _fmt_it(media), scarto, perc,
                                "—" if prima is None else _fmt_it(prima),
                                *([_fmt_it(tetto) if tetto else "—"] if con_budget else []), str(conta.get(cat, 0))])
        mostrata["colonne"], mostrata["righe"] = list(nomi), righe_testo

        def disegna(e=None):
            tip_via()
            testa.delete("all")
            cv.delete("all")
            larg, alt = cv.winfo_width(), cv.winfo_height()
            if larg < 100 or not righe:
                return
            sx = 160
            massimo = max(max(r[1], r[2] or 0, budget_di(r[0]) or 0) for r in righe) or 1
            colonne_x = ([larg - 520, larg - 430, larg - 330, larg - 270, larg - 160, larg - 70, larg - 14]
                         if con_budget else
                         [larg - 430, larg - 340, larg - 240, larg - 180, larg - 70, larg - 14])
            for x, nome in zip([sx - 10] + colonne_x, nomi):
                testa.create_text(x, 12, text=nome, anchor="e", fill=self.COLOR_HEADER, font=("Arial", 9, "bold"))
            spazio = max(60, colonne_x[0] - 90 - sx)
            passo = max(28, min(48, alt / len(righe)))
            for i, (cat, ora, media, diff, prima) in enumerate(righe):
                yc = i * passo + passo / 2
                tag = f"riga{i}"
                nome = str(cat) if len(str(cat)) <= 21 else str(cat)[:20] + "…"
                cv.create_rectangle(0, yc - passo / 2, larg, yc + passo / 2, fill=bg, outline="", tags=tag)
                cv.create_line(0, yc + passo / 2, larg, yc + passo / 2, fill=self.COLOR_BUTTON_BG)
                tetto = budget_di(cat)
                oltre = bool(tetto) and ora > tetto + 0.005
                cv.create_text(sx - 10, yc, text=nome, anchor="e", tags=tag, fill=COLORE_SFORATO if oltre else self.TEXT_COLOR,
                               font=("Arial", 10, "bold" if oltre else "normal"))
                cv.create_rectangle(sx, yc - passo * 0.22, sx + spazio * ora / massimo, yc + passo * 0.22,
                                    fill=colore(diff), outline="", tags=tag)
                if media is not None:
                    xm = sx + spazio * media / massimo
                    cv.create_line(xm, yc - passo * 0.34, xm, yc + passo * 0.34, fill=self.TEXT_COLOR, width=2, tags=tag)
                if tetto:
                    xb = sx + spazio * tetto / massimo
                    cv.create_line(xb, yc - passo * 0.38, xb, yc + passo * 0.38, fill=COLORE_BUDGET, width=3, tags=tag)
                if diff is None:
                    perc, scarto = "—", "—"
                else:
                    perc = "nuova" if media < 0.005 else f"{'+' if diff > 0 else ''}{diff / media * 100:.0f}%"
                    scarto = ("+" if diff > 0 else "") + _fmt_it(diff)
                valori = (_fmt_it(ora), "—" if media is None else _fmt_it(media), scarto, perc,
                          "—" if prima is None else _fmt_it(prima),
                          *(["—" if not tetto else _fmt_it(tetto)] if con_budget else []), str(conta.get(cat, 0)))
                for k, (x, testo) in enumerate(zip(colonne_x, valori)):
                    cv.create_text(x, yc, text=testo, anchor="e", tags=tag, font=("Arial", 10, "bold" if k == 2 else "normal"),
                                   fill=colore(diff) if k in (2, 3) else
                                   (COLORE_SFORATO if oltre and k == 5 else self.TEXT_COLOR))
            cv.configure(scrollregion=(0, 0, larg, max(alt, passo * len(righe))), cursor="hand2")

        cv.bind("<Configure>", disegna)

    def vista_movimenti(del_mese):
        f, t = tabella(corpo, colonne_mov, larghezze_mov)
        f.pack(fill="both", expand=True)
        elenco(t, sorted(del_mese, key=lambda x: x[2], reverse=True))
        doppio_su_riga(t)

    def vista_saldo(anno, mese):
        al = fino()
        somme = defaultdict(lambda: {"Entrata": 0.0, "Uscita": 0.0})
        for d, v in tutti:
            tipo = campo(v, "tipo", "")
            if tipo in ("Entrata", "Uscita") and d <= al and (anno is None or d.year == anno):
                somme[d.year if anno is None else d.month][tipo] += abs(float(campo(v, "importo", 0.0)))
        chiavi = sorted(somme) if anno is None else list(range(1, 13))
        colonne = ("Anno" if anno is None else "Mese", "Entrate", "Uscite", "Saldo", "Progressivo", "Risparmio")
        f, t = tabella(corpo, colonne, (180, 170, 170, 170, 170, 120))
        f.pack(fill="both", expand=True)
        t.column(colonne[0], anchor="w")
        t.heading(colonne[0], anchor="w")
        for c in colonne[1:]:
            t.column(c, anchor="e")
            t.heading(c, anchor="e")
        t.tag_configure("su", foreground=self.COLOR_RED_SMOOTH)
        t.tag_configure("giu", foreground=self.COLOR_GREEN_SMOOTH)

        def riga(nome, e, u, progressivo):
            saldo = e - u
            return (nome, _fmt_it(e), _fmt_it(u), ("+" if saldo > 0.005 else "") + _fmt_it(saldo),
                    progressivo, f"{saldo / e * 100:.0f}%" if e >= 0.005 else "—")

        def segno(e, u):
            return ("giu" if e - u >= -0.005 else "su",)

        tot_e = sum(x["Entrata"] for x in somme.values())
        tot_u = sum(x["Uscita"] for x in somme.values())
        t.insert("", "end", values=riga("TOTALE", tot_e, tot_u, ""), tags=segno(tot_e, tot_u))
        progressivo, periodi = 0.0, {}
        for k in chiavi:
            nome = str(k) if anno is None else MESI[k - 1]
            if k not in somme:
                iid = t.insert("", "end", values=(nome, "—", "—", "—", "—", "—"))
                periodi[iid] = (k, None) if anno is None else (anno, k)
                continue
            e, u = somme[k]["Entrata"], somme[k]["Uscita"]
            progressivo += e - u
            iid = t.insert("", "end", values=riga(nome, e, u, _fmt_it(progressivo)), tags=segno(e, u))
            periodi[iid] = (k, None) if anno is None else (anno, k)
            if anno is not None and k == mese:
                t.selection_set(iid)

        attesa = {"job": None}

        def annulla():
            if attesa["job"]:
                win.after_cancel(attesa["job"])
                attesa["job"] = None

        def scegli_periodo(iid):
            attesa["job"] = None
            if not t.winfo_exists():
                return
            a, m = periodi.get(iid, (anno, None))
            anno_var.set(TUTTI if a is None else str(a))
            mese_var.set(TUTTI if m is None else MESI[m - 1])
            aggiorna()

        def clic(e):
            annulla()
            iid = t.identify_row(e.y)
            if iid:
                attesa["job"] = win.after(400, lambda: scegli_periodo(iid))

        def apri_riga(e):
            annulla()
            iid = t.identify_row(e.y)
            if not iid:
                return
            tipo = {"#2": "Entrata", "#3": "Uscita"}.get(t.identify_column(e.x))
            dettaglio(*periodi.get(iid, (anno, None)), tipo=tipo)

        t.bind("<Button-1>", clic)
        t.bind("<Double-1>", apri_riga)

    def vista_anni(anno):
        al = fino()
        somme = _somme(movs, al)
        if anno is None:
            scelti, anno = sorted(a for a in anni if a <= al.year), al.year
        else:
            scelti = [a for a in (anno - 2, anno - 1, anno) if a in anni]
        serie = {a: [sum(somme.get((a, m), {}).values()) for m in range(1, 13)] for a in scelti}
        cv = tk.Canvas(corpo, bg=bg, highlightthickness=0, height=150)
        cv.pack(fill="x")
        colonne = ("Mese",) + tuple(str(a) for a in scelti) + ("Differenza",)
        f, t = tabella(corpo, colonne, (110,) + (max(55, min(130, 1020 // max(1, len(scelti)))),) * len(scelti) + (180,), altezza=8)
        f.pack(fill="both", expand=True, pady=(8, 0))
        t.column(colonne[0], anchor="w")
        t.heading(colonne[0], anchor="w")
        for c in colonne[1:]:
            t.column(c, anchor="center")
        t.tag_configure("su", foreground=self.COLOR_RED_SMOOTH)
        t.tag_configure("giu", foreground=self.COLOR_GREEN_SMOOTH)
        differenze = [None] * 12
        if len(scelti) > 1:
            ultimo, prima = serie[scelti[-1]], serie[scelti[-2]]
            differenze = [ultimo[m] - prima[m] if prima[m] and chiuso(anno, m + 1) else None
                          for m in range(12)]
        note = [d for d in differenze if d is not None]
        for m in [12] + list(range(12)):
            nome = MESI[m] if m < 12 else "TOTALE"
            valori = [serie[a][m] if m < 12 else sum(serie[a]) for a in scelti]
            diff = differenze[m] if m < 12 else (sum(note) if note else None)
            t.insert("", "end", values=(nome, *[_fmt_it(x) if x else "—" for x in valori],
                                        "—" if diff is None else euro(diff, True)),
                     tags=() if diff is None else ("giu" if bene(diff) else "su",))

        def apri_riga(e):
            iid = t.identify_row(e.y)
            if not iid:
                return
            nome = t.item(iid, "values")[0]
            k = int(t.identify_column(e.x)[1:]) - 2
            a = scelti[k] if 0 <= k < len(scelti) else scelti[-1]
            dettaglio(a, MESI.index(nome) + 1 if nome in MESI else None)

        t.bind("<Double-1>", apri_riga)
        zone = []

        def apri_colonna(e):
            for x1, y1, x2, y2, a, m in zone:
                if x1 <= e.x <= x2 and y1 <= e.y <= y2:
                    dettaglio(a, m)
                    return

        cv.bind("<Double-1>", apri_colonna)
        cv.bind("<Button-1>", tip_via)

        def muovi(e):
            for x1, y1, x2, y2, a, m in zone:
                if x1 <= e.x <= x2 and y1 <= e.y <= y2:
                    tip_su(("col", a, m), lambda: tip_colonna(a, m, somme))
                    return
            tip_via()

        cv.bind("<Motion>", muovi)
        cv.bind("<Leave>", tip_via)

        def disegna(e=None):
            tip_via()
            cv.delete("all")
            zone.clear()
            larg, alt = cv.winfo_width(), 150
            massimo = max(max(s) for s in serie.values()) or 1
            sx, su, base = 60, 26, alt - 22
            gruppo = (larg - sx - 10) / 12
            spessore = gruppo * 0.8 / len(scelti)
            for frazione in (0, 0.5, 1):
                y = base - frazione * (base - su)
                cv.create_line(sx, y, larg - 10, y, fill=self.COLOR_BUTTON_BG)
                cv.create_text(sx - 8, y, text=_fmt_it(massimo * frazione, ",.0f"), anchor="e", fill=self.COLOR_TEXT)
            for m in range(12):
                cv.create_text(sx + (m + 0.5) * gruppo, alt - 9, text=MESI[m][:3], fill=self.COLOR_TEXT)
                for k, a in enumerate(scelti):
                    if serie[a][m]:
                        x = sx + m * gruppo + gruppo * 0.1 + k * spessore
                        zone.append((x, su, x + spessore, base, a, m + 1))
                        cv.create_rectangle(x, base - serie[a][m] / massimo * (base - su), x + spessore, base,
                                            fill=COLORI_ANNI[k % len(COLORI_ANNI)], outline="")
            for k, a in enumerate(scelti):
                cv.create_text(sx + 10 + k * 60, 10, text=str(a), fill=COLORI_ANNI[k % len(COLORI_ANNI)], anchor="w", font=("Arial", 10, "bold"))

        cv.bind("<Configure>", disegna)

    def vista_mesi(anno, mese):
        al = fino()
        somme = _somme(movs, al)

        def mese_cat(m):
            if anno is not None:
                return somme.get((anno, m), {})
            out = defaultdict(float)
            for (_, mm), cats in somme.items():
                if mm == m:
                    for c, v in cats.items():
                        out[c] += v
            return out

        dati = [mese_cat(m) for m in range(1, 13)]
        totale_cat = defaultdict(float)
        for d in dati:
            for c, v in d.items():
                totale_cat[c] += v
        categorie = sorted(totale_cat, key=totale_cat.get, reverse=True)

        scelto = mese or (oggi.month if anno == oggi.year else 12)
        con_diff, ora, prec, nome_diff = False, {}, {}, ""
        if anno is not None:
            a_prec, m_prec = (anno - 1, 12) if scelto == 1 else (anno, scelto - 1)
            parziale = ((anno, scelto) == (al.year, al.month)
                        and al.day < calendar.monthrange(anno, scelto)[1])
            base_somme = _somme(movs, al, al.day) if parziale else somme
            primo = min(((d.year, d.month) for d, _ in movs if d <= al), default=None)
            con_diff = primo is not None and (a_prec, m_prec) >= primo and (anno, scelto) <= (al.year, al.month)
            ora = base_somme.get((anno, scelto), {})
            prec = base_somme.get((a_prec, m_prec), {})
            nome_diff = f"{MESI[scelto - 1][:3]} - {MESI[m_prec - 1][:3]}" + (f" (g.{al.day})" if parziale else "")
            if con_diff:
                categorie += [c for c in prec if c not in totale_cat]

        totali_mese = [sum(d.values()) for d in dati]
        cv = tk.Canvas(corpo, bg=bg, highlightthickness=0, height=110)
        cv.pack(fill="x")
        colonne = ("Categoria",) + tuple(MESI[m][:3] for m in range(12)) + ("Totale",) + ((nome_diff,) if con_diff else ())
        f, t = tabella(corpo, colonne, (150,) + (70,) * 12 + (85,) + ((120,) if con_diff else ()), altezza=8)
        f.pack(fill="both", expand=True, pady=(8, 0))
        t.column(colonne[0], anchor="w")
        t.heading(colonne[0], anchor="w")
        for c in colonne[1:]:
            t.column(c, anchor="center")
        t.tag_configure("su", foreground=self.COLOR_RED_SMOOTH)
        t.tag_configure("giu", foreground=self.COLOR_GREEN_SMOOTH)

        mostrata["esatte"] = {str(c): [d.get(c, 0.0) for d in dati] for c in categorie}
        cat_riga = {}
        for cat in [None] + categorie:
            if cat is None:
                nome, valori, totale = "TOTALE", totali_mese, sum(totali_mese)
                diff = sum(ora.values()) - sum(prec.values())
            else:
                nome, valori, totale = str(cat), [d.get(cat, 0.0) for d in dati], totale_cat.get(cat, 0.0)
                diff = ora.get(cat, 0.0) - prec.get(cat, 0.0)
            riga = [nome, *[_fmt_it(x, ",.0f") if x else "—" for x in valori], _fmt_it(totale)]
            tag = ()
            if con_diff:
                riga.append(("+" if diff > 0.005 else "") + _fmt_it(diff))
                if abs(diff) > 0.005:
                    tag = ("giu" if bene(diff) else "su",)
            iid = t.insert("", "end", values=riga, tags=tag)
            cat_riga[iid] = cat

        def apri_riga(e):
            iid = t.identify_row(e.y)
            if not iid:
                return
            k = int(t.identify_column(e.x)[1:]) - 1
            m = k if 1 <= k <= 12 else (scelto if k == 14 else None)
            dettaglio(anno, m, cat_riga[iid])

        t.bind("<Double-1>", apri_riga)
        zone = []

        def sopra(e):
            return next((m for x1, x2, m in zone if x1 <= e.x <= x2), None)

        def muovi(e):
            m = sopra(e)
            if m is None or anno is None:
                tip_via()
            else:
                tip_su(("mese", anno, m), lambda: tip_colonna(anno, m, somme))

        def apri_colonna(e):
            m = sopra(e)
            if m is not None:
                dettaglio(anno, m)

        cv.bind("<Motion>", muovi)
        cv.bind("<Leave>", tip_via)
        cv.bind("<Button-1>", tip_via)
        cv.bind("<Double-1>", apri_colonna)

        def disegna(e=None):
            tip_via()
            cv.delete("all")
            zone.clear()
            larg = cv.winfo_width()
            massimo = max(totali_mese) or 1
            su, base = 18, 90
            gruppo = (larg - 20) / 12
            for m, v in enumerate(totali_mese):
                xc = 10 + (m + 0.5) * gruppo
                cv.create_text(xc, 101, text=MESI[m][:3], fill=self.COLOR_TEXT)
                if not v:
                    continue
                x1, x2 = xc - gruppo * 0.25, xc + gruppo * 0.25
                y = base - v / massimo * (base - su)
                zone.append((x1, x2, m + 1))
                cv.create_rectangle(x1, y, x2, base, outline="",
                                    fill=self.COLOR_HIGHLIGHT if m + 1 == mese else COLORI_ANNI[0])
                cv.create_text(xc, y - 8, text=_fmt_it(v, ",.0f"), fill=self.TEXT_COLOR, font=("Arial", 8))
            cv.create_line(10, base, larg - 10, base, fill=self.COLOR_BUTTON_BG)

        cv.bind("<Configure>", disegna)

    def aggiorna_periodo(anno, mese):
        scelte, righe, mesi, prima = _periodo(movs, anno, mese, min(fine_filtro["a"] or fino(), fino()))
        speso = sum(x[2] for x in scelte)
        metti(0, nome_tipo(), euro(speso), f"{len(scelte)} movimenti")
        unita = "Media per anno" if mese else "Media al mese"
        metti(1, unita, euro(speso / mesi), f"su {mesi} " + ("anni" if mese else "mesi"))
        pesante = max(righe, key=lambda r: r[1], default=None)
        metti(2, "Categoria principale", euro(pesante[1]) if pesante else "—", str(pesante[0]) if pesante else "")
        alta = max(scelte, key=lambda x: x[2], default=None)
        metti(3, "Importo più alto", euro(alta[2]) if alta else "—",
              str(campo(alta[1], "categoria", "")) if alta else "")
        if prima is None:
            metti(4, f"Sul {anno - 1}" if anno else "Anni con dati",
                  "—" if anno else str(len({d.year for d, _, _ in scelte})),
                  "storico insufficiente" if anno else "")
        else:
            d = speso - prima
            metti(4, f"Sul {anno - 1}", euro(d, True),
                  "alla stessa data" if anno == oggi.year and fino() == oggi else "anno intero", colore(d))
        if vista.get() == "saldo":
            vista_saldo(anno, mese)
        elif vista.get() == "anni":
            vista_anni(anno)
        elif vista.get() == "mesi":
            vista_mesi(anno, mese)
        elif vista.get() == "mov":
            vista_movimenti(scelte)
        else:
            vista_categorie(righe, scelte, periodo=True)

    def aggiorna():
        tip_via()
        for tipo, e in tipi.items():
            e.config(fg=self.COLOR_HIGHLIGHT if tipo == tipo_var.get() else self.TEXT_COLOR)
        aggiorna_conti()
        mostrata.clear()
        for figlio in corpo.winfo_children():
            figlio.destroy()
        for nome, e in etichette.items():
            e.config(fg=self.COLOR_HIGHLIGHT if nome == vista.get() else self.TEXT_COLOR)
        anno = None if anno_var.get() == TUTTI else int(anno_var.get())
        mese = None if mese_var.get() == TUTTI else MESI.index(mese_var.get()) + 1
        if anno is None or mese is None:
            aggiorna_periodo(anno, mese)
            return
        al = fino()
        futuro = (anno, mese) > (al.year, al.month)
        corrente = (anno, mese) == (oggi.year, oggi.month) and al == oggi
        del_mese, speso, da_inizio, prima = _riepilogo(movs, anno, mese, al)
        esito = None if futuro else _confronto(movs, anno, mese, al)
        metti(0, nome_tipo(), euro(speso),
              f"{len(del_mese)} movimenti")
        if esito:
            righe, n, parziale = esito
            media = sum(r[2] for r in righe)
            diff = sum(r[3] for r in righe)
            metti(1, "La tua media", euro(media), f"{n} mesi" + (f", primi {al.day} giorni" if parziale else ""))
            metti(2, "Differenza", euro(diff, True),
                  f"Categorie sopra la media: {sum(1 for r in righe if r[3] > 0.005)}", colore(diff))
            if corrente:
                metti(3, "Stima fine mese", euro(_previsione(movs, anno, mese, oggi, n, speso)), "in base ai mesi precedenti")
            else:
                alte = max(del_mese, key=lambda x: x[2], default=None)
                metti(3, "Importo più alto", euro(alte[2]) if alte else "—",
                      str(campo(alte[1], "categoria", "")) if alte else "")
        else:
            for i, titolo in ((1, "La tua media"), (2, "Differenza"), (3, "Stima")):
                metti(i, titolo, "—", "servono 3 mesi di dati")
        if futuro:
            metti(4, f"Totale {anno}", "—")
        else:
            d = da_inizio - prima
            metti(4, f"Totale {anno} " + ("finora" if al == oggi else "previsto") if anno == oggi.year and (al == oggi or mese == 12) else f"Totale {anno}",
                  euro(da_inizio), f"{euro(d, True)} sul {anno - 1}" if prima else "nessun dato dell'anno prima")
        if vista.get() == "saldo":
            vista_saldo(anno, mese)
        elif vista.get() == "anni":
            vista_anni(anno)
        elif vista.get() == "mesi":
            vista_mesi(anno, mese)
        elif vista.get() == "mov":
            vista_movimenti(del_mese)
        elif esito:
            vista_categorie(esito[0], del_mese)
        else:
            tot = defaultdict(float)
            for _, v, i in del_mese:
                tot[campo(v, "categoria", "")] += i
            vista_categorie([(c, x, None, None, None) for c, x in sorted(tot.items(), key=lambda r: r[1], reverse=True)],
                            del_mese)

    win.bind("<Destroy>", lambda e: self.ferma_animazione_meteo(meteo) if e.widget is win else None, add="+")
    aggiorna()
