import { Drape } from './drape.js';
import { THREE, EffectComposer, UnrealBloomPass, OutputPass, ShaderPass } from './vendor.js';
document.body.style.transform = "translateZ(0)";
document.body.style.backfaceVisibility = "hidden";
document.body.style.perspective = "1000px";


const scene = new THREE.Scene();
scene.background = null;

const camera = new THREE.PerspectiveCamera(
  75,
  window.innerWidth / window.innerHeight,
  0.1,
  1000
);
camera.position.z = 20;


const renderer = new THREE.WebGLRenderer({
  antialias: true,
  powerPreference: "high-performance",
  alpha: true,
  premultipliedAlpha: false,
  stencil: false,
  depth: true,
  preserveDrawingBuffer: false
});
renderer.setSize(window.innerWidth, window.innerHeight);
renderer.toneMapping = THREE.ACESFilmicToneMapping;
renderer.toneMappingExposure = 0.9;
renderer.setClearColor(0x000000, 0);
document.body.appendChild(renderer.domElement);

renderer.domElement.style.position = "absolute";
renderer.domElement.style.top = "0";
renderer.domElement.style.left = "0";
renderer.domElement.style.zIndex = "2";
renderer.domElement.style.pointerEvents = "auto";
renderer.domElement.style.background = "transparent";

const originalBloomSettings = {
  strength: 0.30,
  radius: 1.19,
  threshold: 0.0
};

const composer = new EffectComposer(renderer);
// Keep original coverage separate. Black sockets and eyelids must stay opaque
// even when the glow pass adds light to otherwise transparent pixels.
const base = new THREE.WebGLRenderTarget(innerWidth, innerHeight, { type: THREE.HalfFloatType });
const copy = new ShaderPass({
  uniforms: { source: { value: null } },
  vertexShader: `varying vec2 uv0; void main(){ uv0=uv; gl_Position=projectionMatrix*modelViewMatrix*vec4(position,1.); }`,
  fragmentShader: `varying vec2 uv0; uniform sampler2D source; void main(){ gl_FragColor=texture2D(source,uv0); }`
});
copy.uniforms.source.value = base.texture;
composer.addPass(copy);
function renderScene() {
  renderer.setRenderTarget(base);
  renderer.render(scene, camera);
  renderer.setRenderTarget(null);
  composer.render();
}

const bloomPass = new UnrealBloomPass(
  new THREE.Vector2(window.innerWidth, window.innerHeight),
  originalBloomSettings.strength,
  originalBloomSettings.radius,
  originalBloomSettings.threshold
);
composer.addPass(bloomPass);


// Analog Decay Shader with simple black/white mode
const analogDecayShader = {
  uniforms: {
    tDiffuse: { value: null },
    original: { value: null },
    uTime: { value: 0.0 },
    uResolution: {
      value: new THREE.Vector2(window.innerWidth, window.innerHeight)
    },
    uAnalogGrain: { value: 0.4 },
    uAnalogBleeding: { value: 1.0 },
    uAnalogVSync: { value: 1.0 },
    uAnalogScanlines: { value: 1.0 },
    uAnalogVignette: { value: 1.0 },
    uAnalogJitter: { value: 0.4 },
    uAnalogIntensity: { value: 0.6 },
    uLimboMode: { value: 0.0 }
  },

  vertexShader: `
    varying vec2 vUv;
    void main() {
      vUv = uv;
      gl_Position = projectionMatrix * modelViewMatrix * vec4(position, 1.0);
    }
  `,

  fragmentShader: `
    uniform sampler2D tDiffuse;
    uniform sampler2D original;
    uniform float uTime;
    uniform vec2 uResolution;
    uniform float uAnalogGrain;
    uniform float uAnalogBleeding;
    uniform float uAnalogVSync;
    uniform float uAnalogScanlines;
    uniform float uAnalogVignette;
    uniform float uAnalogJitter;
    uniform float uAnalogIntensity;
    uniform float uLimboMode;
    
    varying vec2 vUv;
    
    float random(vec2 st) {
      return fract(sin(dot(st.xy, vec2(12.9898, 78.233))) * 43758.5453123);
    }
    
    float random(float x) {
      return fract(sin(x) * 43758.5453123);
    }
    
    // Advanced procedural grain based on film grain simulation
    float gaussian(float z, float u, float o) {
      return (1.0 / (o * sqrt(2.0 * 3.1415))) * exp(-(((z - u) * (z - u)) / (2.0 * (o * o))));
    }
    
    vec3 grain(vec2 uv, float time, float intensity) {
      float seed = dot(uv, vec2(12.9898, 78.233));
      float noise = fract(sin(seed) * 43758.5453 + time * 2.0);
      noise = gaussian(noise, 0.0, 0.5 * 0.5);
      
      return vec3(noise) * intensity;
    }
    
    void main() {
      vec2 uv = vUv;
      float time = uTime * 1.8;
      
      // Analog Jitter - temporal instability
      vec2 jitteredUV = uv;
      if (uAnalogJitter > 0.01) {
        float jitterAmount = (random(vec2(floor(time * 60.0))) - 0.5) * 0.003 * uAnalogJitter * uAnalogIntensity;
        jitteredUV.x += jitterAmount;
        jitteredUV.y += (random(vec2(floor(time * 30.0) + 1.0)) - 0.5) * 0.001 * uAnalogJitter * uAnalogIntensity;
      }
      
      // VHS-style vertical sync roll
      if (uAnalogVSync > 0.01) {
        float vsyncRoll = sin(time * 2.0 + uv.y * 100.0) * 0.02 * uAnalogVSync * uAnalogIntensity;
        float vsyncChance = step(0.95, random(vec2(floor(time * 4.0))));
        jitteredUV.y += vsyncRoll * vsyncChance;
      }
      
      vec4 color = texture2D(tDiffuse, jitteredUV);
      
      // Color bleeding/channel separation
      if (uAnalogBleeding > 0.01) {
        float bleedAmount = 0.012 * uAnalogBleeding * uAnalogIntensity;
        float offsetPhase = time * 1.5 + uv.y * 20.0;
        
        vec2 redOffset = vec2(sin(offsetPhase) * bleedAmount, 0.0);
        vec2 blueOffset = vec2(-sin(offsetPhase * 1.1) * bleedAmount * 0.8, 0.0);
        
        float r = texture2D(tDiffuse, jitteredUV + redOffset).r;
        float g = texture2D(tDiffuse, jitteredUV).g;
        float b = texture2D(tDiffuse, jitteredUV + blueOffset).b;
        
        color = vec4(r, g, b, color.a);
      }
      
      // Derive coverage before grain adds light to empty pixels.
      float signal = max(color.r, max(color.g, color.b));
      float coverage = smoothstep(0.009, 0.045, signal);
      coverage *= 1.0 - smoothstep(0.34, 0.49, length(uv - 0.5));

      // Improved procedural film grain
      if (uAnalogGrain > 0.01) {
        vec3 grainEffect = grain(uv, time, 0.075 * uAnalogGrain * uAnalogIntensity);
        grainEffect *= (1.0 - color.rgb);
        color.rgb += grainEffect;
      }
      
      // Scanlines
      if (uAnalogScanlines > 0.01) {
        float scanlineFreq = 600.0 + uAnalogScanlines * 400.0;
        float scanlinePattern = sin(uv.y * scanlineFreq) * 0.5 + 0.5;
        float scanlineIntensity = 0.1 * uAnalogScanlines * uAnalogIntensity;
        color.rgb *= (1.0 - scanlinePattern * scanlineIntensity);
        
        float horizontalLines = sin(uv.y * scanlineFreq * 0.1) * 0.02 * uAnalogScanlines * uAnalogIntensity;
        color.rgb *= (1.0 - horizontalLines);
      }
      
      // Vignetting
      if (uAnalogVignette > 0.01) {
        vec2 vignetteUV = (uv - 0.5) * 2.0;
        float vignette = 1.0 - dot(vignetteUV, vignetteUV) * 0.3 * uAnalogVignette * uAnalogIntensity;
        color.rgb *= vignette;
      }
      
      // Calculate smooth alpha based on max color component to preserve soft bloom gradients
      float maxColor = max(color.r, max(color.g, color.b));
      
      // Subtract a tiny amount to hide the faint atmosphere box (0.002) and smoothly fade out
      float alpha = max(0.0, maxColor - 0.005);
      
      // Preserve the low-intensity falloff of the halo.
      alpha = min(1.0, alpha * 1.5) * coverage;
      vec4 raw = texture2D(original, jitteredUV);
      alpha = max(alpha, raw.a * (1.0 - smoothstep(0.34, 0.49, length(uv - 0.5))));
      if (raw.a > 0.85 && max(raw.r, max(raw.g, raw.b)) < 0.09) {
        color.rgb = mix(raw.rgb, color.rgb, 0.16);
      }
      
      // Reveal a little of the blurred orange light in empty pixels.
      // Work from the bloom signal before grain so no canvas tint leaks out.
      float halo = (1.0 - raw.a) * smoothstep(0.008, 0.22, signal)
                   * (1.0 - smoothstep(0.064, 0.218, length(uv - 0.5)));
      alpha = max(alpha, 0.255 * halo);
      color.rgb += vec3(1.45, 0.32, 0.012) * halo;

      // Double-sided faces and bloom both accumulate alpha. Set the final
      // translucency here, keeping the dark eye sockets and lids legible.
      alpha *= 1.0 - 0.18 * smoothstep(0.16, 0.64, raw.r);

      // Simple Limbo Mode (Black and White)
      if (uLimboMode > 0.5) {
        float gray = dot(color.rgb, vec3(0.299, 0.587, 0.114));
        color.rgb = vec3(gray);
      }
      
      // Output with standard alpha (premultiplied is not strictly necessary if alpha is high enough,
      // but we premultiply to avoid dark fringing on white backgrounds)
      gl_FragColor = vec4(color.rgb * alpha, alpha);
    }
  `
};

const analogDecayPass = new ShaderPass(analogDecayShader);
analogDecayPass.uniforms.original.value = base.texture;
composer.addPass(analogDecayPass);

const outputPass = new OutputPass();
composer.addPass(outputPass);

const params = {
  bodyColor: 0x0f2027, glowColor: "orange", eyeGlowColor: "green",
  ghostOpacity: 0.88, emissiveIntensity: 2.65, pulseSpeed: 1.6, pulseIntensity: 0.24,
  rimLightIntensity: 1.8, particleCount: 250, particleDecayRate: 0.005,
  particleColor: "orange", createParticlesOnlyWhenMoving: true, particleCreationRate: 5,
  fireflyGlowIntensity: 2.6, fireflySpeed: 0.04, limboMode: false
};

// Fluorescent color palette
const fluorescentColors = {
  cyan: 0x00ffff,
  lime: 0x00ff00,
  magenta: 0xff00ff,
  yellow: 0xffff00,
  orange: 0xff4500,
  pink: 0xff1493,
  purple: 0x9400d3,
  blue: 0x0080ff,
  green: 0x00ff80,
  red: 0xff0040,
  teal: 0x00ffaa,
  violet: 0x8a2be2
};

const ambientLight = new THREE.AmbientLight(0x0a0a2e, 0.08);
scene.add(ambientLight);

const ghostGroup = new THREE.Group();
scene.add(ghostGroup);

const ghostGeometry = new THREE.SphereGeometry(2, 40, 40);

const positionAttribute = ghostGeometry.getAttribute("position");
const positions = positionAttribute.array;
for (let i = 0; i < positions.length; i += 3) {
  if (positions[i + 1] < -0.2) {
    const x = positions[i];
    const z = positions[i + 2];
    const noise1 = Math.sin(x * 5) * 0.35;
    const noise2 = Math.cos(z * 4) * 0.25;
    const noise3 = Math.sin((x + z) * 3) * 0.15;
    const combinedNoise = noise1 + noise2 + noise3;
    positions[i + 1] = -2.0 + combinedNoise;
  }
}
ghostGeometry.computeVertexNormals();

// Ghost material
const ghostMaterial = new THREE.MeshStandardMaterial({
  color: params.bodyColor,
  transparent: true,
  opacity: params.ghostOpacity,
  emissive: fluorescentColors[params.glowColor],
  emissiveIntensity: params.emissiveIntensity,
  roughness: 0.02,
  metalness: 0.0,
  side: THREE.DoubleSide,
  alphaTest: 0.1
});

const cloth = new Drape(THREE, ghostGeometry);
// The core is emissive, so use the simulated normals to shade the folds
// lightly during a grab. Leave the original lighting untouched at rest.
const foldLight = {value: 0};
ghostMaterial.onBeforeCompile = shader => {
  shader.uniforms.foldLight = foldLight;
  // Point lights have finite range. Skip the BRDF for fireflies whose
  // attenuated contribution is zero. Keep the exact same lighting in range.
  const lights = THREE.ShaderChunk.lights_fragment_begin.replace(
    'RE_Direct( directLight,', 'if (directLight.visible) RE_Direct( directLight,');
  shader.fragmentShader = shader.fragmentShader.replace('#include <lights_fragment_begin>', lights);
  shader.fragmentShader = 'uniform float foldLight;\n' + shader.fragmentShader.replace(
    '#include <emissivemap_fragment>',
    `#include <emissivemap_fragment>
     float facing = clamp(dot(normal, vec3(-0.48, 0.24, 0.84)), 0.0, 1.0);
     totalEmissiveRadiance *= 1.0 + foldLight * (0.41*facing - 0.32);`
  );
};
const ghostBody = new THREE.Mesh(ghostGeometry, ghostMaterial);
ghostGroup.add(ghostBody);

// Rim lights
const rimLight1 = new THREE.DirectionalLight(
  0x4a90e2,
  params.rimLightIntensity
);
rimLight1.position.set(-8, 6, -4);
scene.add(rimLight1);

const rimLight2 = new THREE.DirectionalLight(
  0x50e3c2,
  params.rimLightIntensity * 0.7
);
rimLight2.position.set(8, -4, -6);
scene.add(rimLight2);


// Improved eyes function - 50% bigger eyes
function createEyes() {
  const eyeGroup = new THREE.Group();
  ghostGroup.add(eyeGroup);

  const socketGeometry = new THREE.SphereGeometry(0.45, 16, 16);
  const socketMaterial = new THREE.MeshBasicMaterial({
    color: 0x000000,
    transparent: false
  });

  // Left eye socket - positioned better
  const leftSocket = new THREE.Mesh(socketGeometry, socketMaterial);
  leftSocket.position.set(-0.7, 0.6, 1.9);
  leftSocket.scale.set(1.1, 1.0, 0.6);
  eyeGroup.add(leftSocket);

  // Right eye socket
  const rightSocket = new THREE.Mesh(socketGeometry, socketMaterial);
  rightSocket.position.set(0.7, 0.6, 1.9);
  rightSocket.scale.set(1.1, 1.0, 0.6);
  eyeGroup.add(rightSocket);

  const eyeGeometry = new THREE.SphereGeometry(0.3, 12, 12);

  // Left eye glow
  const leftEyeMaterial = new THREE.MeshBasicMaterial({
    color: fluorescentColors[params.eyeGlowColor],
    transparent: true,
    opacity: 0
  });
  const leftEye = new THREE.Mesh(eyeGeometry, leftEyeMaterial);
  leftEye.position.set(-0.7, 0.6, 2.0);
  eyeGroup.add(leftEye);

  // Right eye glow
  const rightEyeMaterial = new THREE.MeshBasicMaterial({
    color: fluorescentColors[params.eyeGlowColor],
    transparent: true,
    opacity: 0
  });
  const rightEye = new THREE.Mesh(eyeGeometry, rightEyeMaterial);
  rightEye.position.set(0.7, 0.6, 2.0);
  eyeGroup.add(rightEye);

  const outerGlowGeometry = new THREE.SphereGeometry(0.525, 12, 12);

  const leftOuterGlowMaterial = new THREE.MeshBasicMaterial({
    color: fluorescentColors[params.eyeGlowColor],
    transparent: true,
    opacity: 0,
    side: THREE.BackSide
  });
  const leftOuterGlow = new THREE.Mesh(
    outerGlowGeometry,
    leftOuterGlowMaterial
  );
  leftOuterGlow.position.set(-0.7, 0.6, 1.95);
  eyeGroup.add(leftOuterGlow);

  const rightOuterGlowMaterial = new THREE.MeshBasicMaterial({
    color: fluorescentColors[params.eyeGlowColor],
    transparent: true,
    opacity: 0,
    side: THREE.BackSide
  });
  const rightOuterGlow = new THREE.Mesh(
    outerGlowGeometry,
    rightOuterGlowMaterial
  );
  rightOuterGlow.position.set(0.7, 0.6, 1.95);
  eyeGroup.add(rightOuterGlow);

  return {
    eyeGroup, leftSocket, rightSocket,
    leftEye,
    rightEye,
    leftEyeMaterial,
    rightEyeMaterial,
    leftOuterGlow,
    rightOuterGlow,
    leftOuterGlowMaterial,
    rightOuterGlowMaterial
  };
}

const eyes = createEyes();

// Curves are attached to the same 3D face as the original sockets.
const lids = new THREE.Group();
ghostGroup.add(lids);
const ink = new THREE.MeshBasicMaterial({color:0x29152b});
const curves = [];
for (const side of [-1,1]) {
  const arc = new THREE.QuadraticBezierCurve3(
    new THREE.Vector3(-.43, .10, 0), new THREE.Vector3(0,-.34,0),
    new THREE.Vector3(.43,.10,0)
  );
  const lid = new THREE.Mesh(new THREE.TubeGeometry(arc,16,.114,8,false),ink);
  lid.position.set(side*.72,.48,2.16);
  lids.add(lid);
  const points = [];
  for(let i=0; i<=48; i++){
    const angle=i*.205, r=.036+i*.009;
    points.push(new THREE.Vector3(r*Math.cos(angle),r*Math.sin(angle),0));
  }
  const spiral = new THREE.Mesh(new THREE.TubeGeometry(
    new THREE.CatmullRomCurve3(points),64,.082,7,false),ink);
  spiral.position.copy(lid.position);
  lids.add(spiral);
  curves.push({lid,spiral,side});
}

// Four soft corners form a little steam mark above the temple.
const huff = new THREE.Group();
const steam = new THREE.MeshBasicMaterial({color:0xffedc4});
const corner = new THREE.QuadraticBezierCurve3(
  new THREE.Vector3(.075,.49,0), new THREE.Vector3(.075,.075,0),
  new THREE.Vector3(.49,.075,0)
);
const cornerShape = new THREE.TubeGeometry(corner, 10, .084, 8, false);
for(let i=0; i<4; i++){
  const curl = new THREE.Mesh(cornerShape,steam);
  curl.rotation.z = i*Math.PI/2;
  huff.add(curl);
}
huff.visible = false;
ghostGroup.add(huff);

// A slight inward dip over round eyes reads as a pout at this scale.
const brows = new THREE.Group();
const browCurve = new THREE.QuadraticBezierCurve3(
  new THREE.Vector3(-.31,-.105,0), new THREE.Vector3(.02,.075,0),
  new THREE.Vector3(.27,.075,0)
);
const browShape = new THREE.TubeGeometry(browCurve, 10, .082, 6, false);
for(const side of [-1,1]){
  const brow = new THREE.Mesh(browShape, ink);
  brow.position.set(side*.70,.99,2.3);
  brow.scale.x = side;
  brows.add(brow);
}
eyes.eyeGroup.add(brows);
const wisps = document.createElement('div');
wisps.className = 'wisps';
for(const letter of 'zzZ'){
  const z = document.createElement('span');
  z.textContent = letter;
  wisps.appendChild(z);
}
document.body.appendChild(wisps);

const fireflies = [];
const fireflyGroup = new THREE.Group();
scene.add(fireflyGroup);

function createFireflies() {
  const fireflyGeometry = new THREE.SphereGeometry(0.02, 2, 2);
  const glowGeometry = new THREE.SphereGeometry(0.08, 8, 8);
  for (let i = 0; i < 20; i++) {
    const fireflyMaterial = new THREE.MeshBasicMaterial({
      color: 0xffff44,
      transparent: true,
      opacity: 0.9
    });

    const firefly = new THREE.Mesh(fireflyGeometry, fireflyMaterial);

    firefly.position.set(
      (Math.random() - 0.5) * 40,
      (Math.random() - 0.5) * 30,
      (Math.random() - 0.5) * 20
    );

    const glowMaterial = new THREE.MeshBasicMaterial({
      color: 0xffff88,
      transparent: true,
      opacity: 0.4,
      side: THREE.BackSide
    });

    const glow = new THREE.Mesh(glowGeometry, glowMaterial);
    firefly.add(glow);

    const fireflyLight = new THREE.PointLight(0xffff44, 0.8, 3, 2);
    firefly.add(fireflyLight);

    firefly.userData = {
      velocity: new THREE.Vector3(
        (Math.random() - 0.5) * params.fireflySpeed,
        (Math.random() - 0.5) * params.fireflySpeed,
        (Math.random() - 0.5) * params.fireflySpeed
      ),

      phase: Math.random() * Math.PI * 2,
      pulseSpeed: 2 + Math.random() * 3,
      glow: glow,
      glowMaterial: glowMaterial,
      fireflyMaterial: fireflyMaterial,
      light: fireflyLight
    };

    fireflyGroup.add(firefly);
    fireflies.push(firefly);
  }
}

createFireflies();

// Particle system
const particles = [];
const particleGroup = new THREE.Group();
scene.add(particleGroup);

const particlePool = [];
const particleGeometries = [
  new THREE.SphereGeometry(0.05, 6, 6),
  new THREE.TetrahedronGeometry(0.04, 0),
  new THREE.OctahedronGeometry(0.045, 0)
];

const particleBaseMaterial = new THREE.MeshBasicMaterial({
  color: fluorescentColors[params.particleColor],
  transparent: true,
  opacity: 0,
  alphaTest: 0.1
});

function initParticlePool(count) {
  for (let i = 0; i < count; i++) {
    const geomIndex = Math.floor(Math.random() * particleGeometries.length);
    const geometry = particleGeometries[geomIndex];
    const material = particleBaseMaterial.clone();
    const particle = new THREE.Mesh(geometry, material);
    particle.visible = false;
    particlePool.push(particle);
  }
}

initParticlePool(24);

function createParticle() {
  let particle;
  if (particlePool.length > 0) {
    particle = particlePool.pop();
    particleGroup.add(particle);
    particle.visible = true;
  } else if (particles.length < params.particleCount) {
    const geomIndex = Math.floor(Math.random() * particleGeometries.length);
    const geometry = particleGeometries[geomIndex];
    const material = particleBaseMaterial.clone();
    particle = new THREE.Mesh(geometry, material);
    particleGroup.add(particle);
  } else {
    return null;
  }

  const hue = Math.random() * 0.1 - 0.05;
  particle.material.color.set(fluorescentColors[params.particleColor]).offsetHSL(hue, 0, 0);

  particle.position.copy(ghostGroup.position);
  particle.position.z -= 0.8 + Math.random() * 0.6;

  const scatterRange = 3.5;
  particle.position.x += (Math.random() - 0.5) * scatterRange;
  particle.position.y += (Math.random() - 0.5) * scatterRange - 0.8;

  const sizeVariation = 0.6 + Math.random() * 0.7;
  particle.scale.set(sizeVariation, sizeVariation, sizeVariation);

  particle.rotation.set(
    Math.random() * Math.PI * 2,
    Math.random() * Math.PI * 2,
    Math.random() * Math.PI * 2
  );

  particle.userData.life = 1.0;
  particle.userData.decay = Math.random() * 0.003 + params.particleDecayRate;
  particle.userData.rotationSpeed = {
    x: (Math.random() - 0.5) * 0.015,
    y: (Math.random() - 0.5) * 0.015,
    z: (Math.random() - 0.5) * 0.015
  };
  particle.userData.velocity = {
    x: (Math.random() - 0.5) * 0.012,
    y: (Math.random() - 0.5) * 0.012 - 0.002,
    z: (Math.random() - 0.5) * 0.012 - 0.006
  };

  particle.material.opacity = Math.random() * 0.9;
  particles.push(particle);
  return particle;
}

let resizeTimeout;
window.addEventListener("resize", () => {
  if (resizeTimeout) clearTimeout(resizeTimeout);
  resizeTimeout = setTimeout(() => {
    camera.aspect = window.innerWidth / window.innerHeight;
    camera.updateProjectionMatrix();
    renderer.setSize(window.innerWidth, window.innerHeight);
    base.setSize(window.innerWidth, window.innerHeight);
    composer.setSize(window.innerWidth, window.innerHeight);

    bloomPass.setSize(window.innerWidth, window.innerHeight);
    analogDecayPass.uniforms.uResolution.value.set(
      window.innerWidth,
      window.innerHeight
    );
  }, 250);
});

// Motion owns reaction timers. Read the latest state even after a skipped frame.
const pet = { mode:'hover', vx:0, vy:0, gazeX:0, gazeY:0, alert:false,
  angry:0, dizzy:0, surprise:0, bump:0, phase:0, asleep:false, dream:-1,
  action:'', actionTime:0, side:1, sparkX:0, sparkY:0,
  load:0, stage:'', fidget:0, impatience:0,
  petting:false, surf:0, heave:0, depth:0 };
let dreamStarted = -Infinity;
window._syncPet = state => {
  dreamStarted = state.dream>=0 ? performance.now()/1000 - state.dream : -Infinity;
  Object.assign(pet,state);
  // The always-on-top overlay only reveals the part above the real frame.
  if (state.mode === "peek" || renderer.domElement.style.clipPath) renderer.domElement.style.clipPath = state.mode==='peek'
    ? `inset(0 0 ${92+state.depth}px 0)` : '';
};
const reminder = document.createElement("div");
reminder.className = "reminder";
document.body.appendChild(reminder);
let burden=0, sway=0, protest=0, lifting=0;
let sleepBlend = 0, lastBeat = -1, affection = 0, lean = 0, balance = 0;
const dreamLights = Array.from({length:5}, () => {
  const light = new THREE.Mesh(new THREE.OctahedronGeometry(.105),
    new THREE.MeshBasicMaterial({color:0xffc466,transparent:true,depthWrite:false}));
  light.visible=false;
  scene.add(light);
  return light;
});
function dreamMotion(elapsed) {
  for (let i=0;i<dreamLights.length;i++) {
    const light=dreamLights[i];
    const u=(elapsed-.27*i)/1.9;
    light.visible=u>0 && u<1;
    if (!light.visible) continue;
    light.position.set(-1.25 - 1.65*u + .36*Math.sin(6*u+i), 1.1+4*u, 1);
    light.material.opacity=.74*Math.sin(Math.PI*u);
    light.scale.setScalar(.6+.5*Math.sin(Math.PI*u));
    light.rotation.z=3*u+i;
  }
  return elapsed>=0 && elapsed<1.6
    ? Math.sin(21*elapsed)*Math.sin(Math.PI*elapsed/1.6)**4 : 0;
}
const ember = new THREE.Color(0xff4006);
const hot = new THREE.Color(0xff2c0a);
const mint = new THREE.Color(0x00ff80);
const peach = new THREE.Color(0xffac52);
let frameInterval=0, nextFrame=0;
window.setAppearance = ({eyes, glow, fps}) => {
  mint.setHex(eyes);
  bloomPass.strength=originalBloomSettings.strength*glow/100;
  params.emissiveIntensity=2.65*glow/100;
  frameInterval=fps ? 1000/fps : 0;
  nextFrame=0;
};
const saturate = x => Math.max(0, Math.min(1,x));

let lastParticleTime = 0;
let time = 0;
let currentMovement = 0;
let lastFrameTime = 0;
let isInitialized = false;
let frameCount = 0;

function forceInitialRender() {
  for (let i = 0; i < 10; i++) {
    createParticle();
  }
  renderScene();
  isInitialized = true;

  renderer.domElement.classList.add("fade-in");
}

// Draw the first frame once the page is ready.
setTimeout(forceInitialRender, 100);

// One ember escapes the hem, arcs ahead, then scatters as it is caught.
const escapeSpark = new THREE.Mesh(particleGeometries[2], particleBaseMaterial.clone());
escapeSpark.material.color.set(0xffc367);
escapeSpark.material.opacity = 1;
escapeSpark.visible = false;
particleGroup.add(escapeSpark);
const yawnMouth = new THREE.Mesh(new THREE.SphereGeometry(.26,12,10),ink);
yawnMouth.position.set(0,-.23,2.18);
yawnMouth.visible=false;
ghostGroup.add(yawnMouth);
let lastAction = '', previousTime = 0;

function burst(count, direction) {
  for(let i=0;i<count;i++) {
    const fleck=createParticle();
    if(!fleck) break;
    const a=2*Math.PI*i/count;
    fleck.position.set(direction*1.4,-.12,2.5);
    fleck.scale.setScalar(1.5+Math.random());
    fleck.userData.decay=.026+Math.random()*.018;
    fleck.userData.velocity.x=direction ? direction*(.11+Math.random()*.17) : .15*Math.cos(a);
    fleck.userData.velocity.y=(direction ? -.035 : 0)+.125*Math.sin(a);
  }
}

function smooth(x) {
  const v=saturate(x);
  return v*v*(3-2*v);
}
function pulse(t,a,b,c,d) {
  return smooth((t-a)/(b-a))*(1-smooth((t-c)/(d-c)));
}

function pose(dt, seconds) {
  const held = pet.mode === 'held', sleep = pet.asleep;
  const peek = pet.mode === 'peek', hunt = pet.mode === 'hunt';
  const twitch = dreamMotion(seconds-dreamStarted);
  const glide = 1-Math.exp(-dt*11);
  affection += (Number(pet.petting)-affection)*glide;
  lean += ((pet.mode==='sit' ? pet.surf : 0)-lean)*glide;
  balance += ((pet.mode==='sit' ? pet.heave : 0)-balance)*glide;
  if(held || sleep) affection=0;
  const nuzzle=affection*Math.sin(seconds*4.7);
  const crouch=hunt ? Math.sin(Math.PI*saturate((pet.phase-.67)/.62))**2 : 0;
  const peekTilt=peek ? Math.sin(pet.phase*3)*Math.sin(Math.PI*saturate(pet.phase/4.63)) : 0;
  const playing = pet.mode === 'play', dizzy = pet.dizzy > 0;
  const stunned = saturate(pet.dizzy*2);
  const angry = Math.min(saturate((2.65-pet.angry)*8),saturate(pet.angry*3));
  const alert = saturate(pet.surprise*2);
  const hop = playing ? (pet.phase % .48)/.48 : 0;
  // Two small impatient hops, then a pause to sulk.
  const elapsed = 2.65 - pet.angry;
  const step = Math.min(2, Math.max(0, (elapsed-.18)/.38));
  const stomp = angry * Math.sin(Math.PI * step)**2;
  const beat = playing ? Math.floor(pet.phase/.48) : -1;
  if(beat >= 0 && beat !== lastBeat){
    for(const side of [-1,1]){
      for(let i=0; i<4; i++){
        const spark=createParticle();
        if(!spark) break;
        spark.position.set(side*1.6, -1.8, 0);
        spark.userData.velocity.x = side*(.065 + Math.random()*.105);
        spark.userData.velocity.y = .04+Math.random()*.15;
        spark.userData.decay = .035;
        spark.scale.setScalar(1.4);
      }
    }
  }
  lastBeat = beat;
  const tremble = Math.sin(33*elapsed)*angry*(1-step/2);
  const squish = saturate(pet.bump/.28);
  const focal = innerHeight / (2*Math.tan(THREE.MathUtils.degToRad(camera.fov/2)));
  ghostBody.geometry = cloth.update(dt,pet,focal);
  foldLight.value += (Number(held)-foldLight.value)*(1-Math.exp(-dt*13));
  sleepBlend += ((+sleep)-sleepBlend)*(1-Math.exp(-dt*6));
  const laden = pet.mode==='carry';
  // Sink under the parcel, brace, then lift. A heavy bundle lags behind each turn.
  const pickup = laden ? Math.sin(Math.PI*saturate(pet.phase/.88))**2 : 0;
  const moving = laden ? Math.tanh(Math.hypot(pet.vx,pet.vy)/270) : 0;
  const request = laden ? Math.sin(Math.PI*pet.fidget)**2 : 0;
  burden += ((laden ? pet.load : 0)-burden)*glide;
  sway += (moving-sway)*glide;
  lifting += (pickup-lifting)*glide;
  protest += (request-protest)*glide;
  if(held || sleep) burden=sway=lifting=protest=0;
  const effort = burden*(.34+.13*Math.sin(seconds*3.7)+.31*sway)+.67*lifting;
  const shuffle = protest*(.45+.55*pet.impatience);
  const rock = Math.sin(seconds*7.8);
  const weight = .085*effort+.065*lifting+.03*shuffle*rock;
  if(request>.01){
    const cue = pet.impatience<.22 ? '...' : pet.impatience<.72 ? '?' : '!';
    if(reminder.textContent!==cue) reminder.textContent=cue;
    reminder.style.opacity = Math.min(1,request*3);
    reminder.style.transform = 'translateY('+(-6*request)+'px) scale('+(.72+.28*request)+')';
  }else if(reminder.style.opacity!=='0') reminder.style.opacity=0;
  const act=pet.action, t=pet.actionTime, sign=pet.side;
  const flop=act==='flop' ? pulse(t,0,.42,3.08,3.88) : 0;
  const spying=act==='flop' ? pulse(t,1.63,1.94,2.61,2.85) : 0;
  const wink=act==='wink' ? pulse(t,.25,.55,.99,1.43) : 0;
  const curious=act==='inspect' ? pulse(t,0,.48,1.66,2.4) : 0;
  const dodge=act==='dodge' ? pulse(t,0,.19,.59,2.4) : 0;
  const wave=act==='attention' ? pulse(t,2.2,2.55,3.52,4.16) : 0;
  const yawning=act==='yawn' ? pulse(t,0,.75,1.23,2.1) : 0;
  const stretch=act==='stretch' ? pulse(t,.06,.66,1.05,1.8) : 0;
  const inhale=act==='sneeze' ? pulse(t,0,.77,.83,.97) : 0;
  const achoo=act==='sneeze' ? pulse(t,.82,.98,1.05,1.55) : 0;
  const wind=act==='wind' ? pulse(t,0,.16,.27,1.12) : 0;
  const caught=act==='spark' ? pulse(t,3.08,3.26,3.35,3.64) : 0;
  if(act!==lastAction) previousTime=0;
  if(act==='sneeze' && previousTime<.93 && t>=.93) burst(10,-sign);
  if(act==='spark' && previousTime<3.18 && t>=3.18) burst(12,0);
  lastAction=act;
  previousTime=t;
  escapeSpark.visible=act==='spark' && t<3.2;
  if(escapeSpark.visible) {
    const unit=20/focal;
    escapeSpark.position.set(pet.sparkX*unit,-pet.sparkY*unit-1.8*(1-smooth(t/.56)),0);
    escapeSpark.scale.setScalar((7.8+Math.sin(12*t))*pulse(t,0,.24,3,3.2));
    escapeSpark.rotation.z=t*5;
  }
  yawnMouth.visible=yawning>.02 || inhale>.4;
  if(yawnMouth.visible) yawnMouth.scale.set(.85*yawning+.53*inhale,1.42*yawning+.57*inhale,.5);
  const tilt=sign*(1.24*flop-.09*spying+.16*wink+.2*dodge-.42*wind+
    .17*inhale-.27*achoo)+.19*wave*Math.sin(10*t)+
    curious*(.21*pet.gazeX+.06*Math.sin(4*t))+.08*stretch*Math.sin(t*4);
  const shape=.20*flop-.14*stretch-.05*yawning-.09*inhale+.16*achoo+
    .055*wink+.06*caught+.055*wind+.04*wave*Math.cos(10*t);
  const squash = held ? 0 : shape + weight + sleepBlend*(.14+.025*Math.sin(seconds*2.3))
    + .034*affection+.024*twitch+.052*balance+.07*crouch
    + .065*squish - .025*alert + (playing ? .05*Math.cos(hop*2*Math.PI) : 0);
  const puff = 1 + angry*(.042+.012*Math.sin(elapsed*10));
  ghostGroup.scale.set(puff*(1+.38*squash),puff*(1-squash),puff);
  ghostGroup.position.set(-.34*sign*flop+.08*inhale*Math.sin(23*t)+.24*shuffle*rock+.10*nuzzle-.11*lean+.045*tremble+.12*stunned*Math.sin(seconds*9),
    .48*flop+.17*curious-.52*lifting+.12*sway*rock+.5*shuffle*Math.abs(rock)-2.32*squash + 2.32*(puff-1) + .64*stomp +
    (pet.mode==='hover' ? .14*Math.sin(seconds*2.2):0),0);
  const watch = held ? 0 : 1-sleepBlend;
  ghostGroup.rotation.set(pet.gazeY*.065*watch,pet.gazeX*.13*watch,
    tilt+.12*effort+.16*shuffle*rock+.065*sway*rock+.11*nuzzle+.16*lean+.14*peekTilt+.045*twitch+
    .026*tremble+.18*stunned*Math.sin(seconds*8) + .07*angry*Math.sin(8*elapsed) +
    (playing ? .11*Math.sin(pet.phase*13):0) - (held ? 0 : .06*Math.tanh(pet.vx/360)));
  if (held) {
    ghostGroup.position.set(0,0,0);
    ghostGroup.rotation.set(0,0,0);
  }
  ghostBody.scale.setScalar(held ? 1 : 1+.012*Math.sin(seconds*2.3)*(1-sleepBlend));
  ghostMaterial.emissive.copy(ember).lerp(hot,angry);
  ghostMaterial.emissiveIntensity = (params.emissiveIntensity+
    params.pulseIntensity*Math.sin(time*params.pulseSpeed)+stomp*.26+alert*.5+caught*.5)*(1-.38*sleepBlend);

  // Raised inner brows, a quick glance toward the grip, then a flinch
  // just as the ghost pulls against the hand. Dizzy eyes take precedence.
  const worried = (held || burden>.10) && !dizzy;
  const strain = held ? Math.max(0,pet.effort) : saturate(effort+.4*shuffle);
  const glance = (curious+spying+dodge+wave)*.095*pet.gazeX + (laden ? .11*pet.gazeX+.1*shuffle*rock : held ? .075*Math.sin(pet.heldFor*5.4) - .11*cloth.centreX : 0);
  brows.visible = angry > .02 || worried || wink>.04 || dodge>.05;
  brows.position.y = .28*(1-angry);
  brows.scale.y = .72+.28*angry;
  if(worried) {
    brows.position.y=.23-.24*strain;
    brows.scale.y=held ? 1 : Math.min(1,burden*3);
  }
  for(const brow of brows.children) {
    const side=Math.sign(brow.position.x);
    brow.position.y=.99+(side===sign ? -.14 : .14)*wink;
    brow.scale.y=worried || angry>.02 ? 1 : Math.max(wink,dodge);
    brow.rotation.z = worried ? -side*.72 : -.5*side*dodge+.38*wink;
  }
  huff.visible = angry > .02;
  if (huff.visible) {
    huff.position.set(1.92,2.12+.08*Math.sin(10*elapsed),2.65);
    huff.rotation.z = -.22 + .09*Math.sin(12*elapsed);
    huff.scale.setScalar(angry*(1.06+.12*Math.sin(13*elapsed)));
  }
  for(const face of [eyes.eyeGroup,lids]){
    face.position.copy(cloth.face);
    face.rotation.z = held ? THREE.MathUtils.clamp(
      -.11*cloth.centreX - .003*pet.px, -.15, .15) : 0;
  }
  if (wisps.classList.contains("asleep") !== sleep) wisps.classList.toggle("asleep",sleep);
  // Close toward a single line before switching to the existing happy arcs.
  const happy = affection>.56;
  const sleepy = (sleepBlend>.48 || sleep) && !held && !dizzy;
  const open = held ? 1 : 1-.90*saturate(Math.max(affection/.56,sleepBlend/.48));
  lids.visible = sleepy || dizzy || playing || happy;
  eyes.eyeGroup.visible = !lids.visible;
  for(const {lid,spiral,side} of curves){
    lid.visible = !dizzy;
    lid.rotation.z = playing || happy ? Math.PI : 0;
    lid.scale.y=happy ? .5+.5*saturate((affection-.56)/.44)
      : sleepy ? .48+.52*saturate((sleepBlend-.48)/.52) : 1;
    spiral.visible = dizzy;
    spiral.rotation.z = seconds*side*6;
  }
  const widen = 1+.12*alert+(worried ? .19-.74*strain : 0);
  const height = widen*(1-.11*angry)*open*(1+.16*curious+.15*wave);
  const close=Math.max(.94*yawning,.86*stretch,achoo,act==="yawn" ? smooth((t-1.1)/.6) : 0);
  const glow = pet.alert || held || alert ? 1 : .76;
  for(const side of [-1,1]){
    const socket=side<0 ? eyes.leftSocket:eyes.rightSocket;
    const eye=side<0 ? eyes.leftEye:eyes.rightEye;
    const halo=side<0 ? eyes.leftOuterGlow:eyes.rightOuterGlow;
    const shut=Math.max(close,flop*(1-(side===sign ? .72*spying : 0)),
      wink*(side===sign ? 1 : .2));
    const eyeHeight=height*(1-.77*shut);
    socket.scale.set(1.1+.06*angry,eyeHeight,.6);
    const pupil = worried ? .77 : 1;
    eye.scale.set((.89+.04*angry)*pupil,eyeHeight*.89*pupil,1);
    eye.position.set(side*.7+glance,.6+(worried ? .095*(1-strain):0),2.14);
    halo.scale.set(1,eyeHeight,1);
    socket.rotation.z=eye.rotation.z=halo.rotation.z=side*(angry*.19+.19*wink-(worried ? .14 : 0));
    eye.material.color.copy(mint).lerp(peach,angry);
    halo.material.color.copy(eye.material.color);
    const shine=1-smooth((shut-.46)/.35);
    eye.material.opacity=Math.max(glow,.95*angry)*shine;
    halo.material.opacity=.16*glow*shine;
  }
}

function animate(timestamp) {
  requestAnimationFrame(animate);
  if (!isInitialized || (frameInterval && timestamp+.5<nextFrame)) return;
  if(frameInterval) nextFrame=(timestamp-nextFrame>frameInterval ? timestamp : nextFrame)+frameInterval;

  const deltaTime = Math.min(80, timestamp - lastFrameTime);
  lastFrameTime = timestamp;
  if (deltaTime <= 0) return;

  const timeIncrement = (deltaTime / 16.67) * 0.01;
  time += timeIncrement;
  frameCount++;

  pose(deltaTime/1000, timestamp/1000);

  analogDecayPass.uniforms.uTime.value = time;
  analogDecayPass.uniforms.uLimboMode.value = params.limboMode ? 1.0 : 0.0;

  currentMovement = Math.hypot(pet.vx,pet.vy)/1000;

  for (const firefly of fireflies) {
    const userData = firefly.userData;

    // Pulsing glow effect
    const pulsePhase = time + userData.phase;
    const pulse = Math.sin(pulsePhase * userData.pulseSpeed) * 0.4 + 0.6;

    userData.glowMaterial.opacity = params.fireflyGlowIntensity * 0.4 * pulse;
    userData.fireflyMaterial.opacity =
      params.fireflyGlowIntensity * 0.9 * pulse;
    userData.light.intensity = params.fireflyGlowIntensity * 0.8 * pulse;

    // Random movement
    userData.velocity.x += (Math.random() - 0.5) * 0.001;
    userData.velocity.y += (Math.random() - 0.5) * 0.001;
    userData.velocity.z += (Math.random() - 0.5) * 0.001;

    // Limit velocity
    userData.velocity.clampLength(0, params.fireflySpeed);

    firefly.position.add(userData.velocity);

    // Keep fireflies in bounds
    if (Math.abs(firefly.position.x) > 30) userData.velocity.x *= -0.5;
    if (Math.abs(firefly.position.y) > 20) userData.velocity.y *= -0.5;
    if (Math.abs(firefly.position.z) > 15) userData.velocity.z *= -0.5;
  }

  const normalizedMouseSpeed = currentMovement;

  // Particle creation
  const shouldCreateParticles = params.createParticlesOnlyWhenMoving
    ? currentMovement > .21
    : currentMovement > 0.005;

  if (shouldCreateParticles && timestamp - lastParticleTime > 100) {
    const speedRate = Math.floor(normalizedMouseSpeed * 3);
    const particleRate = Math.min(
      params.particleCreationRate,
      Math.max(1, speedRate)
    );
    for (let i = 0; i < particleRate; i++) {
      createParticle();
    }
    lastParticleTime = timestamp;
  }

  // Particle updates
  const particlesToUpdate = Math.min(particles.length, 60);
  for (let i = 0; i < particlesToUpdate; i++) {
    const index = (frameCount + i) % particles.length;
    if (index < particles.length) {
      const particle = particles[index];
      particle.userData.life -= particle.userData.decay;
      particle.material.opacity = particle.userData.life * 0.85;

      if (particle.userData.velocity) {
        particle.position.x += particle.userData.velocity.x;
        particle.position.y += particle.userData.velocity.y;
        particle.position.z += particle.userData.velocity.z;

        const swirl = Math.cos(time * 1.8 + particle.position.y) * 0.0008;
        particle.position.x += swirl;
      }

      if (particle.userData.rotationSpeed) {
        particle.rotation.x += particle.userData.rotationSpeed.x;
        particle.rotation.y += particle.userData.rotationSpeed.y;
        particle.rotation.z += particle.userData.rotationSpeed.z;
      }

      if (particle.userData.life <= 0) {
        particle.visible = false;
        particle.material.opacity = 0;
        particleGroup.remove(particle);
        particlePool.push(particle);
        particles.splice(index, 1);
        i--;
      }
    }
  }

  renderScene();
}

animate(0);
