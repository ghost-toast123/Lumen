#version 330
// Gemeinsame Uniforms und Hilfsfunktionen für alle Szenen.
uniform vec2  uRes;      // Auflösung in Pixeln
uniform float uTime;     // Sekunden seit Start
uniform float uBass;     // 0..1
uniform float uMid;      // 0..1
uniform float uHigh;     // 0..1
uniform float uLevel;    // Gesamtlautstärke 0..1
uniform float uBeat;     // springt bei einem Beat auf 1 und klingt ab
uniform float uTravel;   // aufsummierte "Fluggeschwindigkeit" (für Sterne)
uniform float uHue;      // Farbverschiebung des Themes
uniform vec3  uColA;     // Theme-Farben
uniform vec3  uColB;
uniform vec3  uColC;
uniform sampler2D uSpec; // 64x1 Spektrum (tief -> hoch)
uniform sampler2D uHist; // 64x64 Spektrum-Verlauf (Zeile 0 = neueste)
uniform sampler2D uCover;      // Albumcover, weichgezeichnet
uniform sampler2D uCoverSharp; // Albumcover, scharf
uniform float uHasCover;       // 1 wenn ein Cover da ist
uniform vec3  uCam;            // Kamera (Tunnel-Szene)
uniform float uFocal;          // Brennweite (Tunnel-Szene)
uniform float uScroll;         // Songtext-Fortschritt (Tunnel-Szene)

out vec4 fragColor;

const float PI = 3.14159265;

float spec(float x) {
    return texture(uSpec, vec2(clamp(x, 0.0, 1.0) * 0.98 + 0.01, 0.5)).r;
}

// Farbverlauf über die drei Theme-Farben, t läuft periodisch
vec3 pal(float t) {
    t = fract(t + uHue);
    vec3 c = mix(uColA, uColB, smoothstep(0.0, 0.5, t));
    c = mix(c, uColC, smoothstep(0.4, 0.8, t));
    c = mix(c, uColA, smoothstep(0.8, 1.0, t));
    return c;
}

float hash21(vec2 p) {
    p = fract(p * vec2(123.34, 456.21));
    p += dot(p, p + 45.32);
    return fract(p.x * p.y);
}

float noise(vec2 p) {
    vec2 i = floor(p), f = fract(p);
    f = f * f * (3.0 - 2.0 * f);
    float a = hash21(i), b = hash21(i + vec2(1, 0));
    float c = hash21(i + vec2(0, 1)), d = hash21(i + vec2(1, 1));
    return mix(mix(a, b, f.x), mix(c, d, f.x), f.y);
}

float fbm(vec2 p) {
    float v = 0.0, a = 0.5;
    for (int i = 0; i < 4; i++) { v += a * noise(p); p *= 2.03; a *= 0.5; }
    return v;
}

mat2 rot(float a) { float c = cos(a), s = sin(a); return mat2(c, -s, s, c); }

vec3 tonemap(vec3 c) {
    c = 1.0 - exp(-c * 1.15);
    return pow(c, vec3(0.92));
}
