<!-- vibeissue-guardrails: 0.2.0 -->
# Guardrails — regole di lavoro

Questo progetto ha guardrail **attivi** (hook in `.claude/hooks/`). Se un'azione viene BLOCCATA, leggi il messaggio e adeguati. Non cercare di aggirarlo con altri comandi.

## Il ciclo
1. Un'issue alla volta: `/next <numero>`.
2. **Prima il piano** in `.vibeissue/PLAN.md` (da `PLAN.template.md`), poi il codice. Senza piano le modifiche vengono rifiutate.
3. Tocca **solo** i file elencati in `## File`. Se te ne serve un altro, aggiungilo al piano e spiega perché in `## Note`.
4. **Prima il test che fallisce**, poi la correzione minima.
5. Hai finito solo quando la verifica passa e tutti i criteri sono spuntati `[x]`. Il gate allo stop lo controlla.
6. Se correggi un tuo errore che potresti ripetere, aggiungi **una** riga a `LESSONS.md`.

## Prima di iniziare
- Leggi `LESSONS.md`: sono errori già fatti in questo repo.
- I comandi di verifica vengono rilevati in automatico e mostrati a inizio sessione. Per rivederli: `python .claude/hooks/detect.py`.

## Divieti
- Niente refactoring, rinomine, riformattazioni o "migliorie" fuori dall'issue.
- Non aggiungere dipendenze senza chiedere.
- Non modificare test esistenti per farli passare, salvo che il piano lo preveda e lo motivi.
- Non toccare hook, `.claude/settings.json`, `.claude/guardrails.json`, `.env`, CI.
- Niente codice commentato, print di debug o TODO lasciati nel diff.

## Quando fermarsi e chiedere
- L'issue è ambigua o i criteri non sono verificabili.
- Il lavoro richiede più file o righe dei limiti in `guardrails.json`: proponi di dividere l'issue.
- Dopo troppi tentativi falliti il gate ti lascia fermare: scrivi `## Bloccato` nel piano con causa e ipotesi, poi fermati.
