---
description: Porta un'issue GitHub fino alla PR, dentro i guardrail vibeissue
argument-hint: [numero issue]
---
<!-- vibeissue-guardrails: 0.2.0 -->

Lavora sull'issue GitHub #$ARGUMENTS seguendo **esattamente** questi passi. Non saltarne nessuno.

1. **Leggi l'issue**: `vibeissue show $ARGUMENTS` (se il comando non esiste: `python scripts/github_issue.py show $ARGUMENTS`). Poi leggi `.claude/GUARDRAILS.md` e `LESSONS.md`.
2. **Esplora** solo il codice necessario a capire l'issue. Non modificare nulla in questa fase.
3. **Piano**: copia `.claude/task/PLAN.template.md` in `.vibeissue/PLAN.md` e compilalo.
   - `## File`: SOLO i file che toccherai.
   - Se l'issue è ambigua, scrivi le domande in `## Note`, commentale sull'issue (`vibeissue comment $ARGUMENTS --body "..."`) e **fermati**.
   - Se servono più di ~10 file, proponi di dividere l'issue e fermati.
4. **Branch**: `git switch -c issue-$ARGUMENTS`.
5. **Test rosso**: scrivi il test che dimostra il bug o la feature ed eseguilo: deve fallire.
6. **Implementa** la modifica minima che lo fa passare.
7. **Verifica** con i comandi rilevati (`python .claude/hooks/detect.py`). Spunta i criteri `[x]` solo dopo averli verificati davvero.
8. **Lezioni**: se hai sbagliato qualcosa che potresti rifare, aggiungi una riga a `LESSONS.md`.
9. **Commit**: `git add -A && git commit -m "fix: <sintesi> (Fixes #$ARGUMENTS)"` (usa `feat:` per le feature).
10. **PR**: `git push -u origin issue-$ARGUMENTS`, poi
    - se disponibile `vibeissue pr-create --head issue-$ARGUMENTS --title "<titolo>" --body "Closes #$ARGUMENTS"`;
    - altrimenti `gh pr create --fill --body "Closes #$ARGUMENTS"`;
    - altrimenti dai all'utente il link `https://github.com/<owner>/<repo>/compare/issue-$ARGUMENTS`.
11. **Commenta l'issue** con un riepilogo di 3 righe: cosa è cambiato, come è stato verificato, link alla PR.
12. Elimina `.vibeissue/PLAN.md` solo dopo che la PR è aperta.
