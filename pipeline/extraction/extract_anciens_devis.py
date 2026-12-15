1
2
3
4
5
6
7
8
9
10
11
12
13
14
15
16
17
18
19
20
21
22
23
24
25
26
27
28
29
30
31
32
33
34
35
36
37
38
39
40
41
42
43
44
45
46
47
48
49
50
51
52
53
54
55
56
57
58
59
60
61
62
63
64
65
66
67
68
69
70
71
72
73
74
75
76
77
78
79
80
81
82
83
84
85
86
87
88
89
90
91
92
93
94
95
96
97
98
99
100
101
102
103
104
105
106
107
108
109
110
111
112
113
114
115
"""Placer ce script avec les cinq PDF devis_*.pdf.
Installation : python3 -m pip install pdfplumber XlsxWriter
Exécution : python3 regrouper_devis.py
"""
from pathlib import Path
import re
import pdfplumber
import xlsxwriter as x

DOSSIER = Path(__file__).resolve().parent


def extraire(pdf):
    """Lire le contenu du devis, sans déduire le client du nom de fichier."""
    with pdfplumber.open(pdf) as document:
        texte = document.pages[0].extract_text(layout=True)
    lignes = [ligne.strip() for ligne in texte.splitlines() if ligne.strip()]
    numero = next(l for l in lignes if "DEVIS n°" in l).split("n°")[-1].strip()
    debut = next(i for i, l in enumerate(lignes) if "Client :" in l)
    client = lignes[debut].split("Client :")[-1].strip()
    ville = lignes[debut + 1]
    fin = next(i for i, l in enumerate(lignes) if l.startswith("Total HT"))
    ht, tva, ttc = [float(l.split()[-1]) for l in lignes[fin:fin+3]]
    taux = float(lignes[fin+1].split()[1].strip("%")) / 100
    attestation = "Non fournie" if "NON FOURNIE" in texte else "Non précisée"

    # Les espaces entre la désignation et le prix séparent les deux colonnes.
    details = []
    for ligne in lignes[debut+2:fin]:
        description, prix = re.split(r"\s{2,}", ligne, maxsplit=1)
        produit = re.fullmatch(r"(\d+) x (.+)", description)
        quantite = int(produit[1]) if produit else None
        libelle = produit[2] if produit else description
        montant = None if prix == "-" else float(prix.replace(" ", "").replace("€", ""))
        details.append([numero, client, libelle, quantite, None, montant, taux, pdf.name])

    # Contrôler les montants sans modifier les chiffres du PDF.
    somme = sum(l[5] or 0 for l in details)
    if round(somme - ht, 2):
        raise ValueError(f"{pdf.name} : somme des lignes {somme} différente du HT {ht}")
    notes = []
    if any(l[5] is None for l in details):
        notes.append(f"{numero} • Pose sans montant indiqué. La case reste vide.")
    if round(ht + tva - ttc, 2):
        notes.append(f"{numero} • TTC du PDF conservé ({ttc:.2f} €). HT + TVA = {ht+tva:.2f} €.")
    return [numero, client, ville, taux, ht, tva, ttc, attestation], details, notes


# Charger et contrôler les cinq devis avant de créer le classeur.
fichiers = sorted(DOSSIER.glob("devis_*.pdf"), key=lambda p: p.stem.split("_")[-1])
if len(fichiers) != 5:
    raise SystemExit(f"{len(fichiers)} devis trouvés. Place les 5 PDF devis_*.pdf avec le script.")
devis = [extraire(pdf) for pdf in fichiers]
sortie = DOSSIER / "Devis_regroupes.xlsx"
if sortie.exists():
    raise SystemExit(f"Renomme le fichier existant avant de relancer le script : {sortie}")

# Mise en forme de la feuille Excel.
w = x.Workbook(str(sortie), {"strings_to_formulas": False})
s=w.add_worksheet('Les 5 devis')
s.hide_gridlines(2)
s.set_landscape()
s.set_paper(8)
s.fit_to_pages(1,1)
s.set_margins(.25,.25,.3,.3)
for i,n in enumerate([17,28,30,13,16,17,19,33]):s.set_column(i,i,n)
def fmt(**kw):return w.add_format(dict(font_name='Calibri',font_size=11,valign='vcenter',font_color='#163449')|kw)
def bar(r,t,c='#14344D'):
 s.merge_range(r,0,r,7,t,fmt(bg_color=c,font_color='white',bold=True,indent=1,font_size=13))
 s.set_row(r,26)
def head(r,n):
 s.write_row(r,0,n.split('|'),fmt(bg_color='#107671',font_color='white',bold=True,indent=1))
 s.set_row(r,23)
bar(0,'Ateliers Michel    /    Récapitulatif des 5 devis')
head(1,'N° de devis|Client|Commune|Taux TVA|Total HT|TVA|Total TTC|Attestation TVA réduite')
def row(r,vals,k,types):
 s.set_row(r,20)
 for j,(v,t) in enumerate(zip(vals,types)):
  opt=dict(bg_color=['#EFF5F8','#FFFFFF'][k%2],bold=j==0,indent=1)
  if t=='m':opt.update(num_format='#,##0.00" €"')
  if t=='p':opt.update(num_format='[=0.055]0.0%;0%')
  if v in ['Non fournie','Pose incluse ?']:opt.update(bg_color='#FFEDC7')
  f=fmt(**opt)
  if isinstance(v,tuple):s.write_formula(r,j,v[0],f,v[1])
  else:s.write(r,j,v,f)

# Premier tableau : une ligne par devis.
for k, (resume, details, notes) in enumerate(devis):
    row(2+k, resume, k, "ssspmmms")

r = 7
for _, _, notes in devis:
    for note in notes:
        s.merge_range(r, 0, r, 7, note, fmt(bg_color="#FFF4DA", indent=1))
        s.set_row(r, 20)
        r += 1
bar(r, "Détail des produits et de la pose    /    Prix unitaire HT calculé à partir du montant de la ligne")
head(r+1, "N° de devis|Client|Désignation|Quantité|PU HT|Ligne HT|Taux TVA|Fichier source")
entete = r+1
r += 2

# Second tableau : une ligne par produit ou prestation.
for k, (resume, details, notes) in enumerate(devis):
    for ligne in details:
        quantite, montant = ligne[3], ligne[5]
        if quantite and montant is not None:
            ligne[4] = (f"=F{r+1}/D{r+1}", montant/quantite)
        row(r, ligne, k, "sssnmmps")
        r += 1
s.autofilter(entete, 0, r-1, 7)
s.freeze_panes(entete+1, 1)
s.set_zoom(85)
w.close()
print(f"{len(devis)} devis et {r-entete-1} lignes enregistrés dans {sortie}")
