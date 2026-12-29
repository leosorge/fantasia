# FANTASIA

## Precisione delle ricerche

Per la ricerca per parole chiave, YouTube fornisce i candidati. FANTASIA
conferma una parola nel titolo oppure nelle prime due righe della descrizione
(massimo 320 caratteri), dove la stessa frase deve contenere un riferimento
quantistico. Per le parole ambigue elencate in `topic-context.json`, il
riferimento è richiesto anche nel titolo. Tag YouTube, hashtag, URL e coda
della descrizione non sono evidenza. A parità di precedenza dei canali
seguiti, i risultati con riscontro nel titolo vengono prima degli altri.
Nel feed, il campo Cerca lavora sui titoli; per la tassonomia usa il menu
Categoria. La ricerca non rietichetta le schede già classificate.

## Canali YouTube seguiti

Modifica [youtube-canali.txt](youtube-canali.txt) per aggiungere o togliere un canale. Incolla un URL di canale o scrivi un `@handle` per riga. Le righe vuote e quelle con `#` iniziale sono ignorate.

Ogni ciclo controlla i nuovi caricamenti dei canali seguiti, anche se il titolo o la descrizione non contengono parole di `Qlist.txt`. Questi video hanno precedenza sui risultati della ricerca per argomento. Restano validi i filtri di data e durata e il limite di tre segnalazioni accodate per ciclo. Da CLI puoi usare una lista alternativa con `--watch-channels percorso.txt`.

Il feed legge i testi in ordine di creazione, li adatta a sei formati interattivi o editoriali e mostra fino a 24 contenuti in un'unica pagina a scorrimento. Su desktop, se c'è spazio, la griglia è di tre colonne per un massimo di otto righe, con schede da 480 × 600 px. Su schermi stretti la griglia si adatta a due colonne o una. I file effettivi su Drive si chiamano **news** e **olds**. La pipeline usa per impostazione predefinita i loro ID. Le variabili `FANTASIA_NEW_ID` e `FANTASIA_OLD_ID` li possono sostituire.

| Codice | Esperto |
| --- | --- |
| 1 | News, con titolo, estratto e link alla fonte quando presente |
| 2 | Quiz multiple choice, con frasi a completamento ricavate dal testo |
| 3 | Carousel, con i sistemi visivi originali di Carousel Builder v2.14.3 e il profilo Neroverde. Il selettore cambia tra Editoriale, Geometrico e Frame. Per il testo restano disponibili Narrativo, A sezioni e Verbatim |

Il feed riusa il CSS originale delle anteprime di Carousel Builder. La scheda HTML ha comandi propri per scorrere le slide e non avvia l’editor completo di Carousel Builder.
| 4 | Game-PIP, Kippu World con tre piani e tre bivi numerici AB, AC e ABC |
| 5 | 3D ruotabile. Compone la geometria dalla descrizione libera del campo Scena. Estratto scorrevole di massimo 300 parole e link alla fonte separato |
| 6 | Quote Card. Sorteggia American Comics, Prism o Beatles · Son of Flowers |

`expert_choice.py` riconosce indizi editoriali e sceglie il formato. Accetta anche le intestazioni facoltative `Titolo:`, `Fonte:`, `Formato:` all'inizio di un file di testo. Il codice `5` usa `Scena` nelle notizie strutturate. I tre valori storici continuano a usare i modelli compatibili (`5.1`–`5.3`). Il codice `6` sorteggia una variante, selezionabile anche con `6.1`–`6.3`. Senza un formato esplicito o un indizio prioritario, il router ripartisce le notizie tra i formati compatibili usando una scelta stabile derivata dal contenuto. Le segnalazioni YouTube con soli dati di pubblicazione ricadono in News. La Quote Card può usare la frase-sintesi o un estratto del testo. Il Quiz usa termini del testo. Per Game-PIP servono tre frasi brevi, ciascuna con un singolo numero o una percentuale. Il gioco mostra ogni frase con il valore da completare e genera distrattori numerici. I file illeggibili o incompatibili restano in coda.

Game-PIP usa i percorsi A sotto, B in superficie e C sopra. Ai tre bivi si sceglie toccando i cartelli, con i pulsanti o con A, B e C. Durante la corsa, tocca il percorso o premi Spazio per saltare e raccogliere le monete.

## GitHub Pages e Drive

1. Metti i file del progetto nella radice del repository dedicato a FANTASIA, inclusa `.github/workflows/fantasia.yml`. Imposta **Settings → Pages → Source → GitHub Actions**. La branch predefinita deve consentire i commit del workflow.
2. Configura il secret GitHub `FANTASIA_DRIVE_CREDENTIALS` con il JSON delle credenziali Drive. Per queste cartelle in Drive personale usa credenziali OAuth utente con refresh token, ottenute con un client abilitato a Drive API e allo scope `https://www.googleapis.com/auth/drive`. Per un Drive condiviso si può usare un service account con permessi di scrittura e cestinamento e impostare `FANTASIA_SHARED_DRIVE_ID`. I service account non hanno spazio di archiviazione proprio.
3. Esegui manualmente il workflow **FANTASIA** per il primo deploy. Il workflow è programmato anche alle 00:15, 06:15, 12:15 e 18:15 UTC. File inseriti a mano e file generati dallo script esistente seguono la stessa coda.
4. Per usare il produttore, imposta `FANTASIA_PRODUCER=intersearQ` e il secret `YOUTUBE_API_KEY`. Accoda fino a tre segnalazioni per ciclo. Rileva la lingua e traduce titolo e descrizione in italiano sul runner con M2M100. Il primo ciclo può richiedere più tempo per scaricare il modello. Il produttore scrive in Drive un file Fantasia News v1 con le sezioni TITOLO, FONTE, SOMMARIO, TESTO, CAROUSEL, QUIZ, GIOCO, 3D e FRASE-SINTESI. Il router sorteggia tra i formati con sezioni valide. GIOCO resta incompleta se la descrizione non contiene tre fatti numerici utilizzabili. `--channels canali.txt` limita i canali per l'esecuzione da CLI.

Il feed su Pages contiene il materiale elaborato. Usa la cartella d'ingresso per testi destinati alla pubblicazione. Il router elabora tutti i file validi del ciclo e costruisce una sola pagina con le 24 schede più recenti disponibili. Il feed esistente si amplia man mano che arrivano nuovi contenuti. Ogni scheda che esce dalla pagina va in `olds` con un nome come `Prime_tre_parole_251126.html`. La data è quella della prima pubblicazione in ora italiana. Le schede eccedenti prodotte e archiviate nello stesso ciclo prendono la data del ciclo. Stato e pagina vengono registrati insieme. Dopo il deploy riuscito il workflow salva le date di pubblicazione e sposta nel Cestino i sorgenti già elaborati, purché non siano stati modificati nel frattempo. Le ricevute identificano i contenuti anche quando cambia soltanto la versione dei metadati Drive.

## Verifica locale

```sh
python -m unittest -v
python main.py check-drive
```

La cartella `demo/` del pacchetto contiene un esempio generato da 14 testi. Apri `demo/docs/index.html` e scorri la griglia. Carousel, Game-PIP e American Comics sono le prime tre schede. I due HTML espulsi sono in `demo/old/`. Con `python main.py demo --root demo` puoi rielaborare la coda locale dopo aver aggiunto nuovi file a `demo/new/`.

## Carousel Builder

Per i nuovi sorgenti strutturati, il formato Carousel usa un manifest Carousel Builder in `MANIFEST-CAROUSEL`.
Importalo nella variante A o B del pannello. Le direzioni ammesse sono Fotografico, Disegnato a mano,
Collage illustrato ed Editoriale geometrico. Il manifest deve indicare la stessa direzione. Usa un URL
HTTPS pubblico per la copertina. Per pubblicare serve una prova visiva approvata. Indicando `language`
nel manifest, l’editor può pubblicare testi già approvati in quella lingua; il valore predefinito è `it`.
Il produttore automatico può continuare a preparare la sezione testuale CAROUSEL. Se è completa, il router può pubblicarla come Carousel con una delle quattro copertine Fantasia.
Le copertine predefinite in `docs/carousel-covers/` provengono dai quattro file `carousel-*` nella cartella Drive FANTASIA.
Un URL esplicito nel manifest sostituisce la copertina predefinita.

## Controllo editoriale preventivo

Il filtro di pertinenza di `intersearQ` esclude le recensioni del prodotto
Civivi Qubit prive di un riferimento quantistico indipendente nel titolo,
anche nei canali seguiti. Non richiede un secondo termine per i normali
video sul qubit e non modifica il feed già pubblicato.

Prima di una nuova pubblicazione dalla coda, il controllo automatico verifica
il sorgente e il formato effettivamente generato; interviene prima del modello
dei titoli e ricontrolla un eventuale titolo alternativo. Le schede trattenute
restano intatte nella cartella news e non sono marcate come elaborate; dopo una
correzione saranno rivalutate. Il riepilogo Actions riporta il conteggio e i
motivi. Non vengono rimosse o rielaborate dal filtro le schede già pubblicate.

Sono trattenuti riferimenti dichiarati non validi, artefatti di traduzione,
ripetizioni e messaggi promozionali che finirebbero nelle schede automatiche
YouTube (anche nelle domande e negli indizi), e i contenuti post-quantum non
espressamente commissionati. La verifica è euristica, non verifica dei fatti.
Il controllo non modifica la rotazione né impone una quota per fonte.

Per un incarico esplicito sul post-quantum l'operatore aggiunge a
`editorial-quality-approvals.json` la ricevuta esatta del sorgente
(`pager.receipt(item, body)`), dopo aver confermato il consenso editoriale.
Un'indicazione inserita nel testo importato non concede eccezioni;
se il sorgente cambia, la ricevuta cambia. Gli interventi manuali autenticati
del pannello non passano dal filtro della coda automatica.
I test locali non usano Drive, Regolo né Pages:

```sh
python -m unittest test_editorial_quality -v
```

## Memoria editoriale dei titoli

Il workflow salva gli esempi editoriali in `old_txt`, in record
`fantasia-titoli-*.txt` con contenuto JSON. Il registro rimane su Drive ed è
esportabile. Al primo passaggio il workflow acquisisce la versione dei sorgenti
delle schede attive. I sorgenti archiviati successivamente vengono registrati
quando entrano nel feed. A ogni ciclo, le modifiche a `TITOLO` dei sorgenti
registrati entrano nella memoria. Il confronto usa le versioni osservate
dal workflow. Una pubblicazione dal backoffice registra un titolo cambiato
quando la lingua di uscita coincide con quella originale.

Per registrare una correzione esplicita concordata in ChatGPT, usa il campo
`admin_request` del workflow con `action: "title_revision"`, un nuovo UUID
in `id`, il codice effettivo in `format` e i titoli completi in `before` e
`after`. Riusa lo stesso UUID quando ripeti la richiesta.

La generazione automatica richiede le variabili Actions
`FANTASIA_TITLE_MODEL_URL` (URL completo dell'endpoint compatibile con Chat
Completions) e `FANTASIA_TITLE_MODEL`. Se il servizio richiede autenticazione,
imposta il secret `FANTASIA_TITLE_MODEL_TOKEN`. Il servizio riceve un estratto
del sorgente corrente e fino a quattro coppie di titoli. Il recupero lessicale
forma una rosa di 12 esempi dello stesso formato. Il reranking dà più peso
alle parole e alle coppie di parole del titolo corrente che ritrova nel
titolo corretto, scarta gli agganci deboli e rimuove i duplicati. A parità di
pertinenza preferisce le correzioni editoriali. Se nessun esempio passa, il
modello riceve la sola fonte. Non usa embedding né un secondo modello. Il primo
rilascio genera titoli per News, Quiz, American Comics e Beatles. Gli altri
formati seguono il percorso usuale. Se il modello è assente, irraggiungibile
o restituisce un titolo ancora troppo lungo dopo un solo tentativo di riscrittura,
si pubblica il titolo di partenza. Cambiamenti limitati a maiuscole, spazi e
punteggiatura ai bordi non sostituiscono il titolo originale. Una risposta che
riproduce uno degli esempi letteralmente viene scartata.

Nel riepilogo di un ciclo di preparazione, **RAG dei titoli** distingue
assenza di configurazione, titoli modificati, risposte uguali all'originale
e ripieghi. Mostra il numero di correzioni lette e quante sono state incluse
nelle richieste, senza esporre titoli, credenziali o testi sorgente.

Per una prova A/B senza deploy, usa `python title_ab.py prova.json` con un file
locale contenente `cases` (lista di oggetti `format`, `source`, con il sorgente
Fantasia in linea) e `corrections` (lista di oggetti `format`, `before`, `after`).
Usa i codici di formato come stringhe: `1`, `2`, `6.1`, `6.3`.
La prova mostra gli esempi recuperati per conteggio e non usa la rete. Con
`--generate` produce anche i due titoli chiamando il modello configurato: il
servizio riceve gli estratti dei sorgenti e gli esempi selezionati. Le due
varianti mantengono gli esempi incorporati; solo la seconda aggiunge le
correzioni del file. Le proposte sui quattro scenari sintetici sono in
`fixtures/rag_news_examples.json`: solo per calibrazione, non per valutazione. Valuta i risultati su fonti diverse da quelle usate come
esempi. Nessuna delle due modalità scrive su Drive o pubblica su Pages.

### Alert di revisione titoli (pilota Qwen 4B)

La normale pubblicazione non aspetta la revisione e il modello dell'alert non
scrive nel repository. L'alert programmato, se attivato, valuta al massimo una
News italiana già online per ciclo, usando il testo pubblico e il modello sul
runner, senza Regolo. In assenza di una proposta valida non manda niente.
L'email mostra titolo attuale e alternativa. I tre link aprono il pannello: **OK
così** lascia il titolo invariato; **Scegli questo** precompila l'alternativa;
**Modifica così** apre il campo da compilare. Per cambiare il titolo confermare
con la normale procedura del pannello (GitHub Actions). I link non autorizzano
modifiche, né funzionano se la scheda è stata sostituita.

Il ramo pilota e l'avvio manuale senza `send_now` usano solo dati sintetici
e producono un file EML, senza invii. Su `main`, dopo il deploy del pannello,
salvare il secret `FANTASIA_ALERT_RESEND_API_KEY` (soli permessi di invio).
Il mittente predefinito è `onboarding@resend.dev`, riservato ai test in cui
l'account Resend è registrato con la stessa casella destinataria,
`cloudscene@gmail.com`. Per l'uso stabile, verificare un dominio in Resend
e impostare `FANTASIA_ALERT_SENDER` con un indirizzo di quel dominio.
Il nome visibile del mittente è **FANTASIA**; non serve accesso a Gmail.
Tenere disattivato il tracciamento dei clic per preservare i link di revisione.

A chiave configurata, il job programmato invia al massimo un alert per ciclo.
`send_now` esegue un ciclo manuale su `main`. Per sospendere gli invii
impostare `FANTASIA_EDITORIAL_ALERTS=false` o revocare la chiave.
Il registro evita i duplicati finché resta in cache; Resend applica inoltre
la propria finestra di idempotenza.

Il Qwen generativo sul runner prepara fino a tre alternative, rimuove doppioni
e scarta numeri non sostenuti dall'estratto pubblico. Il Qwen3-Reranker-4B di
Regolo riceve solo quell'estratto e i titoli candidati. Se manca la chiave o
Regolo è irraggiungibile, il workflow riordina localmente. La chiave di produzione
`FANTASIA_ALERT_REGOLO_TOKEN` può sostituire quella già verificata nel pilota.
Il reranking misura pertinenza: non certifica i fatti. Non influenza il titolo
pubblicato, che cambia soltanto se approvato nel pannello.
