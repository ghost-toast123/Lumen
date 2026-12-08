// Szene: Voxel-Landschaft – das Spektrum als Würfelstadt, die in die Ferne läuft
// x-Achse = Frequenz (gespiegelt um die Mitte), z-Achse = Zeit (vorne = jetzt)

const float GX = 32.0;   // halbe Breite in Zellen
const float GZ = 64.0;   // Tiefe in Zellen

float cellHeight(vec2 c) {
    if (c.x < -GX || c.x >= GX || c.y < 0.0 || c.y >= GZ) return 0.0;
    float bin = abs(c.x + 0.5) / GX;                      // 0 Mitte (Bass) .. 1 aussen (Höhen)
    float v = texture(uHist, vec2(bin * 0.98 + 0.01, (c.y + 0.5) / GZ)).r;
    return floor(v * 7.0) + 1.0;                          // gestapelte Würfel
}

void main() {
    vec2 p = (gl_FragCoord.xy - 0.5 * uRes) / uRes.y;

    vec3 ro = vec3(sin(uTime * 0.07) * 7.0, 19.0 + sin(uTime * 0.05) * 2.0, -14.0);
    vec3 ta = vec3(0.0, 0.0, 26.0);
    vec3 fw = normalize(ta - ro);
    vec3 rt = normalize(cross(vec3(0, 1, 0), fw));
    vec3 up = cross(fw, rt);
    vec3 rd = normalize(p.x * rt + p.y * up + 1.5 * fw);

    vec2 rdxz = rd.xz;
    rdxz.x = abs(rdxz.x) < 1e-5 ? 1e-5 : rdxz.x;
    rdxz.y = abs(rdxz.y) < 1e-5 ? 1e-5 : rdxz.y;

    vec2 cell = floor(ro.xz);
    vec2 stp = sign(rdxz);
    vec2 tDelta = abs(1.0 / rdxz);
    vec2 tMax = (cell + max(stp, 0.0) - ro.xz) / rdxz;

    float tEnter = 0.0;
    int axis = -1;
    float tHit = -1.0;
    vec3 n = vec3(0, 1, 0);
    float hHit = 0.0;
    bool floorHit = false;

    for (int i = 0; i < 220; i++) {
        float tExit = min(tMax.x, tMax.y);
        float h = cellHeight(cell);
        float yEn = ro.y + rd.y * tEnter;
        float yEx = ro.y + rd.y * tExit;
        if (h > 0.0 && min(yEn, yEx) <= h) {
            if (yEn <= h && axis >= 0) {
                tHit = tEnter;
                n = axis == 0 ? vec3(-stp.x, 0, 0) : vec3(0, 0, -stp.y);
            } else {
                tHit = (h - ro.y) / rd.y;
                n = vec3(0, 1, 0);
            }
            hHit = h;
            break;
        }
        if (yEx <= 0.0) {
            tHit = -ro.y / rd.y;
            floorHit = true;
            break;
        }
        if (tMax.x < tMax.y) { tEnter = tMax.x; tMax.x += tDelta.x; cell.x += stp.x; axis = 0; }
        else                 { tEnter = tMax.y; tMax.y += tDelta.y; cell.y += stp.y; axis = 1; }
        if (tEnter > 140.0) break;
    }

    // Himmel
    float horizon = clamp(rd.y * 3.0 + 0.4, 0.0, 1.0);
    vec3 sky = mix(pal(0.62) * 0.35, vec3(0.008, 0.006, 0.02), horizon);
    sky += pal(0.1) * 0.25 * exp(-abs(rd.y + 0.05) * 18.0) * (0.5 + uBass);
    vec3 col = sky;

    if (tHit > 0.0) {
        vec3 pos = ro + rd * tHit;
        vec3 lp = fract(pos);
        float fog = exp(-tHit * 0.022);
        if (floorHit) {
            vec2 g = abs(fract(pos.xz) - 0.5);
            float line = smoothstep(0.47, 0.5, max(g.x, g.y));
            vec3 fc = vec3(0.01, 0.01, 0.025) + pal(0.6) * line * 0.25 * (0.4 + uBass);
            col = mix(sky, fc, fog);
        } else {
            float hn = hHit / 8.0;
            vec3 c = pal(hn * 0.7 + cell.y * 0.004);
            // Würfelkanten
            vec3 e = abs(lp - 0.5);
            float edge;
            if (n.y > 0.5) edge = max(e.x, e.z);
            else if (abs(n.x) > 0.5) edge = max(e.y, e.z);
            else edge = max(e.x, e.y);
            float ed = smoothstep(0.42, 0.5, edge);
            float shade = n.y > 0.5 ? 1.0 : (abs(n.x) > 0.5 ? 0.4 : 0.6);
            vec3 cc = c * shade * 0.55;
            cc += c * ed * 1.4;                                   // leuchtende Kanten
            if (n.y > 0.5) cc += c * 0.5 * (0.4 + uBeat);       // leuchtende Oberseite
            float nearNow = exp(-cell.y * 0.15);                   // die neuesten Reihen strahlen
            cc *= 1.0 + nearNow * (0.8 + uBeat * 1.5);
            col = mix(sky, cc, fog);
        }
    }

    float r = length(p);
    col *= 1.0 - 0.25 * r;
    fragColor = vec4(tonemap(col), 1.0);
}
