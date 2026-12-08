// Szene: Galaxie – rotierende Spiralarme, die mit dem Spektrum leuchten

void main() {
    vec2 p = (gl_FragCoord.xy - 0.5 * uRes) / uRes.y;
    vec2 g = p * rot(0.35);
    g.y *= 1.7;                       // schräg von oben betrachtet
    float r = length(g);
    float a = atan(g.y, g.x);
    float spin = uTravel * 0.5 + uTime * 0.03;

    // logarithmische Spirale mit zwei Armen
    float phase = a - log(r + 0.02) * 2.6 + spin;
    float arms = pow(0.5 + 0.5 * cos(phase * 2.0), 3.0);
    vec2 q = rot(spin + r * 3.0) * g;
    float dust = fbm(q * 5.0 + 3.0);
    float lanes = smoothstep(0.35, 0.65, fbm(q * 9.0 - 2.0));

    float energy = spec(clamp(r * 1.4, 0.0, 1.0));
    float b = arms * (0.4 + dust) * exp(-r * 2.3) * (0.5 + 1.8 * energy);
    vec3 col = mix(pal(0.08), pal(0.6), smoothstep(0.0, 0.7, r)) * b * 1.6;
    col *= 0.55 + 0.45 * lanes;
    col += pal(0.35) * pow(dust, 3.0) * exp(-r * 1.5) * 0.25;

    // heller Kern
    col += mix(vec3(1.0, 0.92, 0.8), pal(0.0), 0.25) * exp(-r * 11.0) * (0.7 + 1.6 * uBass);

    // Sterne im Vordergrund
    for (int i = 0; i < 2; i++) {
        float s = 40.0 + float(i) * 55.0;
        vec2 sp = (p + vec2(uTime * 0.002 * float(i + 1), 0.0)) * s;
        float h = hash21(floor(sp) + float(i) * 7.0);
        float st = step(0.975, h) * smoothstep(0.3, 0.0, length(fract(sp) - 0.5));
        col += mix(vec3(1.0), pal(h), 0.4) * st * (0.4 + 0.6 * sin(uTime * 2.5 + h * 60.0)) * (0.6 + uHigh);
    }

    // Ring, der bei Beats nach aussen läuft
    float rr = (1.0 - uBeat) * 0.9;
    col += pal(0.5) * 0.004 / (abs(r - rr) + 0.004) * uBeat * uBeat * 0.6;

    col += vec3(0.008, 0.005, 0.02);
    col *= 1.0 - 0.25 * dot(p, p);
    fragColor = vec4(tonemap(col), 1.0);
}
