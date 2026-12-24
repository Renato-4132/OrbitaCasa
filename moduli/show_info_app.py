#!/usr/bin/env python3
# -*- coding: utf-8 -*-

import os
import re
import threading
import webbrowser
import tkinter as tk
import tkinter.font as tkfont
from tkinter import ttk, filedialog

import __main__ as _app
from __main__ import NAME, VERSION

# Finestra Informativa e Dettagli dell'Applicazione (About Box)
def show_info_app(self):
    _esistente = getattr(self, "_info_win", None)
    if _esistente is not None and _esistente.winfo_exists():
        _esistente.lift()
        _esistente.focus_force()
        return
    def apri_email(event):
        webbrowser.open("mailto:helporbitacasa@gmail.com")

    def apri_link_python(event):
        webbrowser.open("https://www.python.org/downloads/")

    def apri_github(event):
        webbrowser.open(f"https://github.com/{_app.REPO_OWNER}/{_app.REPO_NAME}")

    def apri_finanza_cafona(event):
        webbrowser.open("https://finanzacafona.it/")

    url_app = {"v": "https://github.com/Renato-4132/OrbitaNotify/releases/latest"}

    url_android = {"v": "https://github.com/Renato-4132/OrbitaCasa-Android/releases/latest"}

    def _risolvi_apk(repo, dest):
        try:
            import json
            import urllib.request
            req = urllib.request.Request(
                f"https://api.github.com/repos/Renato-4132/{repo}/releases/latest",
                headers={"User-Agent": "OrbitaCasa"})
            with urllib.request.urlopen(req, timeout=5) as r:
                dati = json.loads(r.read().decode("utf-8"))
            for a in dati.get("assets", []):
                if a.get("name", "").lower().endswith(".apk"):
                    dest["v"] = a["browser_download_url"]
                    break
        except Exception as ex_apk:
            print(f"APK ultima release di {repo} non trovato: {ex_apk}")

    threading.Thread(target=_risolvi_apk, args=("OrbitaNotify", url_app), daemon=True).start()
    threading.Thread(target=_risolvi_apk, args=("OrbitaCasa-Android", url_android), daemon=True).start()

    _qr_dlg = [None]

    def _mostra_qr_app(nome, url):
        if _qr_dlg[0] is not None and _qr_dlg[0].winfo_exists():
            _qr_dlg[0].destroy()
        import io
        import segno
        from PIL import Image, ImageTk
        dlg = tk.Toplevel(info_win, bg=self.COLOR_TOPLEVEL)
        _qr_dlg[0] = dlg
        dlg.title(nome)
        dlg.resizable(False, False)
        dlg.transient(info_win)
        dlg.withdraw()
        tk.Label(dlg, text=nome, bg=self.COLOR_TOPLEVEL, fg=self.TEXT_COLOR,
                 font=("Arial", 13, "bold")).pack(padx=30, pady=(14, 2))
        tk.Label(dlg, text="Inquadra il QR con il telefono per scaricare l'app",
                 bg=self.COLOR_TOPLEVEL, fg="gray", font=("Arial", 9)).pack(padx=30)
        try:
            q = segno.make(url, error='L')
            b = io.BytesIO()
            q.save(b, kind='png', scale=6, dark="black", light="white", border=2)
            b.seek(0)
            img = ImageTk.PhotoImage(Image.open(b))
            lbl_img = tk.Label(dlg, image=img, bg="white")
            lbl_img.image = img
            lbl_img.pack(pady=10)
        except Exception as ex_qr:
            tk.Label(dlg, text=f"QR non generato: {ex_qr}", bg=self.COLOR_TOPLEVEL,
                     fg="#c0392b", font=("Arial", 8)).pack(pady=10)
        lbl_url = tk.Label(dlg, text=url, wraplength=300, justify=tk.CENTER,
                           bg=self.COLOR_TOPLEVEL, fg=self.TEXT_COLOR, cursor="hand2",
                           font=("Arial", 8, "underline"))
        lbl_url.pack(padx=20)
        lbl_url.bind("<Button-1>", lambda e: webbrowser.open(url))
        tk.Label(dlg, text="Android avviserà che l'APK arriva da fonte sconosciuta:\nconsenti l'installazione dal browser usato.",
                 bg=self.COLOR_TOPLEVEL, fg="gray", font=("Arial", 8),
                 justify=tk.CENTER).pack(padx=20, pady=(8, 4))
        img_ch = self.icone_gui.get("chiudi")
        btn_ch = tk.Label(dlg, compound="left", image=img_ch, text=" Chiudi",
                          background=self.COLOR_WIDGET_BG, foreground=self.TEXT_COLOR,
                          cursor="hand2", padx=15, pady=6, font=("Arial", 9, "bold"))
        btn_ch.image = img_ch
        btn_ch.pack(pady=(4, 12))
        btn_ch.bind("<Button-1>", lambda e: dlg.destroy())
        def _on_destroy(e):
            if e.widget is not dlg:
                return
            _qr_dlg[0] = None
            try:
                if info_win.winfo_exists():
                    info_win.grab_set()
            except Exception:
                pass
        dlg.bind("<Destroy>", _on_destroy)
        dlg.bind("<Escape>", lambda e: dlg.destroy())
        dlg.update_idletasks()
        w, h = max(dlg.winfo_reqwidth(), 380), dlg.winfo_reqheight()
        x = info_win.winfo_rootx() + (info_win.winfo_width() // 2) - (w // 2)
        y = info_win.winfo_rooty() + (info_win.winfo_height() // 2) - (h // 2)
        dlg.geometry(f"{w}x{h}+{max(0, x)}+{max(0, y)}")
        dlg.deiconify()
        dlg.lift()
        dlg.focus_force()
        try:
            dlg.grab_set()
        except tk.TclError:
            pass

    def apri_app_android(event):
        _mostra_qr_app("OrbitaNotify", url_app["v"])

    def apri_app_orbitacasa(event):
        _mostra_qr_app("OrbitaCasa Android", url_android["v"])

    def apri_app_web(event):
        _mostra_qr_app("OrbitaWeb", "https://github.com/Renato-4132/OrbitaWeb/releases/latest/download/OrbitaWeb.apk")

    def apri_manuale(event):
        self.scarica_manuale()

    def apri_manuale_risparmio(event):
        self.scarica_manuale_risparmio()

    URL_DOCKER_ZIP = f"https://github.com/{_app.REPO_OWNER}/{_app.REPO_NAME}/raw/main/orbitacasa-docker.zip"
    _docker_dlg = [None]

    def apri_docker(event=None):
        if _docker_dlg[0] is not None and _docker_dlg[0].winfo_exists():
            _docker_dlg[0].lift()
            _docker_dlg[0].focus_force()
            return
        dlg = tk.Toplevel(info_win, bg=self.COLOR_TOPLEVEL)
        _docker_dlg[0] = dlg
        dlg.title(f"{NAME} in Docker")
        dlg.resizable(False, False)
        dlg.transient(info_win)
        dlg.withdraw()
        testo_docker = (
            f"{NAME} in Docker\n\n"
            f"Fai girare {NAME} su un server (NAS, Raspberry, VPS, PC sempre acceso) "
            "e usalo da qualsiasi browser su https://IP-DEL-SERVER:5800, "
            "senza installare nulla sui PC client. È la stessa app, trasmessa nel browser.\n\n"
            "Il pacchetto contiene Dockerfile, docker-compose.yml, script di avvio e LEGGIMI.md "
            "con le istruzioni passo passo.\n\n"
            f"Ti serve Docker con Compose e il file {_app.NOME_FILE} nella stessa cartella. "
            "Poi basta: docker compose up -d --build\n\n"
            "Non usare l'app sul PC e nel container sullo stesso database (./db) nello stesso momento."
        )
        tk.Label(dlg, text=testo_docker, justify=tk.LEFT, anchor="nw", wraplength=460,
                 bg=self.COLOR_TOPLEVEL, fg=self.TEXT_COLOR, font=("Arial", 9)
                 ).pack(fill="both", expand=True, padx=18, pady=(14, 6))
        lbl_stato = tk.Label(dlg, text="", bg=self.COLOR_TOPLEVEL, fg="gray",
                             font=("Arial", 8), wraplength=460, justify=tk.LEFT)
        lbl_stato.pack(fill="x", padx=18)
        btn_frame = tk.Frame(dlg, bg=self.COLOR_TOPLEVEL)
        btn_frame.pack(fill="x", padx=18, pady=(6, 12))
        _in_corso = [False]
        def _scarica(event=None):
            if _in_corso[0]:
                return
            cartella_dl = os.path.join(os.path.expanduser("~"), "Downloads")
            if not os.path.isdir(cartella_dl):
                cartella_dl = os.path.expanduser("~")
            dest = filedialog.asksaveasfilename(
                parent=dlg, defaultextension=".zip", filetypes=[("ZIP", "*.zip")],
                initialdir=cartella_dl, initialfile="orbitacasa-docker.zip")
            if not dest:
                return
            _in_corso[0] = True
            lbl_stato.config(text="Download in corso...", fg="gray")
            esito = {}
            def _worker():
                tmp = dest + ".part"
                try:
                    import requests
                    r = requests.get(URL_DOCKER_ZIP, timeout=30, stream=True)
                    r.raise_for_status()
                    with open(tmp, "wb") as fh:
                        for chunk in r.iter_content(65536):
                            fh.write(chunk)
                    os.replace(tmp, dest)
                    esito["ok"] = True
                except Exception as ex:
                    try:
                        if os.path.exists(tmp):
                            os.remove(tmp)
                    except Exception:
                        pass
                    esito["err"] = str(ex)
            def _controlla():
                if not dlg.winfo_exists():
                    return
                if not esito:
                    dlg.after(200, _controlla)
                    return
                _in_corso[0] = False
                if esito.get("ok"):
                    lbl_stato.config(text=f"Download completato: {dest}", fg="#27ae60")
                    self.show_toast("Download completato.")
                else:
                    lbl_stato.config(text=f"Download NON completato: {esito.get('err', '')}", fg="#c0392b")
            threading.Thread(target=_worker, daemon=True).start()
            dlg.after(200, _controlla)
        img_dl = self.icone_gui.get("salva")
        btn_scarica = tk.Label(btn_frame, compound="left", image=img_dl, text=" Scarica ZIP",
                               background=self.COLOR_WIDGET_BG, foreground=self.TEXT_COLOR,
                               cursor="hand2", padx=15, pady=6, font=("Arial", 9, "bold"))
        btn_scarica.image = img_dl
        btn_scarica.pack(side=tk.LEFT)
        btn_scarica.bind("<Button-1>", _scarica)
        img_ch = self.icone_gui.get("chiudi")
        btn_ch = tk.Label(btn_frame, compound="left", image=img_ch, text=" Chiudi",
                          background=self.COLOR_WIDGET_BG, foreground=self.TEXT_COLOR,
                          cursor="hand2", padx=15, pady=6, font=("Arial", 9, "bold"))
        btn_ch.image = img_ch
        btn_ch.pack(side=tk.RIGHT)
        btn_ch.bind("<Button-1>", lambda e: dlg.destroy())
        def _on_destroy(e):
            if e.widget is not dlg:
                return
            _docker_dlg[0] = None
            try:
                if info_win.winfo_exists():
                    info_win.grab_set()
            except Exception:
                pass
        dlg.bind("<Destroy>", _on_destroy)
        dlg.bind("<Escape>", lambda e: dlg.destroy())
        dlg.update_idletasks()
        w, h = 500, dlg.winfo_reqheight()
        x = info_win.winfo_rootx() + (info_win.winfo_width() // 2) - (w // 2)
        y = info_win.winfo_rooty() + (info_win.winfo_height() // 2) - (h // 2)
        dlg.geometry(f"{w}x{h}+{max(0, x)}+{max(0, y)}")
        dlg.deiconify()
        dlg.lift()
        dlg.focus_force()
        try:
            dlg.grab_set()
        except tk.TclError:
            pass

    testo_filtri = f"💰 {NAME} - Guida Rapida Interattiva\n\n"
    testo_filtri += (
            "💰 FILTRI TEMPORALI (Controllo Statistiche)\n"
            "• Totali: Aggrega tutto il periodo storico disponibile.\n"
            "• Anno: Aggrega i dati dell'ANNO selezionato.\n"
            "• Mese: Aggrega i dati del MESE selezionato.\n"
            "• Giorno: Mostra i movimenti singoli del GIORNO selezionato.\n"
            "\n 📈 INTERAZIONI TABELLE (Treeview)\n"
            "• Scroll: Usa la rotella del mouse.\n"
            "• Ordinamento: Clicca sull'intestazione di colonna.\n"
            "• Selezione: CTRL o SHIFT per selezioni multiple.\n"
            "• Allegato: con il mouse sulla descrizione, F2 o Ctrl+Shift+O aprono il documento collegato (anteprima nel tooltip).\n"
            "• Memoria all'avvio: la vista scelta con Giorno/Dettaglio mese/Mese/Anno/Totali e lo stato del pallino Pianificate (Mese e Anno) vengono riaperti come li hai lasciati.\n"
            "• Doppio Clic (Mese/Anno/Tot): Apre il pop-up Dettaglio.\n"
            "• Righe 'Pianificata' (Mese/Anno): quote delle spese pianificate, sempre visibili; sommate al Totale Uscite solo con il pallino Pianificate giallo. Assenti nella modalità Totali (storico dei movimenti reali). Doppio Clic/Destro: popup dettaglio quote; nel popup Doppio Clic va alla scadenza, Destro apre la gestione pianificate.\n"
            "\n 📅 DETTAGLIO E CALENDARI SMART\n"
            "• Doppio Clic nel Dettaglio: Vai alla transazione principale.\n"
            "• Modalità Giorno: Doppio Clic apre PDF, Destro su Google Calendar.\n"
            "• Dettaglio Mese, riga pianificata: Doppio Clic va alla scadenza, Destro la copia nel form (importo = quota del mese).\n"
            "• Clic Calendario: Va al giorno selezionato.\n"
            "• Doppio Clic Calendario: Apre l'interfaccia di inserimento rapido.\n"
            "• Hover Calendario: Visualizza Smart Info-Point e riepiloghi.\n"
            "• Tasto Destro Calendario: Gestione avanzata Smart-HUD.\n"
            "\n 📈 GRAFICI A BARRE E ANALISI\n"
            "• Navigazione: Frecce Destra/Sinistra. ESC per uscire.\n"
            "• Grafico Aggregato: Seleziona più categorie + Tasto Destro.\n"
            "• Drill-Down: Doppio clic sulla barra per i dettagli.\n"
            "• Tooltip: Passa il mouse sopra le barre (Hover).\n"
    )
    testo_icone = (
            "💰 PULSANTI & ICONE \n\n"
            "• 📅 OGGI (F5): Ritorna immediatamente alla data odierna.\n"
            "• 📅 GIORNO / MESE / ANNO: Filtra i movimenti in base al periodo.\n"
            "• 💰 TOTALI: Riepilogo complessivo Entrate/Uscite/Saldo.\n"
            "• 📈 GRAFICI: Pannello analisi visiva e statistiche.\n"
            "• ⌨️ SCORCIATOIE (F1): Tasti rapidi da tastiera, con esporta TXT/PDF e stampa.\n"
            "• 📊 BILANCIO PDF (Alt+R): Genera bilancio completo in formato PDF.\n"
            "• 🌐 PORTALE WEB: Genera QR per accesso da Smartphone.\n"
            "• 📌 PROMEMORIA (Ctrl+Y): Gestione note e post-it rapidi.\n"
            "• ⏰ QR & TIMER (Alt+Q): QRCode Promemoria Google e Timer sessione.\n"
            "• 📢 RICORRENZE: Controllo movimenti periodici e scadenze.\n"
            "• ✨ ANALISI IA (Gemini): Analizza l'andamento del bilancio e genera proiezioni/consigli.\n"
            "• 🎛️ PERSONALIZZA ICONE (Ctrl+Shift+C): tasto destro su una icona in alto o sull'area libera della riga Oggi/Giorno/Mese/Anno/Totali apre l'editor: aggiungi, rimuovi, riordina e cambia le icone rapide.\n"
            "• 🔍 RICERCA GLOBALE (F3): Cerca un movimento in tutto lo storico per descrizione/categoria/importo.\n"
            "• 📅 SCADENZE DEL MESE (Ctrl+J): Elenco rapido delle scadenze/ricorrenze del mese corrente.\n"
            "• 📁 DOCUMENTI CONTABILI PDF (Alt+A): Gestione documenti e scontrini digitali.\n"
            "• 📁 DOCUMENTI PERSONALI PDF (Alt+P): Gestione documenti Personali.\n"
            "• 🛒 LISTA SPESA (Alt+S): Lista intelligente divisa per Supermercato.\n"
            "• 🏦 BANCA: Accesso diretto ai servizi web bancari.\n"
            "• ⌨️ SCORCIATOIE TASTIERA: Tasti rapidi per l'utilizzo senza mouse.\n"
            "• 💳 PORTAFOGLIO BANCARIO: Gestione e riepilogo dei conti e delle carte di credito.\n"
            "• 🔄 CAROSELLO: Rotazione automatica statistiche live.\n"
            "• 🔁 CICLICO (F11): Cicla la visualizzazione delle statistiche.\n"
            "• PALLINO PIANIFICATE (Riepilogo Mese/Anno): Accanto all'icona, giallo = le rate degli accantonamenti pianificati sono nel Totale Uscite, grigio = escluse. Conta solo i mesi tra inizio e scadenza del piano; una spesa già coperta dal piano non è contata due volte. Clic per cambiare.\n"
            "• 📚 LIBRERIE / 🧩 MODULI: Segnalano librerie Python e moduli da aggiornare, clic per aggiornare.\n"
            "• 🗗 RIDUCI: Riduce l'applicazione nella barra di sistema.\n"
            "• 📡 SYNC: Sincronizzazione Intelligente Gemini\n"
            "            L'integrazione con l'intelligenza artificiale di Gemini eleva il sistema ben oltre il semplice\n"
            "            download delle fatture. Grazie all'analisi semantica delle email e degli allegati, l'IA è in\n"
            "            grado di riconoscere, estrarre e catalogare automaticamente ogni tipologia di documento che\n"
            "            costituisce un 'modulo contabile'.\n"
            "            Il sistema identifica ed elabora autonomamente:\n"
            "            * Estratti Contabili: Analisi completa dei movimenti bancari e dei saldi.\n"
            "            * Liste Spese: Identificazione di distinte e rendiconti periodici.\n"
            "            * Estratti Carte di Credito: Elaborazione dei fogli riepilogativi delle transazioni card.\n"
            "            * Fatture Varie: Non solo le elettroniche, ma anche proforma e ricevute fiscali.\n"
            "            * Documentazione Finanziaria: Qualsiasi modulo con rilevanza per la gestione della contabilità.\n"
            "• 📱 APP ANDROID (OrbitaCasa Android): sincronizza con il PC movimenti, categorie, archivi e documenti. Sul telefono: 🔗 Sync con il PC, poi 📷 Scansiona QR indirizzo e QR token (Configurazione sul PC). Se un dato cambia su entrambi i lati vince il PC e la copia del telefono resta in una cartella di sicurezza.\n"
            "• 📂 CARTELLA PDF: Apre la directory locale dei file elaborati.\n"
            "• 🔙 RESET SYNC: Ricarica i contatori e forza il controllo file.\n"
            "• 📄 APRI PDF: Visualizza l'ultimo documento PDF elaborato.\n"
            "• 👥 FAIR SHARE: Gestione spese condivise tra più partecipanti. (Anche Ricorrenti)\n"
            "\n TAB 'ANALISI MESE ATTUALE' (sotto il calendario)\n"
            "• 📋 Movimenti: Elenco dettagliato dei movimenti del mese.\n"
            "• 🏷️ Categorie: Riepilogo spese per categoria nel mese.\n"
            "• ✨ Sparkline: Andamento giornaliero del mese in miniatura.\n"
            "• 🔥 Heatmap: Mappa di calore delle spese sul calendario del mese.\n"
            "• 💳 Metodo: Riepilogo spese per metodo di pagamento.\n"
            "• 🏦 Conto: Riepilogo spese per conto/carta utilizzati.\n"
            "• 🔁 Checkout: Movimenti ricorrenti/pianificati in scadenza nel mese.\n"
            "• Pulsante ciclo: passa da tab (Movimenti, Categorie...) a Cruscotto e Saldi dei conti.\n"
            "• Il tab scelto e la vista (tab / Cruscotto / Saldi conti) vengono ricordati al riavvio. ESC torna alla tabella statistiche e al tab Movimenti.\n"
            "\n LEGENDA COLORI CALENDARIO (sopra il calendario)\n"
            "• 🟢 Entrata: giorno con almeno un'entrata registrata.\n"
            "• 🔴 Uscita: giorno con almeno un'uscita registrata.\n"
            "• 🟡 Entrata+Uscita: giorno con entrate e uscite.\n"
            "• ⬛ Weekend: sabato e domenica.\n"
            "• 🔵 Selezionato: giorno attualmente selezionato nel calendario.\n"
            "• ⓘ Righe: passa il mouse per vedere i colori delle righe dei movimenti.\n"
            "\n LEGENDA COLORI MOVIMENTI (tabella)\n"
            "• Verde: Entrata.\n"
            "• Rosso: Uscita.\n"
            "• Giallo corsivo: movimento futuro (data successiva a oggi).\n"
            "• Rosso spento grassetto: uscita del mese corrente in una categoria che ha superato il budget mensile.\n"
            "• Azzurro corsivo: riga 'Pianificata' (quota di una spesa pianificata).\n"
            "\n PANNELLO \"REGISTRA O MODIFICA MOVIMENTO\"\n"
            "• ➕ AGGIUNGI: Registra il movimento compilato nel form.\n"
            "• 🔄 RESET (form): Svuota tutti i campi del form.\n"
            "• ✏️ MODIFICA (F8): Carica in modifica il movimento selezionato (solo in modalità Giorno).\n"
            "• ❌ ANNULLA: Annulla la modifica in corso senza salvare.\n"
            "• 💾 SALVA: Salva le modifiche al movimento in modifica.\n"
            "• ❌ CANCELLA: Elimina il movimento selezionato.\n"
            "• ⏳ RICORRENZE (form): Apre la gestione dei movimenti ricorrenti.\n"
            "• ✅ CATEGORIE (form): Apre la gestione delle categorie.\n"
            "• 📅 PIANIFICA (F9): Crea un Fondo di Ammortamento per la spesa futura selezionata,\n"
            "            distribuendo l'accantonamento nei mesi precedenti alla scadenza.\n"
            "• 📡 SYNC (contatore): Numero di operazioni scaricate da Gmail nella sessione corrente.\n"
            "• 📁 Cartella PDF (form): Apre la cartella locale delle fatture scaricate da Gmail.\n"
            "• 🌐 Sync manuale (form): Avvia subito una sincronizzazione con Gmail.\n"
            "• 🔄 Ricalcola (form): Ricalcola le operazioni web già scaricate.\n"
            "• 📥 Log Importazioni (Ctrl+Shift+L): Storico di cosa è stato importato/sincronizzato.\n"
            "• 📅 Calendario data: Apre il selettore data per il movimento da registrare.\n"
            "• 🔄 Reset data: Riporta la data del movimento a oggi.\n"
            "• ☑️ Blocca data: Impedisce che la data si aggiorni automaticamente a oggi.\n"
            "• 📥 IMPORT IA (Ctrl+B): Importa un movimento da PDF/immagine/testo tramite intelligenza artificiale.\n"
            "• ✨ CHIEDI IA (Ctrl+H): Chat in linguaggio naturale sui dati del database (Gemini).\n"
            "• 💡 SMARTCAT ON/OFF: Indica se il suggerimento automatico di categoria è attivo.\n"
            "\n SCORCIATOIE CLIC NEL FORM\n"
            "• Clic su Conto: apre Portafoglio Bancario.\n"
            "• Clic sull'icona pagamento: apre Estratti per Metodo.\n"
            "• Clic su Partecipante: apre Dare/Avere.\n"
            "• Destro su Ricorrenze: Lista Ricorrenze.\n"
            "• Destro su Categorie: Suggerisci Categorie.\n"
            "• Destro su Pianifica: gestione spese pianificate.\n"
            "• Pulsante comprimi/espandi: riduce o riapre il pannello di inserimento.\n"
            "\n INDICATORI BUDGET (a destra nel pannello)\n"
            "• Target Mese / Target Anno: obiettivi impostati (N/D se non configurati).\n"
            "• Categorie oltre soglia (rosso): budget mensile e annuo superati; il tooltip le elenca e il clic apre i movimenti oltre soglia.\n"
    )
    testo_menu = (
            f"🪐 {NAME} - Menu Laterale (Barra Sinistra)\n\n"
            "🪐 COMANDI GENERALI DELLA BARRA\n"
            "• ➤ / ◀ : Espande o comprime le etichette di testo del menu.\n"
            "• Logo / Nome App: Apre la Piramide, l'hub di navigazione 3D di tutti i moduli.\n"
            "• Campo di ricerca (a barra espansa): Ricerca rapida tra tutte le funzioni dell'app.\n"
            "• Icona lampeggiante al posto della stella in alto a sinistra nella sidebar: ci sono messaggi di servizio non letti, clic per leggerli.\n"
            "\n 📁 GESTIONE\n"
            "• Gestione SuperMarket — Lista della spesa intelligente (Alt+S)\n"
            "• Gestione Documenti (Contabili) (Alt+A)\n"
            "• Gestione Documenti Personali (Alt+P)\n"
            "• Scansiona e salva PDF (Alt+Z)\n"
            "• Gestione Utenze — Acqua, Luce, Gas (Ctrl+U)\n"
            "• ImmoBil — Gestione Immobili (Alt+I)\n"
            "• AutoPark — Gestione Veicoli (Alt+V)\n"
            "• CasaCare — Manutenzione e Risparmio Casa (Alt+C)\n"
            "• PetCare — Gestione Animali (Alt+N)\n"
            "• StockBox — Magazzino e Scorte (Alt+M)\n"
            "• Sincronizza Acquisti Email (Gmail) (Ctrl+Shift+G)\n"
            "• Importa Documento AI (Gemini) (Ctrl+B)\n"
            "• Log Importazioni (Ctrl+Shift+L)\n"
            "• Rubrica (Ctrl+R)\n"
            "• Promemoria (Ctrl+Y)\n"
            "• GCalendar — Generatore QR e Timer promemoria (Alt+Q)\n"
            "• Piano Dieta (Alt+D)\n"
            "• MyBusiness (Alt+U)\n"
            "• Stampa (Ctrl+P)\n"
            "• Pannello Controllo (Ctrl+Z)\n"
            "• Calcolatrice (Ctrl+E)\n"
            "• Salva ed Esci (Ctrl+Q)  |  Riduci a Icona (Ctrl+X)\n"
            "\n 📊 ANALISI\n"
            "• Ricerca Globale (Ctrl+F)\n"
            "• Gestione Tag # (categorie multiple) (Ctrl+Shift+H)\n"
            "• Confronta Periodi (Ctrl+N)\n"
            "• FairShare Partecipanti (Ctrl+D)\n"
            "• Proiezione - Fondo Risparmio (Ctrl+A)\n"
            "• Grafici Interattivi (Alt+H)\n"
            "• Andamento Risparmio\n"
            "• Schedulatore Notifiche (Alt+X)\n"
            "• Calcolatore Inflazione (Alt+Y)\n"
            "• Bilancio Grafico PDF/Excel (Alt+R)\n"
            "\n 🏦 FINANZE\n"
            "• Portafoglio Bancario (Ctrl+S)\n"
            "• Portafoglio Investimenti (Alt+T)\n"
            "• Fondo Pensione\n"
            "• Calcolo Mutuo/Prestiti (Ctrl+O)\n"
            "• Bilancio Giorno (Alt+J)  |  Bilancio Mese (Alt+K)\n"
            "• Bilancio Anno (Alt+L)  |  Bilancio Storico Totale (Alt+G)\n"
            "• Analisi e Bilanci — scelta estratto (Alt+E)\n"
            "• Estratti per Metodo e Conti (Ctrl+Shift+M)\n"
            "• Analisi Andamento Bilancio con IA (Gemini) (Ctrl+Shift+Y)\n"
            "• Analisi e Confronto Documenti con IA (Gemini)\n"
            "• Chiedi al Database (Gemini AI) (Ctrl+H)\n"
            "\n ⏰ RICORRENZE\n"
            "• Gestione Ricorrenze (Ctrl+T)\n"
            "• Lista Ricorrenze (Ctrl+L)\n"
            "• Scadenze Mese (Ctrl+J)\n"
            "• Pianifica — spese pianificate future (Alt+F)\n"
            "\n 📅 CATEGORIE\n"
            "• Analisi Categorie (Ctrl+K) — tab Dettaglio, Aggrega, Time Machine, Trend\n"
            "• Suggerisci Categorie — SmartCat (Ctrl+Shift+K)\n"
            "• Gestione Categorie (Ctrl+Shift+T)\n"
            "• Editor Categorie Estratti (Ctrl+Shift+E)\n"
            "\n 🔧 SISTEMA\n"
            "• Impostazioni App (F4)\n"
            "• Personalizza Icone — editor icone rapide (Ctrl+Shift+C)\n"
            "• Gestisci Profili Utenti (Ctrl+Shift+P)\n"
            "• Attiva / Esci da Modalità Demo\n"
            "• Cambia Password\n"
            "• Registra Prodotto\n"
            "• Gamification — punti, livelli e badge\n"
            "• Controlla / Forza Aggiornamento Software (Controlla: Ctrl+Shift+U)\n"
            "• Annulla Ultimo Aggiornamento\n"
            "• Visualizza Storico Aggiornamenti\n"
            "• Storico Anomalie (Ctrl+Shift+R)  |  Log Accessi\n"
            "• Aggiorna Librerie Python\n"
            "• Verifica Moduli (GitHub)\n"
            "• Contatta Assistenza\n"
            "\n 📁 DATABASE\n"
            "• Esporta DB Transazioni (Ctrl+Shift+X)  |  Importa DB Transazioni (Ctrl+Shift+I)\n"
            "• Reset Database\n"
            "• Cancella Voci Bulk (Ctrl+Shift+D)\n"
            "• Gestisci Backup e Ripristino (Ctrl+Shift+B)\n"
            "• Esegui Backup Completo Zip\n"
            "• Apri Manuale (Ctrl+M)\n"
            "\n 🌐 WEBUI\n"
            "• Visualizza Interfaccia Web Locale (Ctrl+Shift+W)\n"
            "• Gestisci Certificati SSL\n"
            "• QRcode Connessioni Gateway Remoti (Ctrl+Shift+Q)\n"
            "• Manuale CertBot SSL\n"
            "\n 🔧 ALTRE VOCI DELLA BARRA\n"
            "• 💼 Portafoglio — Accesso rapido al Fondo Risparmio\n"
            "• ❓ Info — Apre questa guida (Ctrl+I)\n"
            "• ⚙️ Configura — Impostazioni complete dell'applicazione (F4)\n"
            "• 🔌 Esci — Salva ed esce dal programma (Ctrl+Q)\n"
    )
    testo_privacy = (
            f"🔐 {NAME} - Privacy e dati inviati\n\n"
            "🛡️ I TUOI DATI\n"
            "• I dati contabili restano sui tuoi dispositivi (PC, server o NAS, telefono) e non passano mai da server dello sviluppatore.\n"
            "• Nessun account da creare, nessuna pubblicità, nessuna libreria di analisi o di segnalazione dei crash.\n"
            "• Oltre al controllo degli aggiornamenti e alla registrazione della licenza, che partono da soli (vedi sotto), escono dati solo dalle funzioni che attivi tu, elencate qui sotto.\n"
            "• OrbitaCasa non usa le API bancarie (PSD2): nessun accesso al tuo conto, nessun intermediario.\n"
            "• I backup sono locali, sul tuo PC. Con Docker il server resta tuo: dati sul tuo NAS o server, niente cloud.\n"
            "\n 📤 COSA ESCE\n"
            "• IA con Gemini (analisi finanziaria, Chiedi al Database, analisi bollette e documenti, Analizzatore Semantico, scansione con Analisi AI): il testo, i dati o il documento che analizzi vanno a Google Gemini, con la tua chiave API, solo quando usi la funzione. La chiave resta sul tuo computer.\n"
            "• Gemini nella sync mail e in OrbitaNotify: il testo della mail o della notifica va a Google solo se spunti \"Gemini compila i campi vuoti\" o il ripiego Gemini. Se resta spento, nessun testo va a Google.\n"
            "• Sync Gmail: non invia nulla di tuo, si collega alla tua casella per scaricare fatture e allegati.\n"
            "• Invio estratti e notifiche email: report ed estratti conto vanno agli indirizzi che indichi tu, con la frequenza che imposti.\n"
            "• Mercati e Portafoglio: solo i ticker dei titoli vanno a Yahoo Finance, quando aggiorni i prezzi.\n"
            "• Aggiornamenti: all'avvio o quando lo chiedi controllano la versione e scaricano app, moduli e librerie da GitHub e dall'archivio dei pacchetti Python. Non inviano i tuoi dati contabili, ma dopo un aggiornamento parte la riga di registrazione (ID anonimo dell'installazione, versione, sistema operativo, contatore di utilizzo) descritta in \"Licenza e dati inviati\".\n"
            "• Webserver e accessi remoti: i dati che consulti da telefono o browser viaggiano tra i tuoi dispositivi. Fuori casa si consiglia una VPN. Le notifiche di OrbitaNotify passano da un collegamento protetto da token, con blocco dell'IP dopo 10 tentativi falliti.\n"
            "\n 🔑 LICENZA E DATI INVIATI\n"
            "• La licenza è gratuita e si allunga più usi l'app. OrbitaCasa registra l'installazione con un identificativo anonimo, che non contiene il tuo nome.\n"
            "• Viene inviata una riga di testo a un modulo Google gestito dallo sviluppatore, con: un ID dell'installazione (hash dell'identificativo del sistema) e una chiave pubblica generata dall'app; la versione di OrbitaCasa e il tipo di evento (nuova installazione, aggiornamento, richiesta di licenza, attivazione); il sistema operativo e la sua versione; un contatore di utilizzo e, nella richiesta di licenza, i giorni di utilizzo; la risposta a \"Dove hai sentito parlare di questa app?\" (solo alla prima installazione e solo se rispondi); la tua email, solo se l'hai inserita tu per chiedere la chiave.\n"
            "• Quando: alla prima installazione, dopo ogni aggiornamento dell'app o dei moduli, quando chiedi la licenza e quando inserisci la chiave di attivazione.\n"
            "• Non vengono mai inviati importi, categorie, descrizioni, conti, documenti, estratti né il contenuto di mail e notifiche.\n"
            "• Serve solo per statistiche d'uso e per contattarti riguardo alla licenza.\n"
            "\n 📜 LICENZA DEL CODICE\n"
            "• Business Source License 1.1: codice consultabile e a uso gratuito, con 10 giorni di prova e poi licenza gratuita. Non sono consentiti redistribuzione, vendita, aggiramento del sistema di licenza e uso commerciale competitivo senza autorizzazione scritta. Dal 15/05/2029 il codice passa a GPL v3. Dettagli nel file LICENSE del repository.\n"
    )
    resources_dir = os.path.join(_app.DB_DIR, "resources")
    logo_path = os.path.join(resources_dir, "info_image.png")
    info_win = tk.Toplevel(self, bg=self.COLOR_TOPLEVEL)
    self._info_win = info_win
    info_win.transient(self)
    info_win.title(f"Info & Guida - {NAME}")
    info_win.resizable(False, False)
    info_win.withdraw()
    bottom_frame = ttk.Frame(info_win)
    bottom_frame.pack(side=tk.BOTTOM, fill=tk.X, pady=5, padx=10)
    img_stampa = self.icone_gui.get("stampa")
    btn_stampa = tk.Label(bottom_frame, compound="left", image=img_stampa, text=" Stampa Guida",
                          background=self.COLOR_WIDGET_BG, foreground=self.TEXT_COLOR,
                          cursor="hand2", padx=15, pady=6, font=("Arial", 9, "bold"))
    btn_stampa.image = img_stampa
    btn_stampa.pack(side=tk.LEFT)
    btn_stampa.bind("<Button-1>", lambda e: self._stampa_lista_diretta(testo_filtri + "\n" + testo_icone + "\n" + testo_menu + "\n" + testo_privacy, self.show_custom_warning))
    img_chiudi = self.icone_gui.get("chiudi")
    btn_chiudi = tk.Label(bottom_frame, compound="left", image=img_chiudi, text=" Chiudi (ESC)",
                          background=self.COLOR_WIDGET_BG, foreground=self.TEXT_COLOR,
                          cursor="hand2", padx=15, pady=6, font=("Arial", 9, "bold"))
    btn_chiudi.image = img_chiudi
    btn_chiudi.pack(side=tk.RIGHT)
    btn_chiudi.bind("<Button-1>", lambda e: info_win.destroy())
    notebook = ttk.Notebook(info_win)
    notebook.pack(fill="both", expand=True, padx=10, pady=(2, 0))
    def _add_tab(frame, ico_key, testo):
        img = self.icone_gui.get(ico_key)
        if img:
            notebook.add(frame, image=img, text=f" {testo} ", compound="left")
        else:
            notebook.add(frame, text=f" {testo} ")
    tab_info = ttk.Frame(notebook)
    _add_tab(tab_info, "info", "Info App")
    main_frame = tk.Frame(tab_info, bg=self.COLOR_TOPLEVEL)
    main_frame.pack(expand=True, fill="both", padx=20, pady=10)
    _logo_ref = {}
    if os.path.exists(logo_path):
        try:
            from PIL import Image, ImageTk
            pil_logo = Image.open(logo_path)
            img_logo = ImageTk.PhotoImage(pil_logo)
            lbl_logo = tk.Label(main_frame, image=img_logo, bg=self.COLOR_TOPLEVEL)
            lbl_logo.image = img_logo
            lbl_logo.pack(pady=2)
            _logo_ref["pil"] = pil_logo
            _logo_ref["lbl"] = lbl_logo
        except Exception:
            tk.Label(main_frame, text="🏠", font=("Arial", 30), bg=self.COLOR_TOPLEVEL, fg=self.TEXT_COLOR).pack()
    tk.Label(main_frame, text=f"{NAME}", font=("Arial", 16, "bold"), bg=self.COLOR_TOPLEVEL, fg=self.TEXT_COLOR).pack()
    tk.Label(main_frame, text=f"Versione {VERSION} © 2026 Renato-4132 — Tutti i diritti riservati", font=("Arial", 9), bg=self.COLOR_TOPLEVEL, fg="gray").pack()
    tk.Label(main_frame, text="I tuoi dati restano sui tuoi dispositivi. Dettagli nella scheda Privacy.", font=("Arial", 9), bg=self.COLOR_TOPLEVEL, fg="gray").pack()
    _links = [("email", " Email", apri_email), ("github", " GitHub", apri_github), ("studio", " Manuale Online", apri_manuale), ("studio", " Manuale Risparmio", apri_manuale_risparmio), ("docker", " Docker", apri_docker), ("finanza", " Finanza Cafona", apri_finanza_cafona), ("mobile", " OrbitaCasa Android", apri_app_orbitacasa), ("mobile", " App Notify", apri_app_android), ("mobile", " App Web", apri_app_web), ("python", " Python", apri_link_python)]
    for _riga in (_links[:5], _links[5:]):
        links_frame = tk.Frame(main_frame, bg=self.COLOR_TOPLEVEL)
        links_frame.pack(pady=2)
        for ico_key, txt, cmd in _riga:
            img = self.icone_gui.get(ico_key)
            _evid = cmd is apri_app_orbitacasa
            lbl = tk.Label(links_frame, text=txt if img else "🌐" + txt, image=img, compound="left",
                           fg="#e67e22" if _evid else "#3498db", bg=self.COLOR_TOPLEVEL, cursor="hand2",
                           font=("Arial", 9, "bold") if _evid else ("Arial", 9))
            lbl.image = img
            lbl.pack(side=tk.LEFT, padx=7)
            lbl.bind("<Button-1>", cmd)
    def _crea_tab_scrollabile(parent_tab, testo, adatta=False):
        container = tk.Frame(parent_tab, bg=self.COLOR_WHITE, highlightbackground=self.COLOR_TOPLEVEL, highlightthickness=4, bd=0)
        container.pack(fill="both", expand=True, padx=15, pady=2)
        font_testo = tkfont.Font(family="Arial", size=10)
        scroll = ttk.Scrollbar(container, orient="vertical")
        txt = tk.Text(container, wrap="word", font=font_testo, bg=self.COLOR_WHITE, fg=self.COLOR_BLACK,
                      bd=0, highlightthickness=0, padx=15, pady=5, cursor="arrow",
                      spacing1=0, spacing3=0, width=1, height=1,
                      yscrollcommand=scroll.set)
        scroll.config(command=txt.yview)
        scroll.pack(side="right", fill="y")
        txt.pack(side="left", fill="both", expand=True)
        def _riempi():
            txt.config(state="normal")
            txt.delete("1.0", "end")
            for _t in txt.tag_names():
                if _t.startswith("ind_"):
                    txt.tag_delete(_t)
            _tag_creati = set()
            for riga in testo.split("\n"):
                m = re.match(r"^(\s*[\u2022*]\s+)", riga)
                if m:
                    _rientro = font_testo.measure(m.group(1))
                    _primo = font_testo.measure(re.match(r"^\s*", riga).group(0))
                else:
                    _m_sp = re.match(r"^(\s+)", riga)
                    _rientro = _primo = font_testo.measure(_m_sp.group(1)) if _m_sp else 0
                nome_tag = f"ind_{_primo}_{_rientro}"
                if nome_tag not in _tag_creati:
                    txt.tag_configure(nome_tag, lmargin1=_primo, lmargin2=_rientro)
                    _tag_creati.add(nome_tag)
                txt.insert("end", riga + "\n", nome_tag)
            txt.config(state="disabled")
        _riempi()
        txt.bind("<Button-1>", lambda e: txt.focus_set())
        if adatta:
            _fatto = [False]
            def _adatta_ora():
                if _fatto[0]:
                    return True
                txt.update_idletasks()
                if txt.winfo_height() < 100:
                    return False
                for _ in range(8):
                    txt.update_idletasks()
                    dim = font_testo.cget("size")
                    if txt.yview()[1] < 0.9999 and dim > 8:
                        font_testo.configure(size=dim - 1)
                        _riempi()
                    else:
                        break
                if txt.yview()[1] >= 0.9999:
                    scroll.pack_forget()
                _fatto[0] = True
                return True
            def _adatta_alla_mappa(event=None):
                if _fatto[0]:
                    return
                _fatto[0] = True
                txt.configure(fg=txt.cget("bg"))
                def _passo():
                    if not txt.winfo_exists():
                        return
                    txt.update_idletasks()
                    dim = font_testo.cget("size")
                    if txt.yview()[1] < 0.9999 and dim > 8:
                        font_testo.configure(size=dim - 1)
                        _riempi()
                        txt.after(30, _passo)
                    else:
                        if txt.yview()[1] >= 0.9999:
                            scroll.pack_forget()
                        txt.configure(fg=self.COLOR_BLACK)
                txt.after(60, _passo)
            txt.bind("<Map>", _adatta_alla_mappa)
            return _adatta_ora
        return None
    tab_filtri = ttk.Frame(notebook)
    _add_tab(tab_filtri, "filtri", "Filtri e Tabelle")
    _crea_tab_scrollabile(tab_filtri, testo_filtri)
    tab_icone = ttk.Frame(notebook)
    _add_tab(tab_icone, "tools", "Pulsanti Icone")
    _crea_tab_scrollabile(tab_icone, testo_icone)
    tab_menu = ttk.Frame(notebook)
    _add_tab(tab_menu, "home", "Menu Laterale")
    _crea_tab_scrollabile(tab_menu, testo_menu)
    tab_privacy = ttk.Frame(notebook)
    _add_tab(tab_privacy, "info", "Privacy")
    _fit_privacy = _crea_tab_scrollabile(tab_privacy, testo_privacy, adatta=True)
    info_win.update_idletasks()
    w, h = info_win.winfo_reqwidth(), info_win.winfo_reqheight()
    if h > 660 and _logo_ref:
        try:
            from PIL import Image, ImageTk
            _pil = _logo_ref["pil"]
            _nuova_h = max(150, _pil.height - (h - 660) - 4)
            _nuova_w = max(1, int(_pil.width * _nuova_h / _pil.height))
            _img_rid = ImageTk.PhotoImage(_pil.resize((_nuova_w, _nuova_h), Image.LANCZOS))
            _logo_ref["lbl"].configure(image=_img_rid)
            _logo_ref["lbl"].image = _img_rid
            info_win.update_idletasks()
        except Exception:
            pass
    x = self.winfo_rootx() + (self.winfo_width() // 2) - (w // 2)
    y = self.winfo_rooty() + (self.winfo_height() // 2) - (h // 2)
    info_win.geometry(f"1000x660+{x}+{y}")
    try:
        notebook.select(tab_privacy)
        info_win.update_idletasks()
        if _fit_privacy:
            _fit_privacy()
        notebook.select(tab_info)
        info_win.update_idletasks()
    except Exception:
        pass
    info_win.deiconify()
    info_win.grab_set()
    info_win.bind("<Escape>", lambda e: info_win.destroy())
