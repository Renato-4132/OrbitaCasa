#!/usr/bin/env python3
# -*- coding: utf-8 -*-

import os
import json
import datetime
import threading
import tkinter as tk
from tkinter import ttk, filedialog

def _fmt_it(v, spec=",.2f"):
    s = format(v, spec)
    return s.replace(",", "\x00").replace(".", ",").replace("\x00", ".")

TIPI_VERSAMENTO   = ["TFR", "Lavoratore", "Datore di Lavoro", "Volontario"]
TIPI_RISCATTO     = ["Anticipazione", "Riscatto Parziale", "Riscatto Totale", "Trasferimento ad altro fondo"]
TIPI_PIANO        = ["Negoziale", "Aperto", "PIP"]
ALIQUOTA_PRESTAZIONE_BASE = 0.15
ALIQUOTA_PRESTAZIONE_MIN  = 0.09
RIDUZIONE_ALIQUOTA_ANNUA  = 0.003


def _limite_deducibile(anno):
    # L. 199/2025: dal periodo d'imposta 2026 il tetto passa da 5.164,57 a 5.300 euro
    return 5300.00 if anno >= 2026 else 5164.57


def _netto_prestazione(capitale, versato_netto, aliquota):
    # L'imposta in uscita non colpisce i rendimenti, gia' tassati nel fondo
    imponibile = max(min(capitale, versato_netto), 0.0)
    return capitale - imponibile * aliquota

# Rendimenti medi annui netti % 2016-2025 (fonte COVIP): da aggiornare ogni anno
DATI_RENDIMENTI_AL = "31-12-2025"
RENDIMENTI_FONDI = [
    ("Negoziale", "Media Garantito", 0.7),
    ("Negoziale", "Media Obbligazionario puro", 0.5),
    ("Negoziale", "Media Obbligazionario misto", 2.6),
    ("Negoziale", "Media Bilanciato", 2.7),
    ("Negoziale", "Media Azionario", 4.8),
    ("Negoziale", "Cometa Monetario Plus", 0.51),
    ("Negoziale", "Cometa Reddito", 1.92),
    ("Negoziale", "Cometa Crescita", 3.43),
    ("Negoziale", "Fonchim Crescita", 4.60),
    ("Negoziale", "Fon.Te. Dinamico", 4.91),
    ("Negoziale", "Telemaco Bilanciato Dinamico", 4.63),
    ("Aperto", "Media Garantito", 0.6),
    ("Aperto", "Media Obbligazionario puro", 0.1),
    ("Aperto", "Media Obbligazionario misto", 0.8),
    ("Aperto", "Media Bilanciato", 2.9),
    ("Aperto", "Media Azionario", 5.1),
    ("Aperto", "Amundi Secondapensione Espansione ESG", 5.36),
    ("Aperto", "Allianz Insieme Linea Azionaria", 7.48),
    ("Aperto", "Fideuram Crescita", 5.01),
]


def _montante_con_contributi(ral, anni, crescita, rend, quota, pct_extra):
    montante = 0.0
    for i in range(anni):
        base = ral * (1 + crescita) ** i
        montante = max(montante * (1 + rend) + base * (0.0691 + pct_extra) - quota, 0.0)
    return montante


def _contributi(ral, anni, crescita, pct_tuo, pct_datore, irpef):
    # Ritorna: totale versato tassabile in uscita e costo netto annuo del tuo contributo
    tassabile, costi = 0.0, []
    for i in range(anni):
        base = ral * (1 + crescita) ** i
        tuo, datore = base * pct_tuo, base * pct_datore
        dedotto = min(tuo, max(5300.0 - datore, 0.0))
        tassabile += base * 0.0691 + datore + dedotto
        costi.append(tuo - dedotto * irpef)
    return tassabile, costi


def _montante_costi(costi, rend):
    montante = 0.0
    for c in costi:
        montante = montante * (1 + rend) + c
    return montante


def _montante_tfr(ral, anni, crescita, rend, quota=0.0):
    montante = totale = 0.0
    for i in range(anni):
        tfr = ral * 0.0691 * (1 + crescita) ** i
        totale += tfr
        montante = max(montante * (1 + rend) + tfr - quota, 0.0)
    return montante, totale


def _aliquota_tfr_azienda(totale, anni):
    # Tassazione separata: aliquota media IRPEF 2026 sul reddito di riferimento, minimo 23%
    rif = totale / anni * 12
    if rif <= 28000:
        return 0.23
    imposta = 28000 * 0.23 + (min(rif, 50000) - 28000) * 0.33 + max(rif - 50000, 0) * 0.43
    return imposta / rif


COLORE_VERSATO    = "#4A90D9"
COLORE_CONTROVAL  = "#50C878"
COLORE_TFR_TEO    = "#C45E00"


def _key_data_str(s):
    try:
        return datetime.datetime.strptime(s, "%d-%m-%Y").date()
    except Exception:
        return datetime.date.min


def apri_fondo_pensione(self):
    import __main__ as _app
    PENSIONE_FILE = _app.PENSIONE_FILE
    DB_DIR        = _app.DB_DIR
    if hasattr(self, '_win_fondo_pensione') and self._win_fondo_pensione and \
            self._win_fondo_pensione.winfo_exists():
        self._win_fondo_pensione.lift()
        self._win_fondo_pensione.focus_force()
        return

    def _default_db():
        return {
            "anagrafica": {
                "nome_fondo": "", "gestore": "", "comparto": "",
                "tipo": "Negoziale", "data_adesione": "", "note": "",
                "tasso_inflazione_stimato": 2.0,
                "data_pensione": "",
                "versamento_annuo_stimato": 0.0,
                "rendimento_atteso_pct": 3.0,
                "costo_gestione_pct": 1.0,
            },
            "versamenti": [],
            "valorizzazioni": [],
            "riscatti": [],
        }

    def carica_db():
        try:
            if os.path.exists(PENSIONE_FILE):
                with open(PENSIONE_FILE, "r", encoding="utf-8") as f:
                    dati = json.load(f)
                    base = _default_db()
                    base.update(dati)
                    base["anagrafica"] = {**base["anagrafica"], **dati.get("anagrafica", {})}
                    return base
        except Exception:
            pass
        return _default_db()

    def salva_db(dati):
        try:
            os.makedirs(DB_DIR, exist_ok=True)
            with open(PENSIONE_FILE, "w", encoding="utf-8") as f:
                json.dump(dati, f, indent=2, ensure_ascii=False)
        except Exception as e:
            self.show_toast(f"Errore salvataggio: {e}")

    db = carica_db()

    def nuovo_id(prefisso, lista):
        ids = {x.get("id", "") for x in lista}
        i = 1
        while f"{prefisso}{i}" in ids:
            i += 1
        return f"{prefisso}{i}"

    win = tk.Toplevel(self)
    self._win_fondo_pensione = win
    win.transient(self)
    win.withdraw()
    win.title("Fondo Pensione")
    win.configure(bg=self.COLOR_BACKGROUND)
    w_win, h_win = 1320, 660
    self.update_idletasks()
    root_x = self.winfo_rootx()
    root_y = self.winfo_rooty()
    root_w = self.winfo_width()
    root_h = self.winfo_height()
    pos_x  = root_x + (root_w // 2) - (w_win // 2)
    pos_y  = root_y + (root_h // 2) - (h_win // 2)
    win.geometry(f"{w_win}x{h_win}+{max(0, pos_x)}+{max(0, pos_y)}")
    win.minsize(w_win, h_win)
    win.bind("<Escape>", lambda e: win.destroy())
    win.deiconify()

    bg = self.COLOR_BACKGROUND
    fg = self.TEXT_COLOR

    def _btn(parent, ico, testo, cmd, side="left", padx=6):
        img = self.icone_gui.get(ico)
        b = tk.Label(parent, image=img, text=f" {testo}", compound="left",
                     bg=bg, fg=fg, cursor="hand2", font=("Arial", 9, "bold"))
        if img:
            b.image = img
        b.pack(side=side, padx=padx, pady=4)
        b.bind("<Button-1>", lambda e: cmd())
        return b

    def _valida_data(s):
        if s == "":
            return True
        parti = s.split("-")
        if len(parti) > 3:
            return False
        limiti = [2, 2, 4]
        for i, p in enumerate(parti):
            if not p.isdigit() and p != "":
                return False
            if len(p) > limiti[i]:
                return False
        return len(s) <= 10

    nb = ttk.Notebook(win)
    nb.pack(fill="both", expand=True, padx=8, pady=(8, 0))
    tab_dash  = tk.Frame(nb, bg=bg)
    tab_anag  = tk.Frame(nb, bg=bg)
    tab_vers  = tk.Frame(nb, bg=bg)
    tab_valor = tk.Frame(nb, bg=bg)
    tab_risc  = tk.Frame(nb, bg=bg)
    tab_conv  = tk.Frame(nb, bg=bg)

    def _add_tab(frame, ico_key, testo):
        img = self.icone_gui.get(ico_key)
        if img:
            nb.add(frame, image=img, text=f"  {testo}  ", compound="left")
        else:
            nb.add(frame, text=testo)
    _add_tab(tab_dash,  "report",        "Dashboard")
    _add_tab(tab_anag,  "anagrafica",    "Piano")
    _add_tab(tab_vers,  "saldo",         "Versamenti")
    _add_tab(tab_valor, "grafico_linea", "Valorizzazioni")
    _add_tab(tab_risc,  "reset_campo",   "Riscatti/Anticipazioni")
    _add_tab(tab_conv,  "report",        "Confronto TFR")

    bar_bottom = tk.Frame(win, bg=bg)
    bar_bottom.pack(fill=tk.X, side=tk.BOTTOM, pady=(4, 8))
    bar_bottom_in = tk.Frame(bar_bottom, bg=bg)
    bar_bottom_in.pack()
    _btn(bar_bottom_in, "importa_pdf", "📥 Importa PDF del fondo",
         lambda: _importa_pdf(), side="left", padx=14)
    img_chiudi = self.icone_gui.get("chiudi")
    btn_chiudi = tk.Label(bar_bottom_in, compound="left", image=img_chiudi,
                          text=" Chiudi" if img_chiudi else "❌ Chiudi",
                          background=bg, foreground=fg,
                          cursor="hand2", padx=15, pady=6, font=("Arial", 9, "bold"))
    if img_chiudi:
        btn_chiudi.image = img_chiudi
    btn_chiudi.pack(side="left", padx=14)
    btn_chiudi.bind("<Button-1>", lambda e: win.destroy())

    def _totali():
        vers = db.get("versamenti", [])
        per_tipo = {t: 0.0 for t in TIPI_VERSAMENTO}
        for v in vers:
            per_tipo[v.get("tipo", "Volontario")] = per_tipo.get(v.get("tipo", "Volontario"), 0.0) + float(v.get("importo", 0))
        tot_versato = sum(per_tipo.values())
        risc = db.get("riscatti", [])
        tot_riscattato = sum(float(r.get("importo", 0)) for r in risc)
        valor = sorted(db.get("valorizzazioni", []), key=lambda x: _key_data_str(x.get("data", "")))
        controvalore = float(valor[-1].get("controvalore", 0)) if valor else 0.0
        rendimento_eur = controvalore + tot_riscattato - tot_versato
        rendimento_pct = (rendimento_eur / tot_versato * 100) if tot_versato > 0 else 0.0
        oggi = datetime.date.today()
        tot_deducibile_anno = sum(
            float(v.get("importo", 0)) for v in vers
            if v.get("tipo") in ("Lavoratore", "Datore di Lavoro", "Volontario")
            and _key_data_str(v.get("data", "")).year == oggi.year
        )
        anni_iscr_oggi = _anni_iscrizione(oggi)
        aliquota_oggi = _aliquota_prestazione(anni_iscr_oggi)
        controvalore_netto_oggi = _netto_prestazione(controvalore, tot_versato - tot_riscattato, aliquota_oggi)
        return {
            "per_tipo":            per_tipo,
            "tot_versato":         tot_versato,
            "tot_riscattato":      tot_riscattato,
            "controvalore":        controvalore,
            "ultima_valorizz":     valor[-1] if valor else None,
            "rendimento_eur":      rendimento_eur,
            "rendimento_pct":      rendimento_pct,
            "tot_deducibile_anno": tot_deducibile_anno,
            "anni_iscrizione_oggi":       anni_iscr_oggi,
            "aliquota_prestazione_oggi":  aliquota_oggi,
            "controvalore_netto_oggi":    controvalore_netto_oggi,
        }

    def _confronto_tfr():
        try:
            infl = float(db.get("anagrafica", {}).get("tasso_inflazione_stimato", 2.0)) / 100.0
        except (TypeError, ValueError):
            infl = 0.02
        tasso_annuo = 0.015 + 0.75 * infl
        oggi = datetime.date.today()
        tot_tfr = 0.0
        tot_teorico = 0.0
        for v in db.get("versamenti", []):
            if v.get("tipo") != "TFR":
                continue
            imp = float(v.get("importo", 0))
            d = _key_data_str(v.get("data", ""))
            anni = max((oggi - d).days / 365.25, 0) if d != datetime.date.min else 0
            tot_tfr     += imp
            tot_teorico += imp * ((1 + tasso_annuo) ** anni)
        return tot_tfr, tot_teorico, tasso_annuo

    def _anni_iscrizione(rif=None):
        ades = _key_data_str(db.get("anagrafica", {}).get("data_adesione", ""))
        if ades == datetime.date.min:
            return 0.0
        fine = rif or datetime.date.today()
        return max((fine - ades).days / 365.25, 0.0)

    def _aliquota_prestazione(anni):
        if anni <= 15:
            return ALIQUOTA_PRESTAZIONE_BASE
        riduzione = RIDUZIONE_ALIQUOTA_ANNUA * (anni - 15)
        return max(ALIQUOTA_PRESTAZIONE_BASE - riduzione, ALIQUOTA_PRESTAZIONE_MIN)

    def _proiezione_pensione():
        anag = db.get("anagrafica", {})
        data_pens = _key_data_str(anag.get("data_pensione", ""))
        oggi = datetime.date.today()
        if data_pens == datetime.date.min or data_pens <= oggi:
            return None
        tot = _totali()
        capitale = tot["controvalore"]
        try:
            vers_annuo = float(anag.get("versamento_annuo_stimato", 0.0))
        except (TypeError, ValueError):
            vers_annuo = 0.0
        try:
            rend_pct = float(anag.get("rendimento_atteso_pct", 3.0)) / 100.0
        except (TypeError, ValueError):
            rend_pct = 0.03
        try:
            costo_pct = float(anag.get("costo_gestione_pct", 1.0)) / 100.0
        except (TypeError, ValueError):
            costo_pct = 0.01
        tasso_netto = rend_pct - costo_pct
        anni_mancanti = (data_pens - oggi).days / 365.25
        n_anni_interi = int(anni_mancanti)
        for _ in range(n_anni_interi):
            capitale = capitale * (1 + tasso_netto) + vers_annuo
        frazione = anni_mancanti - n_anni_interi
        capitale += capitale * tasso_netto * frazione + vers_annuo * frazione
        anni_iscr_a_pensione = _anni_iscrizione(data_pens)
        aliquota = _aliquota_prestazione(anni_iscr_a_pensione)
        capitale_netto = _netto_prestazione(
            capitale, tot["tot_versato"] - tot["tot_riscattato"] + vers_annuo * anni_mancanti, aliquota)
        return {
            "anni_mancanti":         anni_mancanti,
            "capitale_lordo":        capitale,
            "aliquota_prestazione":  aliquota,
            "capitale_netto":        capitale_netto,
            "tasso_netto_annuo":     tasso_netto,
            "anni_iscrizione":       anni_iscr_a_pensione,
        }

    def _build_lista_crud(parent, titolo, chiave, prefisso, colonne, campi_form, after_change=None):
        for w in parent.winfo_children():
            w.destroy()
        money_keys = {c["key"] for c in campi_form if c["tipo"] == "importo"}
        top = tk.Frame(parent, bg=bg)
        top.pack(fill=tk.BOTH, expand=True, padx=10, pady=8)
        lf_tree = ttk.LabelFrame(top, text=titolo, padding=6)
        lf_tree.pack(side="left", fill=tk.BOTH, expand=True, padx=(0, 6))
        tb_e = tk.Frame(lf_tree, bg=bg)
        tb_e.pack(fill=tk.X, pady=(0, 4))

        def _esporta_testo():
            lista = sorted(db.get(chiave, []), key=lambda x: _key_data_str(x.get("data", "")))
            larghezze = {c["key"]: max(c["larghezza"] // 8, len(c["label"]) + 2) for c in colonne}
            header = " ".join(f"{c['label']:<{larghezze[c['key']]}}" for c in colonne)
            sep = "─" * len(header)
            lines = ["═" * len(header), titolo.upper().center(len(header)),
                      "═" * len(header), "", header, sep]
            totale = 0.0
            if not lista:
                lines.append("Nessuna voce presente.")
            else:
                for r in lista:
                    riga = []
                    for c in colonne:
                        val = r.get(c["key"], "")
                        if c["key"] in money_keys:
                            imp = float(val or 0)
                            totale += imp
                            val = _fmt_it(imp)
                        w_c = larghezze[c["key"]]
                        riga.append(f"{str(val):<{w_c}.{w_c}}")
                    lines.append(" ".join(riga))
            lines.append(sep)
            lines.append(f"Totale voci: {len(lista)}")
            if money_keys:
                lines.append(f"Totale importi: {_fmt_it(totale)} €")
            lines.append("═" * len(header))
            oggi = datetime.date.today()
            self.show_export_preview("\n".join(lines),
                default_filename=f"{titolo.replace('/', '_').replace(' ', '_')}_{oggi.strftime('%d-%m-%Y')}.txt")

        _btn(tb_e, "salva", "Esporta", _esporta_testo, side="right", padx=10)
        cols = [c["key"] for c in colonne]
        tree = ttk.Treeview(lf_tree, columns=cols, show="headings", height=16, selectmode="browse")
        for c in colonne:
            tree.heading(c["key"], text=c["label"],
                         command=lambda _c=c["key"]: self.treeview_sort_column(tree, _c, False))
            tree.column(c["key"], width=c["larghezza"], anchor=c["anchor"])
        vsb = ttk.Scrollbar(lf_tree, orient="vertical", command=tree.yview)
        tree.configure(yscrollcommand=vsb.set)
        vsb.pack(side="right", fill="y")
        tree.pack(fill=tk.BOTH, expand=True)

        lf_form = ttk.LabelFrame(top, text="Dettaglio", padding=10)
        lf_form.pack(side="left", fill=tk.Y, ipadx=4)
        vars_  = {}
        sel_id = [None]
        row_i  = 0
        for campo in campi_form:
            key = campo["key"]
            tk.Label(lf_form, text=campo["label"], font=("Arial", 9, "bold"),
                     bg=bg, fg=fg, anchor="w").grid(row=row_i, column=0, sticky="w", padx=(0, 6), pady=3)
            if campo["tipo"] == "combo":
                v = tk.StringVar(value=campo["valori"][0] if campo["valori"] else "")
                w = ttk.Combobox(lf_form, textvariable=v, values=campo["valori"], state="readonly",
                                 width=campo.get("larghezza", 18), style="Border.TCombobox")
            elif campo["tipo"] == "data":
                v = tk.StringVar(value=datetime.date.today().strftime("%d-%m-%Y"))
                frm_w = tk.Frame(lf_form, bg=bg)
                w = ttk.Entry(frm_w, textvariable=v, width=campo.get("larghezza", 14),
                             validate="key", validatecommand=(lf_form.register(_valida_data), "%P"))
                w.pack(side="left")
                def _apri_cal(e=None, _w=w, _v=v):
                    self.mostra_calendario_popup_semplice(_w, _v)
                img_cal = self.icone_gui.get("calendario")
                lbl_cal = tk.Label(frm_w, image=img_cal, cursor="hand2", bg=bg)
                if img_cal:
                    lbl_cal.image = img_cal
                lbl_cal.pack(side="left", padx=(4, 0))
                lbl_cal.bind("<Button-1>", _apri_cal)
            elif campo["tipo"] == "importo":
                v = tk.StringVar(value="")
                w = ttk.Entry(lf_form, textvariable=v, width=campo.get("larghezza", 14),
                             validate="key", validatecommand=(lf_form.register(lambda s: len(s) <= 12), "%P"))
            else:
                v = tk.StringVar(value="")
                maxchar = campo.get("maxchar", 40)
                w = ttk.Entry(lf_form, textvariable=v, width=campo.get("larghezza", 20),
                             validate="key", validatecommand=(lf_form.register(lambda s, _m=maxchar: len(s) <= _m), "%P"))
            if campo["tipo"] == "data":
                frm_w.grid(row=row_i, column=1, sticky="w", pady=3)
            else:
                w.grid(row=row_i, column=1, sticky="w", pady=3)
            vars_[key] = v
            row_i += 1

        def ricarica():
            tree.delete(*tree.get_children())
            lista = sorted(db.get(chiave, []), key=lambda x: _key_data_str(x.get("data", "")), reverse=True)
            for r in lista:
                valori = [
                    _fmt_it(float(r.get(c["key"], 0))) if c["key"] in money_keys else r.get(c["key"], "")
                    for c in colonne
                ]
                tree.insert("", "end", iid=r["id"], values=valori)

        def reset_form():
            for campo in campi_form:
                key = campo["key"]
                if campo["tipo"] == "data":
                    vars_[key].set(datetime.date.today().strftime("%d-%m-%Y"))
                elif campo["tipo"] == "combo":
                    vars_[key].set(campo["valori"][0] if campo["valori"] else "")
                else:
                    vars_[key].set("")
            sel_id[0] = None
            tree.selection_remove(tree.selection())

        def on_sel(e=None):
            sel = tree.selection()
            if not sel:
                return
            iid = sel[0]
            r = next((x for x in db.get(chiave, []) if x["id"] == iid), None)
            if r:
                for campo in campi_form:
                    key = campo["key"]
                    if campo["tipo"] == "importo":
                        vars_[key].set(f"{float(r.get(key, 0)):.2f}".replace(".", ","))
                    else:
                        vars_[key].set(r.get(key, ""))
                sel_id[0] = iid
        tree.bind("<<TreeviewSelect>>", on_sel)

        def salva():
            dati_riga = {}
            for campo in campi_form:
                key = campo["key"]
                val = vars_[key].get().strip()
                if campo["tipo"] == "importo":
                    try:
                        imp = float(val.replace(",", "."))
                        if imp <= 0:
                            raise ValueError
                    except ValueError:
                        self.show_toast(f"{campo['label']} non valido.")
                        return
                    dati_riga[key] = imp
                elif campo["tipo"] == "data":
                    try:
                        datetime.datetime.strptime(val, "%d-%m-%Y")
                    except ValueError:
                        self.show_toast("Data non valida.")
                        return
                    dati_riga[key] = val
                else:
                    dati_riga[key] = val
            lista = db.setdefault(chiave, [])
            if sel_id[0]:
                for r in lista:
                    if r["id"] == sel_id[0]:
                        r.update(dati_riga)
                        break
            else:
                dati_riga["id"] = nuovo_id(prefisso, lista)
                lista.append(dati_riga)
            salva_db(db)
            ricarica()
            reset_form()
            if after_change:
                after_change()

        def elimina():
            if not sel_id[0]:
                self.show_toast("Seleziona una riga.")
                return
            if not self.show_custom_askyesno("Conferma", "Eliminare la voce selezionata?"):
                return
            db[chiave] = [r for r in db.get(chiave, []) if r["id"] != sel_id[0]]
            salva_db(db)
            ricarica()
            reset_form()
            if after_change:
                after_change()

        btn_f = tk.Frame(lf_form, bg=bg)
        btn_f.grid(row=row_i, column=0, columnspan=3, pady=(10, 0))
        _btn(btn_f, "aggiungi", "Nuovo",   reset_form)
        _btn(btn_f, "salva",    "Salva",   salva)
        _btn(btn_f, "cancella", "Elimina", elimina)
        ricarica()
        return ricarica

    def _build_dashboard():
        for w in tab_dash.winfo_children():
            w.destroy()
        tot = _totali()

        def kpi_box(parent, label, valore, colore=None):
            f = tk.Frame(parent, bg=self.COLOR_WIDGET_BG,
                         highlightbackground=self.COLOR_HIGHLIGHT, highlightthickness=1)
            f.pack(side="left", expand=True, fill="both", padx=3)
            tk.Label(f, text=label, font=("Arial", 8),
                     bg=self.COLOR_WIDGET_BG, fg=fg).pack(pady=(7, 0))
            tk.Label(f, text=valore, font=("Arial", 11, "bold"),
                     bg=self.COLOR_WIDGET_BG, fg=colore or fg).pack(pady=(2, 7))

        frm_kpi1 = tk.Frame(tab_dash, bg=bg)
        frm_kpi1.pack(fill="x", padx=12, pady=(10, 4))
        colore_rend = self.COLOR_GREEN if tot["rendimento_eur"] >= 0 else self.COLOR_RED
        kpi_box(frm_kpi1, "Totale Versato",      f"€ {_fmt_it(tot['tot_versato'])}")
        kpi_box(frm_kpi1, "Controvalore Attuale", f"€ {_fmt_it(tot['controvalore'])}")
        kpi_box(frm_kpi1, "Totale Riscattato",    f"€ {_fmt_it(tot['tot_riscattato'])}")
        kpi_box(frm_kpi1, "Rendimento",
                f"€ {_fmt_it(tot['rendimento_eur'])}  ({tot['rendimento_pct']:.1f}%)", colore_rend)

        frm_kpi2 = tk.Frame(tab_dash, bg=bg)
        frm_kpi2.pack(fill="x", padx=12, pady=4)
        for t in TIPI_VERSAMENTO:
            kpi_box(frm_kpi2, f"Versato — {t}", f"€ {_fmt_it(tot['per_tipo'].get(t, 0))}")

        ultima = tot["ultima_valorizz"]
        if ultima:
            d_ult = _key_data_str(ultima.get("data", ""))
            vecchio = (datetime.date.today() - d_ult).days > 90
            tk.Label(tab_dash,
                     text=f"{'⚠ ' if vecchio else ''}Controvalore aggiornato al {ultima.get('data', '?')}"
                          f"{' (più di 3 mesi fa: inserisci una nuova valorizzazione)' if vecchio else ''}",
                     font=("Arial", 8, "bold"), bg=bg, fg=self.COLOR_ORANGE if vecchio else fg,
                     anchor="w").pack(fill="x", padx=12, pady=(6, 0))

        limite = _limite_deducibile(datetime.date.today().year)
        if tot["tot_deducibile_anno"] > limite:
            tk.Label(tab_dash,
                     text=f"⚠ Superato il limite deducibile {datetime.date.today().year}: "
                          f"€ {_fmt_it(tot['tot_deducibile_anno'])} versati (lavoratore + datore + volontari) "
                          f"contro un tetto di € {_fmt_it(limite)}.",
                     font=("Arial", 8, "bold"), bg=bg, fg=self.COLOR_ORANGE,
                     anchor="w").pack(fill="x", padx=12, pady=(6, 0))

        tot_tfr, tot_tfr_teo, tasso_annuo = _confronto_tfr()
        frm_tfr = tk.LabelFrame(tab_dash, text=" Confronto con TFR lasciato in azienda (stima) ",
                                bg=self.COLOR_WIDGET_BG, fg=fg, font=("Arial", 9, "bold"))
        frm_tfr.pack(fill="x", padx=12, pady=(10, 4))
        row_tfr = tk.Frame(frm_tfr, bg=self.COLOR_WIDGET_BG)
        row_tfr.pack(fill="x", padx=8, pady=8)
        diff_tfr = tot_tfr_teo - tot_tfr
        tk.Label(row_tfr,
                 text=f"TFR versato al fondo: € {_fmt_it(tot_tfr)}   |   "
                      f"Rivalutazione teorica in azienda (tasso stimato {tasso_annuo*100:.2f}%/anno): "
                      f"€ {_fmt_it(tot_tfr_teo)}  (+€ {_fmt_it(diff_tfr)})",
                 font=("Arial", 9), bg=self.COLOR_WIDGET_BG, fg=fg, anchor="w", justify="left",
                 wraplength=1200).pack(anchor="w")
        tk.Label(frm_tfr,
                 text="Stima approssimativa: applica 1,5% fisso + 75% dell'inflazione stimata "
                      "(impostabile nella scheda Piano) a ciascun versamento TFR dalla propria data ad oggi. "
                      "Non tiene conto della fiscalità agevolata del fondo pensione né di quella del TFR in azienda.",
                 font=("Arial", 7), bg=self.COLOR_WIDGET_BG, fg="gray",
                 anchor="w", wraplength=1200, justify="left").pack(anchor="w", padx=0, pady=(2, 0))

        frm_graf = tk.LabelFrame(tab_dash, text=" Andamento — Versato Netto vs Controvalore ",
                                 bg=bg, fg=fg, font=("Arial", 9, "bold"))
        frm_graf.pack(fill="both", expand=True, padx=12, pady=(10, 10))
        cvs = tk.Canvas(frm_graf, bg=self.COLOR_WIDGET_BG,
                        highlightbackground=self.COLOR_HIGHLIGHT, highlightthickness=1)
        cvs.pack(fill="both", expand=True, padx=8, pady=8)

        def _dati_andamento():
            valor = sorted(db.get("valorizzazioni", []), key=lambda x: _key_data_str(x.get("data", "")))
            punti = []
            for v in valor:
                d = _key_data_str(v.get("data", ""))
                versato_netto = (
                    sum(float(x.get("importo", 0)) for x in db.get("versamenti", []) if _key_data_str(x.get("data", "")) <= d)
                    - sum(float(x.get("importo", 0)) for x in db.get("riscatti", []) if _key_data_str(x.get("data", "")) <= d)
                )
                punti.append({"data": d, "versato": versato_netto, "controvalore": float(v.get("controvalore", 0))})
            return punti

        def _draw_andamento(event=None):
            cvs.delete("all")
            W = cvs.winfo_width()
            H = cvs.winfo_height()
            punti = _dati_andamento()
            if W < 20 or H < 20:
                return
            if len(punti) < 1:
                cvs.create_text(W // 2, H // 2, text="Aggiungi almeno una valorizzazione per vedere il grafico.",
                                font=("Arial", 9), fill="gray")
                return
            pad_l, pad_r, pad_t, pad_b = 60, 20, 34, 24
            max_v = max(max(p["versato"], p["controvalore"]) for p in punti) or 1.0
            step  = (W - pad_l - pad_r) / max(len(punti) - 1, 1)

            def ty(v):
                return H - pad_b - (v / max_v) * (H - pad_t - pad_b)
            for frac in (0, 0.5, 1.0):
                yy = ty(max_v * frac)
                cvs.create_line(pad_l, yy, W - pad_r, yy, fill="#DDDDDD", dash=(3, 2))
                cvs.create_text(pad_l - 6, yy, text=f"{_fmt_it(max_v * frac, ',.0f')}", anchor="e",
                                font=("Arial", 7), fill="gray")
            for serie, colore in (("versato", COLORE_VERSATO), ("controvalore", COLORE_CONTROVAL)):
                pts = [(pad_l + i * step, ty(p[serie])) for i, p in enumerate(punti)]
                for i in range(len(pts) - 1):
                    cvs.create_line(*pts[i], *pts[i + 1], fill=colore, width=2)
                for i, (x, y) in enumerate(pts):
                    tag = f"{serie}_{i}"
                    cvs.create_oval(x - 3, y - 3, x + 3, y + 3, fill=colore, outline="", tags=tag)
                    p = punti[i]
                    cvs.tag_bind(tag, "<Enter>", lambda e, _p=p, _s=serie: self.show_tooltip(
                        e, f"{_p['data'].strftime('%d/%m/%Y')} — {'Versato netto' if _s == 'versato' else 'Controvalore'}: "
                           f"€ {_fmt_it(_p[_s])}"))
                    cvs.tag_bind(tag, "<Leave>", self.hide_tooltip)
            for i, p in enumerate(punti):
                cvs.create_text(pad_l + i * step, H - 10, text=p["data"].strftime("%m/%y"),
                                font=("Arial", 7), fill=fg)
            leg_y = 6
            leg_font = ("Arial", 7)
            leg_gap = 20
            x = pad_l
            cvs.create_rectangle(x, leg_y, x + 10, leg_y + 8, fill=COLORE_VERSATO, outline="")
            txt1 = cvs.create_text(x + 14, leg_y + 4, text="Versato netto", anchor="w", font=leg_font, fill=fg)
            x1, y1, x2, y2 = cvs.bbox(txt1)
            x = x2 + leg_gap
            cvs.create_rectangle(x, leg_y, x + 10, leg_y + 8, fill=COLORE_CONTROVAL, outline="")
            cvs.create_text(x + 14, leg_y + 4, text="Controvalore", anchor="w", font=leg_font, fill=fg)
        cvs.bind("<Configure>", _draw_andamento)
        win.after(150, _draw_andamento)

    def _build_anagrafica():
        for w in tab_anag.winfo_children():
            w.destroy()
        anag = db.setdefault("anagrafica", _default_db()["anagrafica"])
        frm = ttk.LabelFrame(tab_anag, text="Dati del Piano", padding=14)
        frm.pack(padx=16, pady=(16, 8), anchor="nw")
        v_nome  = tk.StringVar(value=anag.get("nome_fondo", ""))
        v_gest  = tk.StringVar(value=anag.get("gestore", ""))
        v_comp  = tk.StringVar(value=anag.get("comparto", ""))
        v_tipo  = tk.StringVar(value=anag.get("tipo", "Negoziale"))
        v_ades  = tk.StringVar(value=anag.get("data_adesione", ""))
        v_infl  = tk.StringVar(value=f"{float(anag.get('tasso_inflazione_stimato', 2.0)):.2f}".replace(".", ","))
        v_note  = tk.StringVar(value=anag.get("note", ""))
        v_pens       = tk.StringVar(value=anag.get("data_pensione", ""))
        v_vers_stim  = tk.StringVar(value=f"{float(anag.get('versamento_annuo_stimato', 0.0)):.2f}".replace(".", ","))
        v_rend_att   = tk.StringVar(value=f"{float(anag.get('rendimento_atteso_pct', 3.0)):.2f}".replace(".", ","))
        v_costo_gest = tk.StringVar(value=f"{float(anag.get('costo_gestione_pct', 1.0)):.2f}".replace(".", ","))

        tk.Label(frm, text="Nome fondo:", font=("Arial", 9, "bold"), anchor="w",bg=bg, fg=fg).grid(row=0, column=0, sticky="w", padx=(0, 8), pady=5)
        ttk.Entry(frm, textvariable=v_nome, width=30).grid(row=0, column=1, sticky="w", pady=5)
        tk.Label(frm, text="Gestore:", font=("Arial", 9, "bold"), anchor="w",bg=bg, fg=fg).grid(row=1, column=0, sticky="w", padx=(0, 8), pady=5)
        ttk.Entry(frm, textvariable=v_gest, width=30).grid(row=1, column=1, sticky="w", pady=5)
        tk.Label(frm, text="Comparto:", font=("Arial", 9, "bold"), anchor="w",bg=bg, fg=fg).grid(row=2, column=0, sticky="w", padx=(0, 8), pady=5)
        ttk.Entry(frm, textvariable=v_comp, width=30).grid(row=2, column=1, sticky="w", pady=5)
        tk.Label(frm, text="Tipo piano:", font=("Arial", 9, "bold"), anchor="w",bg=bg, fg=fg).grid(row=3, column=0, sticky="w", padx=(0, 8), pady=5)
        ttk.Combobox(frm, textvariable=v_tipo, values=TIPI_PIANO, state="readonly",
                     width=27, style="Border.TCombobox").grid(row=3, column=1, sticky="w", pady=5)
        tk.Label(frm, text="Data adesione:", font=("Arial", 9, "bold"), anchor="w",bg=bg, fg=fg).grid(row=4, column=0, sticky="w", padx=(0, 8), pady=5)
        frm_data = tk.Frame(frm, bg=bg)
        frm_data.grid(row=4, column=1, sticky="w", pady=5)

        ent_ades = ttk.Entry(frm_data, textvariable=v_ades, width=14,
                     validate="key", validatecommand=(frm.register(_valida_data), "%P"))
        ent_ades.pack(side="left")

        img_cal = self.icone_gui.get("calendario")
        lbl_cal = tk.Label(frm_data, image=img_cal, cursor="hand2", bg=bg, fg=fg)
        if img_cal:
            lbl_cal.image = img_cal
        lbl_cal.pack(side="left", padx=(4, 0))
        lbl_cal.bind("<Button-1>", lambda e: self.mostra_calendario_popup_semplice(ent_ades, v_ades))
        tk.Label(frm, text="Inflazione media stimata %/anno:", font=("Arial", 9, "bold"), anchor="w",bg=bg, fg=fg).grid(row=5, column=0, sticky="w", padx=(0, 8), pady=5)
        ttk.Entry(frm, textvariable=v_infl, width=10,
                 validate="key", validatecommand=(frm.register(lambda s: len(s) <= 6), "%P")).grid(row=5, column=1, sticky="w", pady=5)
        tk.Label(frm, text="(usata per il confronto con la rivalutazione del TFR nella scheda Dashboard)",
                 font=("Arial", 7),bg=bg, fg=fg).grid(row=6, column=1, sticky="w")
        tk.Label(frm, text="Note:", font=("Arial", 9, "bold"), anchor="w",bg=bg, fg=fg).grid(row=7, column=0, sticky="w", padx=(0, 8), pady=5)
        ttk.Entry(frm, textvariable=v_note, width=40).grid(row=7, column=1, sticky="w", pady=5)

        frm2 = ttk.LabelFrame(tab_anag, text="Proiezione a Scadenza e Costi", padding=14)
        frm2.pack(padx=16, pady=(0, 16), anchor="nw")
        tk.Label(frm2, text="Data prevista pensionamento:", font=("Arial", 9, "bold"), anchor="w",
                 bg=bg, fg=fg).grid(row=0, column=0, sticky="w", padx=(0, 8), pady=5)
        frm_pens = tk.Frame(frm2, bg=bg)
        frm_pens.grid(row=0, column=1, sticky="w", pady=5)
        ent_pens = ttk.Entry(frm_pens, textvariable=v_pens, width=14,
                     validate="key", validatecommand=(frm2.register(_valida_data), "%P"))
        ent_pens.pack(side="left")
        img_cal2 = self.icone_gui.get("calendario")
        lbl_cal2 = tk.Label(frm_pens, image=img_cal2, cursor="hand2", bg=bg, fg=fg)
        if img_cal2:
            lbl_cal2.image = img_cal2
        lbl_cal2.pack(side="left", padx=(4, 0))
        lbl_cal2.bind("<Button-1>", lambda e: self.mostra_calendario_popup_semplice(ent_pens, v_pens))
        tk.Label(frm2, text="Versamento annuo stimato €:", font=("Arial", 9, "bold"), anchor="w",
                 bg=bg, fg=fg).grid(row=1, column=0, sticky="w", padx=(0, 8), pady=5)
        ttk.Entry(frm2, textvariable=v_vers_stim, width=12,
                 validate="key", validatecommand=(frm2.register(lambda s: len(s) <= 10), "%P")).grid(row=1, column=1, sticky="w", pady=5)
        tk.Label(frm2, text="Rendimento atteso %/anno:", font=("Arial", 9, "bold"), anchor="w",
                 bg=bg, fg=fg).grid(row=2, column=0, sticky="w", padx=(0, 8), pady=5)
        ttk.Entry(frm2, textvariable=v_rend_att, width=10,
                 validate="key", validatecommand=(frm2.register(lambda s: len(s) <= 6), "%P")).grid(row=2, column=1, sticky="w", pady=5)
        tk.Label(frm2, text="Costo di gestione annuo % (ISC):", font=("Arial", 9, "bold"), anchor="w",
                 bg=bg, fg=fg).grid(row=3, column=0, sticky="w", padx=(0, 8), pady=5)
        ttk.Entry(frm2, textvariable=v_costo_gest, width=10,
                 validate="key", validatecommand=(frm2.register(lambda s: len(s) <= 6), "%P")).grid(row=3, column=1, sticky="w", pady=5)
        tk.Label(frm2, text="(usati per la proiezione stimata nella scheda Dashboard; l'ISC riduce il rendimento atteso)",
                 font=("Arial", 7), bg=bg, fg=fg).grid(row=4, column=1, sticky="w")

        def salva_anag():
            try:
                infl = float(v_infl.get().replace(",", "."))
            except ValueError:
                self.show_toast("Inflazione stimata non valida.")
                return
            if v_ades.get():
                try:
                    datetime.datetime.strptime(v_ades.get(), "%d-%m-%Y")
                except ValueError:
                    self.show_toast("Data adesione non valida.")
                    return
            if v_pens.get():
                try:
                    datetime.datetime.strptime(v_pens.get(), "%d-%m-%Y")
                except ValueError:
                    self.show_toast("Data pensionamento non valida.")
                    return
            try:
                vers_stim = float(v_vers_stim.get().replace(",", ".") or 0)
            except ValueError:
                self.show_toast("Versamento annuo stimato non valido.")
                return
            try:
                rend_att = float(v_rend_att.get().replace(",", "."))
            except ValueError:
                self.show_toast("Rendimento atteso non valido.")
                return
            try:
                costo_gest = float(v_costo_gest.get().replace(",", "."))
            except ValueError:
                self.show_toast("Costo di gestione non valido.")
                return
            db["anagrafica"] = {
                "nome_fondo": v_nome.get().strip(),
                "gestore":    v_gest.get().strip(),
                "comparto":   v_comp.get().strip(),
                "tipo":       v_tipo.get(),
                "data_adesione": v_ades.get().strip(),
                "tasso_inflazione_stimato": infl,
                "note":       v_note.get().strip(),
                "data_pensione": v_pens.get().strip(),
                "versamento_annuo_stimato": vers_stim,
                "rendimento_atteso_pct": rend_att,
                "costo_gestione_pct": costo_gest,
            }
            salva_db(db)
            self.show_toast("Dati piano salvati.")
            _build_dashboard()
        frm_btn_anag = tk.Frame(frm, bg=bg)
        frm_btn_anag.grid(row=8, column=0, columnspan=2, pady=(14, 0))
        _btn(frm_btn_anag, "salva", "Salva", salva_anag)

    def _build_versamenti():
        _build_lista_crud(
            tab_vers, "Versamenti", "versamenti", "V",
            colonne=[
                {"key": "data",    "label": "Data",       "larghezza": 90,  "anchor": "center"},
                {"key": "tipo",    "label": "Tipo",       "larghezza": 140, "anchor": "w"},
                {"key": "importo", "label": "Importo €",  "larghezza": 90,  "anchor": "e"},
                {"key": "note",    "label": "Note",       "larghezza": 220, "anchor": "w"},
            ],
            campi_form=[
                {"key": "data",    "label": "Data:",       "tipo": "data"},
                {"key": "tipo",    "label": "Tipo:",       "tipo": "combo", "valori": TIPI_VERSAMENTO, "larghezza": 18},
                {"key": "importo", "label": "Importo €:",  "tipo": "importo"},
                {"key": "note",    "label": "Note:",       "tipo": "testo", "maxchar": 40, "larghezza": 20},
            ],
            after_change=_build_dashboard,
        )

    def _build_valorizzazioni():
        _build_lista_crud(
            tab_valor, "Valorizzazioni", "valorizzazioni", "Z",
            colonne=[
                {"key": "data",         "label": "Data",             "larghezza": 90,  "anchor": "center"},
                {"key": "controvalore", "label": "Controvalore €",   "larghezza": 120, "anchor": "e"},
                {"key": "note",         "label": "Note",             "larghezza": 220, "anchor": "w"},
            ],
            campi_form=[
                {"key": "data",         "label": "Data:",            "tipo": "data"},
                {"key": "controvalore", "label": "Controvalore €:",  "tipo": "importo"},
                {"key": "note",         "label": "Note:",            "tipo": "testo", "maxchar": 40, "larghezza": 20},
            ],
            after_change=_build_dashboard,
        )

    def _build_riscatti():
        _build_lista_crud(
            tab_risc, "Riscatti / Anticipazioni", "riscatti", "R",
            colonne=[
                {"key": "data",    "label": "Data",       "larghezza": 90,  "anchor": "center"},
                {"key": "tipo",    "label": "Tipo",       "larghezza": 170, "anchor": "w"},
                {"key": "importo", "label": "Importo €",  "larghezza": 90,  "anchor": "e"},
                {"key": "motivo",  "label": "Motivo",     "larghezza": 150, "anchor": "w"},
                {"key": "note",    "label": "Note",       "larghezza": 140, "anchor": "w"},
            ],
            campi_form=[
                {"key": "data",    "label": "Data:",       "tipo": "data"},
                {"key": "tipo",    "label": "Tipo:",       "tipo": "combo", "valori": TIPI_RISCATTO, "larghezza": 20},
                {"key": "importo", "label": "Importo €:",  "tipo": "importo"},
                {"key": "motivo",  "label": "Motivo:",     "tipo": "testo", "maxchar": 30, "larghezza": 20},
                {"key": "note",    "label": "Note:",       "tipo": "testo", "maxchar": 30, "larghezza": 20},
            ],
            after_change=_build_dashboard,
        )

    def _importa_pdf():
        """Legge un PDF del fondo con Gemini e propone le voci nuove (anteprima prima di salvare)."""
        import __main__ as _app
        from moduli.pensione_import import PROMPT, SEZIONI, estrai_json, leggi, applica
        API_KEY = getattr(_app, "API_KEY", "")
        GEMINI = getattr(_app, "GEMINI", "")
        genai_client = getattr(_app, "genai_client", None)
        types = getattr(_app, "types", None)
        if not API_KEY or genai_client is None or types is None:
            self.show_custom_warning("Configurazione AI Necessaria",
                "Questa funzione richiede una chiave API Gemini (gratuita).\n\n"
                "Vai nella sezione Impostazioni e clicca sul pulsante 'Ottieni'.\n")
            return
        path = filedialog.askopenfilename(
            parent=win, title="Scegli il PDF del fondo pensione",
            filetypes=[("Documenti PDF", "*.pdf")])
        if not path:
            return

        from moduli.spinner_animato import crea_spinner_animato
        splash = tk.Toplevel(win, bg=self.COLOR_WIDGET_BG)
        splash.withdraw()
        splash.overrideredirect(True)
        splash.attributes("-topmost", True)
        sw, sh = 320, 75
        sx = win.winfo_rootx() + (win.winfo_width() // 2) - (sw // 2)
        sy = win.winfo_rooty() + (win.winfo_height() // 2) - (sh // 2)
        splash.geometry(f"{sw}x{sh}+{sx}+{sy}")
        frm_s = tk.Frame(splash, bg=self.COLOR_WIDGET_BG,
                         highlightbackground=self.COLOR_HIGHLIGHT, highlightthickness=1)
        frm_s.pack(expand=True, fill="both")
        inn = tk.Frame(frm_s, bg=self.COLOR_WIDGET_BG)
        inn.pack(expand=True)
        cvs_sp, _ = crea_spinner_animato(inn, self.COLOR_WIDGET_BG, size=28, tick_ms=30)
        cvs_sp.pack(side="left", padx=(0, 8))
        tk.Label(inn, text="Gemini sta leggendo il PDF...", font=("Segoe UI", 9, "bold"),
                 bg=self.COLOR_WIDGET_BG, fg=self.COLOR_HIGHLIGHT).pack(side="left")
        splash.deiconify()
        splash.update()

        def _run():
            risultato, errore = None, None
            try:
                with open(path, "rb") as fh:
                    dati_pdf = fh.read()
                if len(dati_pdf) > 18 * 1024 * 1024:
                    raise ValueError("PDF troppo grande (massimo 18 MB)")
                client = genai_client.Client(api_key=API_KEY)
                parts = [types.Part.from_bytes(data=dati_pdf, mime_type="application/pdf"), PROMPT]
                risposta = client.models.generate_content(model=GEMINI, contents=parts)
                risultato = estrai_json(risposta.text)
            except Exception as err:
                errore = str(err)

            def _mostra():
                if splash.winfo_exists():
                    splash.destroy()
                if not win.winfo_exists():
                    return
                if errore is not None:
                    self.show_custom_warning("Importa PDF", f"Lettura non riuscita:\n{errore}")
                    return
                nuove, gia = leggi(risultato, db)
                _anteprima(nuove, gia)
            self.after(0, _mostra)

        def _anteprima(nuove, gia):
            if not nuove:
                extra = f" ({gia} già presenti)" if gia else ""
                self.show_toast(f"Nessun dato nuovo da importare{extra}")
                return
            dlg = tk.Toplevel(win, bg=bg)
            dlg.title("Importa PDF — anteprima")
            dlg.transient(win)
            titolo = f"{len(nuove)} voci da importare" + (f" · {gia} già presenti" if gia else "")
            tk.Label(dlg, text=titolo, bg=bg, fg=fg,
                     font=("Arial", 10, "bold")).pack(anchor="w", padx=12, pady=(10, 2))
            tk.Label(dlg, text="Togli dalla selezione (Ctrl/Maiusc + clic) le righe da non importare. "
                               "Il PDF è letto da Gemini: controlla i dati.",
                     bg=bg, fg="gray", font=("Arial", 8)).pack(anchor="w", padx=12, pady=(0, 6))
            cols = ("data", "sezione", "tipo", "importo")
            tv = ttk.Treeview(dlg, columns=cols, show="headings",
                              height=min(14, len(nuove)), selectmode="extended")
            for c, t_, w_, a_ in (("data", "Data", 90, "center"), ("sezione", "Sezione", 110, "w"),
                                  ("tipo", "Tipo", 190, "w"), ("importo", "Importo €", 100, "e")):
                tv.heading(c, text=t_)
                tv.column(c, width=w_, anchor=a_)
            for i, pr in enumerate(nuove):
                tv.insert("", "end", iid=str(i), values=(
                    pr["data"], SEZIONI[pr["chiave"]], pr["tipo"] or "—", _fmt_it(pr["importo"])))
            tv.selection_set(tv.get_children())
            tv.pack(fill="both", expand=True, padx=12, pady=4)

            def _conferma():
                scelte = [nuove[int(i)] for i in tv.selection()]
                if not scelte:
                    self.show_toast("Nessuna riga selezionata.")
                    return
                n = applica(db, scelte)
                salva_db(db)
                dlg.destroy()
                _build_versamenti()
                _build_valorizzazioni()
                _build_riscatti()
                _build_dashboard()
                self.show_toast(f"Importate {n} voci")

            frm_b = tk.Frame(dlg, bg=bg)
            frm_b.pack(pady=(4, 10))
            _btn(frm_b, "salva", "Importa selezionate", _conferma, side="left", padx=12)
            _btn(frm_b, "chiudi", "Annulla", dlg.destroy, side="left", padx=12)
            dlg.update_idletasks()
            dlg.geometry(f"+{win.winfo_rootx() + 160}+{win.winfo_rooty() + 90}")
            dlg.grab_set()

        threading.Thread(target=_run, daemon=True).start()

    def _carica_rendimenti():
        try:
            dati = db.get("rendimenti")
            if not dati:
                with open(os.path.join(DB_DIR, "fondi_rendimenti.json"), encoding="utf-8") as f:
                    dati = json.load(f)
            if _key_data_str(dati["al"]) >= _key_data_str(DATI_RENDIMENTI_AL):
                return dati["al"], [(str(t), str(n), float(r)) for t, n, r in dati["fondi"]]
        except (OSError, ValueError, KeyError, TypeError):
            pass
        return DATI_RENDIMENTI_AL, RENDIMENTI_FONDI

    def _modifica_rendimenti(after):
        dlg = tk.Toplevel(win)
        dlg.title("Modifica rendimenti")
        dlg.configure(bg=bg)
        dlg.transient(win)
        dlg.bind("<Escape>", lambda e: dlg.destroy())
        al, fondi = _carica_rendimenti()
        top = tk.Frame(dlg, bg=bg)
        top.pack(fill="x", padx=12, pady=(10, 4))
        tk.Label(top, text="Dati aggiornati al (gg-mm-aaaa):", font=("Arial", 9, "bold"), bg=bg, fg=fg).pack(side="left")
        v_al = tk.StringVar(value=al)
        ent_al = ttk.Entry(top, textvariable=v_al, width=14,
                           validate="key", validatecommand=(dlg.register(_valida_data), "%P"))
        ent_al.pack(side="left", padx=(6, 0))
        img_cal = self.icone_gui.get("calendario")
        lbl_cal = tk.Label(top, image=img_cal, cursor="hand2", bg=bg, fg=fg)
        if img_cal:
            lbl_cal.image = img_cal
        lbl_cal.pack(side="left", padx=(4, 0))
        lbl_cal.bind("<Button-1>", lambda e: self.mostra_calendario_popup_semplice(ent_al, v_al))

        area = tk.Frame(dlg, bg=bg)
        area.pack(fill="both", expand=True, padx=12, pady=4)
        cvs = tk.Canvas(area, bg=bg, highlightthickness=0, width=620, height=400)
        sb = ttk.Scrollbar(area, orient="vertical", command=cvs.yview)
        cvs.configure(yscrollcommand=sb.set)
        sb.pack(side="right", fill="y")
        cvs.pack(side="left", fill="both", expand=True)
        griglia = tk.Frame(cvs, bg=bg)
        cvs.create_window((0, 0), window=griglia, anchor="nw")
        griglia.bind("<Configure>", lambda e: cvs.configure(scrollregion=cvs.bbox("all")))
        dlg.bind("<Button-4>", lambda e: cvs.yview_scroll(-3, "units"))
        dlg.bind("<Button-5>", lambda e: cvs.yview_scroll(3, "units"))
        dlg.bind("<MouseWheel>", lambda e: cvs.yview_scroll(-1 if e.delta > 0 else 1, "units"))
        caselle = []
        n_riga = [0]

        def aggiungi_riga(tipo="Negoziale", nome="", rend=""):
            v_t, v_n, v_r = tk.StringVar(value=tipo), tk.StringVar(value=nome), tk.StringVar(value=rend)
            n_riga[0] += 1
            celle = [
                ttk.Combobox(griglia, textvariable=v_t, values=["Negoziale", "Aperto"], state="readonly",
                             width=11, style="Border.TCombobox"),
                ttk.Entry(griglia, textvariable=v_n, width=38),
                ttk.Entry(griglia, textvariable=v_r, width=8, justify="right"),
                tk.Label(griglia, text="✖", cursor="hand2", bg=bg, fg=self.COLOR_RED),
            ]
            for col, cella in enumerate(celle):
                cella.grid(row=n_riga[0], column=col, sticky="ew", padx=3, pady=1)
            voce = (v_t, v_n, v_r)
            caselle.append(voce)

            def togli(e):
                caselle.remove(voce)
                for cella in celle:
                    cella.destroy()

            celle[-1].bind("<Button-1>", togli)

        def riempi(righe):
            for w in griglia.winfo_children():
                w.destroy()
            caselle.clear()
            for col, (testo, lato) in enumerate((("Tipo", "w"), ("Fondo / comparto", "w"), ("Rend. %", "e"))):
                tk.Label(griglia, text=testo, font=("Arial", 9, "bold"),
                         bg=bg, fg=fg).grid(row=0, column=col, sticky=lato, padx=3)
            for t, n, r in righe:
                aggiungi_riga(t, n, str(r).replace(".", ","))
            cvs.yview_moveto(0)

        def nuova_riga():
            aggiungi_riga()
            dlg.update_idletasks()
            cvs.yview_moveto(1)

        def salva():
            data = v_al.get().strip()
            if _key_data_str(data) == datetime.date.min:
                self.show_toast("Data non valida.")
                return
            nuovi = []
            for i, (v_t, v_n, v_r) in enumerate(caselle, 1):
                tipo, nome, rend = v_t.get(), v_n.get().strip(), v_r.get().strip()
                if not nome and not rend:
                    continue
                try:
                    rend = float(rend.replace(",", "."))
                    if not nome or not -50 <= rend <= 50:
                        raise ValueError
                except ValueError:
                    self.show_toast(f"Errore alla riga {i}: controlla nome e rendimento.")
                    return
                nuovi.append((tipo, nome, rend))
            if _key_data_str(data) < _key_data_str(DATI_RENDIMENTI_AL):
                self.show_toast(f"La data non puo' essere precedente al {DATI_RENDIMENTI_AL}.")
                return
            db["rendimenti"] = {"al": data, "fondi": nuovi}
            salva_db(db)
            dlg.destroy()
            after()

        def predefiniti():
            v_al.set(DATI_RENDIMENTI_AL)
            riempi(RENDIMENTI_FONDI)

        riempi(fondi)
        frm_b = tk.Frame(dlg, bg=bg)
        frm_b.pack(pady=(4, 8))
        _btn(frm_b, "aggiungi", "Aggiungi fondo", nuova_riga, padx=12)
        _btn(frm_b, "reset_campo", "Ripristina predefiniti", predefiniti, padx=12)
        _btn(frm_b, "salva", "Salva", salva, padx=12)
        _btn(frm_b, "chiudi", "Chiudi", dlg.destroy, padx=12)
        dlg.update_idletasks()
        dlg.geometry(f"+{win.winfo_rootx() + 300}+{win.winfo_rooty() + 60}")

    def _build_conviene():
        frm = tk.Frame(tab_conv, bg=bg)
        frm.pack(fill="x", padx=12, pady=(10, 4))

        salvati = db.get("conviene", {})
        campi = {}

        def campo(chiave, testo, valore, riga, col):
            tk.Label(frm, text=testo, font=("Arial", 9, "bold"), bg=bg, fg=fg).grid(row=riga, column=col, sticky="e", padx=(8, 4), pady=2)
            v = tk.StringVar(value=salvati.get(chiave, valore))
            ttk.Entry(frm, textvariable=v, width=8).grid(row=riga, column=col + 1, sticky="w")
            campi[chiave] = v
            return v

        v_ral    = campo("ral", "RAL €:", "30000", 0, 0)
        v_anni   = campo("anni", "Anni:", "30", 0, 2)
        v_cresc  = campo("crescita", "Crescita stipendio %:", "1,0", 0, 4)
        v_tfr    = campo("rend_tfr", "Rendimento netto TFR %:", "2,5", 0, 6)
        v_quota  = campo("quota", "Quota annua fondo €:", "20", 0, 8)
        v_tuo    = campo("tuo", "Tuo contributo %:", "0", 1, 0)
        v_datore = campo("datore", "Datore % (negoziali):", "0", 1, 2)
        v_irpef  = campo("irpef", "Aliquota IRPEF %:", "33", 1, 4)
        tk.Label(frm, text="Tipo:", font=("Arial", 9, "bold"), bg=bg, fg=fg).grid(row=1, column=6, sticky="e", padx=(8, 4))
        v_filtro = tk.StringVar(value="Tutti")
        cmb = ttk.Combobox(frm, textvariable=v_filtro, values=["Tutti", "Negoziale", "Aperto"],
                           state="readonly", width=11, style="Border.TCombobox")
        cmb.grid(row=1, column=7, sticky="w")

        lbl_esito = tk.Label(tab_conv, font=("Arial", 10, "bold"), bg=bg, fg=fg, anchor="w")
        lbl_esito.pack(fill="x", padx=12, pady=6)

        frm_tab = tk.Frame(tab_conv, bg=bg)
        frm_tab.pack(fill="both", expand=True, padx=12)
        colonne = [("tipo", "Tipo", 100, "w"), ("nome", "Fondo / comparto", 320, "w"),
                   ("rend", "Rend. %", 80, "e"), ("netto", "Netto finale €", 140, "e"),
                   ("diff", "Rispetto all'azienda €", 170, "e")]
        tree = ttk.Treeview(frm_tab, columns=[c[0] for c in colonne], show="headings", height=12)
        for chiave, testo, larghezza, anchor in colonne:
            tree.heading(chiave, text=testo)
            tree.column(chiave, width=larghezza, anchor=anchor)
        sb = ttk.Scrollbar(frm_tab, orient="vertical", command=tree.yview)
        tree.configure(yscrollcommand=sb.set)
        sb.pack(side="right", fill="y")
        tree.pack(side="left", fill="both", expand=True)
        tree.tag_configure("azienda", foreground=COLORE_TFR_TEO, font=("Arial", 9, "bold"))
        tree.tag_configure("tuo", foreground=self.COLOR_GREEN, font=("Arial", 9, "bold"))

        frm_graf = tk.Frame(tab_conv, bg=bg)
        cv = tk.Canvas(frm_graf, bg=bg, highlightthickness=0, height=280)
        sb_g = ttk.Scrollbar(frm_graf, orient="vertical", command=cv.yview)
        cv.configure(yscrollcommand=sb_g.set)
        sb_g.pack(side="right", fill="y")
        cv.pack(side="left", fill="both", expand=True)
        cv.bind("<Button-4>", lambda e: cv.yview_scroll(-3, "units"))
        cv.bind("<Button-5>", lambda e: cv.yview_scroll(3, "units"))
        cv.bind("<MouseWheel>", lambda e: cv.yview_scroll(-1 if e.delta > 0 else 1, "units"))
        ultime = []

        def disegna(event=None):
            cv.delete("all")
            larg, alt = cv.winfo_width(), cv.winfo_height()
            if not ultime or larg < 100:
                return
            x0, x1 = 370, max(larg - 120, 420)
            passo = max((alt - 4) / len(ultime), 18)
            massimo = max(max(r[3] for r in ultime), 1.0)
            for i, (tipo, nome, rend, netto, tag) in enumerate(ultime):
                y = 2 + i * passo
                colore = (COLORE_TFR_TEO if tag == "azienda" else self.COLOR_GREEN if tag == "tuo"
                          else "#3b82c4" if tipo == "Negoziale" else "#8a63c9")
                font = ("Arial", 9, "bold" if tag else "normal")
                xf = x0 + (x1 - x0) * max(netto, 0.0) / massimo
                cv.create_text(x0 - 8, y + passo / 2, text=f"{nome} ({tipo})", anchor="e", fill=fg, font=font)
                cv.create_rectangle(x0, y + 2, xf, y + passo - 2, fill=colore, width=0)
                cv.create_text(xf + 6, y + passo / 2, text=f"€ {_fmt_it(netto)}", anchor="w", fill=fg, font=font)
            netto_az = next(r[3] for r in ultime if r[4] == "azienda")
            xa = x0 + (x1 - x0) * max(netto_az, 0.0) / massimo
            cv.create_line(xa, 0, xa, 2 + passo * len(ultime), fill=COLORE_TFR_TEO, dash=(4, 3))
            cv.configure(scrollregion=(0, 0, larg, max(alt, 2 + passo * len(ultime))))

        cv.bind("<Configure>", disegna)

        def alterna():
            if frm_graf.winfo_ismapped():
                frm_graf.pack_forget()
                frm_tab.pack(fill="both", expand=True, padx=12, before=lbl_fonte)
            else:
                frm_tab.pack_forget()
                frm_graf.pack(fill="both", expand=True, padx=12, before=lbl_fonte)

        def num(v):
            return float(v.get().strip().replace(",", "."))

        def calcola(event=None):
            try:
                ral, anni, quota = num(v_ral), int(num(v_anni)), num(v_quota)
                cresc, rend_tfr = num(v_cresc) / 100.0, num(v_tfr) / 100.0
                tuo, datore = num(v_tuo) / 100.0, num(v_datore) / 100.0
                irpef = num(v_irpef) / 100.0
                if ral <= 0 or not 1 <= anni <= 50 or min(tuo, datore, irpef) < 0 or irpef >= 1:
                    raise ValueError
            except (ValueError, OverflowError):
                self.show_toast("Controlla i valori inseriti (anni da 1 a 50).")
                return
            db["conviene"] = {k: v.get().strip() for k, v in campi.items()}
            salva_db(db)
            montante, totale = _montante_tfr(ral, anni, cresc, rend_tfr)
            _, costi_base = _contributi(ral, anni, cresc, tuo, 0.0, irpef)
            netto_az = (montante - totale * _aliquota_tfr_azienda(totale, anni)
                        + _montante_costi(costi_base, rend_tfr))
            aliquota = _aliquota_prestazione(anni)
            righe = [("Azienda", "TFR lasciato in azienda", rend_tfr * 100, netto_az, "azienda")]

            def netto_fondo(tipo, rend, costo_quota):
                pct_datore = datore if tipo == "Negoziale" else 0.0
                m = _montante_con_contributi(ral, anni, cresc, rend / 100.0, costo_quota, tuo + pct_datore)
                t, costi = _contributi(ral, anni, cresc, tuo, pct_datore, irpef)
                extra = [c - b for c, b in zip(costi, costi_base)]
                return _netto_prestazione(m, t, aliquota) - _montante_costi(extra, rend_tfr)

            al, fondi = _carica_rendimenti()
            lbl_fonte.config(text=f"Stima su rendimenti passati (dati al {al}). L'azienda include il tuo contributo "
                                  "netto rivalutato come il TFR.")
            for tipo, nome, rend in fondi:
                if v_filtro.get() not in ("Tutti", tipo):
                    continue
                righe.append((tipo, nome, rend, netto_fondo(tipo, rend, quota), ""))
            anag = db.get("anagrafica", {})
            if anag.get("nome_fondo"):
                rend = float(anag.get("rendimento_atteso_pct", 3.0)) - float(anag.get("costo_gestione_pct", 1.0))
                nome = " - ".join(x for x in (anag.get("nome_fondo"), anag.get("comparto")) if x)
                righe.append(("Il tuo", nome, rend, netto_fondo(anag.get("tipo", "Negoziale"), rend, quota), "tuo"))
            righe.sort(key=lambda r: r[3], reverse=True)
            ultime[:] = righe
            disegna()
            tree.delete(*tree.get_children())
            for tipo, nome, rend, netto, tag in righe:
                tree.insert("", "end", values=(tipo, nome, _fmt_it(rend), _fmt_it(netto), _fmt_it(netto - netto_az)),
                            tags=(tag,) if tag else ())
            migliori = sum(1 for r in righe if r[3] > netto_az)
            lbl_esito.config(text=f"Più alto: {righe[0][1]} (€ {_fmt_it(righe[0][3])}). "
                                  f"Opzioni migliori dell'azienda: {migliori} su {len(righe) - 1}.")

        frm_calc = tk.Frame(frm, bg=bg)
        frm_calc.grid(row=1, column=8, columnspan=2, sticky="w")
        _btn(frm_calc, "report", "Calcola", calcola, padx=12)
        _btn(frm_calc, "report", "Grafico / Tabella", alterna, padx=4)
        cmb.bind("<<ComboboxSelected>>", calcola)
        for w in frm.winfo_children():
            if isinstance(w, ttk.Entry) and not isinstance(w, ttk.Combobox):
                w.bind("<Return>", calcola)
        lbl_fonte = tk.Label(tab_conv, font=("Arial", 8), bg=bg, fg=fg, anchor="w")
        lbl_fonte.pack(fill="x", padx=12, pady=6)
        _btn(tab_conv, "salva", "Modifica rendimenti", lambda: _modifica_rendimenti(calcola), side="top")
        calcola()

    _build_conviene()
    _build_dashboard()
    _build_anagrafica()
    _build_versamenti()
    _build_valorizzazioni()
    _build_riscatti()
