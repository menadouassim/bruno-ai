# Documentation du projet

Ce projet construit un copilote pour les Ateliers Michel à partir de données commerciales et comptables fictives. Il prépare les fichiers sources, relie les informations utiles et les rend accessibles dans une API et une interface web.

## Organisation de la branche `dev`

```text
.
├── pipeline/
│   ├── cleaning/     Nettoyage des tableurs
│   ├── extraction/   Comptabilité, devis, notes et OCR des factures
│   ├── matching/     Correspondance avec le catalogue
│   └── pricing/      Calcul des prix et de la TVA
├── api/              API JSON, graphe et questions-réponses
├── web/              Interface d'administration
├── tests/            Tests du backend
├── docs/             Documentation et analyse des workflows n8n
├── requirements.txt  Dépendances Python
└── data/             Fichiers locaux : raw/ → prepared/
```

Le traitement suit le chemin `data/raw/` → `pipeline/` → `data/prepared/` → `api/` → `web/`. `data/raw/` et `data/prepared/` sont suivis par Git (données fictives, nécessaires au déploiement) ; seul `data/mutable/` (leads, acceptations, notes de chantier saisies via le web) reste local et ignoré.

## Vidéo de démonstration

[Télécharger la vidéo de démonstration (MP4)](https://github.com/menadouassim/bruno-ai/releases/download/demo-video/bruno-demo-video_2026-12-18_23-21-54.mp4)

## Déploiement

- **Site web** : https://web-roan-seven-71.vercel.app
- **API backend** : https://bruno-ai-backend.fly.dev

Le frontend (Vercel) se redéploie automatiquement à chaque push sur `dev`. Le backend (Fly.io) dispose d'un volume persistant pour `data/mutable/`.

## Clé API

Une clé **Groq** est nécessaire pour lancer l'OCR des factures, la correspondance des devis par LLM et les réponses IA de l'API. Définir `GROQ_API_KEY` dans l'environnement avant de lancer ces fonctions :

```bash
export GROQ_API_KEY="votre_cle_groq"
```

Ne jamais inscrire la clé dans le code ou la publier sur GitHub. Le nettoyage, les calculs et les autres traitements déterministes fonctionnent sans elle.
