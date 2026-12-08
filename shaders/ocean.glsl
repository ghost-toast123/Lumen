// Szene: Ozean bei Nacht – Wellen, die mit dem Bass höher werden, Mond und Spiegelungen

float waves(vec2 p) {
    float t = uTime;
    float a = 0.35 + 1.1 * uBass;
    float h = 0.0;
    h += sin(dot(p, vec2(0.8, 0.6)) * 0.9 + t * 1.1) * 0.50;
    h += sin(dot(p, vec2(-0.6, 0.8)) * 1.4 + t * 1.5) * 0.30;
    h += sin(dot(p, vec2(0.3, -0.95)) * 2.3 + t * 2.0) * 0.15 * (0.5 + uMid);
    h += sin(dot(p, vec2(0.95, 0.3)) * 3.7 + t * 2.8) * 0.08 * (0.5 + uHigh * 1.5);
    h += (noise(p * 1.3 + t * 0.25) - 0.5) * 0.25;
    return h * a * 0.55;
}

vec3 sky(vec3 rd) {
    vec3 moonDir = normalize(vec3(0.25, 0.28, 1.0));
    float y = max(rd.y, 0.0);
    vec3 c = mix(pal(0.6) * 0.35, vec3(0.01, 0.01, 0.035), smoothstep(0.0, 0.45, y));
    float m = dot(rd, moonDir);
    c += vec3(1.0, 0.97, 0.9) * smoothstep(0.9993, 0.9996, m) * 1.2;
    c += pal(0.55) * pow(max(m, 0.0), 60.0) * (0.35 + 0.4 * uBass);
    vec2 sp = rd.xy / max(rd.z, 0.1) * 90.0;
    float h = hash21(floor(sp));
    c += step(0.988, h) * smoothstep(0.35, 0.0, length(fract(sp) - 0.5)) * smoothstep(0.05, 0.3, y)
       * (0.6 + 0.4 * sin(uTime * 2.0 + h * 50.0));
    return c;
}

void main() {
    vec2 p = (gl_FragCoord.xy - 0.5 * uRes) / uRes.y;
    vec3 ro = vec3(0.0, 2.3, uTravel * 4.0);
    vec3 rd = normalize(vec3(p.x, p.y - 0.12, 1.0));
    vec3 col = sky(rd);

    if (rd.y < 0.0) {
        float t = (ro.y - 1.6) / -rd.y;   // oberhalb der höchsten Welle starten
        bool hit = false;
        for (int i = 0; i < 90; i++) {
            vec3 pos = ro + rd * t;
            float d = pos.y - waves(pos.xz);
            if (d < 0.004 * t) { hit = true; break; }
            t += max(d * 0.55, 0.01 * t);
            if (t > 120.0) break;
        }
        vec3 pos = ro + rd * t;
        vec2 e = vec2(0.04 * (1.0 + t * 0.05), 0.0);
        vec3 n = normalize(vec3(waves(pos.xz - e.xy) - waves(pos.xz + e.xy), 2.0 * e.x,
                                waves(pos.xz - e.yx) - waves(pos.xz + e.yx)));
        vec3 refl = reflect(rd, n);
        float fres = pow(1.0 - max(dot(-rd, n), 0.0), 4.0) * 0.9 + 0.1;
        vec3 water = pal(0.62) * 0.04 + pal(0.3) * 0.03 * max(n.y, 0.0);
        vec3 wc = mix(water, sky(refl), fres);
        // Schaum auf den Kämmen bei starkem Bass/Beat
        float crest = smoothstep(0.35, 0.8, waves(pos.xz) / (0.35 + 1.1 * uBass + 1e-3));
        wc += pal(0.5) * crest * (0.15 + 0.6 * uBeat);
        float fog = exp(-t * 0.025);
        col = mix(sky(vec3(rd.x, 0.0, rd.z)), wc, fog);
        if (!hit) col = sky(vec3(rd.x, 0.001, rd.z));
    }

    col *= 1.0 - 0.3 * dot(p, p);
    fragColor = vec4(tonemap(col * 1.2), 1.0);
}
