# Nessrine Bouzrina

## DATA-01 — Nettoyage des tableurs

Branche : `feature/data-preparation`.

1. Compter les lignes des deux tableurs.
2. Normaliser numéros de devis, dates, montants, TVA et statuts ; garder `null` quand l'information manque.
3. Isoler les doublons exacts et signaler les conflits ; conserver le numéro de ligne source.
4. Normaliser les heures de pose et détecter les dépassements.
5. Produire JSON et SQLite, puis vérifier que leurs comptes et montants concordent.

## DATA-02 — Lecture des factures par Groq

Branche locale : `feature/groq-invoice-ocr`.

Le module `GroqInvoiceExtractor` envoie l'image à Groq Vision, demande un objet JSON et vérifie dates, quantités, montants et totaux. La clé vient de `GROQ_API_KEY`. Le test simulé passe ; les six appels réels restent à lancer avec une clé.

## DATA-03 — Correspondance avec le catalogue

Branche : `feature/data-preparation`.

Le script `pipeline/matching/match_facture_products.py` compare les références et désignations extraites aux produits du référentiel. Il confirme seulement les références exactes compatibles et garde les autres cas à valider.
