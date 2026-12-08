// Szene: Songtext Kinetic – Hintergrund aus dem verschwommenen Albumcover mit Glitch auf den Beats
// (die Schrift selbst zeichnet lyricscenes.py darüber)

vec3 coverAt(vec2 q) {
    // q: Bildschirmkoordinaten um die Mitte -> Cover-UV (Bild füllt den Bildschirm)
    vec2 cuv = vec2(q.x, -q.y) + 0.5;
    return texture(uCover, clamp(cuv, 0.001, 0.999)).rgb;
}

void main() {
    vec2 uv = gl_FragCoord.xy / uRes;
    vec2 p = (gl_FragCoord.xy - 0.5 * uRes) / uRes.y;

    // Glitch: horizontale Streifen springen bei Beats seitlich weg
    float slice = floor(uv.y * 28.0);
    float gh = hash21(vec2(slice, floor(uTime * 14.0)));
    float glitch = step(0.78, gh) * smoothstep(0.25, 0.9, uBeat);
    p.x += glitch * (gh - 0.89) * 0.6;

    // langsames Drehen, Zoomen und flüssiges Verziehen
    vec2 q = p * rot(sin(uTime * 0.045) * 0.35) * (0.62 - 0.06 * uBass - 0.04 * uBeat);
    q += 0.10 * vec2(fbm(q * 2.2 + uTime * 0.06), fbm(q * 2.2 - uTime * 0.05 + 7.3)) - 0.05;

    // RGB-Verschiebung, stärker auf dem Beat
    float sh = 0.004 + 0.025 * uBeat + 0.01 * uHigh;
    vec3 c;
    c.r = coverAt(q + vec2(sh, 0.0)).r;
    c.g = coverAt(q).g;
    c.b = coverAt(q - vec2(sh, 0.0)).b;

    // ohne Cover: wabernder Farbverlauf aus dem Theme
    float n = fbm(p * 1.5 + uTime * 0.05);
    vec3 fallback = mix(pal(0.0), pal(0.5), n) * (0.35 + 0.4 * fbm(p * 3.0 - uTime * 0.04));
    vec3 col = mix(fallback, c * 1.1, uHasCover);

    // abdunkeln, damit die Schrift lesbar bleibt
    col *= 0.38 + 0.18 * uBass;

    // Licht-Sweep
    float sweep = exp(-pow((p.x + p.y * 0.4) - mod(uTime * 0.35, 3.0) + 1.5, 2.0) * 6.0);
    col += pal(0.3) * sweep * 0.06;

    // Spektrum-Glühen am unteren Rand
    float x = abs(uv.x - 0.5) * 2.0;
    float s = spec(x);
    col += pal(x * 0.5) * exp(-uv.y / (s * 0.12 + 0.01)) * s * 0.5;

    // Scanlines + Blitz auf dem Beat
    col *= 0.94 + 0.06 * sin(gl_FragCoord.y * 1.6);
    col += pal(0.15) * uBeat * uBeat * 0.08;
    col += glitch * pal(gh) * 0.12;

    col *= 1.0 - 0.45 * dot(p, p);
    fragColor = vec4(clamp(col, 0.0, 1.0), 1.0);
}
