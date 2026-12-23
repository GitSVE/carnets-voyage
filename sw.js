/* Garde une copie complète de l'appli sur le téléphone : elle s'ouvre aussitôt, avec ou sans réseau.
   - Une version = un casier (cache). L'appli ne lit que le casier de la version en place.
   - Une nouvelle version se prépare dans un autre casier : les fichiers inchangés sont repris du téléphone, les autres sont téléchargés,
     et chacun est comparé à son empreinte. Une page d'erreur, un fichier coupé ou la page d'accueil d'un wifi ne passent donc pas.
   - Quand tout y est, elle remplace l'ancienne d'un coup et s'affiche à l'ouverture suivante. S'il manque un fichier, l'ancienne reste en place.
   VERSION et FICHIERS sont écrits par tests/version.py : ne pas les modifier à la main. */
const VERSION = '0.12.0-22c5573e';
const FICHIERS = {
  'index.html': 'c70d9b7cf28daa92f57707358ca1d7104a742218bfc446903c19caf704695407',
  'local-db.js': '3184f9a928bc3cbe20734f75d7dc6c1610dfaf2729200a186a67443434790bf1',
  'leaflet.js': 'db49d009c841f5ca34a888c96511ae936fd9f5533e90d8b2c4d57596f4e5641a',
  'leaflet.css': 'a7837102824184820dfa198d1ebcd109ff6d0ff9a2672a074b9a1b4d147d04c6',
  'terres.json': '9b9f584709c119d63fbadf484ce425260497697b7166be7a2fe360e8c0b171a8',
  'lignes.json': 'feb4adb0bbfcafb7cb17efb0988d98e482cd012af3b9260d741ddce9f8e6c219',
  'source-sans-3-latin.woff2': '19143dca075972bc84e3fd9eab7416dd40cc565dccb2435a044bdfabe060c7d5',
  'source-sans-3-latin-ext.woff2': 'a85a7459bdb3cdc1136751e151a506bae653fc29ada3ca86237477df6f1b59e6',
  'source-sans-3-vietnamese.woff2': 'a91edbcdcb4e0f97ca0558994918fd3e489356c0f63aa0bc54972b5e513b4a59',
  'jetbrains-mono-latin.woff2': '18be452724bfdc236c074ca94a249a7f41a86752c7d04ab258ce9ed5651f6a7e',
  'jetbrains-mono-latin-ext.woff2': '79bfdab9ba467e26eea4122e6f2567e188dd8a09a8c730d501fc487c4ab99c6e',
  'jetbrains-mono-vietnamese.woff2': '2288795da89dd97e648954b96e22b4501bd85dfc453264460b252f888b582ca2',
  'manifest.webmanifest': 'fb0ccf079f009701b3e870ec73b5ae83f21916827cf14ca286c9df9e873ad869',
  'icon-192.png': 'c472ba59f8a4120e096c1f21c990f025cb7b6eb430129d41ccbddb405ca290b8',
  'icon-512.png': 'b93c670e9cbe358456ea0291fe0fe23d816792fc9438767f1b88b55fee79a16f',
  'raccourci-notes.png': '82993610bf57cebf25123807245b6f06b1efdf06f966db7223c9715a17864aa0',
  'raccourci-photo.png': '5855ca045ab7282b714f5c4f200b859936c6a01455e1df557dbc588d7b4f7f14',
  'raccourci-convertir.png': 'ac55431ef6bb816cb128a98808caf689ac3b06136bd444af7228b4f76f1143f1',
  'raccourci-depense.png': 'd07af1946e09fb4cba7667d1b4d8ceccbf4b5d817a91e9ab1804fc3a08db821d',
};
const PREFIXE = 'carnets-voyage-', CASIER = PREFIXE + VERSION;   // plusieurs applis partagent gitsve.github.io : ne toucher qu'aux casiers de celle-ci
const DOSSIER = new URL('./', location);

const lire = (casier, nom) => caches.match(nom, { cacheName: casier, ignoreVary: true });
async function conforme(r, nom) {   // la copie du fichier si c'est exactement celui de cette version, sinon rien
  if (!r?.ok) return null;
  const octets = await r.arrayBuffer(), h = new Uint8Array(await crypto.subtle.digest('SHA-256', octets));
  if ([...h].map(x => x.toString(16).padStart(2, '0')).join('') !== FICHIERS[nom]) return null;
  return new Response(octets, { headers: { 'Content-Type': r.headers.get('Content-Type') || '' } });
}
async function obtenir(nom, anciens, signal) {
  if (await conforme(await lire(CASIER, nom), nom)) return;   // déjà reçu : la préparation avait été coupée
  let copie = null;
  for (const casier of anciens) if (copie = await conforme(await lire(casier, nom), nom)) break;
  for (const cache of ['no-cache', 'reload']) copie ||= await fetch(nom, { cache, signal }).then(r => conforme(r, nom)).catch(() => null);
  if (!copie) throw new Error('fichier non reçu : ' + nom);
  await (await caches.open(CASIER)).put(nom, copie);
}
let enCours = null;
const preparer = () => enCours ||= remplir().finally(() => { enCours = null; });
async function remplir() {
  const anciens = (await caches.keys()).filter(k => k.startsWith(PREFIXE) && k !== CASIER);
  const limite = AbortSignal.timeout(120000);   // réseau qui ne répond plus : abandonner, et reprendre à la prochaine ouverture là où on en était
  const manque = (await Promise.allSettled(Object.keys(FICHIERS).map(nom => obtenir(nom, anciens, limite)))).find(x => x.reason);
  if (manque) throw manque.reason;
}

self.addEventListener('install', e => e.waitUntil(preparer().then(() => self.skipWaiting())));
self.addEventListener('activate', e => e.waitUntil(caches.keys()
  .then(ks => Promise.all(ks.filter(k => k.startsWith(PREFIXE) && k !== CASIER).map(k => caches.delete(k))))
  .then(() => self.clients.claim())));
self.addEventListener('message', e => { if (e.data === 'version') e.ports[0]?.postMessage(VERSION.split('-')[0]); });

self.addEventListener('fetch', e => {
  const u = new URL(e.request.url);
  if (e.request.method !== 'GET' || u.origin !== DOSSIER.origin || !u.pathname.startsWith(DOSSIER.pathname)) return;
  const nom = u.pathname.slice(DOSSIER.pathname.length) || 'index.html';
  if (Object.hasOwn(FICHIERS, nom)) e.respondWith(servir(e, nom));   // le reste passe par le réseau, sans rien garder
});
async function servir(e, nom) {
  const copie = await Promise.race([lire(CASIER, nom).catch(() => null), new Promise(r => setTimeout(r, 8000))]);   // stockage bloqué : ne pas attendre sans fin
  if (copie) return copie;
  e.waitUntil(preparer().catch(() => {}));   // fichier effacé du téléphone : le remettre en place
  try { return await fetch(e.request); }
  catch (x) {
    if (e.request.mode !== 'navigate') throw x;
    return new Response('<!DOCTYPE html><html lang="fr"><meta charset="utf-8"><meta name="viewport" content="width=device-width"><title>Carnets de voyage</title><body style="font:17px/1.5 system-ui,sans-serif;margin:15vh 24px"><h1>Pas de réseau</h1><p>La copie de l\'appli est illisible ou absente sur ce téléphone. Fermez l\'appli, puis rouvrez-la avec du réseau. Vos voyages ne sont pas touchés.</p>', { status: 503, headers: { 'Content-Type': 'text/html; charset=utf-8' } });
  }
}
