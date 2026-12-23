"""Essais automatiques de l'appli sur un téléphone simulé (Chrome).

GitHub les rejoue à chaque envoi (.github/workflows/essais.yml).
À la main : python3 tests/essais.py [mot du titre d'un essai]   (il faut Chrome et « pip install playwright »)

Un essai par défaut déjà rencontré : après chaque correction, en ajouter un. Le voyage est fictif.
"""
import base64, functools, http.server, json, math, os, pathlib, re, shutil, subprocess, sys, tempfile, threading, time, traceback
from playwright.sync_api import expect, sync_playwright
import version

DEPOT = pathlib.Path(__file__).resolve().parent.parent
TMP = pathlib.Path(tempfile.mkdtemp())
ESSAIS = []
expect.set_options(timeout=15000)
NUMERO = re.search(r"const VERSION = '([^']*)'", version.lire(DEPOT, 'sw.js'))[1]; VERSION_APPLI = NUMERO.split('-')[0]; NB_FICHIERS = len(version.LIGNE.findall(version.lire(DEPOT, 'sw.js')))


# ---------- outils ----------
class Site(http.server.SimpleHTTPRequestHandler):
    """Le dépôt, servi à la même adresse que sur GitHub : /carnets-voyage/. Un essai peut servir une autre version (dossier) et simuler des pannes."""
    dossier, pannes, recus = DEPOT, {}, []   # pannes : fichier, ou '*' pour tous -> 'muet', 'coupe', un code d'erreur, ou une page envoyée à la place
    def translate_path(self, chemin): return str(Site.dossier / chemin.split('?')[0].removeprefix('/carnets-voyage/')) if chemin.startswith('/carnets-voyage/') else '/rien'
    def do_GET(self):
        nom = self.path.split('?')[0].removeprefix('/carnets-voyage/') or 'index.html'; panne = Site.pannes.get(nom, Site.pannes.get('*')); Site.recus.append(nom)
        if panne is None:
            try: return super().do_GET()
            except (BrokenPipeError, ConnectionResetError): return   # page fermée avant la fin
        if panne == 'muet': return time.sleep(120)
        corps = (Site.dossier / nom).read_bytes() if panne == 'coupe' else str(panne).encode()
        self.send_response(panne if isinstance(panne, int) else 200); self.send_header('Content-Type', 'text/html; charset=utf-8'); self.send_header('Content-Length', str(len(corps))); self.end_headers(); self.wfile.write(corps[:len(corps) // 2] if panne == 'coupe' else corps)
    def end_headers(self): self.send_header('Cache-Control', 'no-cache'); super().end_headers()
    def log_message(self, *a): pass
Site.extensions_map = {**Site.extensions_map, '.webmanifest': 'application/manifest+json', '.js': 'text/javascript'}

ETAPES = [('Rome', 41.8931, 12.4828, 2, 'vol'), ('Train de nuit', None, None, 1, 'terre'), ('Palerme', 38.1112, 13.3524, 2, 'terre'), ('Cefalù', 38.0386, 14.0228, 1, 'terre'),
          ('Lipari', 38.4674, 14.9540, 2, 'bateau'), ('Catane', 37.5023, 15.0873, 1, 'bateau'), ('Syracuse', 37.0755, 15.2866, 2, 'terre'), ('Rome', 41.8931, 12.4828, 1, 'vol')]

def voyage(**plus):
    etapes = [dict(id=f'e{i}', ordre=i, nom=n, lat=la, lon=lo, nuits=nu, arrivee=a, transit=la is None, quoi='', etiquette='', hebergement='', jours=[], depart='') for i, (n, la, lo, nu, a) in enumerate(ETAPES, 1)]
    etapes[4]['activites'] = [dict(id='a1', nom='Volcan', j=0, fait=False, lat=38.40, lon=14.96), dict(id='a2', nom='Plage', j=1, fait=True, lat=None, lon=None)]
    return dict(dict(id='essai', titre='Essai Italie', depart='2030-05-01', statut='en cours', regions=[], encarts=[dict(id='c1', titre='Sicile', de='e3', a='e7')], personnes=['A', 'B'], devise='PHP', taux=60,
                     depenses=[dict(id='d1', montant=600, devise='LOC', cat='Repas', payeur=0, note='Pizza', cree=1)], etapes=etapes,
                     docs=[dict(id='b1', nom='billet.pdf', type='application/pdf', taille=9, cree=1, data='data:application/pdf;base64,' + base64.b64encode(b'%PDF-1.4 essai').decode())]), **plus)

class Tel:
    """Un téléphone neuf, avec l'appli ouverte."""
    def __init__(self, nav, base, donnees=True, script='', **options):
        self.base = base
        self.cx = nav.new_context(**{**dict(viewport=dict(width=390, height=844), device_scale_factor=2, is_mobile=True, has_touch=True, locale='fr-FR', accept_downloads=True), **options})
        self.pg = self.cx.new_page(); self.pg.set_default_timeout(15000)
        self.erreurs = []; self.pg.on('pageerror', lambda e: self.erreurs.append(str(e)[:200]))
        if script: self.pg.add_init_script(script)
        self.pg.goto(base)
        if donnees: self.restaurer(voyage()); self.ouvrir()
    def restaurer(self, *voyages, fichier=None, choix=None):
        f = fichier or TMP / 'restaurer.json'
        if not fichier: f.write_text(json.dumps(dict(app='carnets-de-voyage', version=2, le='2030-01-01', voyages=voyages)))
        self.accueil(); self.pg.set_input_files('#restaurer', str(f))
        if choix: self.pg.check(f'dialog input[value={choix}]')
        self.pg.click('dialog button.pri[value=ok]'); expect(self.pg.locator('#toast')).to_contain_text(re.compile('restaurés?( |$)'))
    def accueil(self): self.pg.goto('about:blank'); self.pg.goto(self.base + '#'); self.pg.locator('[data-a=sauver]:not([disabled])').wait_for()   # toujours une page neuve : ni message ni fenêtre de l'essai d'avant
    def ouvrir(self, id='essai'):
        self.pg.goto(self.base + '#v-' + id); self.pg.locator('li.et').first.wait_for()
    def copie(self): return self.pg.evaluate('async () => Object.fromEntries(await Promise.all((await caches.keys()).map(async k => [k, (await (await caches.open(k)).keys()).length])))')
    def copie_prete(self): self.accueil(); expect(self.pg.locator('#version')).to_have_text(f'Version {VERSION_APPLI}, prête hors ligne')
    def onglet(self, nom): self.pg.click(f'[data-o={nom}]')
    def carte(self): expect(self.pg.locator('#carte .pt').first).to_be_visible(); expect(self.pg.locator('#carte .leaflet-fond-pane path').first).to_be_attached()
    def etape(self, nom): return self.pg.locator('li.et', has_text=nom)
    def modifier(self, nom): self.etape(nom).locator('button[data-a=etape]').first.click()
    def base_locale(self, magasin='docs'):
        return self.pg.evaluate("""m => new Promise((res, rej) => { const r = indexedDB.open('carnets-voyage'); r.onerror = () => rej(r.error); r.onsuccess = () => {
            const b = r.result, s = b.transaction(m).objectStore(m), k = s.getAllKeys(), v = s.getAll(); v.onsuccess = () => { b.close(); res(Object.fromEntries(k.result.map((x, i) => [x, m === 'docs' ? v.result[i] : 1]))); }; }; })""", magasin)
    def lu(self, chemin): return self.base_locale().get('voyages/essai' + chemin)
    def fenetre(self): return self.pg.locator('dialog[open]')
    def depense(self, montant, pg=None):
        pg = pg or self.pg; pg.click('[data-o=depenses]'); pg.click('button[data-a=depense].pri'); pg.fill('dialog [name=montant]', str(montant)); pg.click('dialog button.pri[value=ok]'); expect(pg.locator('dialog[open]')).to_have_count(0)
    def montants(self): return sorted(d['montant'] for d in self.lu('')['depenses'])

def git(*a): return subprocess.run(['git', '-C', str(DEPOT), *a], capture_output=True, text=True)

def attendre(condition, message, secondes=15):
    fin = time.time() + secondes
    while time.time() < fin:
        if condition(): return
        time.sleep(.1)
    raise AssertionError(message)

def essai(titre):
    def poser(f): ESSAIS.append((titre, f)); return f
    return poser


# ---------- essais ----------
@essai('Numéro de version, fichiers mis en cache et identité de l\'appli')
def _(nav, base):
    defauts = version.defauts(DEPOT); assert not defauts, f'lancer python3 tests/version.py suivi du nouveau numéro ({" ; ".join(defauts)})'
    gardes = [n for n, _ in version.LIGNE.findall(version.lire(DEPOT, 'sw.js'))]
    for f in set(re.findall(r'[\w-]+(?:\.[\w-]+)*\.(?:js|json|css|png|woff2|webmanifest)\b', version.lire(DEPOT, 'index.html'))): assert f in gardes or f == 'sw.js' or not (DEPOT / f).is_file(), f'{f} : utilisé par la page mais pas gardé hors ligne'
    if git('rev-parse', 'origin/main').returncode == 0:
        change = [f for f in gardes if git('diff', '--quiet', 'origin/main', '--', f).returncode]
        assert not change or f"VERSION_APPLI = '{VERSION_APPLI}'" not in git('show', 'origin/main:index.html').stdout, f'même numéro que la version en ligne ({", ".join(change)} modifié)'
    assert json.loads((DEPOT / 'manifest.webmanifest').read_text())['id'] == '/carnets-voyage/'

@essai('Créer un voyage, une étape et une dépense, puis rouvrir l\'appli')
def _(nav, base):
    t = Tel(nav, base, donnees=False); pg = t.pg
    pg.click('[data-a=nouveau-voyage]'); pg.fill('dialog [name=titre]', 'Week-end'); pg.fill('dialog [name=depart]', '2030-06-01'); pg.click('dialog button.pri[value=ok]')
    pg.click('button[data-a=etape].pri'); pg.fill('dialog [name=nom]', 'Turin'); pg.fill('dialog [name=lat]', '45,07'); pg.fill('dialog [name=lon]', '7,68'); pg.click('dialog button.pri[value=ok]'); expect(pg.locator('#carte .pt')).to_have_count(1)
    pg.reload(); expect(t.etape('Turin')).to_be_visible(); expect(pg.locator('#carte .pt')).to_have_count(1); expect(pg.locator('#vhead')).to_contain_text('Départ 1/6')
    return t

@essai('Une étape sans lieu ne vide pas la carte (v0.9.1)')
def _(nav, base):
    t = Tel(nav, base); pg = t.pg; t.carte(); n = pg.locator('#carte .pt').count()
    pg.click('button[data-a=etape].pri'); pg.fill('dialog [name=nom]', 'Lieu inconnu'); pg.click('dialog button.pri[value=ok]')
    expect(t.etape('Lieu inconnu')).to_contain_text('Pas encore placée'); expect(pg.locator('#carte .pt')).to_have_count(n); expect(pg.locator('.flot')).to_have_count(1)
    t.modifier('Lieu inconnu'); expect(pg.locator('dialog [name=lat]')).to_have_value(''); pg.fill('dialog [name=lat]', 'abc'); pg.click('dialog button.pri[value=ok]'); expect(pg.locator('#toast')).to_have_text('Coordonnées invalides'); expect(t.fenetre()).to_be_visible()
    return t

@essai('Mémoire stable quand on change d\'onglet (v0.9.1)')
def _(nav, base):
    t = Tel(nav, base); c = t.cx.new_cdp_session(t.pg); c.send('Performance.enable'); mesures = []
    for tour in range(5):
        t.carte(); t.pg.wait_for_timeout(500)
        for _ in range(3): c.send('HeapProfiler.collectGarbage')
        m = {x['name']: x['value'] for x in c.send('Performance.getMetrics')['metrics']}; mesures.append((m['Nodes'], m['JSHeapUsedSize'] / 1e6))
        t.onglet('bilan'); t.onglet('itin')
    (n1, m1), (n2, m2) = mesures[1], mesures[-1]
    assert n2 < n1 * 1.1 and m2 < m1 * 1.1, f'la mémoire grossit : {m1:.0f} Mo puis {m2:.0f} Mo, {n1:.0f} éléments puis {n2:.0f}'
    return t

@essai('Le carnet s\'enregistre pendant la frappe et avec le bouton Retour (v0.9.1, v0.9.2)')
def _(nav, base):
    t = Tel(nav, base); pg = t.pg; t.onglet('carnet'); pg.click('[data-a=tout-deplier]')
    pg.locator('textarea[data-e=e3][data-k=j0]').press_sequentially('Marché de Ballarò'); attendre(lambda: t.lu('/etapes/e3')['jours'] == ['Marché de Ballarò'], 'texte non enregistré pendant la frappe')
    pg.locator('textarea[data-e=e4][data-k=j0]').press_sequentially('Plage'); pg.go_back(); expect(pg.locator('h1')).to_have_text('Mes voyages'); attendre(lambda: t.lu('/etapes/e4')['jours'] == ['Plage'], 'texte perdu avec le bouton Retour')
    return t

@essai('La touche Entrée enregistre dans toutes les fenêtres (v0.9.2)')
def _(nav, base):
    t = Tel(nav, base); pg = t.pg
    def saisir(champ, valeur, controle, quoi):
        pg.fill(f'dialog [name={champ}]', valeur); pg.press(f'dialog [name={champ}]', 'Enter'); expect(t.fenetre()).to_have_count(0); attendre(controle, f'{quoi} : la touche Entrée n\'enregistre pas')
    pg.click('button[data-a=etape].pri'); expect(pg.locator('dialog [name=nom]')).to_be_focused(); saisir('nom', 'Naples', lambda: any(x.get('nom') == 'Naples' for x in t.base_locale().values()), 'nouvelle étape')
    t.modifier('Catane'); saisir('nuits', '3', lambda: t.lu('/etapes/e6')['nuits'] == 3, 'étape')
    t.etape('Lipari').locator('[data-a=act-plier]').click(); pg.locator('[data-a=act-modif]').first.click(); saisir('nom', 'Stromboli', lambda: t.lu('/etapes/e5')['activites'][0]['nom'] == 'Stromboli', 'activité')
    pg.click('[data-a=modif-voyage]'); saisir('titre', 'Italie du Sud', lambda: t.lu('')['titre'] == 'Italie du Sud', 'voyage')
    t.onglet('depenses'); pg.click('button[data-a=depense].pri'); pg.fill('dialog [name=montant]', '12,5'); saisir('note', 'Glace', lambda: len(t.lu('')['depenses']) == 2, 'nouvelle dépense')
    pg.locator('ul.deps li', has_text='Pizza').click(); saisir('note', 'Pizzeria', lambda: any(d['note'] == 'Pizzeria' for d in t.lu('')['depenses']), 'dépense')
    t.onglet('docs'); pg.click('[data-a=doc-renommer]'); saisir('nom', 'vol.pdf', lambda: t.lu('/docs/b1')['nom'] == 'vol.pdf', 'document')
    return t

@essai('Les messages passent devant la fenêtre de saisie (v0.9.2)')
def _(nav, base):
    t = Tel(nav, base); pg = t.pg; t.modifier('Catane'); pg.fill('dialog [name=lon]', '999'); pg.click('dialog button.pri[value=ok]')
    expect(pg.locator('#toast')).to_have_text('Coordonnées invalides'); assert pg.evaluate("document.querySelector('#toast').matches(':popover-open')"), 'message caché derrière la fenêtre'
    return t

PANNE = "(() => { const o = IDBFactory.prototype.open; IDBFactory.prototype.open = function (...a) { if (localStorage.getItem('panne')) { const r = {}; setTimeout(() => { r.error = new DOMException('panne simulée', 'UnknownError'); r.onerror?.({ target: r }); }); return r; } const r = o.apply(this, a); r.addEventListener('success', () => { window.__base = r.result; }); return r; }; })()"

@essai('Stockage en panne : alerte au lieu d\'une appli vide ; base refermée : enregistrement quand même (v0.9.2)')
def _(nav, base):
    t = Tel(nav, base, script=PANNE); pg = t.pg; t.onglet('depenses'); pg.evaluate('window.__base.close()')
    pg.click('button[data-a=depense].pri'); pg.fill('dialog [name=montant]', '7'); pg.click('dialog button.pri[value=ok]'); attendre(lambda: len(t.lu('')['depenses']) == 2, 'dépense perdue')
    pg.evaluate("localStorage.setItem('panne', 1)"); pg.reload(); expect(pg.locator('h1')).to_have_text('Stockage inaccessible'); expect(pg.locator('[data-a=nouveau-voyage]')).to_have_count(0)
    pg.evaluate("localStorage.removeItem('panne')"); pg.click('[data-a=recharger]'); expect(pg.locator('#vhead h1')).to_have_text('Essai Italie'); pg.goto(base + '#'); expect(pg.locator('[data-a=journal]')).to_be_visible()
    return t

@essai('Noms avec des caractères spéciaux, placement laissé en plan (v0.9.2)')
def _(nav, base):
    v = voyage(); v['etapes'][2]['nom'] = 'Chez <B> & fils'; t = Tel(nav, base, donnees=False); pg = t.pg; t.restaurer(v); t.ouvrir(); t.carte()
    assert any('Chez <B> & fils' in x for x in pg.locator('#carte .leaflet-tooltip').all_text_contents()), 'nom tronqué sur la carte'
    t.modifier('Catane'); pg.click('dialog button[value=placer]'); t.onglet('bilan'); t.onglet('itin'); expect(pg.locator('.bandeau')).to_contain_text('Catane')
    pg.goto(base + '#'); pg.click('a.card'); t.carte(); pg.locator('#carte').click(position=dict(x=60, y=200)); pg.wait_for_timeout(300); expect(t.fenetre()).to_have_count(0)
    return t

@essai('Recherche de lieu : résultat, mention OpenStreetMap, service muet (v0.9.2)')
def _(nav, base):
    t = Tel(nav, base, service_workers='block'); pg = t.pg; muet, attente = [], []
    def repondre(r):
        attente.append(r) if muet else r.fulfill(status=200, headers={'access-control-allow-origin': '*'}, content_type='application/json', body=json.dumps([dict(lat='40.85', lon='14.27', display_name='Naples, Italie')]))
    pg.route('https://nominatim.openstreetmap.org/**', repondre); pg.click('button[data-a=etape].pri'); expect(t.fenetre()).to_contain_text('© OpenStreetMap')
    pg.fill('dialog [name=nom]', 'Naples'); pg.click('dialog button[value=trouver]'); expect(pg.locator('dialog [name=lat]')).to_have_value('40.85')
    muet.append(1); pg.fill('dialog [name=nom]', 'Bari'); pg.click('dialog button[value=trouver]'); expect(pg.locator('#geo')).to_contain_text('Pas de réponse', timeout=25000)
    for r in attente: r.abort()
    return t

@essai('Sauvegarde complète, puis restauration à l\'identique sur un autre téléphone')
def _(nav, base):
    a = Tel(nav, base); a.accueil()
    with a.pg.expect_download() as d: a.pg.click('[data-a=sauver]')
    f = TMP / 'sauvegarde.json'; d.value.save_as(f); b = Tel(nav, base, donnees=False); b.restaurer(fichier=f); x, y = a.base_locale(), b.base_locale()
    sans = lambda o: {k: {c: v for c, v in d.items() if c != 'asset'} for k, d in o.items()}   # l'emplacement du fichier change d'un téléphone à l'autre
    assert sans(x) == sans(y) and len(x) == 10, 'données différentes après restauration'; assert len(b.base_locale('fichiers')) == 1, 'document perdu'
    a.cx.close(); return b

@essai('Hors ligne : ouverture, carte et raccourci « + Dépense »')
def _(nav, base):
    t = Tel(nav, base); pg = t.pg; pg.evaluate('navigator.serviceWorker.ready.then(() => 1)'); pg.reload(); t.carte(); t.cx.set_offline(True)
    pg.goto(base); pg.click('a.card'); t.carte(); expect(pg.locator('.flot')).to_have_count(1); pg.goto(base + '?action=depense'); expect(pg.locator('dialog h3')).to_have_text('Nouvelle dépense')
    pg.fill('dialog [name=montant]', '3'); pg.click('dialog button.pri[value=ok]'); attendre(lambda: len(t.lu('')['depenses']) == 2, 'dépense perdue hors ligne')
    return t

@essai('Image de partage et suppression du voyage')
def _(nav, base):
    t = Tel(nav, base); pg = t.pg; t.carte()
    with pg.expect_download() as d: pg.click('button[title^="Image de partage"]')
    f = TMP / 'image.png'; d.value.save_as(f); o = f.read_bytes(); taille = (int.from_bytes(o[16:20], 'big'), int.from_bytes(o[20:24], 'big')); assert taille == (1080, 1920) and len(o) > 20000, f'image {taille}, {len(o)} octets'
    t.onglet('bilan'); pg.click('[data-a=modif-voyage]'); pg.click('dialog button[value=suppr]'); pg.click('dialog button[value=oui]'); expect(pg.locator('#toast')).to_have_text('Voyage supprimé', timeout=60000); assert not t.base_locale() and not t.base_locale('fichiers'), 'restes après suppression'
    return t

@essai('Deux fenêtres ouvertes : rien ne s\'efface (v0.9.3)')
def _(nav, base):
    t = Tel(nav, base); A = t.pg; t.onglet('depenses'); A.click('button[data-a=depense].pri'); A.fill('dialog [name=montant]', '1')
    B = t.cx.new_page(); B.set_default_timeout(15000); B.goto(base + '#v-essai'); t.depense(2, B); A.bring_to_front(); A.click('dialog button.pri[value=ok]'); expect(t.fenetre()).to_have_count(0); t.depense(3)
    assert t.montants() == [1, 2, 3, 600], f'dépenses perdues : {t.montants()}'; expect(B.locator('ul.deps li')).to_have_count(4)
    for pg in (A, B): pg.click('[data-o=carnet]'); pg.click('[data-a=tout-deplier]')
    A.locator('textarea[data-e=e3][data-k=j0]').fill('Vu par A'); B.locator('textarea[data-e=e3][data-k=j1]').fill('Vu par B'); attendre(lambda: t.lu('/etapes/e3')['jours'] == ['Vu par A', 'Vu par B'], 'un texte du carnet a été effacé')
    expect(A.locator('textarea[data-e=e3][data-k=j1]')).to_have_value('Vu par B')
    B.click('[data-a=modif-voyage]'); B.click('dialog button[value=suppr]'); B.click('dialog button[value=oui]'); expect(A.locator('h1')).to_have_text('Mes voyages'); expect(A.locator('#toast')).to_contain_text('autre fenêtre')
    return t

@essai('Texte tapé juste avant de fermer ou de recharger la page (v0.9.3)')
def _(nav, base):
    t = Tel(nav, base); pg = t.pg; t.onglet('carnet'); pg.click('[data-a=tout-deplier]'); pg.locator('textarea[data-e=e3][data-k=j0]').press_sequentially('Dernier mot'); pg.reload(); pg.locator('#vhead').wait_for()
    attendre(lambda: t.lu('/etapes/e3')['jours'] == ['Dernier mot'], 'texte perdu'); assert not pg.evaluate("Object.keys(localStorage).filter(k => k.startsWith('carnets-saisie')).length"), 'texte repris mais pas rangé'
    return t

@essai('Restauration coupée en route : l\'ancien voyage intact, ou le nouveau complet (v0.9.3)')
def _(nav, base):
    photo = lambda n: dict(id=f'p{n}', nom=f'p{n}.png', type='image/png', taille=400000, cree=n, data='data:image/png;base64,' + base64.b64encode(os.urandom(400000)).decode())
    ancien, neuf = voyage(titre='Ancien', docs=[photo(n) for n in range(4)]), voyage(titre='Nouveau', docs=[photo(n) for n in range(3)]); neuf['etapes'] = neuf['etapes'][2:] + [dict(neuf['etapes'][0], id='z', nom='Ajoutée')]
    f = TMP / 'neuf.json'; f.write_text(json.dumps(dict(app='carnets-de-voyage', version=2, le='2030-01-01', voyages=[neuf]))); t = Tel(nav, base, donnees=False); t.restaurer(ancien); pg = t.pg; vus = []
    for ms in (0, 15, 40, 80, 150, 300, None):   # None : sans coupure
        t.accueil(); pg.set_input_files('#restaurer', str(f)); pg.check('dialog input[value=ecraser]'); pg.evaluate("setTimeout(() => document.querySelector('dialog button.pri[value=ok]').click())")
        if ms is None: expect(pg.locator('#toast')).to_have_text('1 voyage restauré')
        else: pg.wait_for_timeout(ms)
        pg.goto('about:blank'); t.accueil()
        d = t.base_locale(); etat = (d['voyages/essai']['titre'], sum('/etapes/' in k for k in d), sum('/docs/' in k for k in d), len(t.base_locale('fichiers'))); vus.append(etat[0]); assert etat in (('Ancien', 8, 4, 4), ('Nouveau', 7, 3, 3)), f'coupure à {ms} ms : voyage abîmé {etat}'
        if etat[0] == 'Nouveau': t.restaurer(ancien, choix='ecraser')
    assert vus[-1] == 'Nouveau', 'restauration annoncée mais pas enregistrée'
    return t

@essai('Fichier de sauvegarde abîmé : le reste est restauré et l\'appli s\'ouvre (v0.9.3)')
def _(nav, base):
    v = voyage(depart=20300501, taux='60'); v['etapes'][0]['nuits'] = '2'; v['etapes'][2]['lat'] = '38,1112'; v['etapes'][3] = None; v['etapes'][5]['id'] = 'e1'; v['depenses'] += [None, dict(montant='x')]; v['docs'].append(dict(id='b2', nom='vide.pdf', data=''))
    t = Tel(nav, base, donnees=False); pg = t.pg; f = TMP / 'abime.json'; f.write_text(json.dumps(dict(app='carnets-de-voyage', version=2, voyages=[v, None]))); t.accueil(); pg.set_input_files('#restaurer', str(f))
    for x in ('1 voyage illisible', '1 étape', '2 dépenses', '1 document'): expect(t.fenetre()).to_contain_text(x)
    pg.click('dialog button.pri[value=ok]'); expect(pg.locator('#toast')).to_have_text('1 voyage restauré'); pg.reload(); t.ouvrir(); expect(pg.locator('li.et')).to_have_count(7); assert t.lu('/etapes/e3')['lat'] == 38.1112 and t.lu('/etapes/e1')['nuits'] == 2, 'valeurs non corrigées'
    for o in ('carnet', 'depenses', 'docs', 'bilan', 'itin'): t.onglet(o)
    t.carte(); return t

def nouvelle(numero='99.0.0', **ajouts):   # la prochaine version : un dossier à part, avec d'autres fichiers modifiés au besoin
    d = TMP / f'version-{numero}-{len(ajouts)}'; shutil.rmtree(d, ignore_errors=True); d.mkdir()
    for f in ['sw.js', *(n for n, _ in version.LIGNE.findall(version.lire(DEPOT, 'sw.js')))]: shutil.copy(DEPOT / f, d / f)
    for f, texte in ajouts.items(): f = d / f.replace('_', '.'); f.write_text(f.read_text() + texte)
    version.ecrire(d, numero); return d

@essai('Mise à jour depuis la version en ligne : données gardées, puis tout marche sans réseau (v0.9.6)')
def _(nav, base):   # le vrai chemin des téléphones, avec le service worker de la version en ligne
    ancienne = TMP / 'en-ligne'; ancienne.mkdir(exist_ok=True)
    if (z := subprocess.run(['git', '-C', str(DEPOT), 'archive', 'origin/main'], capture_output=True)).returncode: return   # copie du dépôt sans la branche main
    subprocess.run(['tar', '-x', '-C', str(ancienne)], input=z.stdout, check=True); Site.dossier = ancienne
    t = Tel(nav, base); pg = t.pg; pg.evaluate('navigator.serviceWorker.ready.then(() => 1)'); pg.reload(); t.carte(); avant = t.base_locale(); Site.dossier = DEPOT
    def a_jour(): t.accueil(); pg.wait_for_timeout(500); return VERSION_APPLI + ', prête hors ligne' in pg.locator('#version').inner_text()
    attendre(a_jour, 'nouvelle version jamais complète'); assert t.base_locale() == avant, 'données modifiées par la mise à jour'
    Site.pannes = {'*': 'muet'}; t.cx.set_offline(True); t.accueil(); pg.click('a.card'); t.carte(); t.depense(5); assert t.montants() == [5, 600]
    return t

@essai('Réseau muet, site en panne ou wifi d\'hôtel : l\'appli s\'ouvre aussitôt (v0.9.6)')
def _(nav, base):
    t = Tel(nav, base); pg = t.pg; t.copie_prete()
    for panne in ('muet', 503, '<h1>Bienvenue sur notre wifi</h1>', 'coupe'):
        Site.pannes = {'*': panne}; debut = time.time(); t.accueil(); duree = time.time() - debut; assert duree < 4, f'{panne} : ouverte en {duree:.0f} s'
        pg.click('a.card'); t.carte(); pg.wait_for_timeout(700)
    t.cx.set_offline(True); t.accueil(); assert t.copie() == {f'carnets-voyage-{NUMERO}': NB_FICHIERS}, t.copie()   # aucune page d'erreur n'a remplacé la copie
    return t

@essai('Mise à jour : seul ce qui change est téléchargé, et elle sert à l\'ouverture suivante (v0.9.6)')
def _(nav, base):
    t = Tel(nav, base); pg = t.pg; t.copie_prete(); Site.dossier = nouvelle(); Site.recus = []; t.accueil()
    expect(pg.locator('#version')).to_have_text(f'Version {VERSION_APPLI} · Passer à la version 99.0.0'); assert set(Site.recus) == {'sw.js', 'index.html'}, f'téléchargés : {Site.recus}'
    autre = t.cx.new_page(); autre.goto(base + '#'); expect(autre.locator('#version')).to_have_text('Version 99.0.0, prête hors ligne'); autre.close()
    pg.click('#version button'); expect(pg.locator('#version')).to_have_text('Version 99.0.0, prête hors ligne'); t.cx.set_offline(True); t.accueil(); t.ouvrir(); t.carte()
    return t

@essai('Mise à jour coupée ou abîmée : l\'ancienne version reste entière, puis reprend (v0.9.6)')
def _(nav, base):
    suivante = nouvelle(**{'local-db_js': '\nwindow.STOCKAGE = 99;\n'}); etat = lambda: [pg.locator('#version').inner_text().split(',')[0].split(' ·')[0], pg.evaluate('window.STOCKAGE || 0')]
    for fichier, panne in (('index.html', 'coupe'), ('local-db.js', 404), ('index.html', version.lire(DEPOT, 'index.html'))):   # le dernier : site qui sert encore l'ancienne page
        t = Tel(nav, base, donnees=False); pg = t.pg; t.copie_prete(); Site.dossier, Site.pannes = suivante, {fichier: panne}
        for _ in range(2): t.accueil(); pg.wait_for_timeout(1200); assert etat() == ['Version ' + VERSION_APPLI, 0], f'{fichier} : {etat()}'
        t.cx.set_offline(True); t.accueil(); assert etat() == ['Version ' + VERSION_APPLI, 0]; t.cx.set_offline(False)
        Site.pannes = {}; Site.recus = []; t.accueil(); expect(pg.locator('#version')).to_contain_text('Passer à la version 99.0.0'); assert Site.recus.count('sw.js') and set(Site.recus) <= {'sw.js', fichier}, f'téléchargés : {Site.recus}'
        t.accueil(); assert etat() == ['Version 99.0.0', 99], etat(); t.cx.close(); Site.dossier = DEPOT
    return t

def etapes(*L): return [dict(id=f'e{i}', ordre=i, nom=n, lat=la, lon=lo, nuits=1, arrivee='terre', transit=False, quoi='', etiquette='', hebergement='', jours=[], depart='') for i, (n, la, lo) in enumerate(L, 1)]
ISLANDE = etapes(('Reykjavik', 64.15, -21.94), ('Vik', 63.42, -19.01), ('Akureyri', 65.68, -18.09), ('Egilsstaðir', 65.27, -14.39))
POINTS = "() => { const c = document.querySelector('#calque').getBoundingClientRect(); return [...document.querySelectorAll('#carte .pt')].map(e => { const r = e.getBoundingClientRect(); return [(r.left + r.width / 2 - c.left) / c.width, (r.top + r.height / 2 - c.top) / c.height]; }); }"   # place des étapes dans le cadre 9:16, de 0 à 1
COUPES = "() => { const c = document.querySelector('#carte').getBoundingClientRect(); return [...document.querySelectorAll('#carte .lbl')].filter(e => getComputedStyle(e).visibility !== 'hidden').filter(e => { const r = e.getBoundingClientRect(); return r.left < c.left - 1 || r.right > c.right + 1; }).map(e => e.textContent); }"   # noms coupés par le bord
CACHES = "() => [...document.querySelectorAll('#carte .pt')].filter(e => { const r = e.getBoundingClientRect(); return [...document.querySelectorAll('.flot')].some(f => { const q = f.getBoundingClientRect(); return r.left > q.left && r.right < q.right && r.top > q.top && r.bottom < q.bottom; }); }).length"   # étapes sous un encart

@essai('Fond de carte : ni fausse bande de terre, ni erreur en quittant pendant un zoom (v0.9.4)')
def _(nav, base):
    t = Tel(nav, base, donnees=False); pg = t.pg; t.restaurer(voyage(encarts=[], etapes=ISLANDE)); t.ouvrir(); t.carte(); pg.wait_for_timeout(300)
    terre = lambda x, y: pg.evaluate("([x, y]) => { const c = document.querySelector('#carte').getBoundingClientRect(), p = document.querySelector('#carte .leaflet-fond-pane path'); return p.isPointInFill(new DOMPoint(c.left + x * c.width, c.top + y * c.height).matrixTransform(p.getScreenCTM().inverse())); }", [x, y])
    assert terre(.5, .5) and not terre(.5, .1) and not terre(.5, .9), 'la mer et la terre sont inversées autour de l\'Islande'
    for _ in range(3): pg.click('.leaflet-control-zoom-in'); pg.wait_for_timeout(60); t.onglet('bilan'); pg.wait_for_timeout(400); t.onglet('itin'); t.carte()
    return t

@essai('Mise en page : le cadrage en cours est gardé en ajoutant un encart et en plein écran (v0.9.4)')
def _(nav, base):
    t = Tel(nav, base); pg = t.pg; t.carte(); pg.click('button[title^="Mise en page"]'); pg.click('.leaflet-control-zoom-in'); pg.wait_for_timeout(600); choisi = pg.evaluate(POINTS)
    garde = lambda: max(abs(a - b) for p, q in zip(choisi, pg.evaluate(POINTS)) for a, b in zip(p, q)) < .01
    pg.click('[data-a=mep-ajout]'); pg.check('dialog input[value=e7]'); pg.click('dialog button.pri[value=ok]'); pg.click('[data-a=mep-zone-ok]'); expect(pg.locator('.flot')).to_have_count(2); attendre(garde, 'cadrage perdu en ajoutant un encart', 3)
    for ou in ('en plein écran', 'en quittant le plein écran'): pg.locator('.btn-plein').first.click(); pg.wait_for_timeout(300); attendre(garde, f'cadrage perdu {ou}', 3)
    pg.click('[data-a=mep-ok]'); attendre(lambda: 'miseEnPage' in t.lu(''), 'mise en page non enregistrée'); pg.reload(); t.carte(); attendre(garde, 'cadrage perdu après rechargement', 3)
    return t

@essai('Noms entiers et étapes visibles sur la carte, même avec une seule étape (v0.9.4)')
def _(nav, base):
    t = Tel(nav, base, donnees=False); pg = t.pg; t.restaurer(voyage(), voyage(id='islande', encarts=[], etapes=ISLANDE), voyage(id='seule', encarts=[], etapes=ISLANDE[:1]))
    for id in ('essai', 'islande', 'seule'):
        t.ouvrir(id); t.carte(); pg.click('button[title^="Revenir au cadrage"]'); pg.wait_for_timeout(500)
        coupes = pg.evaluate(COUPES)
        assert not coupes, f'noms coupés par le bord : {coupes}'; assert all(0 < x < 1 and 0 < y < 1 for x, y in pg.evaluate(POINTS)), f'{id} : étape hors du cadre'
        caches = pg.evaluate(CACHES); assert not caches, f'{caches} étape(s) sous un encart'
    return t

@essai('Étapes serrées : encarts séparés, à l\'écart des boutons, aucun nom coupé (v0.9.5)')
def _(nav, base):
    L = [[('du Bois', 39.36, 17.18), ('du Lac', 38.98, 16.77), ('de la Baie', 39.33, 17.13), ('du Port', 39.30, 16.64), ('du Vieux Port', 38.92, 16.80), ('', 41.46, 10.31), ('de la Tour', 41.32, 10.20), ('du Moulin', 41.25, 10.12), ('du Phare', 41.31, 10.23), ('du Pont', 41.38, 10.28)],
         [('du Bois', -41.48, 174.19), ('du Lac', -41.16, 174.65), ('de la Baie', -41.40, 174.14), ('', -41.81, 174.21), ('du Vieux Port', -38.62, 175.49), ('du Port', -38.64, 175.45), ('de la Tour', -38.22, 175.07), ('du Moulin', -38.54, 175.40), ('du Phare', -42.39, 170.55), ('du Pont', -41.93, 170.62), ('du Col', -42.42, 170.61), ('du Marais', -42.40, 170.60)]]
    t = Tel(nav, base, donnees=False); pg = t.pg; t.restaurer(*[voyage(id=f'serre{i}', encarts=[], etapes=etapes(*[(f'Lieu {k} {n}', a, o) for k, (n, a, o) in enumerate(x, 1)])) for i, x in enumerate(L)])
    for i in range(len(L)):
        t.ouvrir(f'serre{i}'); t.carte(); pg.wait_for_timeout(500); assert pg.locator('.flot').count() >= 2, 'encarts absents'
        coupes, caches = pg.evaluate(COUPES), pg.evaluate(CACHES); assert not coupes and not caches, f'noms coupés : {coupes}, étapes sous un encart : {caches}'
        gene = pg.evaluate("() => { const R = s => [...document.querySelectorAll(s)].map(e => e.getBoundingClientRect()), F = R('.flot'), B = R('#carte .leaflet-control:not(.leaflet-control-attribution)'); return F.flatMap((f, i) => [...F.slice(i + 1), ...B].filter(b => Math.min(f.right, b.right) - Math.max(f.left, b.left) > 6 && Math.min(f.bottom, b.bottom) - Math.max(f.top, b.top) > 6)).length; }")
        assert not gene, f'{gene} encart(s) sous un autre encart ou sous un bouton'
    return t

@essai('Photos : une petite vignette, gardée avec le document (v0.9.4)')
def _(nav, base):
    photo = DEPOT / 'icon-512.png'; ancienne = dict(id='p1', nom='ancienne.png', type='image/png', taille=1, cree=2, data='data:image/png;base64,' + base64.b64encode(photo.read_bytes()).decode())
    t = Tel(nav, base, donnees=False); pg = t.pg; t.restaurer(voyage(docs=[ancienne])); t.ouvrir(); t.onglet('docs'); champ = pg.locator('#doc-in').element_handle(); vignettes = pg.locator('.docs .ic img[src^="data:image/jpeg"]'); expect(vignettes).to_have_count(1)
    attendre(lambda: 'vignette' in t.lu('/docs/p1'), 'vignette non gardée'); champ.set_input_files(str(photo)); expect(vignettes).to_have_count(2)   # la liste a été redessinée pendant le choix du fichier
    attendre(lambda: sum('vignette' in d for d in t.base_locale().values()) == 2, 'vignettes non gardées')
    assert max(len(d.get('vignette', '')) for d in t.base_locale().values()) < 20000, 'vignette trop lourde'
    return t

@essai('Grosse trace GPX : les 800 points qui comptent le plus (v0.9.4)')
def _(nav, base):
    f = TMP / 'marche.gpx'; f.write_text('<?xml version="1.0"?><gpx version="1.1" xmlns="http://www.topografix.com/GPX/1/1"><trk><name>Etna &amp; retour</name><trkseg>' + ''.join(f'<trkpt lat="{37.7 + i * 2e-6 + .01 * math.sin(i / 90):.6f}" lon="{15 + .01 * math.cos(i / 55):.6f}"><ele>1</ele></trkpt>' for i in range(20000)) + '</trkseg></trk></gpx>')
    t = Tel(nav, base); pg = t.pg; t.modifier('Catane'); pg.set_input_files('#gpx-in', str(f)); expect(pg.locator('#gpx-l')).to_contain_text('Etna & retour · 800 points'); assert len(t.lu('/etapes/e6')['traces'][0]['pts']) == 800
    pg.click('dialog button[value=annuler]'); expect(pg.locator('#leg-gpx')).to_be_visible()
    return t


# ---------- lancement ----------
def main():
    filtre = ' '.join(sys.argv[1:]).lower(); rates = 0
    srv = http.server.ThreadingHTTPServer(('127.0.0.1', 0), Site); threading.Thread(target=srv.serve_forever, daemon=True).start()
    base = f'http://127.0.0.1:{srv.server_port}/carnets-voyage/'
    with sync_playwright() as p:   # rien d'extérieur n'est appelé : les polices et la recherche de lieux sont simulées ou absentes
        nav = p.chromium.launch(executable_path=shutil.which('google-chrome') or shutil.which('chromium'), args=['--no-proxy-server', '--host-resolver-rules=MAP * ~NOTFOUND, EXCLUDE 127.0.0.1'])
        for titre, f in ESSAIS:
            if filtre not in titre.lower(): continue
            debut = time.time(); Site.dossier, Site.pannes, Site.recus = DEPOT, {}, []
            try:
                t = f(nav, base); assert not t or not t.erreurs, f'erreur dans la page : {t.erreurs}'; print(f'OK     {titre} ({time.time() - debut:.0f} s)', flush=True)
            except Exception: rates += 1; print(f'ECHEC  {titre}\n{traceback.format_exc(limit=-3)}', flush=True)
            for c in nav.contexts: c.close()
        nav.close()
    print(f'\n{rates} essai(s) en échec : ne pas mettre en ligne.' if rates else '\nTout est bon.'); sys.exit(1 if rates else 0)

if __name__ == '__main__': main()
