// Szene: Flüssiger Blob – schimmernde Metaballs, die mit der Musik wabern
float smin(float a, float b, float k) {
    float h = clamp(0.5 + 0.5 * (b - a) / k, 0.0, 1.0);
    return mix(b, a, h) - k * h * (1.0 - h);
}

float map(vec3 p) {
    float t = uTime * 0.55;
    float d = 1e5;
    for (int i = 0; i < 6; i++) {
        float fi = float(i);
        vec3 c = vec3(sin(t * 0.7 + fi * 1.3) * 0.95,
                      sin(t * 0.53 + fi * 2.1) * 0.55,
                      cos(t * 0.61 + fi * 1.7) * 0.6);
        float rad = 0.30 + 0.20 * spec(fi / 6.0 * 0.45) + 0.05 * uBass;
        d = smin(d, length(p - c) - rad, 0.55);
    }
    float w = 0.05 * (0.25 + uMid * 1.3);
    d += w * sin(p.x * 5.0 + uTime * 2.1) * sin(p.y * 5.0 + uTime * 1.7) * sin(p.z * 5.0 + uTime * 1.3);
    return d;
}

vec3 calcNormal(vec3 p) {
    const vec2 k = vec2(1, -1);
    const float h = 0.002;
    return normalize(k.xyy * map(p + k.xyy * h) + k.yyx * map(p + k.yyx * h) +
                     k.yxy * map(p + k.yxy * h) + k.xxx * map(p + k.xxx * h));
}

void main() {
    vec2 p = (gl_FragCoord.xy - 0.5 * uRes) / uRes.y;
    vec3 ro = vec3(0.0, 0.0, 3.3);
    vec3 rd = normalize(vec3(p, -1.6));

    float t = 0.0, glow = 0.0;
    bool hit = false;
    for (int i = 0; i < 80; i++) {
        float d = map(ro + rd * t);
        glow += 0.015 / (1.0 + d * d * 30.0);
        if (d < 0.001) { hit = true; break; }
        t += d * 0.8;
        if (t > 8.0) break;
    }

    float r = length(p);
    vec3 col = vec3(0.01, 0.008, 0.02) + pal(0.75) * 0.06 * (1.0 - r);
    col += pal(0.6) * glow * (0.35 + uBass * 1.2);

    if (hit) {
        vec3 pos = ro + rd * t;
        vec3 n = calcNormal(pos);
        vec3 v = -rd;
        float fres = pow(1.0 - max(dot(n, v), 0.0), 3.0);
        vec3 l1 = normalize(vec3(0.6, 0.8, 0.5));
        vec3 l2 = normalize(vec3(-0.7, -0.3, 0.4));
        float dif = max(dot(n, l1), 0.0);
        float dif2 = max(dot(n, l2), 0.0);
        float spc = pow(max(dot(reflect(-l1, n), v), 0.0), 40.0);
        vec3 base = pal(dot(n, vec3(0.3, 0.6, 0.2)) * 0.5 + uTime * 0.02 + fres * 0.4);
        col = base * (0.12 + 0.65 * dif) + pal(0.35) * dif2 * 0.25;
        col += pal(0.55) * fres * (0.8 + uHigh * 1.5);
        col += vec3(1.0) * spc * (0.6 + uBeat);
    }

    col *= 1.0 - 0.3 * r;
    fragColor = vec4(tonemap(col), 1.0);
}
