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
        self.pg.goto(self.base + '#v-' + id); self.vue('liste'); self.pg.locator('li.et').first.wait_for()
    def copie(self): return self.pg.evaluate('async () => Object.fromEntries(await Promise.all((await caches.keys()).map(async k => [k, (await (await caches.open(k)).keys()).length])))')
    def copie_prete(self): self.accueil(); expect(self.pg.locator('#version')).to_have_text(f'Version {VERSION_APPLI}, prête hors ligne')
    def onglet(self, nom): self.pg.click(f'[data-o={nom}]')
    def vue(self, nom, pg=None):   # bascule Carte / Liste de l'itinéraire
        pg = pg or self.pg; pg.locator('.tabs').wait_for(); b = pg.locator(f'[data-v={nom}]')
        if b.count() and b.get_attribute('aria-pressed') != 'true': b.click()
    def carte(self): self.vue('carte'); expect(self.pg.locator('#carte .pt').first).to_be_visible(); expect(self.pg.locator('#carte .leaflet-fond-pane path').first).to_be_attached()
    def etape(self, nom): self.vue('liste'); return self.pg.locator('li.et', has_text=nom)
    def modifier(self, nom): self.etape(nom).locator('.num').first.click(); self.pg.click('dialog.feuille [data-a=etape]')
    def menu(self, action, pg=None): pg = pg or self.pg; pg.click('[data-a=menu-voyage]'); pg.click(f'dialog.feuille [data-a={action}]')
    def champ(self, etape, k, pg=None):   # texte d'un jour (j0, j1…, d) ou hébergement (h) : déplie l'étape, touche le texte, rend le champ
        pg = pg or self.pg; li = pg.locator(f'li.et[data-id={etape}]'); li.wait_for()
        if not li.locator('.acts').count(): li.locator('.plus').click()
        li.locator(f'[data-a=txt][data-k={k}]').click(); t = li.locator(f'textarea[data-k={k}]'); expect(t).to_be_focused(); return t
    def nouvelle_etape(self): self.vue('liste'); self.pg.click('button[data-a=etape].pri')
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
    noms = [r['short_name'] for r in json.loads((DEPOT / 'manifest.webmanifest').read_text())['shortcuts']]; assert noms == ['+ Dépense', 'Convertisseur', 'Créer une note'], noms   # 3 au plus : Android en affiche 4, dont celui des paramètres du site

@essai('Créer un voyage, une étape et une dépense, puis rouvrir l\'appli')
def _(nav, base):
    t = Tel(nav, base, donnees=False); pg = t.pg
    pg.click('[data-a=nouveau-voyage]'); pg.fill('dialog [name=titre]', 'Week-end'); pg.click('dialog button.pri[value=ok]')
    pg.click('button[data-a=etape].pri'); pg.fill('dialog [name=nom]', 'Turin'); pg.fill('dialog [name=debut]', '2030-06-01'); pg.fill('dialog [name=lat]', '45,07'); pg.fill('dialog [name=lon]', '7,68'); pg.click('dialog button.pri[value=ok]'); expect(t.etape('Turin')).to_be_visible()
    pg.reload(); expect(t.etape('Turin')).to_be_visible(); t.vue('carte'); expect(pg.locator('#carte .pt')).to_have_count(1); expect(pg.locator('#app')).not_to_contain_text('Départ'); t.onglet('bilan'); expect(pg.locator('.dates-v')).to_contain_text('1/6 → 2/6/2030')
    return t

@essai('Une étape sans lieu ne vide pas la carte (v0.9.1)')
def _(nav, base):
    t = Tel(nav, base); pg = t.pg; t.carte(); n = pg.locator('#carte .pt').count()
    t.nouvelle_etape(); pg.fill('dialog [name=nom]', 'Lieu inconnu'); pg.click('dialog button.pri[value=ok]')
    expect(t.etape('Lieu inconnu')).to_contain_text('Pas encore placée'); t.vue('carte'); expect(pg.locator('#carte .pt')).to_have_count(n); expect(pg.locator('.flot')).to_have_count(1)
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
    assert n2 < n1 + 200 and m2 < m1 * 1.1, f'la mémoire grossit : {m1:.0f} Mo puis {m2:.0f} Mo, {n1:.0f} éléments puis {n2:.0f}'
    return t

@essai('Le carnet s\'enregistre pendant la frappe et avec le bouton Retour (v0.9.1, v0.9.2)')
def _(nav, base):
    t = Tel(nav, base); pg = t.pg
    t.champ('e3', 'j0').press_sequentially('Marché de Ballarò'); attendre(lambda: t.lu('/etapes/e3')['jours'] == ['Marché de Ballarò'], 'texte non enregistré pendant la frappe')
    t.champ('e4', 'j0').press_sequentially('Plage'); pg.go_back(); expect(pg.locator('h1')).to_have_text('Mes voyages'); attendre(lambda: t.lu('/etapes/e4')['jours'] == ['Plage'], 'texte perdu avec le bouton Retour')
    return t

@essai('La touche Entrée enregistre dans toutes les fenêtres (v0.9.2)')
def _(nav, base):
    t = Tel(nav, base); pg = t.pg
    def saisir(champ, valeur, controle, quoi):
        pg.fill(f'dialog [name={champ}]', valeur); pg.press(f'dialog [name={champ}]', 'Enter'); expect(t.fenetre()).to_have_count(0); attendre(controle, f'{quoi} : la touche Entrée n\'enregistre pas')
    t.nouvelle_etape(); expect(pg.locator('dialog [name=nom]')).to_be_focused(); saisir('nom', 'Naples', lambda: any(x.get('nom') == 'Naples' for x in t.base_locale().values()), 'nouvelle étape')
    t.modifier('Catane'); saisir('nuits', '3', lambda: t.lu('/etapes/e6')['nuits'] == 3, 'étape')
    t.etape('Lipari').locator('.plus').click(); pg.locator('[data-a=act-modif]').first.click(); saisir('nom', 'Stromboli', lambda: t.lu('/etapes/e5')['activites'][0]['nom'] == 'Stromboli', 'activité')
    t.menu('modif-voyage'); saisir('titre', 'Italie du Sud', lambda: t.lu('')['titre'] == 'Italie du Sud', 'voyage')
    t.onglet('depenses'); pg.click('button[data-a=depense].pri'); pg.fill('dialog [name=montant]', '12,5'); saisir('note', 'Glace', lambda: len(t.lu('')['depenses']) == 2, 'nouvelle dépense')
    pg.locator('ul.deps li', has_text='Pizza').click(); saisir('note', 'Pizzeria', lambda: any(d['note'] == 'Pizzeria' for d in t.lu('')['depenses']), 'dépense')
    t.onglet('docs'); pg.click('[data-a=doc-menu]'); pg.click('dialog.feuille [data-a=doc-renommer]'); saisir('nom', 'vol.pdf', lambda: t.lu('/docs/b1')['nom'] == 'vol.pdf', 'document')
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
    pg.goto(base + '#'); pg.click('a.card'); t.carte(); expect(pg.locator('.bandeau')).to_have_count(0); pg.locator('#carte').click(position=dict(x=60, y=200)); pg.wait_for_timeout(300); expect(t.fenetre()).to_have_count(0)
    return t

@essai('Recherche de lieu : résultat, mention OpenStreetMap, service muet (v0.9.2)')
def _(nav, base):
    t = Tel(nav, base, service_workers='block'); pg = t.pg; muet, attente = [], []
    def repondre(r):
        attente.append(r) if muet else r.fulfill(status=200, headers={'access-control-allow-origin': '*'}, content_type='application/json', body=json.dumps([dict(lat='40.85', lon='14.27', display_name='Naples, Italie')]))
    pg.route('https://nominatim.openstreetmap.org/**', repondre); t.nouvelle_etape(); expect(t.fenetre()).to_contain_text('© OpenStreetMap')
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
    t.onglet('bilan'); t.menu('suppr-voyage'); pg.click('dialog button[value=oui]'); expect(pg.locator('#toast')).to_have_text('Voyage supprimé', timeout=60000); assert not t.base_locale() and not t.base_locale('fichiers'), 'restes après suppression'
    return t

@essai('Deux fenêtres ouvertes : rien ne s\'efface (v0.9.3)')
def _(nav, base):
    t = Tel(nav, base); A = t.pg; t.onglet('depenses'); A.click('button[data-a=depense].pri'); A.fill('dialog [name=montant]', '1')
    B = t.cx.new_page(); B.set_default_timeout(15000); B.goto(base + '#v-essai'); t.depense(2, B); A.bring_to_front(); A.click('dialog button.pri[value=ok]'); expect(t.fenetre()).to_have_count(0); t.depense(3)
    assert t.montants() == [1, 2, 3, 600], f'dépenses perdues : {t.montants()}'; expect(B.locator('ul.deps li')).to_have_count(4)
    for pg in (A, B): pg.click('[data-o=itin]'); t.vue('liste', pg)
    t.champ('e3', 'j0', A).fill('Vu par A'); t.champ('e3', 'j1', B).fill('Vu par B'); attendre(lambda: t.lu('/etapes/e3')['jours'] == ['Vu par A', 'Vu par B'], 'un texte du carnet a été effacé')
    A.locator('#vhead h1').click(); expect(A.locator('.jx[data-j="1"] .txt')).to_have_text('Vu par B')
    t.menu('suppr-voyage', B); B.click('dialog button[value=oui]'); expect(A.locator('h1')).to_have_text('Mes voyages'); expect(A.locator('#toast')).to_contain_text('autre fenêtre')
    return t

@essai('Texte tapé juste avant de fermer ou de recharger la page (v0.9.3)')
def _(nav, base):
    t = Tel(nav, base); pg = t.pg; t.champ('e3', 'j0').press_sequentially('Dernier mot'); pg.reload(); pg.locator('#vhead').wait_for()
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
    t.menu('lecture'); expect(pg.locator('.lecture article')).to_have_count(7)
    for o in ('depenses', 'docs', 'bilan', 'itin'): t.onglet(o)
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
    pg.click('dialog button[value=annuler]'); t.carte(); expect(pg.locator('#leg-gpx')).to_be_visible()
    return t


GLISSER = """async ([sel, vers]) => {   // glisse une poignée au doigt jusqu'au milieu d'une autre ligne
  const p = document.querySelector(sel), r = p.getBoundingClientRect(), q = document.querySelector(vers).getBoundingClientRect(), pause = () => new Promise(x => setTimeout(x, 60));
  const ev = (t, y) => p.dispatchEvent(new PointerEvent(t, { bubbles: true, cancelable: true, pointerId: 7, clientX: r.x + 5, clientY: y })); const y0 = r.y + r.height / 2, y1 = q.y + q.height / 2;
  ev('pointerdown', y0); await pause(); for (let i = 1; i <= 6; i++) { ev('pointermove', y0 + (y1 - y0) * i / 6); await pause(); } ev('pointerup', y1); }"""

@essai('Réordonner les étapes et les activités avec la poignée (v0.10.0)')
def _(nav, base):
    t = Tel(nav, base); pg = t.pg; noms = lambda: [x for x in pg.locator('li.et .l1 b').all_text_contents()]; tire = lambda i: f'.tire[data-id={i}]:not([data-act])'
    pg.evaluate(GLISSER, [tire('e4'), tire('e2')]); attendre(lambda: noms()[:4] == ['Rome', 'Cefalù', 'Train de nuit', 'Palerme'], f'montée : {noms()}'); expect(t.etape('Cefalù')).to_contain_text('3/5'); expect(t.fenetre()).to_have_count(0)
    pg.evaluate(GLISSER, [tire('e1'), tire('e3')]); attendre(lambda: noms()[:4] == ['Cefalù', 'Train de nuit', 'Palerme', 'Rome'], f'descente : {noms()}')
    pg.focus(tire('e4')); pg.keyboard.press('ArrowDown'); attendre(lambda: noms()[0] == 'Train de nuit', 'flèche du clavier sans effet'); avant = noms(); pg.reload(); t.vue('liste'); pg.locator('li.et').first.wait_for(); assert noms() == avant, 'ordre perdu'
    t.restaurer(voyage(etapes=[dict(x, ordre=1) for x in voyage()['etapes']]), choix='ecraser'); t.ouvrir(); n = noms(); pg.evaluate(GLISSER, [f'li.et:nth-child(3) .tire', 'li.et:nth-child(1) .tire']); attendre(lambda: noms()[0] == n[2], 'rangs en double : ordre non changé')
    v = voyage(); v['etapes'][4]['activites'][1]['j'] = 0; t.restaurer(v, choix='ecraser'); t.ouvrir(); t.etape('Lipari').locator('.plus').click(); pg.evaluate(GLISSER, ['[data-act=a2].tire', '[data-act=a1].tire']); attendre(lambda: [a['id'] for a in t.lu('/etapes/e5')['activites']] == ['a2', 'a1'], 'activités non déplacées')
    return t

@essai('Encarts : le menu d\'édition ne déplace ni ne réduit le cadre 9:16 (v0.10.0)')
def _(nav, base):
    for h in (600, 740, 844):
        t = Tel(nav, base, viewport=dict(width=390, height=h)); pg = t.pg; t.carte(); pg.wait_for_timeout(500)
        cadre = lambda: pg.evaluate("() => { const r = document.querySelector('#calque').getBoundingClientRect(), b = document.querySelector('#bandeau').getBoundingClientRect(); return [[r.x, r.y, r.width, r.height].map(Math.round), b.height && Math.round(r.bottom - b.top)]; }")
        for plein in (False, True):
            if plein: pg.locator('.btn-plein').first.click(); pg.wait_for_timeout(400)
            avant = cadre()[0]; assert abs(avant[2] / avant[3] - 9 / 16) < .005, avant
            pg.click('button[title^="Mise en page"]'); pg.wait_for_timeout(300); apres = cadre(); assert apres[0] == avant and apres[1] <= 0, f'écran {h}, plein {plein} : {avant} puis {apres}'
            pg.locator('.flot-o button[data-f=zone]').first.dispatch_event('pointerdown'); pg.wait_for_timeout(300); expect(pg.locator('[data-a=mep-zone-ok]')).to_be_visible(); apres = cadre(); assert apres[0] == avant and apres[1] <= 0, f'zone : {apres}'
            pg.click('[data-a=mep-zone-annuler]'); pg.click('[data-a=mep-annuler]'); pg.wait_for_timeout(300)
        if h != 844: t.cx.close()
    return t

@essai('Dépenses : une ligne chacune, filtres, équivalent en euros ; documents : recherche (v0.10.0)')
def _(nav, base):
    dep = [dict(id=f'd{i}', montant=600, devise='LOC', cat=c, payeur=p, note='Un libellé vraiment très long pour cette dépense du soir', cree=i) for i, (c, p) in enumerate([('Repas', 0), ('Repas', 1), ('Vol', 0)])]
    t = Tel(nav, base, donnees=False); pg = t.pg; t.restaurer(voyage(depenses=dep, docs=[dict(voyage()['docs'][0], id=f'b{i}', nom=n) for i, n in enumerate(['Réservation hôtel.pdf', 'Billet.pdf'])])); t.ouvrir(); t.onglet('depenses'); L = pg.locator('ul.deps li'); expect(L).to_have_count(3)
    assert all(L.nth(i).bounding_box()['height'] < 50 for i in range(3)) and pg.evaluate('document.documentElement.scrollWidth') <= 390, 'dépense sur plusieurs lignes'
    pg.click('[data-t=cat][data-v=Repas]'); expect(L).to_have_count(2); expect(pg.locator('.compte')).to_contain_text('20,00 €'); pg.click('[data-t=payeur][data-v="1"]'); expect(L).to_have_count(1); pg.click('[data-t=cat][data-v=Vol]'); expect(L).to_have_count(0); pg.click('[data-t=cat][data-v=Vol]'); pg.click('[data-t=payeur][data-v="1"]'); expect(L).to_have_count(3)
    pg.click('button[data-a=depense].pri'); pg.fill('dialog [name=montant]', '1 450,5'); expect(pg.locator('#equiv')).to_have_text(re.compile(r'= 24,18')); pg.check('dialog [name=devise][value=EUR]'); expect(pg.locator('#equiv')).to_contain_text('PHP'); pg.check('dialog [name=cat][value=Transport]'); pg.check('dialog [name=payeur][value="1"]'); pg.click('dialog button.pri[value=ok]'); expect(L).to_have_count(4)
    x = max(t.lu('')['depenses'], key=lambda d: d['cree']); assert (x['montant'], x['devise'], x['cat'], x['payeur']) == (1450.5, 'EUR', 'Transport', 1), x
    t.onglet('docs'); pg.fill('#doc-q', 'hotel reser'); expect(pg.locator('.docs li:visible')).to_have_count(1); pg.fill('#doc-q', 'zzz'); expect(pg.locator('#doc-rien')).to_be_visible(); return t

@essai('Étape du jour, dates seulement dans le Bilan, placement et retour à la liste (v0.10.0)')
def _(nav, base):
    import datetime
    d = datetime.date.today() - datetime.timedelta(days=4); f = lambda x: f'{x.day}/{x.month}'; v = voyage(depart=d.isoformat(), titre='Italie (3/5 – 28/5/2026)'); v['etapes'][0].update(hebergement='Hôtel', jours=['a', 'b'], depart='c')
    t = Tel(nav, base, donnees=False); pg = t.pg; t.restaurer(v); expect(pg.locator('a.card b')).to_have_text('Italie'); t.ouvrir(); expect(pg.locator('li.auj b')).to_have_text('Palerme'); expect(pg.locator('h1')).to_have_text('Italie')
    expect(pg.locator('li.et:has(.acts) b').first).to_have_text('Palerme'); t.champ('e3', 'j1')
    pg.keyboard.type('Ici'); t.onglet('bilan'); attendre(lambda: t.lu('/etapes/e3')['jours'] == ['', 'Ici'], 'note du jour perdue'); expect(pg.locator('.dates-v')).to_contain_text(f(d)); assert t.lu('')['titre'] == 'Italie (3/5 – 28/5/2026)', 'titre enregistré modifié'
    t.onglet('itin'); t.modifier('Catane'); pg.click('dialog button[value=placer]'); pg.locator('#carte').click(position=dict(x=150, y=300)); expect(t.fenetre()).to_contain_text('Modifier l\'étape'); expect(pg.locator('[data-v=liste]')).to_have_attribute('aria-pressed', 'true'); pg.click('dialog button[value=annuler]')
    t.etape('Lipari').locator('.num').click(); pg.click('dialog.feuille [data-a=voir-carte]'); t.carte(); return t

@essai('Encarts : aucun nom sur un autre, même masqué sur la grande carte ; noms sans les nuits (v0.10.1)')
def _(nav, base):
    L = [('Rizières', 16.9130, 121.0570), ('Cascade', 16.9560, 121.0980), ('Village', 16.9750, 121.1250), ('Grottes', 17.0840, 120.9010), ('Port', 14.5995, 120.9842)]
    v = voyage(encarts=[dict(id='c1', titre='Montagne', de='e1', a='e4')], etapes=[dict(id=f'e{i}', ordre=i, nom=x, lat=a, lon=o, nuits=2, arrivee='terre', transit=False, quoi='', etiquette='aucune' if i in (2, 3) else 'gauche', hebergement='', jours=[], depart='') for i, (x, a, o) in enumerate(L, 1)])
    t = Tel(nav, base, donnees=False); pg = t.pg; t.restaurer(v); t.ouvrir(); t.carte(); pg.wait_for_timeout(500)
    noms = pg.evaluate("() => [...document.querySelectorAll('.flot .lbl')].filter(e => getComputedStyle(e).visibility !== 'hidden').map(e => { const g = document.createRange(); g.selectNodeContents(e); const r = g.getBoundingClientRect(); return [e.textContent, r.left, r.right, r.top + 3, r.bottom - 3]; })")
    assert len(noms) == 4 and not any('· 2' in x[0].replace('\xa0', ' ')[4:] for x in noms), noms
    genes = [(a[0], b[0]) for i, a in enumerate(noms) for b in noms[i + 1:] if min(a[2], b[2]) - max(a[1], b[1]) > 1 and min(a[4], b[4]) - max(a[3], b[3]) > 1]; assert not genes, f'noms superposés : {genes}'
    return t

@essai('Étape dépliée : flèche toujours là, une seule à la fois, jours complets, lecture, fenêtre d\'activité (v0.15.0)')
def _(nav, base):
    v = voyage(); v['etapes'][2]['jours'] = ['', '', '', 'Ancien jour']; t = Tel(nav, base, donnees=False); pg = t.pg; t.restaurer(v); t.ouvrir(); expect(pg.locator('.acts')).to_have_count(0); expect(pg.locator('.plus')).to_have_count(8); expect(pg.locator('[data-o=carnet]')).to_have_count(0)
    t.etape('Lipari').locator('.plus').click(); t.etape('Palerme').locator('.plus').click(); expect(pg.locator('.acts')).to_have_count(1); expect(pg.locator('.jx')).to_have_count(4); expect(pg.locator('.jx').last).to_contain_text('Ancien jour')
    t.champ('e3', 'h').fill('Hôtel'); t.champ('e3', 'd').fill('Bus à 8 h'); pg.locator('.jx[data-j="1"] [data-a=act-ajout]').click()   # quitter un texte en touchant un bouton : le bouton répond et le texte reste
    expect(pg.locator('dialog [name=j]')).to_have_value('1'); expect(t.fenetre()).to_contain_text('© OpenStreetMap'); expect(t.fenetre()).not_to_contain_text('demande du réseau'); hauts = pg.locator('.duo button').evaluate_all('l => l.map(b => b.offsetTop)'); assert len(hauts) == 2 and hauts[0] == hauts[1], hauts
    pg.fill('dialog [name=nom]', 'Musée'); pg.click('dialog button.pri[value=ok]'); expect(pg.locator('.jx[data-j="1"]')).to_contain_text('Musée'); e = t.lu('/etapes/e3'); assert (e['hebergement'], e['depart'], e['activites'][0]['j'], e['jours'][3]) == ('Hôtel', 'Bus à 8 h', 1, 'Ancien jour'), e
    t.menu('lecture'); expect(pg.locator('.lecture')).to_contain_text('Bus à 8 h'); pg.click('#carnet [data-a=lecture]'); expect(pg.locator('#book')).to_be_visible(); assert pg.evaluate('document.documentElement.scrollWidth') <= 390 and not t.erreurs, t.erreurs
    return t

@essai('Urgence et contacts : saisie, appel, WhatsApp, sauvegarde, hors ligne (v0.11.0)')
def _(nav, base):
    t = Tel(nav, base); pg = t.pg; t.menu('urgence'); expect(pg.locator('.manque')).to_have_count(4)
    def saisir(nom, tel, note=''): pg.fill('dialog [name=nom]', nom); pg.fill('dialog [name=tel]', tel); pg.fill('dialog [name=note]', note); pg.click('dialog button.pri[value=ok]'); expect(pg.locator('.ctc', has_text=nom)).to_be_visible()
    pg.click('.manque [data-type=carte]'); expect(pg.locator('#ctc-aide')).to_contain_text('jamais le numéro de la carte'); saisir('Banque <b>', '+33 1 00 00 00 00'); expect(pg.locator('.manque')).to_have_count(3); expect(pg.locator('.ctc a[href^="https://wa.me"]')).to_have_count(0)
    pg.click('.manque [data-type=secours]'); saisir('Secours', '112'); pg.click('.tete-f button')
    t.menu('contacts'); expect(pg.locator('.ctc')).to_have_count(0); pg.click('dialog button.pri[data-a=contact]'); saisir('Marco', '+39 (0)90 000 0000', 'Bateau'); pg.click('dialog button.pri[data-a=contact]'); saisir('Anna', '0039 90 000 0001'); pg.click('dialog button.pri[data-a=contact]'); saisir('Sans indicatif', '090 000 0002')
    assert pg.locator('.ctc a').evaluate_all('l => l.map(a => a.getAttribute("href"))') == ['tel:003990 0000001'.replace(' ', ''), 'https://wa.me/39900000001', 'tel:+39900000000', 'https://wa.me/39900000000', 'tel:0900000002']
    pg.locator('.ctc', has_text='Sans indicatif').locator('[data-a=contact]').click(); pg.click('dialog button[value=suppr]'); pg.click('dialog button[value=oui]'); expect(pg.locator('.ctc')).to_have_count(2); assert pg.evaluate('document.documentElement.scrollWidth') <= 390
    t.accueil()
    with pg.expect_download() as d: pg.click('[data-a=sauver]')
    f = TMP / 'contacts.json'; d.value.save_as(f); u = Tel(nav, base, donnees=False); u.restaurer(fichier=f); assert u.lu('')['contacts'] == t.lu('')['contacts'] and len(t.lu('')['contacts']) == 4, 'contacts différents après restauration'
    u.copie_prete(); u.cx.set_offline(True); u.accueil(); u.pg.click('a.card'); u.menu('urgence'); expect(u.pg.locator('.ctc')).to_have_count(2); assert not t.erreurs, t.erreurs
    return u

@essai('Notes du jour et photos : saisie, zoom, sauvegarde, raccourcis, suppression de l\'étape (v0.12.0)')
def _(nav, base):
    import datetime
    d = datetime.date.today() - datetime.timedelta(days=4); t = Tel(nav, base, donnees=False); pg = t.pg; t.restaurer(voyage(depart=d.isoformat())); photo = TMP / 'photo.png'
    x = t.cx.new_page(); x.set_viewport_size(dict(width=600, height=900)); x.set_content('<h1>Prix</h1>'); x.screenshot(path=str(photo), scale='css'); x.close()
    t.ouvrir(); t.menu('notes-jour'); expect(pg.locator('.jnav')).to_contain_text('Palerme'); pg.fill('[data-note]', 'Portail 12'); pg.set_input_files('.prise input[multiple]', [str(photo), str(photo)]); expect(pg.locator('.vigns img')).to_have_count(2); expect(pg.locator('[data-note]')).to_have_value('Portail 12')
    pg.locator('.vigns button').first.click(); expect(pg.locator('#visio img')).to_be_visible(); pg.click('[data-a=photo-suppr]'); pg.click('[data-a=photo-suppr]'); expect(pg.locator('.vigns img')).to_have_count(1)
    pg.fill('[data-note]', 'Portail 34'); pg.reload(); attendre(lambda: t.lu('/etapes/e3').get('notes') == {'j1': 'Portail 34'}, 'note perdue en rechargeant'); pg.locator('#vhead').wait_for(); t.onglet('docs'); expect(pg.locator('.docs li')).to_have_count(1)
    t.accueil()
    with pg.expect_download() as x: pg.click('[data-a=sauver]')
    f = TMP / 'notes.json'; x.value.save_as(f); u = Tel(nav, base, donnees=False); u.restaurer(fichier=f); sans = lambda o: {k: {c: v for c, v in d.items() if c not in ('asset', 'vignette')} for k, d in o.items()}; assert sans(u.base_locale()) == sans(t.base_locale()), 'notes différentes après restauration'
    pg = u.pg; u.copie_prete(); u.cx.set_offline(True); pg.goto(base + '?action=notes'); expect(pg.locator('[data-note]')).to_have_value('Portail 34'); expect(pg.locator('.vigns img')).to_have_count(1); pg.locator('.vigns button').click(); attendre(lambda: pg.evaluate("document.querySelector('#visio img').naturalWidth") == 600, 'photo illisible hors ligne')
    pg.goto('about:blank'); pg.goto(base + '?action=photo'); pg.set_input_files('.prise.geant input', str(photo)); expect(pg.locator('.vigns img')).to_have_count(2); pg.click('.tete-f button')
    u.modifier('Palerme'); pg.click('dialog button[value=suppr]'); pg.click('dialog button[value=oui]'); attendre(lambda: len(u.base_locale('fichiers')) == 1, 'photos orphelines'); assert not t.erreurs, t.erreurs
    return u

@essai('Taux du jour et convertisseur : dépenses figées, table, repères, hors ligne (v0.12.0)')
def _(nav, base):
    import datetime
    taux = [64]; t = Tel(nav, base, donnees=False); pg = t.pg; pg.route('https://open.er-api.com/**', lambda r: r.fulfill(status=200, headers={'access-control-allow-origin': '*'}, content_type='application/json', body=json.dumps(dict(rates=dict(PHP=taux[0], USD=1.16)))) if taux[0] else r.abort())
    t.restaurer(voyage(depart=(datetime.date.today() - datetime.timedelta(days=3)).isoformat())); t.ouvrir(); attendre(lambda: t.lu('')['taux'] == 64, 'taux du jour non repris'); assert t.lu('')['depenses'][0]['taux'] == 60; t.onglet('depenses'); expect(pg.locator('.bilan-dep b').first).to_have_text(re.compile('10,00')); t.depense(640); attendre(lambda: [d['taux'] for d in t.lu('')['depenses']] == [60, 64], 'taux de la dépense'); expect(pg.locator('.bilan-dep b').first).to_have_text(re.compile('20,00'))
    t.menu('convertir'); pg.fill('#cv-in', '850'); expect(pg.locator('#cv-res')).to_have_text(re.compile('13,28')); expect(pg.locator('#cv-bon')).to_contain_text('62,72'); expect(pg.locator('#cv-table tr')).to_have_count(7)
    taux[0] = 70; pg.click('[data-a=cv-maj]'); expect(pg.locator('#cv-res')).to_have_text(re.compile('12,14')); expect(pg.locator('#cv-bon')).to_contain_text('68,60'); expect(pg.locator('#cv-table')).to_contain_text('7,14'); taux[0] = 0; pg.click('[data-a=cv-maj]'); expect(pg.locator('#toast')).to_contain_text('dernier taux connu'); assert t.lu('')['taux'] == 70
    pg.click('[data-a=cv-montants]'); pg.fill('[name=plus]', '350'); pg.click('dialog button.pri[value=ok]'); expect(pg.locator('#cv-table')).to_contain_text('5,00'); pg.click('.tete-f button'); assert pg.evaluate('document.documentElement.scrollWidth') <= 390
    taux[0] = 1; t.menu('dep-regles'); pg.fill('[name=devise]', 'USD'); expect(pg.locator('[name=taux]')).to_have_value('1,16'); pg.click('dialog button[value=annuler]'); t.copie_prete(); t.cx.set_offline(True); pg.goto(base + '?action=convertir'); expect(pg.locator('#cv-taux')).to_contain_text('70,00'); return t

@essai('Page à partager : contenu choisi, rien de privé, hors ligne, sans script (v0.13.0)')
def _(nav, base):
    import datetime
    d = datetime.date.today() - datetime.timedelta(days=3); v = voyage(depart=d.isoformat(), contacts=[dict(id='c', type='guide', nom='GUIDEPRIVE', tel='+33 1')]); t = Tel(nav, base, donnees=False); pg = t.pg; t.restaurer(v)
    t.ouvrir(); etapes = [e for e in t.base_locale() if '/etapes/' in e]
    pg.evaluate("""async () => { const db = await claude.use('db'), c = 'voyages/' + location.hash.slice(3) + '/etapes', s = await db.collection(c).orderBy('ordre').get(), i = s.docs.map(d => d.id);
      await db.doc(c + '/' + i[0]).update({ quoi: 'Repos · 3 : <b>marché</b>', hebergement: 'Hotel Bleu, 12 RUEPRIVEE', notes: { j0: 'CODEPRIVE' }, jours: ['RECITPRIVE'], activites: [{ id: 'a', nom: 'Temple', j: 0, fait: true }, { id: 'b', nom: 'PASFAITE', j: 0, fait: false }] }); }""")
    t.cx.set_offline(True); t.menu('page-apercu'); expect(pg.locator('.alerte')).to_contain_text('non cochée')
    with pg.expect_download() as x: pg.click('[data-a=page-enregistrer]')
    f = TMP / 'page.html'; x.value.save_as(f); h = f.read_text()
    for mot in ('Le 3 : &lt;b&gt;marché', 'Hébergement : Hotel Bleu<', 'Temple', '<svg'): assert mot in h, mot
    for mot in ('PRIVE', 'PASFAITE', '<script', 'http://', 'https://'): assert mot not in h, mot
    assert x.value.suggested_filename.endswith('-voyage.html'); p = t.cx.new_page(); p.goto(f.as_uri()); assert p.evaluate('document.documentElement.scrollWidth <= innerWidth'); n = p.locator('ol > li').count(); assert 0 < n < len(etapes), f'étapes à venir non écartées : {n} sur {len(etapes)}'; p.close(); return t

@essai('Couleur, nom du voyage, date dans la 1re étape, voyage fini reconnu à ses dates (v0.14.0)')
def _(nav, base):
    import datetime
    jour = lambda n: (datetime.date.today() + datetime.timedelta(days=n)).isoformat(); fini = voyage(id='fini', titre='Fini', depart=jour(-13), statut='en cours'); cours = voyage(depart=jour(-20), statut='terminé'); cours['etapes'][7]['nuits'] = 15
    t = Tel(nav, base, donnees=False); pg = t.pg; t.restaurer(fini, cours); t.accueil(); expect(pg.locator('a.card')).to_have_count(2); expect(pg.locator('.cards')).not_to_contain_text('en cours')
    accent = lambda: pg.evaluate("getComputedStyle(document.documentElement).getPropertyValue('--accent')"); barre = lambda: pg.get_attribute('meta[name=theme-color]', 'content')
    pg.click('#b-menu'); expect(pg.locator('.pastilles button')).to_have_count(20); assert pg.evaluate("document.querySelector('dialog').scrollWidth <= innerWidth"); pg.click('[data-couleur=lavande]'); expect(pg.locator('[data-couleur=lavande]')).to_have_attribute('aria-pressed', 'true'); pg.click('dialog [data-a=fermer]')
    t.accueil(); assert '#a79cec' in accent() and barre() == '#6958cf', (accent(), barre())
    pg.click('#b-conv'); expect(pg.locator('#cv-in')).to_be_visible(); assert pg.url.endswith('#v-essai'), f'convertisseur ouvert sur le voyage fini : {pg.url}'; pg.click('.tete-f button'); expect(pg.locator('#b-conv')).to_be_hidden()
    pg.goto(base + '#v-fini'); expect(pg.locator('[data-v=carte]')).to_have_attribute('aria-pressed', 'true'); expect(pg.locator('#carte')).to_be_visible()
    t.ouvrir(); t.menu('modif-voyage'); expect(pg.locator('dialog input')).to_have_count(1); pg.fill('dialog [name=titre]', 'Sicile'); pg.click('dialog button.pri[value=ok]'); expect(pg.locator('#vhead h1')).to_have_text('Sicile')
    t.modifier('Palerme'); expect(pg.locator('dialog [name=debut]')).to_have_count(0); pg.click('dialog button[value=annuler]')
    pg.locator('li.et .num').first.click(); pg.click('dialog.feuille [data-a=etape]'); pg.fill('dialog [name=debut]', '2031-03-01'); pg.click('dialog button.pri[value=ok]'); expect(t.etape('Palerme')).to_contain_text('4–5/3'); assert t.lu('')['depart'] == '2031-03-01'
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
