#!/usr/bin/env python3
# -*- coding: utf-8 -*-

"""Bilancio in Excel: stesse sezioni, stessi dati del Report PDF.
I calcoli arrivano da _genera_report_pdf_core."""
import os
from tkinter import filedialog

EUR = '#,##0.00 €;[Red]-#,##0.00 €'
BLU, VERDE, ROSSO, ARANCIO = '2C3E50', '2ECC70', 'E84D3D', 'F29C12'


def crea_excel(d, file):
    from openpyxl import Workbook
    from openpyxl.chart import BarChart, Reference
    from openpyxl.styles import Font, PatternFill
    from openpyxl.cell.cell import ILLEGAL_CHARACTERS_RE

    sez, punti, mesi_nomi = d['sezioni'], d['data_punti'], d['mesi_nomi']
    periodo = str(d['anno_curr']) if d['anno_da'] == d['anno_curr'] else f"{d['anno_da']}–{d['anno_curr']}"
    if d['mese_filtro'] > 0:
        periodo += f"  ·  {mesi_nomi[d['mese_filtro']]}"
    if d['conto_filtro']:
        periodo += f"  ·  {d['conto_filtro']}"

    wb = Workbook()
    wb.remove(wb.active)

    def foglio(nome, larghezze, titolo):
        ws = wb.create_sheet(nome)
        for i, w in enumerate(larghezze):
            ws.column_dimensions[chr(65 + i)].width = w
        ws['A1'] = titolo
        ws['A1'].font = Font(bold=True, size=14, color=BLU)
        ws.page_setup.orientation = 'landscape'
        ws.sheet_properties.pageSetUpPr.fitToPage = True
        ws.page_setup.fitToHeight = 0
        return ws

    def scrivi(ws, riga, valori, euro=(), grassetto=False):
        for col, v in enumerate(valori, 1):
            formula = isinstance(v, str) and v.startswith('=') and (col in euro or grassetto)
            if isinstance(v, str):
                v = ILLEGAL_CHARACTERS_RE.sub('', v)
            c = ws.cell(riga, col, v)
            if isinstance(v, str) and not formula:
                c.data_type = 's'
            if col in euro:
                c.number_format = EUR
            if grassetto:
                c.font = Font(bold=True)

    def intestazione(ws, riga, valori):
        for col, v in enumerate(valori, 1):
            c = ws.cell(riga, col, v)
            c.font = Font(bold=True, color='FFFFFF')
            c.fill = PatternFill('solid', fgColor=BLU)

    def grafico(ws, titolo, col_da, col_a, riga_int, ultima, ancora, colori, orizzontale=False):
        ch = BarChart()
        ch.title = titolo
        ch.title.overlay = False
        ch.roundedCorners = False
        ch.width = 22
        ch.height = max(8, (ultima - riga_int) * 0.6) if orizzontale else 9
        if orizzontale:
            ch.type = 'bar'
            ch.x_axis.scaling.orientation = 'maxMin'
        ch.add_data(Reference(ws, min_col=col_da, max_col=col_a, min_row=riga_int, max_row=ultima),
                    titles_from_data=True)
        ch.set_categories(Reference(ws, min_col=1, min_row=riga_int + 1, max_row=ultima))
        for serie, colore in zip(ch.series, colori):
            serie.graphicalProperties.solidFill = colore
        ch.y_axis.scaling.min = 0
        ch.x_axis.delete = False
        ch.y_axis.delete = False
        ch.legend.overlay = False
        ws.add_chart(ch, ancora)

    def tabella_eu(ws, riga, prima_col, voci, titolo_grafico, ancora):
        intestazione(ws, riga, [prima_col, 'Entrate', 'Uscite', 'Saldo'])
        for i, (nome, ent, usc) in enumerate(voci, riga + 1):
            scrivi(ws, i, [nome, ent, usc, f'=SUM(B{i})-SUM(C{i})'], euro=(2, 3, 4))
        ultima = riga + len(voci)
        t = ultima + 1
        if voci:
            scrivi(ws, t, ['Totale', f'=SUM(B{riga + 1}:B{ultima})', f'=SUM(C{riga + 1}:C{ultima})',
                           f'=SUM(B{t})-SUM(C{t})'], euro=(2, 3, 4), grassetto=True)
            grafico(ws, titolo_grafico, 2, 3, riga, ultima, ancora, (VERDE, ROSSO))
        return t + 2

    def tabella_cat(ws, riga, categorie, valori, conteggi, colore, titolo_grafico, ancora):
        intestazione(ws, riga, ['Categoria', 'N. movimenti', 'Uscite'])
        for i, c in enumerate(categorie, riga + 1):
            scrivi(ws, i, [c, conteggi[c], valori[c]], euro=(3,))
        ultima = riga + len(categorie)
        t = ultima + 1
        scrivi(ws, t, ['Totale', f'=SUM(B{riga + 1}:B{ultima})', f'=SUM(C{riga + 1}:C{ultima})'],
               euro=(3,), grassetto=True)
        grafico(ws, titolo_grafico, 3, 3, riga, ultima, ancora, (colore,), orizzontale=True)
        return t + 2

    ws = foglio('Riepilogo', [18, 16, 16, 16], f'Report Finanziario — {periodo}')
    tabella_eu(ws, 3, 'Mese',
               [(mesi_nomi[m], punti[f'curr_m_{m}_in'], punti[f'curr_m_{m}_out']) for m in d['mesi_attivi']],
               f'Riepilogo {periodo}', 'F3')

    if sez.get('categorie', True) and d['cat_a_sorted']:
        ws = foglio('Categorie', [30, 14, 16], f'Categorie Uscite {periodo}')
        tabella_cat(ws, 3, d['cat_a_sorted'], d['cat_anno_val'], d['cat_anno_count'],
                    ARANCIO, 'Categorie Uscite', 'E3')

    conti = d['_db_p'].get('conti', [])
    if d['conto_filtro']:
        conti = [c for c in conti if c.get('nome', '') == d['conto_filtro']]
    if sez.get('portafoglio', True) and conti:
        ws = foglio('Portafoglio', [30, 16, 16, 16], 'Portafoglio Bancario')
        intestazione(ws, 3, ['Conto', 'Saldo', 'Tipo'])
        for i, c in enumerate(conti, 4):
            nome = ('★ ' if c.get('principale') else '') + c.get('nome', '?')
            scrivi(ws, i, [nome, float(c.get('saldo', 0)), c.get('tipo', 'altro')], euro=(2,))
        ultima = 3 + len(conti)
        scrivi(ws, ultima + 1, ['TOTALE PORTAFOGLIO', f'=SUM(B4:B{ultima})'], euro=(2,), grassetto=True)
        riga = ultima + 4
        nomi = sorted(set(d['conto_st_in']) | set(d['conto_st_out']))
        for titolo, ent, usc in (
                (f'Movimenti per Conto — {periodo}', d['conto_anno_in'], d['conto_anno_out']),
                (f"Movimenti Storici per Conto ({d['range_anni']})", d['conto_st_in'], d['conto_st_out'])):
            voci = [(n, ent.get(n, 0), usc.get(n, 0)) for n in nomi
                    if ent.get(n, 0) > 0 or usc.get(n, 0) > 0]
            if voci:
                ws.cell(riga - 1, 1, titolo).font = Font(bold=True, color=BLU)
                riga = max(tabella_eu(ws, riga, 'Conto', voci, titolo, f'F{riga}') + 1, riga + 20)

    if sez.get('storico', True) and d['anni_lista']:
        ws = foglio('Storico', [30, 16, 16, 16], f"Bilancio Storico {d['range_anni']}")
        riga = tabella_eu(ws, 3, 'Anno',
                          [(str(a), punti[f'st_a_{a}_in'], punti[f'st_a_{a}_out']) for a in d['anni_lista']],
                          'Bilancio Storico', 'F3')
        riga = max(riga + 1, 23)
        if d['cat_s_sorted']:
            ws.cell(riga - 1, 1, 'Categorie Uscite Storiche').font = Font(bold=True, color=BLU)
            tabella_cat(ws, riga, d['cat_s_sorted'], d['cat_st_val'], d['cat_st_count'],
                        'BF382B', 'Categorie Uscite Storiche', f'F{riga}')

    trasf = d['trasf_tra_conti']
    if sez.get('trasferimenti', True) and trasf:
        ws = foglio('Movimenti tra conti', [13, 26, 26, 40, 16], f'Movimenti tra Conti — {periodo}')
        intestazione(ws, 3, ['Data', 'Da conto', 'A conto', 'Note', 'Importo'])
        for i, r in enumerate(trasf, 4):
            scrivi(ws, i, [r['data'], r['da'], r['a'], r['note'], r['importo']], euro=(5,))
            ws.cell(i, 1).number_format = 'dd/mm/yyyy'
        ultima = 3 + len(trasf)
        scrivi(ws, ultima + 1, ['TOTALE', '', '', '', f'=SUM(E4:E{ultima})'], euro=(5,), grassetto=True)
        ws.auto_filter.ref = f'A3:E{ultima}'
        ws.freeze_panes = 'A4'

    COLONNE = ['Data', 'Categoria', 'Descrizione', 'Conto', 'Metodo', 'Ora', 'Tag', 'Entrata', 'Uscita']
    LARGHEZZE = [13, 24, 42, 18, 16, 8, 22, 15, 15]

    def blocco(ws, riga, righe):
        intestazione(ws, riga, COLONNE)
        for i, r in enumerate(sorted(righe, key=lambda r: r[9]), riga + 1):
            val, tipo = r[3], r[4]
            scrivi(ws, i, [r[9], r[1], r[2], r[5], r[6], r[7], r[8],
                           val if tipo == 'entrata' else None,
                           val if tipo != 'entrata' else None], euro=(8, 9))
            ws.cell(i, 1).number_format = 'dd/mm/yyyy'
        prima, ultima = riga + 1, riga + len(righe)
        scrivi(ws, ultima + 1, ['Totale', '', '', '', '', '', '',
                                f'=SUBTOTAL(9,H{prima}:H{ultima})', f'=SUBTOTAL(9,I{prima}:I{ultima})'],
               euro=(8, 9), grassetto=True)
        return prima, ultima

    def gruppi(nome, titolo, elenco):
        if not elenco:
            return
        ws = foglio(nome, LARGHEZZE, f'{titolo} — {periodo}')
        riga = 3
        for voce, righe in elenco:
            ws.cell(riga, 1, f'{voce}  ({len(righe)} movimenti)').font = Font(bold=True, size=12, color=BLU)
            _, ultima = blocco(ws, riga + 1, righe)
            riga = ultima + 4
        nomi = sorted(set(d['conto_st_in']) | set(d['conto_st_out']))

    movimenti = d['movimenti_per_id']
    if sez.get('mesi', True):
        for m in d['mesi_attivi']:
            righe = movimenti.get(f'curr_m_{m}_in', []) + movimenti.get(f'curr_m_{m}_out', [])
            if righe:
                ws = foglio(mesi_nomi[m], LARGHEZZE, f'{mesi_nomi[m]} — {periodo}')
                _, ultima = blocco(ws, 3, righe)
                ws.auto_filter.ref = f'A3:I{ultima}'
                ws.freeze_panes = 'A4'
    if sez.get('categorie', True):
        gruppi('Dettaglio categorie', 'Dettaglio Categorie',
               [(c, movimenti[f'curr_cat_{c}']) for c in d['cat_a_alfa'] if movimenti.get(f'curr_cat_{c}')])
    if sez.get('portafoglio', True):
        per_conto = d['movimenti_per_conto_periodo']
        gruppi('Dettaglio conti', 'Dettaglio Conti', [(n, per_conto[n]) for n in sorted(per_conto) if per_conto[n]])

    wb.save(file)


def genera_bilancio_excel(self, anno_da, anno_a, mese=0, sezioni=None, conto_filtro=None):
    import __main__ as _app
    try:
        import openpyxl
    except ImportError:
        self.show_custom_warning("Bilancio Excel",
            "Manca la libreria openpyxl.\nInstallala con:  pip install openpyxl")
        return
    nome = f"Bilancio_{anno_da}.xlsx" if anno_da == anno_a else f"Bilancio_{anno_da}-{anno_a}.xlsx"
    file = filedialog.asksaveasfilename(
        defaultextension=".xlsx", filetypes=[("File Excel", "*.xlsx")],
        initialdir=_app.EXPORT_FILES, initialfile=nome, title="Salva Bilancio Excel",
        confirmoverwrite=False, parent=self)
    if not file:
        return
    if os.path.exists(file) and not self.show_custom_askyesno(
            "Sovrascrivere file?",
            f"Il file '{os.path.basename(file)}' \nesiste già. Vuoi sovrascriverlo?"):
        return
    try:
        self._genera_report_pdf_core(anno_da=anno_da, anno_a=anno_a, mese_filtro=mese, sezioni=sezioni,
                                     conto_filtro=conto_filtro, excel_file=file)
        self.show_custom_info("Successo", f"Excel creato correttamente:\n{os.path.basename(file)}")
    except Exception as e:
        self.show_custom_warning("Errore", f"Impossibile creare il file Excel: {e}")
