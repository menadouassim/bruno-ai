# Ateliers Michel : fonctionnement du copilote

Le projet aide Bruno à exploiter ses devis, son planning, sa comptabilité, ses factures fournisseurs et ses notes de chantier. Il prépare ces sources fictives, explique leurs liens et fournit une base pour répondre aux questions et calculer un devis. Les rapprochements incertains restent visibles pour validation.

```text
Fichiers sources + référentiel
            ↓
Pipeline Python → JSON préparés ──→ Graphe Python ──→ API FastAPI ──→ Web
            │                       ↑                 ↑
            └→ SQLite              Référentiel       Calculateur de prix
               (devis, planning)
```

## 1. Préparer les sources

Le pipeline nettoie les tableurs de devis et de poses, lit le CSV comptable, extrait cinq anciens devis PDF et structure quatre notes de chantier. Groq Vision lit les six factures scannées ; un autre script compare leurs lignes aux produits du référentiel. Un module LLM peut aussi proposer des produits pour les descriptions des devis. Les scripts écrivent des JSON dans `data/prepared/`, avec les fichiers sources, les montants en centimes et `null` quand une valeur manque. Les propositions incertaines ne deviennent pas des correspondances confirmées.

## 2. Comprendre SQLite et le graphe

**SQLite** range les enregistrements en tables pour les compter, filtrer et comparer les montants. Le code présent dans `dev` y charge les devis 2026 et le planning. Les autres extractions existent en JSON ; un import plus large vers SQLite a été préparé localement, mais n'est pas encore intégré à `dev`. **L'API actuelle ne lit pas SQLite** : elle utilise les JSON et le référentiel.

Le **graphe Python** relie les clients, chantiers, notes, devis, produits, fournisseurs, accords, règles RGE/TVA et factures. Chaque lien garde une source et un niveau de confiance. Par exemple, un produit peut être relié à son fournisseur et à une règle de TVA ; une facture peut être reliée à un client avec la mention « à vérifier ». Les lignes de facture sans produit confirmé créent des anomalies. Sur les données locales, le graphe construit 368 nœuds et 693 liens, dont 451 à vérifier.

**Neo4j** est prévu pour stocker et interroger ce graphe dans une base dédiée. Le chargeur Neo4j n'existe pas encore dans `dev` : le graphe utilisé par l'API est aujourd'hui reconstruit en mémoire. Avant ce chargement, il faut corriger les identifiants de devis : les 98 lignes 2026 et les 5 anciens devis ne donnent actuellement que 99 nœuds `Devis`, car certains numéros sont partagés.

## 3. Calculer et consulter

Le calculateur utilise le catalogue pour les prix, le temps de pose et les règles de TVA/RGE. Il calcule HT, TVA et TTC par du code déterministe ; son module sait aussi calculer un acompte lorsqu'un taux est fourni. La route `/prix` signale qu'une validation humaine est requise et ne calcule pas d'acompte sans ce taux.

L'API FastAPI renvoie du JSON pour les devis, leurs liens, les factures, le prix et les questions. Pour `/ask`, certaines questions de synthèse sont calculées directement en Python ; les autres utilisent Groq pour formuler une réponse à partir de faits extraits du graphe, avec leurs sources. L'interface web affiche aujourd'hui les devis, les factures et une page d'assistant. La clé `GROQ_API_KEY` est nécessaire aux appels Groq, pas aux calculs de prix.

Concrètement, Bruno peut ouvrir un devis, voir les produits proposés et les règles qui leur sont liées, consulter les sources, poser une question et demander une simulation de prix. Les liens probables et les chiffres calculés restent signalés comme tels.
