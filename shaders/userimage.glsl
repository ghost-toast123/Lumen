// Szene: Eigenes Bild – dein Bild oder GIF, das auf die Musik reagiert
uniform sampler2D uUserImg;
uniform float uImgAspect;
uniform float uHasImg;

vec3 img(vec2 p, float zoom) {
    // Bild füllt den Bildschirm (wie "Füllen" bei Windows-Hintergründen)
    float sa = uRes.x / uRes.y;
    vec2 q = p / zoom;
    vec2 uv;
    if (uImgAspect > sa) uv = vec2(q.x / uImgAspect, q.y) + 0.5;
    else uv = vec2(q.x / sa, q.y * uImgAspect / sa) + 0.5;
    uv.y = 1.0 - uv.y;
    return texture(uUserImg, clamp(uv, 0.001, 0.999)).rgb;
}

void main() {
    vec2 p = (gl_FragCoord.xy - 0.5 * uRes) / uRes.y;
    vec2 uv = gl_FragCoord.xy / uRes;
    float zoom = 1.02 + 0.035 * uBass + 0.02 * uBeat;               // pulsiert mit dem Bass
    vec2 drift = vec2(sin(uTime * 0.05), cos(uTime * 0.04)) * 0.008;
    float sh = 0.002 + 0.012 * uBeat;                                // Farbversatz auf dem Beat
    vec3 c = vec3(img(p + drift + vec2(sh, 0.0), zoom).r,
                  img(p + drift, zoom).g,
                  img(p + drift - vec2(sh, 0.0), zoom).b);
    vec3 fallback = mix(pal(0.0), pal(0.5), fbm(p * 2.0 + uTime * 0.05)) * 0.4;
    c = mix(fallback, c, uHasImg);
    // Glühen: helle Stellen leuchten im Takt stärker
    float l = dot(c, vec3(0.299, 0.587, 0.114));
    c += c * smoothstep(0.55, 1.0, l) * (0.25 * uBass + 0.35 * uBeat);
    // Spektrum am unteren Rand
    float x = abs(uv.x - 0.5) * 2.0;
    float s = spec(x);
    c += pal(x * 0.5) * exp(-uv.y / (s * 0.1 + 0.008)) * s * 0.6;
    c *= 1.0 - 0.3 * dot(p, p);
    fragColor = vec4(clamp(c, 0.0, 1.0), 1.0);
}
