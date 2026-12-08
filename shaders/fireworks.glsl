// Szene: Feuerwerk – jeder Beat zündet eine Rakete über einer Skyline am Wasser
uniform vec4 uBursts[8];   // x, y, Startzeit, Farbe
uniform vec4 uBurstsB[8];  // Grösse, Typ, -, -

const float WATER = -0.34;

float building(float x) {
    float id = floor(x * 14.0);
    float h = hash21(vec2(id, 3.1));
    return WATER + 0.03 + h * h * 0.16 * smoothstep(0.0, 0.25, abs((id + 0.5) / 14.0) + 0.1);
}

vec3 fireworks(vec2 p) {
    vec3 col = vec3(0.0);
    for (int i = 0; i < 8; i++) {
        vec4 b = uBursts[i];
        float age = uTime - b.z;
        if (age < 0.0 || age > 3.2) continue;
        float size = uBurstsB[i].x;
        float type = uBurstsB[i].y;
        float reach = size * 0.32 * (1.0 - exp(-age * 2.6));
        if (length(p - b.xy) > reach + 0.35 + 0.12 * age * age) continue;
        vec3 c1 = pal(b.w);
        vec3 c2 = pal(b.w + 0.25);
        // Blitz beim Zünden
        col += mix(vec3(1.0), c1, 0.5) * 0.015 / (length(p - b.xy) + 0.03) * exp(-age * 9.0);
        const int N = 36;
        for (int j = 0; j < N; j++) {
            float fj = float(j);
            float h1 = hash21(vec2(fj, b.w * 91.0 + float(i)));
            float ang = fj / float(N) * 6.28318 + h1 * 0.25;
            float spd = 0.75 + 0.35 * fract(h1 * 13.7);
            if (type > 0.5) spd *= (mod(fj, 2.0) < 1.0 ? 1.0 : 0.55);  // Doppelring
            vec2 dir = vec2(cos(ang), sin(ang));
            vec2 pp = b.xy + dir * reach * spd + vec2(0.0, -0.06 * age * age);
            vec2 tail = b.xy + dir * reach * spd * 0.82 + vec2(0.0, -0.06 * max(age - 0.12, 0.0) * max(age - 0.12, 0.0));
            // Abstand zu einer kurzen Spur (Linie tail -> pp)
            vec2 pa = p - tail, ba = pp - tail;
            float k = clamp(dot(pa, ba) / (dot(ba, ba) + 1e-6), 0.0, 1.0);
            float d = length(pa - ba * k);
            float fade = exp(-age * 1.25) * (0.65 + 0.35 * sin(age * 28.0 + fj * 3.0));
            vec3 c = mix(c1, c2, step(0.5, fract(h1 * 7.0)));
            col += c * (0.00045 / (d * d + 0.00004)) * fade * (0.3 + 0.7 * k);
        }
    }
    return col;
}

void main() {
    vec2 p = (gl_FragCoord.xy - 0.5 * uRes) / uRes.y;
    bool water = p.y < WATER;
    vec2 q = p;
    if (water) {
        q.y = 2.0 * WATER - p.y;
        q.x += sin(p.y * 90.0 + uTime * 3.0) * 0.004 * (WATER - p.y) * 10.0;
    }

    vec3 col = mix(pal(0.6) * 0.12, vec3(0.006, 0.004, 0.02), smoothstep(WATER, 0.5, q.y));
    vec2 sp = q * 80.0;
    float h = hash21(floor(sp));
    col += step(0.99, h) * smoothstep(0.3, 0.0, length(fract(sp) - 0.5)) * 0.6;
    col += fireworks(q);

    // Skyline mit Fenstern
    float bh = building(q.x);
    if (q.y < bh) {
        vec2 w = vec2(q.x * 70.0, q.y * 85.0);
        float lit = step(0.72, hash21(floor(w))) * step(0.25, fract(w.x)) * step(0.3, fract(w.y));
        col = vec3(0.01, 0.008, 0.02) + pal(hash21(floor(w) * 0.37)) * lit * 0.35 * (0.6 + 0.4 * uLevel);
    }
    if (water) col *= vec3(0.45, 0.5, 0.65);

    col *= 1.0 - 0.25 * dot(p, p);
    fragColor = vec4(tonemap(col), 1.0);
}
