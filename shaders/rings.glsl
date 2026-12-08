// Szene: Frequenz-Ringe – kreisförmiges Neon-Spektrum
void main() {
    vec2 p = (gl_FragCoord.xy - 0.5 * uRes) / uRes.y;
    float r = length(p);
    float a = atan(p.x, p.y);              // 0 oben
    float t = abs(a) / PI;                 // gespiegelt: Bass oben, Höhen unten

    vec3 col = vec3(0.012, 0.01, 0.025) + pal(0.65) * 0.05 * fbm(p * 2.5 + uTime * 0.03);

    float base = 0.19 + 0.035 * uBass + 0.02 * uBeat;

    // Balken
    float nb = 72.0;
    float cell = fract(t * nb);
    float seg = (floor(t * nb) + 0.5) / nb;
    float s = spec(seg);
    float len = 0.012 + s * 0.30;
    float inBar = step(base, r) * step(r, base + len) * smoothstep(0.0, 0.08, cell) * smoothstep(0.78, 0.68, cell);
    float along = clamp((r - base) / max(len, 1e-3), 0.0, 1.0);
    vec3 barCol = pal(seg * 0.55 + 0.05);
    col += barCol * inBar * (0.55 + 1.1 * along);

    // weiches Glühen um die Balkenspitzen
    float center = 1.0 - abs(cell - 0.38) * 2.2;
    float tip = abs(r - (base + len));
    col += barCol * 0.006 / (tip + 0.006) * s * max(center, 0.0) * 0.6;

    // gespiegelte, kürzere Balken nach innen
    float lenIn = s * 0.07;
    float inBar2 = step(base - 0.012 - lenIn, r) * step(r, base - 0.012) * smoothstep(0.0, 0.08, cell) * smoothstep(0.78, 0.68, cell);
    col += barCol * inBar2 * 0.35;

    // Grundring
    col += pal(0.1) * 0.0022 / abs(r - base + 0.006) * (0.4 + uBass);

    // rotierende gestrichelte Echo-Ringe
    for (int i = 1; i <= 5; i++) {
        float fi = float(i);
        float rr = base * (1.0 - 0.13 * fi);
        float dir = mod(fi, 2.0) * 2.0 - 1.0;
        float ang = atan(p.y, p.x) + uTime * 0.15 * dir * (1.0 + uMid);
        float dash = smoothstep(0.35, 0.5, fract(ang * (5.0 + fi * 2.0) / (2.0 * PI)));
        col += pal(0.2 + 0.12 * fi) * 0.0012 / abs(r - rr) * dash * (0.25 + uMid * 1.2);
    }

    // äussere Wellen je nach Bass
    for (int i = 0; i < 3; i++) {
        float fi = float(i);
        float rr = 0.55 + fi * 0.12 + 0.02 * sin(a * 6.0 + uTime + fi) * uMid;
        col += pal(0.5 + fi * 0.1) * 0.0008 / abs(r - rr) * (0.15 + uBass * 0.8);
    }

    // Schockwelle bei Beats
    float sr = base + (1.0 - uBeat) * 1.1;
    col += pal(0.45) * 0.005 / abs(r - sr) * uBeat * uBeat;

    // Kern
    col += pal(0.05) * 0.012 / (r + 0.03) * (0.25 + uBass * 1.2);

    // Staubpartikel
    vec2 q = p * rot(uTime * 0.02) * 14.0;
    vec2 id = floor(q);
    float h = hash21(id);
    float d = length(fract(q) - 0.5 - (vec2(h, fract(h * 17.0)) - 0.5) * 0.6);
    col += pal(h) * smoothstep(0.06, 0.0, d) * step(0.82, h) * (0.3 + uHigh * 1.5) * smoothstep(0.15, 0.4, r);

    col *= 1.0 - 0.35 * r;
    fragColor = vec4(tonemap(col), 1.0);
}
