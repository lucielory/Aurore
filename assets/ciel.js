const NUIT = "dark";
const JOUR = "light";
const LIBELLES = {
    [NUIT]: { texte: "Nuit", action: ", passer en mode jour" },
    [JOUR]: { texte: "Jour", action: ", passer en mode nuit" }
};
const CLE_THEME_STREAMLIT = `stActiveTheme-${window.location.pathname}-v2`;
const ECHELLE = 0.35;
const INTERVALLE_IMAGE = 1000 / 30;
const ATTENTE_THEME = 1000;
const PAS_ATTENTE = 30;
const NOMBRE_MASQUES = 8;
const mouvementReduit = window.matchMedia("(prefers-reduced-motion: reduce)");

const SOMMETS = "attribute vec2 p; void main() { gl_Position = vec4(p, 0.0, 1.0); }";

const FRAGMENTS = `
precision mediump float;
uniform vec2 uResolution;
uniform float uTemps;
uniform float uNuit;
uniform float uDefilement;
uniform float uMarge;
uniform vec4 uMasques[${NOMBRE_MASQUES}];
uniform vec4 uMasqueDoux;

float hasard(vec2 p) { p = fract(p * vec2(123.34, 456.21)); p += dot(p, p + 45.32); return fract(p.x * p.y); }

float bruit(vec2 p) {
    vec2 i = floor(p), f = fract(p);
    f = f * f * (3.0 - 2.0 * f);
    return mix(mix(hasard(i), hasard(i + vec2(1.0, 0.0)), f.x), mix(hasard(i + vec2(0.0, 1.0)), hasard(i + vec2(1.0, 1.0)), f.x), f.y);
}

float fbm(vec2 p) {
    float v = 0.0, a = 0.5;
    for (int i = 0; i < 4; i++) { v += a * bruit(p); p = p * 2.02 + vec2(1.7, 9.2); a *= 0.5; }
    return v;
}

vec3 palette(float t, vec3 a, vec3 b, vec3 c, vec3 d) {
    t = fract(t) * 4.0;
    if (t < 1.0) return mix(a, b, t);
    if (t < 2.0) return mix(b, c, t - 1.0);
    if (t < 3.0) return mix(c, d, t - 2.0);
    return mix(d, a, t - 3.0);
}

float masquer(vec2 uv, float plancher) {
    float m = 1.0;
    for (int i = 0; i < ${NOMBRE_MASQUES}; i++) {
        vec4 e = uMasques[i];
        if (e.z > 0.0) m *= mix(plancher, 1.0, smoothstep(0.55, 1.45, length((uv - e.xy) / e.zw)));
    }
    return m;
}

void main() {
    vec2 uv = gl_FragCoord.xy / uResolution;
    float t = uTemps * 0.035;
    float x = uv.x * (uResolution.x / uResolution.y) * 0.9;
    float vague = fbm(vec2(x * 1.5 + t, t * 0.7));
    float pied = 0.551 + 0.36 * (vague - 0.5) + 0.10 * sin(uv.x * 3.1 + t * 2.0) + uDefilement * 0.45;
    float d = uv.y - pied;
    float rayons = pow(smoothstep(0.25, 0.95, fbm(vec2(x * 7.0 + vague * 3.0 - t * 2.0, uv.y * 0.9))), 1.4);
    float corps = smoothstep(-0.03, 0.05, d) * exp(-max(d, 0.0) * 3.6) * (0.3 + 1.25 * rayons);
    float cote = 0.35 + 0.65 * smoothstep(0.0, 0.75, uv.x);
    float teinte = x * 0.10 + uv.y * 0.7 - 0.15 + t * 0.5 + vague * 0.25;

    float doux = 1.0;
    if (uMasqueDoux.z > 0.0) doux = mix(0.5, 1.0, smoothstep(0.45, 1.3, length((uv - uMasqueDoux.xy) / uMasqueDoux.zw)));

    float masqueNuit = masquer(uv, 0.05) * doux;
    float alphaNuit = clamp(corps * 1.3 * cote, 0.0, 0.78) * masqueNuit;
    vec3 couleurNuit = palette(teinte, vec3(0.30, 1.0, 0.70), vec3(1.0, 0.84, 0.45), vec3(1.0, 0.50, 0.72), vec3(0.55, 0.80, 1.0));

    vec2 case_ = floor(gl_FragCoord.xy);
    float scintillement = 0.55 + 0.45 * sin(uTemps * 1.3 + hasard(case_ + 3.0) * 40.0);
    float etoile = step(0.9985, hasard(case_)) * scintillement * smoothstep(0.25, 0.95, uv.y) * uNuit * (1.0 - alphaNuit) * 0.9 * masqueNuit;

    float horsMenu = smoothstep(uMarge, uMarge + 0.08, uv.x);
    float alphaJour = clamp(corps * 1.4 * cote, 0.0, 0.62) * horsMenu * masquer(uv, 0.35);
    vec3 couleurJour = mix(palette(teinte, vec3(0.31, 0.82, 0.66), vec3(0.40, 0.80, 0.80), vec3(0.94, 0.55, 0.69), vec3(0.98, 0.70, 0.50)), vec3(1.0), 0.12);

    float alpha = mix(alphaJour, alphaNuit, uNuit);
    vec3 couleur = mix(couleurJour, couleurNuit, uNuit) * alpha + vec3(1.0, 0.97, 0.9) * etoile;
    gl_FragColor = vec4(couleur, clamp(alpha + etoile, 0.0, 1.0));
}`;

const deuxImages = () => new Promise((fin) => requestAnimationFrame(() => requestAnimationFrame(fin)));
const pause = (duree) => new Promise((fin) => setTimeout(fin, duree));

function themeActif() {
    const application = document.querySelector(".stApp");
    return application && getComputedStyle(application).colorScheme === "light" ? JOUR : NUIT;
}

function themeChoisi() {
    try {
        return ['"Dark"', '"Light"'].includes(window.localStorage.getItem(CLE_THEME_STREAMLIT));
    } catch {
        return false;
    }
}

// Streamlit n'offre pas d'API pour changer de thème : on passe par son menu, que la feuille de style masque.
async function ouvrirMenu() {
    document.querySelector('[data-testid="stMainMenu"] button')?.click();
    await deuxImages();
}

// Sans requestAnimationFrame : pendant une transition de vue, le navigateur suspend le rendu.
async function attendreTheme(theme) {
    const limite = performance.now() + ATTENTE_THEME;

    while (themeActif() !== theme && performance.now() < limite) {
        await pause(PAS_ATTENTE);
    }
}

async function choisirTheme(theme) {
    document.querySelector(`[data-testid="stMainMenuItem-theme-${theme === NUIT ? "Dark" : "Light"}"]`)?.click();
    document.dispatchEvent(new KeyboardEvent("keydown", { key: "Escape", bubbles: true }));
    await attendreTheme(theme);
}

function zoneVisible(element, margeX, margeY) {
    const { left, top, width, height, bottom } = element.getBoundingClientRect();

    if (width < 4 || bottom < 0 || top > innerHeight) {
        return null;
    }

    return [(left + width / 2) / innerWidth, 1 - (top + height / 2) / innerHeight, (width / 2 + margeX) / innerWidth, (height / 2 + margeY) / innerHeight];
}

function compiler(gl) {
    const programme = gl.createProgram();
    const shaders = [[gl.VERTEX_SHADER, SOMMETS], [gl.FRAGMENT_SHADER, FRAGMENTS]].map(([type, source]) => {
        const shader = gl.createShader(type);
        gl.shaderSource(shader, source);
        gl.compileShader(shader);
        gl.attachShader(programme, shader);
        return shader;
    });

    gl.linkProgram(programme);
    shaders.forEach((shader) => gl.deleteShader(shader));
    return gl.getProgramParameter(programme, gl.LINK_STATUS) ? programme : null;
}

function preparer(gl) {
    const programme = compiler(gl);

    if (!programme) {
        return null;
    }

    gl.useProgram(programme);
    gl.bindBuffer(gl.ARRAY_BUFFER, gl.createBuffer());
    gl.bufferData(gl.ARRAY_BUFFER, new Float32Array([-1, -1, 3, -1, -1, 3]), gl.STATIC_DRAW);
    const position = gl.getAttribLocation(programme, "p");
    gl.enableVertexAttribArray(position);
    gl.vertexAttribPointer(position, 2, gl.FLOAT, false, 0, 0);

    return Object.fromEntries(
        ["uResolution", "uTemps", "uNuit", "uDefilement", "uMarge", "uMasques", "uMasqueDoux"].map((nom) => [nom, gl.getUniformLocation(programme, nom)])
    );
}

function creerCiel() {
    const toile = document.createElement("canvas");
    toile.className = "aurore-ciel";
    toile.setAttribute("aria-hidden", "true");
    const grain = document.createElement("div");
    grain.className = "aurore-grain";
    grain.setAttribute("aria-hidden", "true");
    document.body.prepend(toile, grain);

    const gl = toile.getContext("webgl", { alpha: true, premultipliedAlpha: true, antialias: false, powerPreference: "low-power" });
    let uniformes = gl && preparer(gl);

    if (!uniformes) {
        return { appliquer() {} };
    }

    const masques = new Float32Array(NOMBRE_MASQUES * 4);
    const masqueDoux = new Float32Array(4);
    const debut = performance.now();
    let nuit = themeActif() === NUIT ? 1 : 0;
    let cible = nuit;
    let marge = 0;
    let defilement = 0;
    let aMesurer = true;
    let dernierDessin = -Infinity;
    let demande = 0;

    function mesurer() {
        aMesurer = false;
        masques.fill(0);
        masqueDoux.fill(0);
        [...document.querySelectorAll(".ciel-masque")].map((element) => zoneVisible(element, 56, 34)).filter(Boolean)
            .slice(0, NOMBRE_MASQUES).forEach((zone, rang) => masques.set(zone, rang * 4));
        const titre = document.querySelector(".ciel-masque-doux");
        masqueDoux.set((titre && zoneVisible(titre, 60, 30)) || [0, 0, 0, 0]);
        const menu = document.querySelector('[data-testid="stSidebar"]');
        marge = menu && innerWidth > 1100 ? Math.max(0, menu.getBoundingClientRect().right) / innerWidth : 0;
        defilement = Math.min(1.2, (document.querySelector('[data-testid="stMain"]')?.scrollTop ?? 0) / innerHeight);
    }

    function dimensionner() {
        toile.width = Math.max(2, Math.round(innerWidth * ECHELLE));
        toile.height = Math.max(2, Math.round(innerHeight * ECHELLE));
        gl.viewport(0, 0, toile.width, toile.height);
        aMesurer = true;
    }

    function dessiner(maintenant) {
        nuit += (cible - nuit) * 0.15;

        if (Math.abs(cible - nuit) < 0.002) {
            nuit = cible;
        }

        if (aMesurer) {
            mesurer();
        }

        gl.clearColor(0, 0, 0, 0);
        gl.clear(gl.COLOR_BUFFER_BIT);
        gl.uniform2f(uniformes.uResolution, toile.width, toile.height);
        gl.uniform1f(uniformes.uTemps, mouvementReduit.matches ? 40 : (maintenant - debut) / 1000 + 40);
        gl.uniform1f(uniformes.uNuit, nuit);
        gl.uniform1f(uniformes.uDefilement, defilement);
        gl.uniform1f(uniformes.uMarge, marge);
        gl.uniform4fv(uniformes.uMasques, masques);
        gl.uniform4fv(uniformes.uMasqueDoux, masqueDoux);
        gl.drawArrays(gl.TRIANGLES, 0, 3);
    }

    // Au plus une image, donc une mesure, toutes les INTERVALLE_IMAGE ms ; rien tant que l'onglet est caché.
    function animer(maintenant) {
        demande = 0;

        if (!uniformes || document.hidden) {
            return;
        }

        if (maintenant - dernierDessin >= INTERVALLE_IMAGE) {
            dernierDessin = maintenant;
            dessiner(maintenant);
        }

        if (!mouvementReduit.matches || nuit !== cible || aMesurer) {
            demande = requestAnimationFrame(animer);
        }
    }

    function relancer() {
        aMesurer = true;

        if (!demande) {
            demande = requestAnimationFrame(animer);
        }
    }

    toile.addEventListener("webglcontextlost", (evenement) => {
        evenement.preventDefault();
        cancelAnimationFrame(demande);
        demande = 0;
        uniformes = null;
    });
    toile.addEventListener("webglcontextrestored", () => {
        uniformes = preparer(gl);
        dimensionner();
        relancer();
    });

    dimensionner();
    window.addEventListener("resize", () => { dimensionner(); relancer(); });
    document.addEventListener("scroll", relancer, { capture: true, passive: true });
    document.addEventListener("visibilitychange", relancer);
    new MutationObserver(relancer).observe(document.body, { childList: true, subtree: true });
    relancer();

    return {
        appliquer(theme) {
            cible = theme === NUIT ? 1 : 0;

            if (mouvementReduit.matches) {
                nuit = cible;
            }

            relancer();
        }
    };
}

function synchroniser() {
    const theme = themeActif();
    document.documentElement.dataset.theme = theme;
    window.aurore.ciel.appliquer(theme);

    for (const bouton of window.aurore.boutons) {
        bouton.dataset.theme = theme;
        bouton.querySelector(".libelle").textContent = LIBELLES[theme].texte;
        bouton.querySelector(".action").textContent = LIBELLES[theme].action;
    }
}

async function changerTheme(theme) {
    await ouvrirMenu();
    await choisirTheme(theme);
    synchroniser();
}

async function basculer(bouton) {
    const suivant = themeActif() === NUIT ? JOUR : NUIT;

    if (!document.startViewTransition || mouvementReduit.matches) {
        changerTheme(suivant);
        return;
    }

    const { left, top, width, height } = bouton.getBoundingClientRect();
    const x = left + width / 2;
    const y = top + height / 2;
    const racine = document.documentElement.style;
    racine.setProperty("--aube-x", `${x}px`);
    racine.setProperty("--aube-y", `${y}px`);
    racine.setProperty("--aube-rayon", `${Math.hypot(Math.max(x, innerWidth - x), Math.max(y, innerHeight - y)) + 120}px`);
    await ouvrirMenu();
    document.startViewTransition(async () => {
        await choisirTheme(suivant);
        synchroniser();
    });
}

export default function ({ data, parentElement }) {
    window.aurore ??= { ciel: creerCiel(), boutons: new Set() };
    const bouton = parentElement.querySelector(".bascule");
    bouton.hidden = !data?.bascule;
    bouton.onclick = () => basculer(bouton);
    window.aurore.boutons.add(bouton);

    if (themeChoisi()) {
        synchroniser();
    } else {
        changerTheme(NUIT);
    }

    return () => window.aurore.boutons.delete(bouton);
}
