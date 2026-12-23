"""Prépare une version à mettre en ligne : python3 tests/version.py 0.9.7

Écrit le numéro dans index.html et sw.js, et l'empreinte de chaque fichier dans sw.js : le téléphone la compare avant de remplacer sa copie.
À lancer après la dernière modification. Si c'est oublié, l'essai « Numéro de version » échoue.
"""
import hashlib, pathlib, re, sys

LIGNE = re.compile(r"^  '([^']+)': '([0-9a-f]*)',$", re.M)      # une ligne de FICHIERS dans sw.js
NUMERO = {'index.html': re.compile(r"(const VERSION_APPLI = ')[^']*'"), 'sw.js': re.compile(r"(const VERSION = ')[^']*'")}

def lire(dossier, nom): return (pathlib.Path(dossier) / nom).read_text(encoding='utf-8')
def empreinte(dossier, nom): return hashlib.sha256((pathlib.Path(dossier) / nom).read_bytes()).hexdigest()
def version(lignes, numero): return numero + '-' + hashlib.sha256(''.join(n + h for n, h in lignes).encode()).hexdigest()[:8]   # change avec le contenu : deux envois différents n'ont jamais le même casier

def ecrire(dossier, numero):
    dossier = pathlib.Path(dossier); page = lire(dossier, 'index.html'); assert len(NUMERO['index.html'].findall(page)) == 1
    (dossier / 'index.html').write_text(NUMERO['index.html'].sub(lambda m: m[1] + numero + "'", page), encoding='utf-8')
    sw = LIGNE.sub(lambda m: f"  '{m[1]}': '{empreinte(dossier, m[1])}',", lire(dossier, 'sw.js')); assert len(NUMERO['sw.js'].findall(sw)) == 1
    (dossier / 'sw.js').write_text(NUMERO['sw.js'].sub(lambda m: m[1] + version(LIGNE.findall(sw), numero) + "'", sw), encoding='utf-8')

def defauts(dossier):
    """Ce qui empêcherait le téléphone de recevoir cette version."""
    sw = lire(dossier, 'sw.js'); lignes = LIGNE.findall(sw); numero = re.search(r"const VERSION_APPLI = '([^']*)'", lire(dossier, 'index.html'))[1]
    d = [f'{n} : absent du dépôt' if not (pathlib.Path(dossier) / n).is_file() else f'{n} : modifié depuis la préparation de la version' for n, h in lignes if not (pathlib.Path(dossier) / n).is_file() or empreinte(dossier, n) != h]
    if re.search(r"const VERSION = '([^']*)'", sw)[1] != version(lignes, numero): d.append('VERSION de sw.js : ne correspond pas à index.html et aux fichiers')
    return d

if __name__ == '__main__':
    if len(sys.argv) != 2 or not re.fullmatch(r'\d+\.\d+\.\d+', sys.argv[1]): sys.exit(__doc__)
    depot = pathlib.Path(__file__).resolve().parent.parent; ecrire(depot, sys.argv[1]); print(defauts(depot) or f'Version {sys.argv[1]} prête.')
