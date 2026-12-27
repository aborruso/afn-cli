# LOG

## 2026-12-27

- Creato il progetto: note sull'API del WebGIS AFN (`docs/api.md`) e piano in attesa di approvazione (`tasks/todo.md`)
- Aggiunti due requisiti: help sufficiente a un agente AI (`docs/requisiti-cli-agenti.md`, testo già usato per alice-pdf) e doppia forma CLI più libreria Python
- Fase 1: `afn cerca` e `afn valori`, con la libreria `import afn`. Solo libreria standard al posto di typer, per avere help ed errori scritti a mano
- Prova di accettazione con un agente nuovo e solo l'help: cinque compiti su cinque riusciti al primo tentativo. Dai suoi appunti: provincia accanto ai comuni omonimi, avviso corretto quando lo zero dipende da `--con-anteprima`, foto senza data segnalate anche da `afn valori`, ordine per data completa, sigle degli enti spiegate
- Repo pubblico: https://github.com/aborruso/afn-cli
- Seconda prova con un altro agente e altri compiti: cinque su cinque. Ritocchi all'help su foto senza data, buffer, eFoto e risultati vuoti
- Fase 2: `afn anteprima` (per id, al massimo 50) e `afn fotoindici` (elenco per foglio, punto o id; scarico solo con `--scarica`), con le funzioni di libreria equivalenti
- Confini dei comuni: il livello ISTAT usato è quello generalizzato 2026. Il geoportale ha anche i dettagliati, ma del 2021 (`docs/api.md`)
- Prova di accettazione della fase 2 con un agente nuovo e solo l'help: cinque compiti su cinque al primo tentativo. Dai suoi appunti: come scegliere una serie di fotoindici, fogli doppi, file già presenti segnalati anche nell'avanzamento
