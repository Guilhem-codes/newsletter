#!/usr/bin/env python3
"""Newsletter hebdomadaire Sécurité & Défense (association universitaire).

1. Lit des flux RSS (médias spécialisés + recherches Google Actualités) sur la semaine écoulée.
2. Présélectionne les articles (mots-clés, doublons, équilibre entre sources).
3. Demande à Gemini de rédiger l'édition à partir de ces seuls articles.
4. Vérifie le résultat (liens, mots interdits, longueur) et écrit editions/AAAA-MM-JJ.md et .html.
Format : NB nouvelles (6 par défaut), 2 à 3 lignes chacune, précédées d'un emoji.
Si Gemini est indisponible, produit une version « sans rédaction » (liste des articles).
"""
import os, re, sys, json, time, html, datetime, urllib.parse, urllib.request, urllib.error
import feedparser
try:
    from googlenewsdecoder import gnewsdecoder
except Exception:
    gnewsdecoder = None

DEPOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
JOURS = int(os.environ.get("JOURS") or 7)
AUTEUR = os.environ.get("NEWSLETTER_AUTEUR") or ""          # ex. « Association XYZ »
TITRE = os.environ.get("NEWSLETTER_TITRE") or "Sécurité & Défense : la semaine"
CLE = os.environ.get("GEMINI_API_KEY", "")
MODELES = [m for m in [os.environ.get("GEMINI_MODEL") or "gemini-flash-latest", "gemini-flash-lite-latest"] if m]
AUJOURDHUI = datetime.date.fromisoformat(os.environ["NEWSLETTER_DATE"]) if os.environ.get("NEWSLETTER_DATE") else datetime.date.today()
INTERDITS = [m.strip() for m in (os.environ.get("MOTS_INTERDITS") or "").split(",") if m.strip()]
NB = int(os.environ.get("NB_NOUVELLES") or 6)      # nombre de nouvelles par édition
PAR_FLUX, MAX_ARTICLES = 8, 70
UA = "Mozilla/5.0 (X11; Linux x86_64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/124.0 Safari/537.36"

def gnews(q, hl="en-US", gl="US", ceid="US:en"):
    return "https://news.google.com/rss/search?q=%s&hl=%s&gl=%s&ceid=%s" % (urllib.parse.quote("%s when:%dd" % (q, JOURS)), hl, gl, ceid)

FLUX = [
    "https://breakingdefense.com/feed/",
    "https://thedefensepost.com/feed/",
    "https://defence-industry.eu/feed/",
    "https://warontherocks.com/feed/",
    "https://www.defenseone.com/rss/all/",
    "https://www.opex360.com/feed/",
]
FLUX += [gnews(q) for q in [
    "NATO", "Ukraine Russia war", "Middle East war ceasefire", "South China Sea OR Taiwan Strait", "cyberattack state-sponsored",
    "terrorist attack", "European defence spending", "nuclear weapons arms control", "Sahel OR Africa security crisis", "defence budget",
    "drone warfare", "sanctions Russia defence",
]]
FLUX += [gnews(q, "fr", "FR", "FR:fr") for q in [
    "défense européenne", "OTAN", "cyberattaque", "terrorisme", "armée française", "guerre en Ukraine",
]]

SUJET = re.compile(r"(nato|otan|army|armed forces|military|defen[cs]e|security|war\b|conflict|ceasefire|missile|drone|nuclear|cyber|terror|"
                   r"sanction|navy|air force|troops|attack|intelligence|armée|militaire|défense|sécurité|guerre|conflit|cessez|nucléaire|"
                   r"terroris|frappe|attaque|renseignement|marine)", re.I)

def nettoyer(t):
    return re.sub(r"\s+", " ", re.sub(r"<[^>]+>", " ", html.unescape(t or ""))).strip()

def norm(t):
    return re.sub(r"[^a-z0-9]+", " ", t.lower()).strip()

def lire_flux(url):
    req = urllib.request.Request(url, headers={"User-Agent": UA, "Accept": "application/rss+xml, application/xml, text/xml, */*"})
    with urllib.request.urlopen(req, timeout=30) as r:
        return feedparser.parse(r.read())

def vrai_lien(u):
    if gnewsdecoder and "news.google.com" in u:
        try:
            r = gnewsdecoder(u, interval=2)
            if (r.get("status") or r.get("success")) and r.get("decoded_url"): return r["decoded_url"].split("#")[0]
        except Exception:
            pass
    return u.split("#")[0]

def collecter():
    debut = datetime.datetime.combine(AUJOURDHUI - datetime.timedelta(days=JOURS), datetime.time.min)
    fin = datetime.datetime.combine(AUJOURDHUI, datetime.time.max)
    par_flux, avert, vus_liens, vus_titres = [], [], set(), set()
    for u in FLUX:
        nom = urllib.parse.urlparse(u).netloc
        try:
            f = lire_flux(u)
        except Exception as e:
            avert.append("Flux inaccessible (%s) : %s" % (str(e)[:60], nom)); continue
        if not f.entries:
            avert.append("Flux vide : %s" % u[:90]); continue
        lot = []
        for e in f.entries:
            d = e.get("published_parsed") or e.get("updated_parsed")
            if not d: continue
            dd = datetime.datetime(*d[:6])
            if not (debut <= dd <= fin): continue
            titre = nettoyer(e.get("title")); extrait = nettoyer(e.get("summary"))[:320]
            lien = e.get("link", "")
            if not lien or not SUJET.search(titre + " " + extrait): continue
            lot.append({"titre": titre, "extrait": extrait, "url": lien, "date": dd.strftime("%Y-%m-%d"),
                        "media": nettoyer(getattr(e, "source", {}).get("title", "")) or nettoyer(f.feed.get("title", "")) or nom})
        lot.sort(key=lambda a: a["date"], reverse=True)
        par_flux.append(lot)
    # tour de rôle entre flux pour garder de la variété ; doublons fusionnés (le nombre de reprises sert d'indice d'importance)
    elements, jetons = [], []
    for rang in range(PAR_FLUX):
        for lot in par_flux:
            if rang >= len(lot): continue
            a = lot[rang]
            if a["url"] in vus_liens: continue
            t = set(w for w in norm(a["titre"]).split() if len(w) > 3)
            doublon = next((i for i, j in enumerate(jetons) if t and j and len(t & j) / len(t | j) >= 0.5), None)
            if doublon is not None:
                elements[doublon]["reprises"] += 1; vus_liens.add(a["url"]); continue
            if len(elements) >= MAX_ARTICLES: continue
            vus_liens.add(a["url"]); a["reprises"] = 1; elements.append(a); jetons.append(t)
    for a in elements: a["url"] = vrai_lien(a["url"])
    for i, a in enumerate(elements, 1): a["n"] = i
    return elements, avert

def signature():
    jour = AUJOURDHUI.strftime("%d/%m/%Y")
    return "*Semaine se terminant le %s%s*" % (jour, (" · " + AUTEUR) if AUTEUR else "")

def sans_ia(elements):
    ordre = sorted(elements, key=lambda a: (-a["reprises"], a["date"]), reverse=False)[:NB]
    out = ["# %s" % TITRE, "", signature(), "",
           "*Sélection automatique sans rédaction (rédaction par IA indisponible).*", ""]
    for a in ordre:
        out += ["📰 **%s** (%s) : [%s](%s)" % (a["titre"], a["date"], a["media"], a["url"]), ""]
    return "\n".join(out)

def prompt(elements):
    lignes = ["[%d] %s | %s | %s | %s | couvert par %d source(s) | URL: %s" % (a["n"], a["date"], a["media"], a["titre"], a["extrait"] or "(pas d'extrait)", a["reprises"], a["url"]) for a in elements]
    return """Tu rédiges l'édition hebdomadaire de la newsletter LinkedIn « %s », publiée par une association universitaire de sécurité et de défense.
Public : étudiants en relations internationales, droit, sciences politiques, futurs professionnels de la défense.

TÂCHE : choisir les %d nouvelles les plus importantes des 7 derniers jours parmi les articles ci-dessous, et les présenter chacune en 2 à 3 lignes.

CRITÈRES DE CHOIX
- Importance pour la sécurité internationale : escalade ou apaisement d'un conflit, grand accord ou contrat, attaque majeure, décision stratégique d'un État ou de l'OTAN, évolution technologique marquante.
- Un fait couvert par plusieurs sources est un indice d'importance.
- Variété : évite de prendre plusieurs nouvelles sur le même conflit ou le même pays si d'autres faits importants existent ailleurs.
- Écarte les articles d'opinion, publicitaires, ou sans fait précis.

FORMAT DE CHAQUE NOUVELLE (un paragraphe, une ligne vide entre deux nouvelles)
<emoji> **Titre court en gras** : 2 à 3 lignes (35 à 55 mots) qui disent qui, quoi, où, et pourquoi c'est important. [Nom du média](URL)
- L'emoji est au tout début. Utilise le drapeau du pays principalement concerné (🇺🇦, 🇨🇳, 🇮🇱, 🇫🇷...). S'il n'y a pas de pays unique, utilise un emoji de thème (🛡️ OTAN ou défense, 💻 cyber, 🚀 missiles, 🛩️ aviation, ⚓ naval, 🌍 région, ⚠️ menace).
- Un seul emoji par nouvelle, et aucun ailleurs dans le texte.

RÈGLES STRICTES
1. N'utilise QUE les titres et extraits fournis. N'ajoute aucun fait, chiffre, nom ou date absent de ces éléments. Ne complète jamais de mémoire.
2. Le lien est copié EXACTEMENT depuis l'article. Ne cite jamais une URL absente de la liste.
3. Formule avec prudence (« selon », « d'après ») : les sources sont de la presse. Si l'information est incomplète, dis-le.
4. Ton sobre, factuel, sans superlatifs.

STRUCTURE DE LA RÉPONSE
# %s
%s

puis les %d nouvelles. Rien d'autre (pas d'introduction, pas de conclusion). Réponds uniquement avec le Markdown.

ARTICLES (semaine du %s au %s)
%s
""" % (TITRE, NB, TITRE, signature(), NB, (AUJOURDHUI - datetime.timedelta(days=JOURS - 1)).strftime("%d/%m"), AUJOURDHUI.strftime("%d/%m"), "\n".join(lignes))

def gemini(texte):
    derniere = ""
    for modele in MODELES:
        url = "https://generativelanguage.googleapis.com/v1beta/models/%s:generateContent" % modele
        corps = json.dumps({"contents": [{"parts": [{"text": texte}]}], "generationConfig": {"temperature": 0.3}}).encode()
        for essai in range(3):
            try:
                req = urllib.request.Request(url, data=corps, headers={"Content-Type": "application/json", "x-goog-api-key": CLE})
                with urllib.request.urlopen(req, timeout=120) as r:
                    d = json.loads(r.read().decode())
                t = d["candidates"][0]["content"]["parts"][0]["text"]
                if t and len(t) > 300: return t.strip()
                derniere = "réponse vide ou trop courte (%s)" % modele
            except urllib.error.HTTPError as e:
                derniere = "HTTP %s (%s)" % (e.code, modele)
                if e.code not in (429, 500, 503): break
            except Exception as e:
                derniere = "%s (%s)" % (e, modele)
            time.sleep(5 * (essai + 1))
    raise RuntimeError(derniere or "échec Gemini")

LIEN = re.compile(r"\[([^\]]+)\]\((https?://[^)\s]+)\)")

def verifier(md, elements, mode="ia"):
    permis = {a["url"] for a in elements}
    avert = []
    def rep(m):
        if m.group(2) in permis: return m.group(0)
        avert.append("Lien non reconnu retiré : %s" % m.group(2)); return m.group(1)
    md = LIEN.sub(rep, md)
    for mot in INTERDITS:
        if mot.lower() in md.lower(): avert.append("Mot interdit présent : « %s »." % mot)
    mots = len(md.split())
    nb = len(LIEN.findall(md))
    if mode == "ia":
        if mots < 120 or mots > 520: avert.append("Longueur inhabituelle : %d mots pour %d nouvelles attendues." % (mots, NB))
        if nb != NB: avert.append("%d lien(s) de source au lieu de %d : vérifiez le nombre de nouvelles." % (nb, NB))
    if "news.google.com" in md: avert.append("Certains liens passent par Google Actualités (décodage impossible) : ils fonctionnent mais sont moins lisibles.")
    return md, avert

PAGE = """<!doctype html><html lang="fr"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1">
<title>%(titre)s : %(jour)s</title><style>
body{font:16px/1.6 Georgia,serif;max-width:720px;margin:32px auto;padding:0 18px;color:#1a1a1a}
h1{font:700 28px/1.2 system-ui,sans-serif}h2{font:700 20px/1.3 system-ui,sans-serif;margin-top:32px;border-bottom:1px solid #ddd;padding-bottom:4px}
a{color:#0a66c2}.bar{position:sticky;top:0;background:#fff;padding:10px 0;border-bottom:1px solid #eee;font:14px system-ui,sans-serif}
button{font:600 14px system-ui,sans-serif;padding:8px 14px;border:0;border-radius:6px;background:#0a66c2;color:#fff;cursor:pointer}
.note{color:#666;font-size:13px}
</style></head><body>
<div class="bar"><button id="b">Copier la newsletter</button> <span class="note" id="m">Collez ensuite dans l'éditeur d'articles LinkedIn.</span></div>
<div id="c">%(corps)s</div>
<script>
document.getElementById('b').onclick=async function(){var h=document.getElementById('c').innerHTML,t=document.getElementById('c').innerText,m=document.getElementById('m');
try{await navigator.clipboard.write([new ClipboardItem({'text/html':new Blob([h],{type:'text/html'}),'text/plain':new Blob([t],{type:'text/plain'})})]);m.textContent='Copié : collez dans LinkedIn.'}
catch(e){var r=document.createRange();r.selectNodeContents(document.getElementById('c'));var s=getSelection();s.removeAllRanges();s.addRange(r);m.textContent='Texte sélectionné : faites Ctrl+C (ou Cmd+C), puis collez dans LinkedIn.'}};
</script></body></html>"""

def en_html(md):
    try:
        import markdown
        return markdown.markdown(md, extensions=["extra", "sane_lists"])
    except ImportError:
        return "<pre>%s</pre>" % html.escape(md)

def main():
    elements, avert = collecter()
    print("%d articles retenus ; %d signalement(s) de flux" % (len(elements), len(avert)))
    mode = "ia"
    if len(elements) < 2 * NB:
        avert.append("Peu d'articles retenus (%d) : choix limité ; vérifiez les flux." % len(elements))
    if not elements:
        md = "# %s\n\n%s\n\nAucun article collecté cette semaine.\n" % (TITRE, signature()); mode = "vide"
    elif not CLE:
        avert.append("GEMINI_API_KEY absente : version sans rédaction."); md = sans_ia(elements); mode = "sans-ia"
    else:
        try:
            md = gemini(prompt(elements))
        except Exception as e:
            avert.append("Rédaction automatique impossible (%s) : version sans rédaction." % e)
            md = sans_ia(elements); mode = "sans-ia"
    md, a2 = verifier(md, elements, mode); avert += a2
    jour = AUJOURDHUI.isoformat()
    os.makedirs(os.path.join(DEPOT, "editions"), exist_ok=True)
    with open(os.path.join(DEPOT, "editions", jour + ".md"), "w", encoding="utf-8") as f: f.write(md)
    with open(os.path.join(DEPOT, "editions", jour + ".html"), "w", encoding="utf-8") as f:
        f.write(PAGE % {"titre": html.escape(TITRE), "jour": jour, "corps": en_html(md)})
    with open(os.path.join(DEPOT, "date.txt"), "w") as f: f.write(jour)
    corps = []
    if avert: corps.append("**À vérifier avant de publier :**\n" + "\n".join("- " + a for a in avert) + "\n")
    corps.append("Mode de rédaction : **%s** (%d articles analysés). Pour publier : ouvrez la page de l'édition, cliquez sur « Copier la newsletter », puis collez dans l'éditeur d'articles LinkedIn.\n\n---\n" % (mode, len(elements)))
    corps.append(md)
    with open(os.path.join(DEPOT, "issue_body.md"), "w", encoding="utf-8") as f: f.write("\n".join(corps))
    print("mode=%s, %d avertissement(s)" % (mode, len(avert)))

if __name__ == "__main__":
    main()
