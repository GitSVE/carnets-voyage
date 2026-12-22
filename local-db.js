/* Stockage local de l'app hors de Claude.
   Reproduit la petite partie de l'API utilisée par l'app (doc, collection, onSnapshot, get, orderBy)
   au-dessus de IndexedDB, avec un cache mémoire. Tout reste sur le téléphone.
   Plusieurs fenêtres peuvent être ouvertes (appli installée, raccourci, Chrome) et partagent ce stockage :
   chaque modification part donc de la dernière version enregistrée, et prévient les autres fenêtres. */
window.CARNETS_LOCAL = true;
(() => {
  const NOM_BASE = 'carnets-voyage', MAGASIN = 'docs', FICHIERS = 'fichiers';
  let mem = new Map();          // chemin -> données
  const ecouteurs = new Set();  // { col, ordre, cb }
  let pret = null, idb = null, ouverture = null;

  function ouvrir() {
    return new Promise((res, rej) => {
      const r = indexedDB.open(NOM_BASE, 2), t = setTimeout(() => rej(new Error('Le stockage ne répond pas')), 8000);
      r.onupgradeneeded = () => {
        const b = r.result;
        if (!b.objectStoreNames.contains(MAGASIN)) b.createObjectStore(MAGASIN);
        if (!b.objectStoreNames.contains(FICHIERS)) b.createObjectStore(FICHIERS);
      };
      r.onsuccess = () => { clearTimeout(t); res(r.result); };
      r.onerror = () => { clearTimeout(t); rej(r.error); };
    });
  }
  function connexion() {   // si le système ferme la base (veille, manque de place), elle est rouverte à la prochaine écriture
    return ouverture ||= ouvrir().then(b => {
      b.onclose = b.onversionchange = () => { b.close(); if (idb === b) idb = null; };
      return idb = b;
    }).finally(() => { ouverture = null; });
  }
  async function transaction(magasin, mode) {
    for (let essai = 0; ; essai++) {
      const b = idb || await connexion();
      try { return b.transaction(magasin, mode); }
      catch (e) { if (essai || e?.name !== 'InvalidStateError') throw e; if (idb === b) idb = null; }
    }
  }
  async function charger() {
    const tx = await transaction(MAGASIN, 'readonly'), st = tx.objectStore(MAGASIN);
    mem = await new Promise((res, rej) => {
      const k = st.getAllKeys(), v = st.getAll();
      v.onsuccess = () => res(new Map(k.result.map((c, i) => [c, v.result[i]])));
      k.onerror = v.onerror = ev => rej(ev.target.error);
    });
  }
  function demarrer() {   // échoue si les données sont illisibles : l'appli l'affiche, au lieu de s'ouvrir vide et de perdre la saisie
    return pret ||= (async () => {
      try { await navigator.storage?.persist?.(); } catch (e) {}
      for (const attente of [300, 1500, 0]) {   // une panne passagère disparaît souvent en réessayant
        try { return await charger(); }
        catch (e) { if (!attente) throw e; await new Promise(r => setTimeout(r, attente)); }
      }
    })();
  }
  function erreurTx(tx) { const e = new Error(tx.error?.message || 'Écriture annulée'); if (tx.error?.name === 'QuotaExceededError') e.code = 'quota_exceeded'; return e; }
  /* Toutes les écritures passent ici, en une seule opération : tout est enregistré, ou rien ne change.
     ecritures : [chemin, valeur], [chemin] pour effacer, ou [chemin, f] pour changer des champs à partir de la dernière version enregistrée.
     fichiers : [id, blob], ou [id] pour effacer. Un même chemin n'apparaît qu'une fois. */
  async function ecrireTout(ecritures, fichiers = []) {
    await demarrer();
    const tx = await transaction(fichiers.length ? [MAGASIN, FICHIERS] : MAGASIN, 'readwrite'), neuf = new Map();
    await new Promise((res, rej) => {
      let cause = null;
      const proteger = f => { try { f(); } catch (e) { cause = cause || e; try { tx.abort(); } catch (x) {} } };
      const poser = (magasin, cle, val) => { const st = tx.objectStore(magasin); if (val === undefined) st.delete(cle); else st.put(val, cle); };
      const garder = (chemin, val) => { poser(MAGASIN, chemin, val); neuf.set(chemin, val); };
      tx.oncomplete = () => res();
      tx.onabort = () => rej(cause || erreurTx(tx));   // la cause exacte (stockage plein…) n'est connue qu'ici
      proteger(() => {
        ecritures.forEach(([chemin, x]) => {
          if (typeof x !== 'function') return garder(chemin, x === undefined ? undefined : clone(x));
          const rq = tx.objectStore(MAGASIN).get(chemin);
          rq.onsuccess = () => proteger(() => {
            if (rq.result === undefined) { const e = new Error('Élément introuvable'); e.code = 'not_found'; throw e; }
            garder(chemin, { ...rq.result, ...clone(x(rq.result)) });
          });
        });
        fichiers.forEach(([id, blob]) => poser(FICHIERS, id, blob));
      });
    });
    fichiers.forEach(([id, blob]) => { if (!blob && urls.has(id)) { URL.revokeObjectURL(urls.get(id)); urls.delete(id); } });
    neuf.forEach((val, chemin) => { if (val === undefined) mem.delete(chemin); else mem.set(chemin, val); });
    if (!neuf.size) return;
    notifier(neuf.keys());
    canal?.postMessage('change');
  }

  /* autres fenêtres : relire quand l'une d'elles enregistre, et en revenant au premier plan (Android endort les fenêtres cachées) */
  const canal = window.BroadcastChannel ? new BroadcastChannel(NOM_BASE) : null;
  let relecture = null, encore = false;
  function relire() {
    if (!pret) return;                                // pas encore ouvert : le chargement lira la dernière version
    if (relecture) { encore = true; return; }
    relecture = (async () => {
      await demarrer();
      do {
        encore = false;
        const avant = mem; await charger();
        const cles = new Set([...avant.keys(), ...mem.keys()]), change = [...cles].filter(c => JSON.stringify(avant.get(c)) !== JSON.stringify(mem.get(c)));
        if (change.length) notifier(change);
      } while (encore);
    })().catch(() => {}).finally(() => { relecture = null; });   // stockage illisible : la prochaine écriture le dira
  }
  if (canal) canal.onmessage = relire;
  document.addEventListener('visibilitychange', () => { if (document.visibilityState === 'visible') relire(); });
  addEventListener('pageshow', ev => { if (ev.persisted) relire(); });

  const clone = o => JSON.parse(JSON.stringify(o));
  function instantane(col, ordre) {
    const pre = col + '/';
    let docs = [...mem.entries()].filter(([k]) => k.startsWith(pre) && !k.slice(pre.length).includes('/'))
      .map(([k, v]) => ({ id: k.slice(pre.length), _v: v }));
    if (ordre) docs.sort((a, b) => (a._v[ordre] ?? 0) - (b._v[ordre] ?? 0));
    return { docs: docs.map(d => ({ id: d.id, data: () => clone(d._v) })), metadata: { fromCache: false }, size: docs.length };
  }
  function notifier(chemins) {   // une seule fois par liste concernée
    const cols = new Set([...chemins].map(c => c.slice(0, c.lastIndexOf('/'))));
    ecouteurs.forEach(l => { if (cols.has(l.col)) try { l.cb(instantane(l.col, l.ordre)); } catch (e) { (window.reportError || console.error)(e); } });
  }

  function collection(col, ordre) {
    return {
      orderBy: champ => collection(col, champ),
      onSnapshot(cb, err) {
        const l = { col, ordre, cb };
        ecouteurs.add(l);
        demarrer().then(() => { if (ecouteurs.has(l)) cb(instantane(col, ordre)); }, e => err?.(e));
        return () => ecouteurs.delete(l);
      },
      async get() { await demarrer(); return instantane(col, ordre); }
    };
  }
  function doc(chemin) {
    return {
      set: d => ecrireTout([[chemin, d]]),
      update: d => ecrireTout([[chemin, () => d]]),
      delete: () => ecrireTout([[chemin]])
    };
  }
  const db = { doc, collection: c => collection(c), tout: ecrireTout };

  /* Fichiers du coffre à documents (PDF, images), gardés dans IndexedDB */
  const urls = new Map();
  const assets = {
    async upload(blob, opts) {
      const id = Date.now().toString(36) + Math.random().toString(36).slice(2, 10);
      const type = opts?.type || blob.type || 'application/octet-stream';
      const b = blob.type === type ? blob : new Blob([blob], { type });
      await ecrireTout([], [[id, b]]);
      const url = URL.createObjectURL(b); urls.set(id, url);
      return { id, url, sizeBytes: b.size, contentType: type };
    },
    async url(id) {
      if (urls.has(id)) return urls.get(id);
      await demarrer();
      const tx = await transaction(FICHIERS, 'readonly');
      const b = await new Promise((res, rej) => { const rq = tx.objectStore(FICHIERS).get(id); rq.onsuccess = () => res(rq.result); rq.onerror = () => rej(rq.error); });
      if (!b) return null;
      const u = URL.createObjectURL(b); urls.set(id, u); return u;
    },
    async delete(id) {
      await ecrireTout([], [[id]]);
      return { deleted: true };
    }
  };

  /* Téléchargements : fichier enregistré dans « Téléchargements » du téléphone */
  const TYPES = { json: 'application/json', html: 'text/html', htm: 'text/html', gpx: 'application/gpx+xml', png: 'image/png', pdf: 'application/pdf', jpg: 'image/jpeg', jpeg: 'image/jpeg', webp: 'image/webp', txt: 'text/plain' };
  const downloads = {
    async save({ filename, data }) {
      const ext = (filename.match(/\.([a-z0-9]+)$/i) || [])[1]?.toLowerCase();
      const type = TYPES[ext] || 'application/octet-stream';
      const url = URL.createObjectURL(data instanceof Blob ? new Blob([data], { type }) : new Blob([data], { type }));
      const a = document.createElement('a'); a.href = url; a.download = filename; document.body.append(a); a.click(); a.remove();
      setTimeout(() => URL.revokeObjectURL(url), 30000);
      return { status: 'saved' };
    }
  };

  /* Géocodage via OpenStreetMap (Nominatim) à la place de « Trouver avec Claude ».
     Règles d'usage : https://operations.osmfoundation.org/policies/nominatim/
     (recherche sur action de l'utilisateur seulement, une à la fois, résultats gardés en cache par l'app) */
  const geo = {
    async chercher(nom, viewbox, limite = 1) {   // viewbox : zone des étapes déjà placées, pour lever les ambiguïtés
      const q = new URLSearchParams({ q: nom, format: 'jsonv2', limit: String(limite), 'accept-language': 'fr' });
      if (viewbox) q.set('viewbox', viewbox);
      const arret = new AbortController(), t = setTimeout(() => arret.abort(), 15000);   // réseau faible : ne pas chercher sans fin
      let j;
      try {
        const r = await fetch('https://nominatim.openstreetmap.org/search?' + q, { signal: arret.signal });
        if (!r.ok) { const e = new Error('Service indisponible'); e.code = r.status === 429 ? 'rate_limited' : 'error'; throw e; }
        j = await r.json();
      } catch (e) { if (arret.signal.aborted) { e = new Error('Pas de réponse'); e.code = 'timeout'; } throw e; }
      finally { clearTimeout(t); }
      const resultats = j.map(x => ({ lat: +x.lat, lon: +x.lon, lieu: x.display_name, certitude: 'moyenne' }));
      if (!resultats.length) return { lat: null, lon: null, lieu: '', certitude: 'basse', resultats };
      return { ...resultats[0], resultats };
    }
  };

  window.claude = {
    async use(nom) {
      if (nom === 'db') { await demarrer(); return db; }
      if (nom === 'downloads') return downloads;
      if (nom === 'sample') return geo;
      if (nom === 'assets') return assets;
      return null;
    }
  };
})();
