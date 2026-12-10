// Szene: Songtext Bühne – fünf Hintergründe rund ums Albumcover
// (die Schrift selbst zeichnet lyricscenes.py darüber)
// uBgMode: 0 Fliessend, 1 Konzertbühne, 2 Cover-Mosaik, 3 Schallplatte, 4 Kaleidoskop
uniform float uBgMode;
uniform float uSepia;     // 1 = Bereiche ausserhalb des Hauptbildschirms in Sepia (Stil "Sternbild")
uniform vec4  uPrimary;   // Hauptbildschirm als uv-Rechteck (x0, y0, x1, y1)

// ---------------------------------------------------------------- Hilfen

vec3 coverBlur(vec2 q) {          // q: Bildschirmkoordinaten um die Mitte
    vec2 cuv = vec2(q.x, -q.y) + 0.5;
    return texture(uCover, clamp(cuv, 0.001, 0.999)).rgb;
}

// Ersatzbild, wenn (noch) kein Cover da ist: Farbverlauf mit Formen in den Theme-Farben
vec3 fakeCover(vec2 uv) {
    vec3 c = mix(pal(0.0), pal(0.5), uv.y + 0.2 * sin(uv.x * 6.0 + uTime * 0.2));
    float d = length(uv - vec2(0.5, 0.45));
    c = mix(c, pal(0.25), smoothstep(0.26, 0.24, d));
    c *= 0.6 + 0.4 * fbm(uv * 5.0 + uTime * 0.05);
    return c;
}

vec3 coverSharp(vec2 uv) {        // uv: 0..1, oben links = (0,0)
    vec3 real = textureLod(uCoverSharp, uv, 0.0).rgb;
    return mix(fakeCover(uv), real, uHasCover);
}

vec2 mirrorUv(vec2 uv) {          // gespiegelt kacheln, ohne Nähte
    return 1.0 - abs(1.0 - mod(uv, 2.0));
}

float segDist(vec2 p, vec2 a, vec2 b) {
    vec2 pa = p - a, ba = b - a;
    float h = clamp(dot(pa, ba) / dot(ba, ba), 0.0, 1.0);
    return length(pa - ba * h);
}

// ---------------------------------------------------------------- 0: Fliessend

vec3 bgFlow(vec2 p, vec2 uv) {
    vec2 q = p * rot(sin(uTime * 0.045) * 0.35) * (0.62 - 0.06 * uBass - 0.04 * uBeat);
    q += 0.10 * vec2(fbm(q * 2.2 + uTime * 0.06), fbm(q * 2.2 - uTime * 0.05 + 7.3)) - 0.05;
    float sh = 0.004 + 0.025 * uBeat + 0.01 * uHigh;
    vec3 c = vec3(coverBlur(q + vec2(sh, 0.0)).r, coverBlur(q).g, coverBlur(q - vec2(sh, 0.0)).b);
    float n = fbm(p * 1.5 + uTime * 0.05);
    vec3 fallback = mix(pal(0.0), pal(0.5), n) * (0.35 + 0.4 * fbm(p * 3.0 - uTime * 0.04));
    vec3 col = mix(fallback, c * 1.1, uHasCover);
    col *= 0.38 + 0.18 * uBass;
    float sweep = exp(-pow((p.x + p.y * 0.4) - mod(uTime * 0.35, 3.0) + 1.5, 2.0) * 6.0);
    col += pal(0.3) * sweep * 0.06;
    return col;
}

// ---------------------------------------------------------------- 1: Konzertbühne

vec3 bgConcert(vec2 p, vec2 uv) {
    float aspect = uRes.x / uRes.y;
    const float FLOOR = -0.30;
    bool refl = p.y < FLOOR;
    vec2 q = p;
    if (refl) q.y = 2.0 * FLOOR - p.y;                 // Bühnenboden spiegelt

    vec3 col = vec3(0.006, 0.004, 0.014);

    // LED-Wand mit dem Cover (Pixelraster) und Spektrum-Säulen links/rechts
    vec2 wc = vec2(0.0, 0.08);
    float wh = 0.62;
    vec2 wl = (q - wc) / wh + 0.5;                     // 0..1 auf der Wand
    if (abs(q.x - wc.x) < wh * 0.5 && abs(q.y - wc.y) < wh * 0.5) {
        float grid = 72.0;
        vec2 cell = floor(vec2(wl.x, 1.0 - wl.y) * grid);
        vec2 f = fract(vec2(wl.x, 1.0 - wl.y) * grid) - 0.5;
        vec3 led = coverSharp((cell + 0.5) / grid);
        float dotm = smoothstep(0.5, 0.3, length(f));
        col = led * dotm * (0.32 + 0.2 * uBass + 0.25 * uBeat);
    } else {
        float side = abs(q.x) - wh * 0.5;
        if (side > 0.03 && side < aspect * 0.5 && abs(q.y - wc.y) < wh * 0.5) {
            float col_i = floor((side - 0.03) / 0.035);
            vec2 f = vec2(fract((side - 0.03) / 0.035), fract((q.y - wc.y + wh * 0.5) / 0.02));
            float e = spec(clamp(col_i / 22.0, 0.0, 1.0));
            float lit = step((q.y - wc.y + wh * 0.5) / wh, e) * step(0.2, f.x) * step(0.25, f.y);
            col += pal(col_i * 0.04) * lit * 0.32;
        }
    }

    // Scheinwerfer von der Decke, schwenken im Takt
    float fog = 0.55 + 0.45 * fbm(q * 2.5 + vec2(uTime * 0.08, -uTime * 0.03));
    for (int i = 0; i < 6; i++) {
        float fi = float(i);
        vec2 src = vec2((fi - 2.5) / 2.5 * aspect * 0.42, 0.56);
        float ang = -1.5708 + sin(uTime * (0.5 + 0.13 * fi) + fi * 1.7) * 0.55 + uBeat * 0.08 * sin(fi * 3.0);
        vec2 d = q - src;
        float a = atan(d.y, d.x);
        float da = abs(mod(a - ang + 3.14159, 6.28318) - 3.14159);
        float width = 0.11 + 0.04 * uBass;
        float beam = smoothstep(width, 0.0, da) * (0.35 + 0.65 * smoothstep(width, 0.0, da * 2.5)) * exp(-length(d) * 0.35);
        col += pal(fi / 6.0) * beam * fog * (0.25 + 0.5 * uLevel + 0.5 * uBeat);
        col += pal(fi / 6.0) * smoothstep(0.03, 0.0, length(d)) * 1.5;     // Lampe
    }

    // Laser vom Bühnenrand, nur wenn die Musik Höhen hat
    float laser = smoothstep(0.15, 0.5, uHigh) + uBeat * 0.6;
    for (int i = 0; i < 8; i++) {
        float fi = float(i);
        vec2 src = vec2(sign(fi - 3.5) * aspect * 0.48, FLOOR + 0.02);
        float ang = 1.5708 + sign(src.x) * 0.55 + sin(uTime * 1.3 + fi * 2.1) * 0.3;
        vec2 dir = vec2(cos(ang), sin(ang));
        float d = segDist(q, src, src + dir * 2.0);
        col += pal(0.5 + fi * 0.05) * (0.002 / (d + 0.002)) * laser * 0.5;
    }

    // Publikum als Silhouette mit Armen, die bei Beats hochgehen
    if (!refl && p.y < FLOOR + 0.12) {
        float x = p.x * 26.0;
        float id = floor(x);
        float h = hash21(vec2(id, 1.3));
        float head = length(vec2(fract(x) - 0.5, (p.y - (FLOOR + 0.035 + h * 0.03)) * 26.0)) - 0.32;
        float body = p.y - (FLOOR + 0.02 + h * 0.02);
        float armUp = step(0.6, h) * (uBeat * 0.06 + 0.02);
        float arm = abs(fract(x) - 0.2) < 0.06 && p.y < FLOOR + 0.06 + h * 0.03 + armUp ? -1.0 : 1.0;
        if (head < 0.0 || body < 0.0 || arm < 0.0) col = vec3(0.0);
    }
    if (refl) col *= 0.35 * (0.8 + 0.2 * sin(p.y * 160.0));

    col += pal(0.1) * pow(uBeat, 4.0) * 0.18;        // Stroboskop bei starken Beats
    return col;
}

// ---------------------------------------------------------------- 2: Cover-Mosaik

vec3 bgMosaic(vec2 p, vec2 uv) {
    float tilt = 0.18 * sin(uTime * 0.21);
    vec2 q = p * rot(sin(uTime * 0.13) * 0.08);
    q /= 1.0 + q.y * tilt;                          // leichte 3D-Neigung
    float size = 1.15;
    float n = 30.0;
    vec2 g = q / size * n;
    vec2 id = floor(g);
    vec2 f = fract(g) - 0.5;
    vec2 cuv = mirrorUv((id + 0.5) / n + 0.5);
    cuv.y = 1.0 - cuv.y;
    vec3 c = coverSharp(cuv);
    // Höhe jedes Würfels aus dem Spektrum (Mitte = Bass, aussen = Höhen) + Welle
    float r = length(id / n);
    float e = spec(clamp(r * 1.2, 0.0, 1.0));
    float h = e * e + 0.25 * sin(r * 12.0 - uTime * 2.5) * uMid;
    float flash = step(0.985, hash21(id + floor(uTime * 4.0))) * uBeat;
    float s = 0.36 + 0.1 * h;                       // halbe Würfelgrösse
    vec2 off = vec2(-0.06, 0.06) * h;               // hohe Würfel stehen weiter vorne
    vec2 fo = f - off;
    float inside = step(max(abs(fo.x), abs(fo.y)), s);
    // Seitenflächen (Extrusion) unten rechts
    float side = step(max(abs(f.x - off.x * 0.3), abs(f.y - off.y * 0.3)), s) * (1.0 - inside);
    vec3 col = vec3(0.01);
    col = mix(col, c * 0.35, side);
    float bevel = smoothstep(s - 0.06, s, max(abs(fo.x), abs(fo.y)));
    vec3 top = c * (0.55 + 0.9 * h) + bevel * 0.25 * (fo.y > 0.0 ? 1.0 : -0.5);
    col = mix(col, top, inside);
    col += vec3(1.0) * flash * inside * 0.6;
    col *= 0.75 + 0.25 * uBass;
    return col;
}

// ---------------------------------------------------------------- 3: Schallplatte

vec3 bgVinyl(vec2 p, vec2 uv) {
    vec3 col = coverBlur(p * 0.5) * 0.22 * uHasCover + pal(0.6) * 0.03;
    vec2 c = vec2(0.0, 0.0);
    vec2 d = p - c;
    float r = length(d);
    float R = 0.46 + 0.01 * uBass;
    float spin = uTravel * 2.2 + uTime * 0.6 - sin(uBeat * 3.14159) * uBeat * 0.5;   // Scratch bei Beats
    float a = atan(d.y, d.x);

    // Spektrum-Kranz um die Platte
    float bin = abs(a) / 3.14159;
    float e = spec(bin);
    float ringIn = R + 0.015;
    if (r > ringIn && r < ringIn + 0.02 + e * 0.12) {
        float seg = step(0.3, fract(bin * 60.0));
        col += pal(bin * 0.6) * seg * (0.6 + e);
    }
    col += pal(0.5) * 0.003 / (abs(r - R - 0.004) + 0.003) * (0.4 + uBass);

    if (r < R) {
        // Vinyl mit Rillen und feststehendem Lichtreflex
        float grooves = 0.5 + 0.5 * sin(r * 520.0);
        vec3 vinyl = vec3(0.025) + vec3(0.02) * grooves;
        float light = pow(abs(cos(a - 0.8)), 24.0) + pow(abs(cos(a + 2.2)), 40.0) * 0.6;
        vinyl += mix(vec3(0.6), pal(0.3), 0.4) * light * (0.12 + 0.08 * grooves) * smoothstep(0.17, 0.25, r);
        col = vinyl;
        // Etikett = Albumcover, dreht sich mit
        float L = 0.17;
        if (r < L) {
            vec2 lp = rot(spin) * d / (2.0 * L) + 0.5;
            col = coverSharp(vec2(lp.x, 1.0 - lp.y)) * (0.75 + 0.35 * uBeat);
            col *= smoothstep(0.012, 0.016, r);                 // Mittelloch
        }
        col *= smoothstep(R, R - 0.004, r);
    }

    // Tonarm
    vec2 pivot = vec2(0.56, 0.36);
    vec2 needle = vec2(0.26, -0.18 + 0.01 * sin(uTime * 0.7));
    float arm = segDist(p, pivot, needle);
    col = mix(col, vec3(0.75, 0.75, 0.8) * (0.6 + 0.4 * smoothstep(0.012, 0.0, arm)), smoothstep(0.009, 0.006, arm));
    col = mix(col, vec3(0.5), smoothstep(0.035, 0.03, length(p - pivot)));
    col = mix(col, vec3(0.85), smoothstep(0.02, 0.016, segDist(p, needle, needle + vec2(-0.03, -0.015))));
    return col;
}

// ---------------------------------------------------------------- 4: Kaleidoskop

vec3 bgKaleido(vec2 p, vec2 uv) {
    float r = length(p);
    float a = atan(p.y, p.x) + uTime * 0.12 + uTravel * 0.3;
    float N = 8.0;
    float seg = 6.28318 / N;
    a = mod(a, seg);
    a = abs(a - seg * 0.5);
    float zoom = 0.9 - 0.12 * uBass - 0.18 * uBeat;    // blüht bei Beats auf
    vec2 k = vec2(cos(a), sin(a)) * r * zoom * 1.7;
    k += vec2(0.15 + uTime * 0.03, 0.1 + uTime * 0.017);
    vec3 col = coverSharp(mirrorUv(k));
    col *= 0.55 + 0.25 * uBass + 0.35 * uBeat;
    // leuchtende Ringe
    col += pal(r * 0.8 - uTime * 0.05) * 0.004 / (abs(fract(r * 3.0 - uTime * 0.3) - 0.5) * 0.3 + 0.004) * 0.12 * (0.4 + uMid);
    return col;
}

// ---------------------------------------------------------------- 5: Minimal (Stil "Stapel")

vec3 bgMinimal(vec2 p, vec2 uv) {
    vec3 col = vec3(0.012, 0.010, 0.012);
    col += pal(0.0) * 0.045 * exp(-dot(p, p) * 3.0) * (0.5 + uBass);
    // leuchtender Bildschirmrand in der Akzentfarbe
    vec2 e = min(uv, 1.0 - uv) * vec2(uRes.x / uRes.y, 1.0);
    float g = exp(-e.x * 40.0) + exp(-e.y * 40.0);          // ohne Diagonalen in den Ecken
    float line = exp(-e.x * 220.0) + exp(-e.y * 220.0);
    col += pal(0.0) * min(g, 1.2) * (0.28 + 0.3 * uBass + 0.25 * uBeat);
    col += pal(0.0) * min(line, 1.0) * 0.45;
    return col;
}

// ---------------------------------------------------------------- 6: Cover gross (Stil "Sternbild")

vec3 bgCoverBig(vec2 p, vec2 uv) {
    float aspect = uRes.x / uRes.y;
    vec2 q = p - uCam.xy * 0.35;                                  // Parallaxe zur Kamera
    q = rot(sin(uTime * 0.031) * 0.025) * q;
    float zoom = 1.12 + 0.05 * sin(uTime * 0.043);
    vec2 cuv = vec2(q.x, -q.y) / (aspect * zoom) + 0.5
             + vec2(sin(uTime * 0.021), cos(uTime * 0.017)) * 0.025;
    vec3 c = coverSharp(clamp(cuv, 0.002, 0.998));
    float l = dot(c, vec3(0.299, 0.587, 0.114));
    c = mix(vec3(l), c, 0.85);                                    // leicht entsättigt
    c = 1.0 - exp(-c * 1.1);
    c *= 0.62 + 0.08 * uBass;
    c *= 1.0 - 0.35 * dot(p, p);
    if (uSepia > 0.5 && (uv.x < uPrimary.x || uv.x > uPrimary.z || uv.y < uPrimary.y || uv.y > uPrimary.w)) {
        float s = dot(c, vec3(0.299, 0.587, 0.114));
        c = vec3(s) * vec3(1.25, 1.0, 0.68) * 1.15;               // warmer Sepia-Ton
    }
    return c;
}

// ---------------------------------------------------------------- 7: Wolken (Stil "Sternbild")

float fbm6(vec2 p) {
    float v = 0.0, a = 0.5;
    mat2 m = mat2(1.6, 1.2, -1.2, 1.6);
    for (int i = 0; i < 6; i++) { v += a * noise(p); p = m * p; a *= 0.5; }
    return v;
}

vec3 sepiaOutside(vec3 c, vec2 uv) {
    if (uSepia > 0.5 && (uv.x < uPrimary.x || uv.x > uPrimary.z || uv.y < uPrimary.y || uv.y > uPrimary.w)) {
        float s = dot(c, vec3(0.299, 0.587, 0.114));
        c = vec3(s) * vec3(1.25, 1.0, 0.68) * 1.15;
    }
    return c;
}

float billow(vec2 p) {
    float v = 0.0, a = 0.5;
    mat2 m = mat2(1.6, 1.2, -1.2, 1.6);
    for (int i = 0; i < 6; i++) { v += a * abs(noise(p) * 2.0 - 1.0); p = m * p; a *= 0.5; }
    return v;
}

float cloudField(vec2 r) {
    // grosse Wolkenformen + kleinere Wölbungen
    float base = fbm6(r * 0.55);
    float puff = fbm6(r * 1.6 + 4.0) * 0.8 + fbm6(r * 4.0 + 9.0) * 0.2;
    return base * 0.7 + puff * 0.4 - 0.05;
}

vec3 bgClouds(vec2 p, vec2 uv) {
    vec2 q = (p - uCam.xy * 0.35) * 2.2;
    q += vec2(uTime * 0.009, uTime * 0.002);                       // Wolken ziehen langsam
    vec2 r = q + (vec2(fbm6(q * 0.3 + 3.1), fbm6(q * 0.3 + 8.7)) - 0.5) * 0.5;
    float d = cloudField(r);
    float dens = smoothstep(0.29, 0.47, d);
    // weiches Selbstschatten-Licht: Dichte Richtung Lichtquelle (oben links) aufsummieren
    vec2 Ld = normalize(vec2(-0.55, 0.8)) * 0.06;
    float acc = 0.0;
    for (int j = 1; j <= 4; j++) acc += max(cloudField(r + Ld * float(j)) - 0.40, 0.0);
    float lit = exp(-acc * 1.7);
    float rim = smoothstep(0.55, 0.36, d) * dens;                  // helle Ränder ("Silberstreifen")
    vec3 shadow = vec3(0.13, 0.135, 0.15);
    vec3 light = vec3(0.95, 0.93, 0.89);
    vec3 cloud = mix(shadow, light, clamp(lit * 0.95 + rim * 0.35, 0.0, 1.0));
    cloud *= 0.85 + 0.15 * smoothstep(0.45, 0.8, d);
    vec3 sky = mix(vec3(0.03, 0.03, 0.035), vec3(0.10, 0.10, 0.11), uv.y);
    vec3 col = mix(sky, cloud, dens);
    col *= 0.82 + 0.08 * uBass + 0.06 * uBeat;                     // gedämpft, damit die Schrift lesbar bleibt
    col *= 1.0 - 0.3 * dot(p, p);
    return sepiaOutside(col, uv);
}

// ---------------------------------------------------------------- Hauptteil

void main() {
    vec2 uv = gl_FragCoord.xy / uRes;
    vec2 p = (gl_FragCoord.xy - 0.5 * uRes) / uRes.y;

    // Glitch: horizontale Streifen springen bei Beats seitlich weg
    float slice = floor(uv.y * 28.0);
    float gh = hash21(vec2(slice, floor(uTime * 14.0)));
    float glitch = step(0.78, gh) * smoothstep(0.25, 0.9, uBeat);
    vec2 pg = p + vec2(glitch * (gh - 0.89) * 0.6, 0.0);

    int mode = int(uBgMode + 0.5);
    if (mode == 7) {
        fragColor = vec4(clamp(bgClouds(p, uv), 0.0, 1.0), 1.0);
        return;
    }
    if (mode == 6) {
        fragColor = vec4(clamp(bgCoverBig(p, uv), 0.0, 1.0), 1.0);
        return;
    }
    if (mode == 5) {
        fragColor = vec4(clamp(bgMinimal(p, uv), 0.0, 1.0), 1.0);
        return;
    }
    vec3 col;
    if (mode == 1) col = bgConcert(pg, uv);
    else if (mode == 2) col = bgMosaic(pg, uv);
    else if (mode == 3) col = bgVinyl(pg, uv);
    else if (mode == 4) col = bgKaleido(pg, uv);
    else col = bgFlow(pg, uv);

    // Schrift lesbar halten: helle Cover dämpfen und hinter dem Text ein dunkles Band
    col = 1.0 - exp(-col * 1.25);                                   // weiche Begrenzung statt Überstrahlen
    float lum = dot(col, vec3(0.299, 0.587, 0.114));
    col *= 1.0 - 0.35 * smoothstep(0.35, 0.8, lum);                  // sehr helle Stellen zusätzlich dämpfen
    if (mode != 3) col *= 1.0 - 0.6 * exp(-pow(p.y * 2.8, 2.0)) * smoothstep(0.95, 0.2, abs(p.x) / (uRes.x / uRes.y));
    else col *= 0.85;

    // Spektrum-Glühen am unteren Rand (nicht bei der Bühne, die hat ihren Boden)
    if (mode != 1) {
        float x = abs(uv.x - 0.5) * 2.0;
        float s = spec(x);
        col += pal(x * 0.5) * exp(-uv.y / (s * 0.12 + 0.01)) * s * 0.5;
    }

    col *= 0.94 + 0.06 * sin(gl_FragCoord.y * 1.6);
    col += pal(0.15) * uBeat * uBeat * 0.06;
    col += glitch * pal(gh) * 0.12;
    col *= 1.0 - 0.4 * dot(p, p);
    fragColor = vec4(clamp(col, 0.0, 1.0), 1.0);
}
