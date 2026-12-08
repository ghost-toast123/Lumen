// Szene: Partikel / Sterne – Flug durch ein Sternenfeld, Beats zünden Lichtstreifen
void main() {
    vec2 p = (gl_FragCoord.xy - 0.5 * uRes) / uRes.y;
    vec2 pr = p * rot(uTime * 0.025);
    float r = length(p);

    // Nebel im Hintergrund
    float neb = fbm(pr * 1.6 + vec2(uTime * 0.02, 0.0));
    float neb2 = fbm(pr * 3.1 - vec2(0.0, uTime * 0.015) + neb);
    vec3 col = pal(0.7) * pow(neb2, 3.0) * 0.35 * (0.6 + uBass * 0.8)
             + pal(0.3) * pow(neb, 4.0) * 0.18;

    const int L = 9;
    for (int i = 0; i < L; i++) {
        float fi = float(i) / float(L);
        float depth = fract(fi + uTravel);
        float scale = mix(22.0, 0.8, depth);
        float fade = smoothstep(0.0, 0.25, depth) * smoothstep(1.0, 0.85, depth);
        vec2 uv = pr * scale + fi * vec2(37.1, 91.7);
        vec2 id = floor(uv);
        vec2 gv = fract(uv) - 0.5;
        float n = hash21(id + fi * 13.0);
        if (n < 0.35) continue;                       // nicht jede Zelle hat einen Stern
        vec2 pos = (vec2(n, fract(n * 34.17)) - 0.5) * 0.6;
        vec2 dv = gv - pos;
        float d = length(dv);
        float band = fract(n * 7.13);
        float e = spec(band);
        float size = (0.25 + 0.75 * fract(n * 345.1)) * (0.5 + 1.6 * e + 0.6 * uHigh);
        float glow = 0.012 * size / (d + 0.004);
        float flare = max(0.0, 1.0 - abs(dv.x * dv.y) * 900.0) * size * 0.25 * e;
        float m = (glow + flare) * smoothstep(0.5, 0.15, d);
        col += mix(vec3(1.0), pal(band * 0.8), 0.7) * m * fade;
    }

    // Lichtstreifen bei Beats
    float ang = atan(p.y, p.x);
    float sid = floor(ang * 40.0);
    float ray = hash21(vec2(sid, floor(uTime * 2.0)));
    float streak = step(0.86, ray) * smoothstep(0.08, 0.6, r) * (1.0 - abs(fract(ang * 40.0) - 0.5) * 2.0);
    col += pal(ray) * streak * uBeat * 0.6;

    // Zentrum
    col += pal(0.55) * 0.02 / (r + 0.06) * (0.2 + uBass);

    col *= 1.0 - 0.3 * r;
    fragColor = vec4(tonemap(col), 1.0);
}
