// Szene: Synthwave – Retro-Sonne, Berge aus dem Spektrum und ein Neon-Gitter, über das man fliegt

const float HOR = -0.06;   // Horizont

vec3 sunColor(float yy) {
    return mix(vec3(1.0, 0.88, 0.35), pal(0.0), clamp(0.55 - yy * 0.55, 0.0, 1.0));
}

void main() {
    vec2 p = (gl_FragCoord.xy - 0.5 * uRes) / uRes.y;
    vec3 col;
    vec2 sc = vec2(0.0, HOR + 0.21);
    float R = 0.21 + 0.015 * uBass + 0.008 * uBeat;

    if (p.y > HOR) {
        float sy = p.y - HOR;
        col = mix(pal(0.0) * 0.45, vec3(0.012, 0.004, 0.04), smoothstep(0.0, 0.5, sy));

        // Sterne
        vec2 sp = p * 70.0;
        float h = hash21(floor(sp));
        col += step(0.986, h) * smoothstep(0.35, 0.0, length(fract(sp) - 0.5))
             * (0.5 + 0.5 * sin(uTime * 3.0 + h * 40.0)) * smoothstep(0.12, 0.4, sy);

        // Sonne mit Streifen in der unteren Hälfte
        float r = length(p - sc);
        float yy = (p.y - sc.y) / R;
        float sun = smoothstep(R, R - 0.003, r);
        if (yy < 0.15) {
            float band = fract(yy * 7.0 - uTime * 0.35);
            float thick = clamp((0.15 - yy) * 0.55, 0.0, 0.75);
            sun *= step(thick, band);
        }
        col = mix(col, sunColor(yy), sun);
        col += sunColor(0.0) * exp(-max(r - R, 0.0) * 9.0) * (0.25 + 0.35 * uBass) * (1.0 - sun);

        // Berge: Silhouette aus Rauschen + Spektrum
        float x = p.x;
        float mh = 0.03 + 0.09 * fbm(vec2(x * 2.5 + 3.0, 1.7)) * smoothstep(0.05, 0.5, abs(x))
                 + spec(clamp(abs(x) * 0.9, 0.0, 1.0)) * 0.11 * smoothstep(0.08, 0.35, abs(x));
        float edge = HOR + mh;
        if (p.y < edge) {
            col = vec3(0.02, 0.006, 0.05) + pal(0.55) * 0.05 * (edge - p.y) * 10.0;
            col += pal(0.5) * smoothstep(0.006, 0.0, edge - p.y) * (0.6 + uBeat);
        }
        // Dunst am Horizont
        col += pal(0.0) * exp(-sy * 30.0) * 0.35;
    } else {
        // Boden: perspektivisches Gitter
        float d = HOR - p.y;
        float z = 0.32 / d;
        float x = p.x * z;
        float gz = z + uTravel * 7.0;
        vec2 g = vec2(x, gz);
        vec2 fw = fwidth(g) + 1e-4;
        vec2 gd = abs(fract(g) - 0.5);
        float lx = 1.0 - smoothstep(0.0, fw.x * 1.5, 0.5 - gd.x);
        float lz = 1.0 - smoothstep(0.0, fw.y * 1.5, 0.5 - gd.y);
        float line = max(lx, lz);

        // Felder leuchten nach dem Spektrum-Verlauf
        float bin = clamp(abs(floor(x) + 0.5) / 10.0, 0.0, 1.0);
        float row = clamp(z / 30.0, 0.0, 1.0);
        float e = texture(uHist, vec2(bin * 0.98 + 0.01, row)).r;

        float fade = exp(-z * 0.07);
        col = vec3(0.012, 0.004, 0.035);
        col += pal(0.6) * line * (0.55 + 0.9 * uBeat) * fade;
        col += pal(0.1 + bin * 0.4) * e * e * 0.35 * fade;
        // Spiegelung der Sonne
        col += sunColor(-0.5) * exp(-abs(p.x) * 10.0) * exp(-d * 6.0) * 0.35 * (0.8 + 0.4 * sin(z * 3.0 - uTime * 4.0));
        col += pal(0.0) * exp(-d * 30.0) * 0.45;
    }

    col *= 1.0 - 0.3 * dot(p, p);
    fragColor = vec4(tonemap(col * 1.1), 1.0);
}
