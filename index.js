/* ─── ROBOT 3D ─── */
(function(){
  const canvas = document.getElementById('robot-canvas');
  const renderer = new THREE.WebGLRenderer({ canvas, antialias: true, alpha: true });
  renderer.setPixelRatio(Math.min(window.devicePixelRatio, 2));
  renderer.toneMapping = THREE.ACESFilmicToneMapping;
  renderer.toneMappingExposure = 1.15;

  const scene = new THREE.Scene();
  const camera = new THREE.PerspectiveCamera(40, 1, 0.1, 100);
  camera.position.set(0, 0.8, 8.2);
  camera.lookAt(0, 0.5, 0);

  function resize() {
    const w = canvas.clientWidth, h = canvas.clientHeight;
    renderer.setSize(w, h, false);
    camera.aspect = w / h;
    camera.updateProjectionMatrix();
  }
  resize();
  window.addEventListener('resize', resize);

  /* ── MATERIALS ── */
  const matBody = new THREE.MeshPhysicalMaterial({
    color: 0xebebf2, roughness: 0.10, metalness: 0.02,
    clearcoat: 1.0, clearcoatRoughness: 0.05,
  });
  const matFace = new THREE.MeshStandardMaterial({
    color: 0x07070f, roughness: 0.30, metalness: 0.50,
  });
  const matChrome = new THREE.MeshStandardMaterial({
    color: 0x9999aa, roughness: 0.03, metalness: 1.0,
  });

  /* ── BUILD ROBOT ── */
  const robot = new THREE.Group();

  /* ─ CANVAS SHADOW (radial gradient texture) ─ */
  const sC = document.createElement('canvas');
  sC.width = sC.height = 256;
  const sX = sC.getContext('2d');
  const sG = sX.createRadialGradient(128,128,0,128,128,128);
  sG.addColorStop(0,   'rgba(0,5,30,0.72)');
  sG.addColorStop(0.4, 'rgba(0,0,20,0.30)');
  sG.addColorStop(1,   'rgba(0,0,10,0)');
  sX.fillStyle = sG; sX.fillRect(0,0,256,256);
  const shadowMesh = new THREE.Mesh(
    new THREE.PlaneGeometry(5, 5),
    new THREE.MeshBasicMaterial({ map: new THREE.CanvasTexture(sC), transparent: true, depthWrite: false })
  );
  shadowMesh.rotation.x = -Math.PI / 2;
  shadowMesh.position.y = -2.62;
  robot.add(shadowMesh);

  /* ─ BODY — LatheGeometry for smooth organic silhouette ─ */
  const pts = [
    new THREE.Vector2(0.04, -2.00),
    new THREE.Vector2(0.52, -1.88),
    new THREE.Vector2(0.90, -1.65),
    new THREE.Vector2(1.06, -1.12),
    new THREE.Vector2(1.14, -0.32),
    new THREE.Vector2(1.12,  0.38),
    new THREE.Vector2(1.04,  0.85),
    new THREE.Vector2(0.90,  1.22),
    new THREE.Vector2(0.70,  1.52),
    new THREE.Vector2(0.46,  1.72),
    new THREE.Vector2(0.22,  1.85),
    new THREE.Vector2(0.04,  1.90),
  ];
  const body = new THREE.Mesh(new THREE.LatheGeometry(pts, 56), matBody);
  robot.add(body);

  /* ─ NECK ─ */
  const neck = new THREE.Mesh(new THREE.CylinderGeometry(0.30, 0.44, 0.24, 24), matBody);
  neck.position.y = 2.02;
  robot.add(neck);

  /* ─ HEAD ─ */
  const head = new THREE.Group();
  head.position.y = 2.44;
  robot.add(head);

  // Outer white shell
  const headShell = new THREE.Mesh(new THREE.SphereGeometry(0.95, 52, 40), matBody);
  headShell.scale.set(1.0, 0.88, 0.86);
  head.add(headShell);

  // Ear bumps
  [-1, 1].forEach(s => {
    const ear = new THREE.Mesh(new THREE.SphereGeometry(0.30, 22, 18), matBody);
    ear.scale.set(0.50, 0.85, 0.48);
    ear.position.set(s * 0.87, 0.04, 0.10);
    head.add(ear);

    const earDot = new THREE.Mesh(
      new THREE.CircleGeometry(0.085, 16),
      new THREE.MeshStandardMaterial({
        color: s > 0 ? 0x4285f4 : 0x00c8ff,
        emissive: s > 0 ? 0x2255cc : 0x009999,
        emissiveIntensity: 1.2,
      })
    );
    earDot.rotation.y = s < 0 ? Math.PI : 0;
    earDot.position.set(s * 1.0, 0.04, 0.10);
    head.add(earDot);
  });

  // ── FACE PANEL ──
  // Front of head shell: radius 0.95, z-scale 0.86 → front at z ≈ 0.817
  const faceDisc = new THREE.Mesh(
    new THREE.CircleGeometry(0.64, 44),
    matFace
  );
  faceDisc.position.set(0, -0.06, 0.80);
  head.add(faceDisc);

  // Chrome rim around face
  const faceRim = new THREE.Mesh(
    new THREE.TorusGeometry(0.64, 0.026, 10, 56),
    matChrome
  );
  faceRim.position.set(0, -0.06, 0.80);
  head.add(faceRim);

  // ── CAMERA / LENS (layered for depth) ──
  // Outer chrome barrel
  const lensBarrel = new THREE.Mesh(
    new THREE.TorusGeometry(0.235, 0.042, 16, 52),
    matChrome
  );
  lensBarrel.position.set(0, -0.06, 0.825);
  head.add(lensBarrel);

  // Glass lens (transmission)
  const lensGlass = new THREE.Mesh(
    new THREE.CircleGeometry(0.195, 36),
    new THREE.MeshPhysicalMaterial({
      color: 0x0d2030, roughness: 0, metalness: 0.1,
      transmission: 0.55, clearcoat: 1.0,
    })
  );
  lensGlass.position.set(0, -0.06, 0.840);
  head.add(lensGlass);

  // Inner dark iris
  const lensIris = new THREE.Mesh(
    new THREE.CircleGeometry(0.13, 28),
    new THREE.MeshStandardMaterial({ color: 0x03030a, roughness: 0, metalness: 0.6 })
  );
  lensIris.position.set(0, -0.06, 0.845);
  head.add(lensIris);

  // Lens specular highlight
  const lensHi = new THREE.Mesh(
    new THREE.CircleGeometry(0.038, 12),
    new THREE.MeshStandardMaterial({ color: 0xffffff, emissive: 0xffffff, emissiveIntensity: 1.4 })
  );
  lensHi.position.set(0.055, 0.025, 0.850);
  head.add(lensHi);

  // Cyan glow ring (animated)
  const lensGlowRing = new THREE.Mesh(
    new THREE.TorusGeometry(0.235, 0.018, 8, 52),
    new THREE.MeshStandardMaterial({
      color: 0x00d4ff, emissive: 0x00d4ff,
      emissiveIntensity: 1.4, transparent: true, opacity: 0.85,
    })
  );
  lensGlowRing.position.set(0, -0.06, 0.825);
  head.add(lensGlowRing);

  // ── LED STRIP (8 cylindrical LEDs with point lights) ──
  const leds = [], ledLights = [];
  for (let i = 0; i < 8; i++) {
    const m = new THREE.MeshStandardMaterial({
      color: 0x00ff66, emissive: 0x00ff66, emissiveIntensity: 2.5,
    });
    const led = new THREE.Mesh(new THREE.CylinderGeometry(0.036, 0.036, 0.055, 10), m);
    led.rotation.x = Math.PI / 2;
    led.position.set(-0.28 + i * 0.08, 0.37, 0.76);
    head.add(led);
    leds.push(led);

    // Point light per LED
    const pl = new THREE.PointLight(0x00ff66, 0.3, 0.65);
    pl.position.copy(led.position);
    head.add(pl);
    ledLights.push(pl);
  }

  // ── SCAN LINE (sweeps across face panel) ──
  const scanLine = new THREE.Mesh(
    new THREE.PlaneGeometry(1.22, 0.016),
    new THREE.MeshStandardMaterial({
      color: 0x00d4ff, emissive: 0x00d4ff,
      emissiveIntensity: 4.0, transparent: true, opacity: 0.8,
    })
  );
  scanLine.position.set(0, -0.06, 0.81);
  head.add(scanLine);

  // ── BODY DETAILS ──
  // Speaker — concentric rings
  [0.12, 0.22, 0.32].forEach(r => {
    const ring = new THREE.Mesh(
      new THREE.TorusGeometry(r, 0.014, 6, 44),
      new THREE.MeshStandardMaterial({ color: 0xbbbbc8, roughness: 0.7, metalness: 0.25 })
    );
    ring.position.set(0, -0.85, 1.10);
    robot.add(ring);
  });

  // ── ARMS ──
  [-1, 1].forEach(s => {
    const ag = new THREE.Group();
    ag.position.set(s * 1.24, 0.38, 0);
    ag.rotation.z = s * -0.22;
    robot.add(ag);

    // Shoulder sphere
    ag.add(new THREE.Mesh(new THREE.SphereGeometry(0.17, 18, 14), matBody));
    // Upper arm
    const ua = new THREE.Mesh(new THREE.CylinderGeometry(0.11, 0.14, 0.78, 16), matBody);
    ua.position.y = -0.39;
    ag.add(ua);
    // Hand
    const hand = new THREE.Mesh(new THREE.SphereGeometry(0.115, 14, 12), matBody);
    hand.position.y = -0.82;
    ag.add(hand);
  });

  // ── FEET ──
  [-1, 1].forEach(s => {
    const fg = new THREE.Group();
    fg.position.set(s * 0.45, -2.30, 0.08);
    robot.add(fg);

    fg.add(new THREE.Mesh(new THREE.BoxGeometry(0.54, 0.22, 0.72), matBody));
    // Rounded toe
    const toe = new THREE.Mesh(
      new THREE.SphereGeometry(0.27, 18, 12, 0, Math.PI),
      matBody
    );
    toe.scale.set(1, 0.41, 1);
    toe.position.set(0, 0, 0.36);
    toe.rotation.x = Math.PI / 2;
    fg.add(toe);
  });

  // ── BASE GLOW RING ──
  const baseGlowRing = new THREE.Mesh(
    new THREE.TorusGeometry(1.1, 0.030, 8, 76),
    new THREE.MeshStandardMaterial({
      color: 0x00d4ff, emissive: 0x00d4ff,
      emissiveIntensity: 2.0, transparent: true, opacity: 0.65,
    })
  );
  baseGlowRing.rotation.x = Math.PI / 2;
  baseGlowRing.position.y = -2.58;
  robot.add(baseGlowRing);

  // ── ORBIT RINGS ──
  const orbitRing1 = new THREE.Mesh(
    new THREE.TorusGeometry(2.1, 0.020, 6, 90),
    new THREE.MeshStandardMaterial({
      color: 0x7c5cbf, emissive: 0x7c5cbf,
      emissiveIntensity: 1.0, transparent: true, opacity: 0.45,
    })
  );
  orbitRing1.rotation.x = Math.PI / 3.2;
  orbitRing1.rotation.z = 0.2;
  robot.add(orbitRing1);

  const orbitRing2 = new THREE.Mesh(
    new THREE.TorusGeometry(1.72, 0.014, 5, 80),
    new THREE.MeshStandardMaterial({
      color: 0x00d4ff, emissive: 0x00d4ff,
      emissiveIntensity: 0.9, transparent: true, opacity: 0.30,
    })
  );
  orbitRing2.rotation.x = -Math.PI / 4;
  orbitRing2.rotation.z = -0.3;
  robot.add(orbitRing2);

  scene.add(robot);

  /* ── LIGHTS ── */
  scene.add(new THREE.AmbientLight(0x99aacc, 0.75));

  const keyLight = new THREE.DirectionalLight(0xffffff, 3.0);
  keyLight.position.set(3, 5, 6);
  scene.add(keyLight);

  const fillLight = new THREE.DirectionalLight(0x4466cc, 0.75);
  fillLight.position.set(-5, 2, 2);
  scene.add(fillLight);

  const rimLight = new THREE.DirectionalLight(0x00c8ff, 0.70);
  rimLight.position.set(0, 4, -5);
  scene.add(rimLight);

  const bottomLight = new THREE.DirectionalLight(0x7c5cbf, 0.40);
  bottomLight.position.set(0, -5, 2);
  scene.add(bottomLight);

  // Lens point light (cyan glow projected forward)
  const lensLight = new THREE.PointLight(0x00d4ff, 0.9, 3.2);
  lensLight.position.set(0, 2.38, 1.9);
  scene.add(lensLight);

  // Base point light (ground bounce)
  const baseLight = new THREE.PointLight(0x00d4ff, 0.45, 3.8);
  baseLight.position.set(0, -2.6, 0.6);
  scene.add(baseLight);

  /* ── INTERACTION ── */
  let mouseX = 0, mouseY = 0, targetX = 0, targetY = 0;
  let isDragging = false, lastX = 0, dragRotY = 0;

  canvas.addEventListener('mousemove', e => {
    const r = canvas.getBoundingClientRect();
    mouseX = ((e.clientX - r.left) / r.width  - 0.5) * 2;
    mouseY = -((e.clientY - r.top)  / r.height - 0.5) * 2;
  });
  canvas.addEventListener('mouseleave', () => { mouseX = 0; mouseY = 0; });
  canvas.addEventListener('mousedown', e => { isDragging = true; lastX = e.clientX; });
  window.addEventListener('mouseup', () => { isDragging = false; });
  window.addEventListener('mousemove', e => {
    if (!isDragging) return;
    dragRotY += (e.clientX - lastX) * 0.006;
    lastX = e.clientX;
  });
  canvas.addEventListener('touchstart', e => { isDragging = true; lastX = e.touches[0].clientX; }, { passive: true });
  window.addEventListener('touchend', () => { isDragging = false; });
  window.addEventListener('touchmove', e => {
    if (!isDragging) return;
    dragRotY += (e.touches[0].clientX - lastX) * 0.006;
    lastX = e.touches[0].clientX;
  }, { passive: true });

  /* ── ANIMATE ── */
  let t = 0;
  function animate() {
    requestAnimationFrame(animate);
    t += 0.016;

    targetX += (mouseX - targetX) * 0.055;
    targetY += (mouseY - targetY) * 0.055;

    // Float
    robot.position.y = Math.sin(t * 0.70) * 0.15;

    // Body gentle sway + drag + mouse
    robot.rotation.y = dragRotY + Math.sin(t * 0.22) * 0.18 + targetX * 0.28;

    // Head tracks mouse
    head.rotation.x = targetY * 0.26 + Math.sin(t * 0.44) * 0.032;
    head.rotation.y = targetX * 0.30 + Math.sin(t * 0.30) * 0.048;

    // LED sequential wave
    leds.forEach((led, i) => {
      const phase = t * 4.0 - i * 0.55;
      const ei = 1.6 + Math.sin(phase) * 1.2;
      led.material.emissiveIntensity = ei;
      ledLights[i].intensity = 0.22 + Math.sin(phase) * 0.18;
    });

    // Scan line sweeps across face
    scanLine.position.y = -0.06 + Math.sin(t * 1.1) * 0.42;
    scanLine.material.opacity = Math.max(0, 0.55 + Math.cos(t * 1.1) * 0.42);

    // Orbit rings spin
    orbitRing1.rotation.y = t * 0.38;
    orbitRing2.rotation.y = -t * 0.54;

    // Base glow breathes
    const bp = 1.6 + Math.sin(t * 1.4) * 0.65;
    baseGlowRing.material.emissiveIntensity = bp;
    baseGlowRing.material.opacity = 0.45 + Math.sin(t * 1.4) * 0.22;
    baseLight.intensity = 0.32 + Math.sin(t * 1.4) * 0.14;

    // Lens glow pulses
    lensGlowRing.material.emissiveIntensity = 1.0 + Math.sin(t * 1.9) * 0.55;
    lensLight.intensity = 0.75 + Math.sin(t * 1.9) * 0.30;

    // Shadow breathes with float
    const sy = 1.0 + Math.sin(t * 0.70) * 0.055;
    shadowMesh.scale.set(sy, sy, sy);
    shadowMesh.material.opacity = 0.88 - Math.sin(t * 0.70) * 0.10;

    renderer.render(scene, camera);
  }
  animate();
})();

/* ─── PARTICLES ─── */
(function(){
  const container = document.getElementById('particles');
  for (let i = 0; i < 28; i++) {
    const p = document.createElement('div');
    p.className = 'particle';
    p.style.cssText = `
      left:${Math.random()*100}%;
      --dur:${5 + Math.random()*8}s;
      --delay:${Math.random()*8}s;
      opacity:0;
      background:${Math.random() > 0.5 ? '#00d4ff' : '#7c5cbf'};
    `;
    container.appendChild(p);
  }
})();

/* ─── NAVBAR SCROLL ─── */
window.addEventListener('scroll', () => {
  document.getElementById('navbar').classList.toggle('scrolled', window.scrollY > 40);
});

/* ─── HAMBURGER ─── */
document.getElementById('hamburger').addEventListener('click', () => {
  document.getElementById('mobile-menu').classList.toggle('open');
});
function closeMobile() {
  document.getElementById('mobile-menu').classList.remove('open');
}

/* ─── SCROLL ANIMATIONS ─── */
const observer = new IntersectionObserver(entries => {
  entries.forEach(e => { if (e.isIntersecting) e.target.classList.add('visible'); });
}, { threshold: 0.12, rootMargin: '0px 0px -40px 0px' });
document.querySelectorAll('.fade-up').forEach(el => observer.observe(el));

/* ─── STAT COUNTERS ─── */
function animateCounter(el, target, suffix) {
  let start = 0;
  const dur = 1800;
  const step = timestamp => {
    if (!start) start = timestamp;
    const p = Math.min((timestamp - start) / dur, 1);
    const ease = 1 - Math.pow(1 - p, 3);
    const val = Math.round(ease * target);
    el.querySelector('[data-target]').firstChild.textContent = val;
    if (p < 1) requestAnimationFrame(step);
  };
  requestAnimationFrame(step);
}

const statsObserver = new IntersectionObserver(entries => {
  entries.forEach(e => {
    if (!e.isIntersecting) return;
    const card = e.target;
    const numEl = card.querySelector('[data-target]');
    if (!numEl || numEl.dataset.animated) return;
    numEl.dataset.animated = 'true';
    animateCounter(card, parseInt(numEl.dataset.target));
    statsObserver.unobserve(card);
  });
}, { threshold: 0.4 });
document.querySelectorAll('.stat-card').forEach(el => statsObserver.observe(el));

/* ─── LOADER ─── */
window.addEventListener('load', () => {
  setTimeout(() => document.getElementById('loader').classList.add('hidden'), 600);
});
