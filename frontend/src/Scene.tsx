import { Canvas, useFrame, useThree } from "@react-three/fiber";
import { useEffect, useMemo, useRef } from "react";
import * as THREE from "three";
import { RoomEnvironment } from "three/examples/jsm/environments/RoomEnvironment.js";

import { LID, type Simulation, TUBE, insideRadius } from "./simulation";

// Red means raw and identifiable. Violet means clean and private.
const RAW = ["#4a0c1d", "#c2405f", "#8e2440", "#d4707f"];
const CLEAN = ["#2f1d73", "#7a68cc", "#5136a8", "#a898ea"];
const SHADES = 12;
const PALETTE = RAW.map((raw, i) =>
  Array.from({ length: SHADES + 1 }, (_, step) =>
    new THREE.Color(raw).lerp(new THREE.Color(CLEAN[i]), step / SHADES),
  ),
);
const AMBER = new THREE.Color("#e39a12");
const WHITE = new THREE.Color("#ffffff");
const LIT = new THREE.Color("#5136a8");
const LIT_DARK = new THREE.Color("#8f79ea");
const UNLIT = new THREE.Color("#a898ea");
const BLOOD = new THREE.Color("#a3203f");
const REFUSED = new THREE.Color("#c22a4e");
const REFUSED_DARK = new THREE.Color("#ff6f8f");
const CAP = new THREE.Color("#9a86e6");
const GLASS = new THREE.Color("#7c6cc0");
const GLASS_DARK = new THREE.Color("#cbbdff");

export default function Scene({ simulation }: { simulation: Simulation }) {
  return (
    <Canvas flat dpr={[1, 2]} camera={{ position: [0, 0, 12.1], fov: 35 }} aria-hidden="true">
      <Mover simulation={simulation} />
      <Tube simulation={simulation} />
      <Dots simulation={simulation} />
      <Dish simulation={simulation} />
    </Canvas>
  );
}

/** Advances time once per frame and controls the light and the camera. */
function Mover({ simulation }: { simulation: Simulation }) {
  const { gl, scene, camera, pointer, viewport } = useThree();
  const sun = useRef<THREE.DirectionalLight>(null);

  useEffect(() => {
    const maker = new THREE.PMREMGenerator(gl);
    const room = maker.fromScene(new RoomEnvironment(), 0.04).texture;
    scene.environment = room;
    return () => {
      room.dispose();
      maker.dispose();
    };
  }, [gl, scene]);

  useFrame((_, seconds) => {
    simulation.resize(viewport.width, viewport.height);
    simulation.move(Math.min(0.05, seconds));
    scene.environmentIntensity = 0.06 + 0.45 * simulation.light;
    if (sun.current) sun.current.intensity = 0.15 + 1.75 * simulation.light;
    camera.position.x += (pointer.x * 0.5 - camera.position.x) * 0.04;
    camera.position.y += (pointer.y * 0.25 - camera.position.y) * 0.04;
    camera.lookAt(0, 0, 0);
  }, -1);
  return <directionalLight ref={sun} position={[-4, 6, 8]} />;
}

// ---- glass, cap, label and beam

const glassShape = (() => {
  const points: THREE.Vector2[] = [];
  for (let i = 0; i <= 24; i++) {
    const angle = (i / 24) * (Math.PI / 2);
    points.push(new THREE.Vector2(Math.sin(angle), TUBE.bottom + 1 - Math.cos(angle)));
  }
  points.push(new THREE.Vector2(1, TUBE.top - 0.12), new THREE.Vector2(1.07, TUBE.top));
  return new THREE.LatheGeometry(points, 72);
})();

/** Bright edges and a clear middle, the way real glass looks. */
const rim = new THREE.ShaderMaterial({
  transparent: true,
  depthWrite: false,
  uniforms: { color: { value: new THREE.Color("#7c6cc0") }, strength: { value: 1 } },
  vertexShader: `
    varying vec3 vNormal; varying vec3 vView;
    void main() {
      vec4 place = modelViewMatrix * vec4(position, 1.0);
      vNormal = normalize(normalMatrix * normal); vView = normalize(-place.xyz);
      gl_Position = projectionMatrix * place;
    }`,
  fragmentShader: `
    uniform vec3 color; uniform float strength; varying vec3 vNormal; varying vec3 vView;
    void main() {
      float edge = pow(1.0 - abs(dot(normalize(vNormal), normalize(vView))), 2.2);
      gl_FragColor = vec4(color, (0.04 + 0.8 * edge) * strength);
      #include <colorspace_fragment>
    }`,
});

const capShape = (() => {
  const outline = new THREE.Shape();
  const ridges = 40;
  for (let i = 0; i <= ridges * 2; i++) {
    const angle = (i / (ridges * 2)) * 2 * Math.PI;
    const reach = i % 2 ? 1.17 : 1.23;
    const [x, y] = [Math.cos(angle) * reach, Math.sin(angle) * reach];
    if (i === 0) outline.moveTo(x, y);
    else outline.lineTo(x, y);
  }
  const shape = new THREE.ExtrudeGeometry(outline, {
    depth: 0.62, bevelEnabled: true, bevelSize: 0.05, bevelThickness: 0.06, bevelSegments: 4,
  });
  return shape.rotateX(-Math.PI / 2);
})();

function Tube({ simulation }: { simulation: Simulation }) {
  const all = useRef<THREE.Group>(null);
  const cap = useRef<THREE.Mesh>(null);
  const beam = useRef<THREE.Group>(null);
  const rings = useRef<THREE.Group>(null);

  useFrame(() => {
    const { time, tilt, speed } = simulation;
    all.current?.position.setX(simulation.tubeX);
    // A gentle wobble while it spins, like a tube in a centrifuge.
    all.current?.rotation.set(
      Math.sin(time * 3.1) * tilt * 0.35, 0, simulation.lean + Math.cos(time * 3.1) * tilt * 0.45,
    );
    if (cap.current) {
      cap.current.position.y = TUBE.top + 0.02 + simulation.cap * 3.5;
      cap.current.rotation.y = simulation.cap * 5;
      cap.current.visible = simulation.cap < 0.98;
      (cap.current.material as THREE.MeshPhysicalMaterial).color.copy(CAP).lerp(REFUSED, simulation.lock);
    }
    if (beam.current) {
      beam.current.visible = simulation.beam !== null;
      beam.current.position.y = beamHeight(simulation);
    }
    rings.current?.children.forEach((ring, i) => {
      const hit = simulation.hits[i];
      ring.visible = hit !== undefined;
      if (!hit) return;
      ring.position.set(hit.x * 0.6, LID + 0.03, 0);
      ring.scale.setScalar(0.2 + hit.age * 2.2);
      ((ring as THREE.Mesh).material as THREE.MeshBasicMaterial).opacity = 1 - hit.age / 0.9;
    });
    (rim.uniforms.color!.value as THREE.Color).copy(GLASS_DARK).lerp(GLASS, simulation.light);
    rim.uniforms.strength!.value = 0.35 + 0.65 * simulation.light + Math.min(0.3, speed / 60);
  });

  return (
    <group ref={all}>
      <mesh geometry={glassShape} material={rim} renderOrder={3} />
      <mesh geometry={glassShape} renderOrder={2}>
        <meshPhysicalMaterial
          color="#ffffff" transparent opacity={0.13} roughness={0.06} clearcoat={1}
          envMapIntensity={1.6} depthWrite={false} side={THREE.DoubleSide}
        />
      </mesh>
      <mesh ref={cap} geometry={capShape}>
        <meshPhysicalMaterial color="#9a86e6" roughness={0.42} clearcoat={0.5} clearcoatRoughness={0.4} />
      </mesh>
      <Label simulation={simulation} />
      <Handle simulation={simulation} />
      <group ref={beam}>
        <mesh rotation-x={Math.PI / 2}>
          <torusGeometry args={[1.16, 0.022, 12, 96]} />
          <meshBasicMaterial color="#5136a8" />
        </mesh>
        <mesh rotation-x={-Math.PI / 2} renderOrder={1}>
          <circleGeometry args={[1.14, 72]} />
          <meshBasicMaterial color="#cfc3ff" transparent opacity={0.55} depthWrite={false} side={THREE.DoubleSide} />
        </mesh>
      </group>
      <group ref={rings}>
        {[0, 1, 2, 3, 4].map((i) => (
          <mesh key={i} rotation-x={-Math.PI / 2} visible={false}>
            <ringGeometry args={[0.72, 0.8, 48]} />
            <meshBasicMaterial color="#ffffff" transparent depthWrite={false} />
          </mesh>
        ))}
      </group>
    </group>
  );
}

/** An unseen shape around the tube that lets visitors grab it and swing it. */
function Handle({ simulation }: { simulation: Simulation }) {
  const start = useRef<{ x: number; last: number } | null>(null);
  const { gl } = useThree();
  const cursor = (name: string) => (gl.domElement.style.cursor = name);
  const letGo = () => {
    start.current = null;
    simulation.hold(null);
    cursor("");
  };
  return (
    <mesh
      visible={false}
      onPointerOver={() => start.current ?? cursor("grab")}
      onPointerOut={() => start.current ?? cursor("")}
      onPointerDown={(event) => {
        (event.target as Element).setPointerCapture(event.pointerId);
        start.current = { x: event.clientX, last: event.clientX };
        cursor("grabbing");
      }}
      onPointerMove={(event) => {
        if (!start.current) return;
        simulation.hold((start.current.x - event.clientX) * 0.004, event.clientX - start.current.last);
        start.current.last = event.clientX;
      }}
      onPointerUp={letGo}
      onPointerCancel={letGo}
    >
      <cylinderGeometry args={[1.2, 1.2, 5.6, 12]} />
    </mesh>
  );
}

function beamHeight({ beam }: Simulation): number {
  const middle = (TUBE.top + TUBE.bottom) / 2;
  return middle + (Math.cos((beam ?? 0) * 2.4) * (TUBE.top - TUBE.bottom)) / 2;
}

/** The paper label, wrapped around the glass. Its patient is invented. */
function Label({ simulation }: { simulation: Simulation }) {
  const mesh = useRef<THREE.Mesh>(null);
  const drawn = useRef(-1);
  const paper = useMemo(() => {
    const sheet = document.createElement("canvas");
    sheet.width = 768;
    sheet.height = 512;
    const texture = new THREE.CanvasTexture(sheet);
    texture.colorSpace = THREE.SRGBColorSpace;
    texture.anisotropy = 8;
    return { sheet, texture };
  }, []);

  useFrame(() => {
    const { label } = simulation;
    if (mesh.current) {
      mesh.current.visible = label.shown > 0.02;
      (mesh.current.material as THREE.MeshStandardMaterial).opacity = label.shown;
    }
    if (drawn.current === label.version) return;
    drawn.current = label.version;
    const pen = paper.sheet.getContext("2d")!;
    pen.fillStyle = "#ffffff";
    pen.fillRect(0, 0, 768, 512);
    label.lines.forEach((line, i) => {
      pen.fillStyle = line.coded ? "#5136a8" : "#8e2440";
      pen.font = `600 ${i === 0 ? 76 : 62}px Bahnschrift, "DIN Alternate", "Segoe UI", sans-serif`;
      pen.fillText(line.text, 64, 120 + i * 100);
    });
    pen.fillStyle = "#645d80";
    pen.font = `400 38px "Segoe UI", sans-serif`;
    pen.fillText("Invented example", 64, 450);
    paper.texture.needsUpdate = true;
  });

  return (
    <mesh ref={mesh} position-y={-0.15} renderOrder={4}>
      <cylinderGeometry args={[1.012, 1.012, 1.35, 48, 1, true, -1, 2]} />
      <meshStandardMaterial map={paper.texture} transparent roughness={0.8} />
    </mesh>
  );
}

function Dish({ simulation }: { simulation: Simulation }) {
  const dish = useRef<THREE.Mesh>(null);
  useFrame(() => {
    if (!dish.current) return;
    dish.current.visible = simulation.drops.some((drop) => !drop.safe);
    dish.current.position.set(simulation.dish.x, simulation.dish.y, 0);
  });
  return (
    <mesh ref={dish} material={rim} renderOrder={3}>
      <cylinderGeometry args={[0.86, 0.8, 0.3, 64, 1, true]} />
    </mesh>
  );
}

// ---- dots

const ball = new THREE.IcosahedronGeometry(1, 2);

/** Rows, people and thrown rows: up to about 8,000 little spheres drawn in three calls. */
function Dots({ simulation }: { simulation: Simulation }) {
  const rows = useRef<THREE.InstancedMesh>(null);
  const people = useRef<THREE.InstancedMesh>(null);
  const drops = useRef<THREE.InstancedMesh>(null);
  const group = useRef<THREE.Group>(null);
  const color = useMemo(() => new THREE.Color(), []);

  useFrame(() => {
    const { light, tilt, time } = simulation;
    group.current?.position.setX(simulation.tubeX);
    group.current?.rotation.set(
      Math.sin(time * 3.1) * tilt * 0.35, 0, simulation.lean + Math.cos(time * 3.1) * tilt * 0.45,
    );
    const slope = Math.tan(simulation.slosh);
    const scan = simulation.beam === null ? null : beamHeight(simulation);

    draw(rows.current, simulation.rows, (mesh, row, i) => {
      if (row.wait > 0) return hide(mesh, i);
      const mouth = Math.min(1, Math.max(0.15, (TUBE.top + 0.9 - row.y) / 1.6));
      const reach = insideRadius(row.y) * row.spread * mouth;
      const [cos, sin] = [Math.cos(row.angle), Math.sin(row.angle)];
      const stretch = 1 + Math.max(0, simulation.speed - 3) * reach * 0.55;
      // The surface stays level while the glass leans.
      const y = Math.min(TUBE.top - 0.05, row.y - cos * reach * slope * row.level);
      place(mesh, i, cos * reach, row.wait > 0 || row.y > TUBE.top ? row.y : y, sin * reach, 0.036, stretch, cos, sin);
      color.copy(PALETTE[row.shade]![Math.round(row.clean * SHADES)]!);
      if (row.flash > 0) color.lerp(AMBER, Math.min(1, row.flash));
      if (scan !== null) color.lerp(WHITE, Math.max(0, 0.75 - Math.abs(row.y - scan) * 3));
      mesh.setColorAt(i, color);
    });

    draw(people.current, simulation.people, (mesh, person, i) => {
      const bob = person.lit || person.refused ? Math.sin(time * 1.4 + person.x * 2) * 0.05 : 0;
      place(mesh, i, person.x, person.y + bob, 0, person.size);
      if (person.refused) color.copy(REFUSED_DARK).lerp(REFUSED, light);
      else if (person.lit) color.copy(LIT_DARK).lerp(LIT, light);
      else color.copy(UNLIT);
      // Answers glow when the lights go out.
      color.multiplyScalar(1 + 5 * (1 - light));
      mesh.setColorAt(i, color);
    });

    draw(drops.current, simulation.drops, (mesh, drop, i) => {
      place(mesh, i, drop.x, drop.y, 0, drop.size);
      mesh.setColorAt(i, drop.state === "sinking" ? LIT : BLOOD);
    });
  });

  return (
    <>
      <group ref={group}>
        <instancedMesh ref={rows} args={[ball, undefined, 4200]} frustumCulled={false}>
          <meshStandardMaterial roughness={0.45} />
        </instancedMesh>
      </group>
      <instancedMesh ref={people} args={[ball, undefined, 4200]} frustumCulled={false}>
        <meshStandardMaterial roughness={0.4} />
      </instancedMesh>
      <instancedMesh ref={drops} args={[ball, undefined, 200]} frustumCulled={false}>
        <meshStandardMaterial roughness={0.25} />
      </instancedMesh>
    </>
  );
}

function draw<T>(
  mesh: THREE.InstancedMesh | null, items: T[],
  each: (mesh: THREE.InstancedMesh, item: T, i: number) => void,
): void {
  if (!mesh) return;
  mesh.count = Math.min(items.length, mesh.instanceMatrix.count);
  for (let i = 0; i < mesh.count; i++) each(mesh, items[i]!, i);
  mesh.instanceMatrix.needsUpdate = true;
  if (mesh.instanceColor) mesh.instanceColor.needsUpdate = true;
}

/** Writes one sphere, optionally stretched along its path around the tube. */
function place(
  mesh: THREE.InstancedMesh, i: number, x: number, y: number, z: number, size: number,
  stretch = 1, cos = 1, sin = 0,
): void {
  const long = size * stretch;
  mesh.instanceMatrix.array.set(
    [-sin * long, 0, cos * long, 0, 0, size, 0, 0, -cos * size, 0, -sin * size, 0, x, y, z, 1],
    i * 16,
  );
}

function hide(mesh: THREE.InstancedMesh, i: number): void {
  place(mesh, i, 0, -99, 0, 0);
}
