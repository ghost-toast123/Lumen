// Szene: Songtext 3D-Tunnel – Flug durch einen Tunnel, Wände mit Albumcover und Spektrum-Ringen
// (die Songtext-Zeilen im Raum zeichnet lyricscenes.py mit derselben Kamera darüber)

void main() {
    vec2 p = (gl_FragCoord.xy - 0.5 * uRes) / uRes.y;
    float focal = uFocal > 0.0 ? uFocal : 1.2;
    vec3 ro = vec3(uCam.xy, 0.0);
    vec3 rd = normalize(vec3(p, focal));

    const float R = 2.6;
    float a2 = dot(rd.xy, rd.xy);
    float b2 = 2.0 * dot(ro.xy, rd.xy);
    float c2 = dot(ro.xy, ro.xy) - R * R;
    float t = (-b2 + sqrt(max(b2 * b2 - 4.0 * a2 * c2, 0.0))) / (2.0 * a2 + 1e-6);
    vec3 hp = ro + rd * t;

    float zw = hp.z + uScroll * 4.5 + uTravel * 3.0;     // Weltposition entlang des Tunnels
    float ang = atan(hp.y, hp.x) / (2.0 * PI) + 0.5;

    // Spektrum-Verlauf: vorne = jetzt, hinten = älter (läuft auf dich zu)
    float bin = abs(ang - 0.5) * 2.0;
    float row = clamp(hp.z / 45.0, 0.0, 1.0);
    float e = texture(uHist, vec2(bin * 0.98 + 0.01, row)).r;

    // Wände: Albumcover gekachelt
    vec3 wallCover = texture(uCoverSharp, vec2(ang * 4.0, zw * 0.12)).rgb;
    vec3 wall = mix(pal(ang * 2.0) * 0.05, wallCover * 0.28, uHasCover);

    // Gitter: Ringe und Längslinien
    vec2 g = vec2(ang * 28.0, zw * 0.8);
    vec2 fw = fwidth(g) + 1e-4;
    vec2 gd = abs(fract(g) - 0.5) / fw;
    float lineRing = 1.0 - smoothstep(0.0, 1.5, (0.5 / fw.y - gd.y));
    float lineLong = 1.0 - smoothstep(0.0, 1.5, (0.5 / fw.x - gd.x));
    vec3 col = wall;
    col += pal(ang + zw * 0.015) * lineRing * (0.15 + 1.8 * e);
    col += pal(0.6) * lineLong * 0.12;
    col += pal(bin * 0.6 + 0.1) * e * e * 0.35;

    // Lichtpuls, der bei Beats durch den Tunnel rast
    float pulseZ = (1.0 - uBeat) * 40.0;
    col += pal(0.2) * exp(-abs(hp.z - pulseZ) * 0.6) * uBeat * 0.8;

    // Nebel in die Tiefe + Licht am Ende
    float fog = exp(-t * 0.055);
    vec3 deep = pal(0.55) * 0.06;
    col = mix(deep, col, fog);
    col += pal(0.1) * 0.06 / (length(p - uCam.xy * 0.05) * 6.0 + 0.25) * (0.5 + uBass * 1.5);

    col *= 1.0 - 0.35 * dot(p, p);
    fragColor = vec4(tonemap(col), 1.0);
}
