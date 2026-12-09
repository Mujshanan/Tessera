import { useEffect, useRef } from "react";
import * as THREE from "three";
import { OrbitControls } from "three/examples/jsm/controls/OrbitControls.js";
import { useWorkplaceStore } from "../store";

function createCylinderBetween(
  p1: THREE.Vector3,
  p2: THREE.Vector3,
  radius: number,
  material: THREE.Material,
): THREE.Mesh {
  const dir = new THREE.Vector3().subVectors(p2, p1);
  const len = Math.max(dir.length(), 1e-6);
  const geom = new THREE.CylinderGeometry(radius, radius, len, 12);
  const mesh = new THREE.Mesh(geom, material);
  mesh.position.copy(p1).add(p2).multiplyScalar(0.5);
  mesh.quaternion.setFromUnitVectors(new THREE.Vector3(0, 1, 0), dir.normalize());
  return mesh;
}

export function TrussViewport3D() {
  const mountRef = useRef<HTMLDivElement | null>(null);
  const sceneData = useWorkplaceStore((s) => s.workspace?.scene ?? null);
  const deformScale = useWorkplaceStore((s) => s.deformScale);
  const showDeformed = useWorkplaceStore((s) => s.showDeformed);
  const selectedMemberId = useWorkplaceStore((s) => s.selectedMemberId);
  const setDeformScale = useWorkplaceStore((s) => s.setDeformScale);
  const setShowDeformed = useWorkplaceStore((s) => s.setShowDeformed);
  const setSelectedMemberId = useWorkplaceStore((s) => s.setSelectedMemberId);

  useEffect(() => {
    const container = mountRef.current;
    if (!container) return;

    const renderer = new THREE.WebGLRenderer({ antialias: true });
    renderer.setPixelRatio(Math.min(window.devicePixelRatio, 2));
    renderer.setSize(container.clientWidth, container.clientHeight);
    renderer.setClearColor(0x0a0f18, 1);
    container.innerHTML = "";
    container.appendChild(renderer.domElement);

    const scene = new THREE.Scene();
    const camera = new THREE.PerspectiveCamera(
      45,
      Math.max(container.clientWidth, 1) / Math.max(container.clientHeight, 1),
      0.05,
      500,
    );

    const controls = new OrbitControls(camera, renderer.domElement);
    controls.enableDamping = true;

    scene.add(new THREE.AmbientLight(0xffffff, 0.8));
    const dirLight = new THREE.DirectionalLight(0xffffff, 1.1);
    dirLight.position.set(6, 10, 8);
    scene.add(dirLight);

    const grid = new THREE.GridHelper(16, 16, 0x2a3b55, 0x182233);
    grid.position.y = -0.02;
    scene.add(grid);

    const clickableMeshes: THREE.Mesh[] = [];

    if (sceneData && sceneData.nodes.length > 0) {
      const nodeMap = new Map(sceneData.nodes.map((n) => [n.id, n]));
      let minX = Infinity;
      let maxX = -Infinity;
      let minY = Infinity;
      let maxY = -Infinity;

      for (const n of sceneData.nodes) {
        minX = Math.min(minX, n.x);
        maxX = Math.max(maxX, n.x);
        minY = Math.min(minY, n.y);
        maxY = Math.max(maxY, n.y);
      }

      const cx = (minX + maxX) * 0.5;
      const cy = (minY + maxY) * 0.5;
      const span = Math.max(maxX - minX, maxY - minY, 2.0);
      camera.position.set(cx + span * 0.35, cy + span * 0.45, span * 1.45);
      controls.target.set(cx, cy, 0);
      controls.update();

      const maxForce = Math.max(sceneData.max_abs_force_N, 1.0);

      for (const m of sceneData.members) {
        const ni = nodeMap.get(m.i);
        const nj = nodeMap.get(m.j);
        if (!ni || !nj) continue;

        const p1 = new THREE.Vector3(ni.x, ni.y, ni.z);
        const p2 = new THREE.Vector3(nj.x, nj.y, nj.z);

        const ratio = Math.min(Math.abs(m.axial_force_N) / maxForce, 1.0);
        // Tension = cyan/blue, Compression = orange/red, zero = slate
        const baseColor =
          m.axial_force_N > 1
            ? new THREE.Color().setHSL(0.56, 0.85, 0.65 - ratio * 0.18)
            : m.axial_force_N < -1
              ? new THREE.Color().setHSL(0.03, 0.9, 0.62 - ratio * 0.14)
              : new THREE.Color(0x94a3b8);

        const isSelected = selectedMemberId === m.id;
        const mat = new THREE.MeshStandardMaterial({
          color: isSelected ? 0xfef08a : baseColor,
          emissive: isSelected ? 0x713f12 : 0x000000,
          roughness: 0.35,
          metalness: 0.15,
        });
        const radius = Math.max(0.035, Math.min(0.11, Math.sqrt(m.area_m2 / Math.PI) * 2.2));
        const mesh = createCylinderBetween(p1, p2, radius, mat);
        mesh.userData.memberId = m.id;
        clickableMeshes.push(mesh);
        scene.add(mesh);

        if (showDeformed) {
          const dp1 = new THREE.Vector3(
            ni.x + ni.dx * deformScale,
            ni.y + ni.dy * deformScale,
            ni.z + ni.dz * deformScale,
          );
          const dp2 = new THREE.Vector3(
            nj.x + nj.dx * deformScale,
            nj.y + nj.dy * deformScale,
            nj.z + nj.dz * deformScale,
          );
          const lineGeom = new THREE.BufferGeometry().setFromPoints([dp1, dp2]);
          const lineMat = new THREE.LineBasicMaterial({ color: 0xfacc15 });
          scene.add(new THREE.Line(lineGeom, lineMat));
        }
      }

      const nodeGeom = new THREE.SphereGeometry(0.075, 16, 16);
      for (const n of sceneData.nodes) {
        const nodeMat = new THREE.MeshStandardMaterial({
          color: n.is_loaded ? 0xf43f5e : 0xe2e8f0,
        });
        const sphere = new THREE.Mesh(nodeGeom, nodeMat);
        sphere.position.set(n.x, n.y, n.z);
        scene.add(sphere);

        if (n.support[0] || n.support[1]) {
          const coneGeom = new THREE.ConeGeometry(0.14, 0.24, n.support[0] && n.support[1] ? 4 : 16);
          const coneMat = new THREE.MeshStandardMaterial({
            color: n.support[0] && n.support[1] ? 0x22c55e : 0x38bdf8,
          });
          const cone = new THREE.Mesh(coneGeom, coneMat);
          cone.position.set(n.x, n.y - 0.16, n.z);
          scene.add(cone);
        }

        if (n.is_loaded) {
          const arrow = new THREE.ArrowHelper(
            new THREE.Vector3(0, -1, 0),
            new THREE.Vector3(n.x, n.y + 0.85, n.z),
            0.72,
            0xf43f5e,
            0.2,
            0.12,
          );
          scene.add(arrow);
        }
      }
    } else {
      camera.position.set(4, 3, 6);
      controls.target.set(2, 1.5, 0);
      controls.update();
    }

    const raycaster = new THREE.Raycaster();
    const pointer = new THREE.Vector2();
    const handlePointerDown = (event: MouseEvent) => {
      const rect = renderer.domElement.getBoundingClientRect();
      pointer.x = ((event.clientX - rect.left) / rect.width) * 2 - 1;
      pointer.y = -((event.clientY - rect.top) / rect.height) * 2 + 1;
      raycaster.setFromCamera(pointer, camera);
      const hits = raycaster.intersectObjects(clickableMeshes, false);
      if (hits.length > 0) {
        const mid = hits[0].object.userData.memberId as number | undefined;
        if (mid !== undefined) {
          setSelectedMemberId(mid);
        }
      }
    };
    renderer.domElement.addEventListener("pointerdown", handlePointerDown);

    const handleResize = () => {
      if (!container) return;
      const w = Math.max(container.clientWidth, 1);
      const h = Math.max(container.clientHeight, 1);
      camera.aspect = w / h;
      camera.updateProjectionMatrix();
      renderer.setSize(w, h);
    };
    window.addEventListener("resize", handleResize);

    let rafId = 0;
    const animate = () => {
      rafId = requestAnimationFrame(animate);
      controls.update();
      renderer.render(scene, camera);
    };
    animate();

    return () => {
      cancelAnimationFrame(rafId);
      window.removeEventListener("resize", handleResize);
      renderer.domElement.removeEventListener("pointerdown", handlePointerDown);
      controls.dispose();
      renderer.dispose();
    };
  }, [sceneData, deformScale, showDeformed, selectedMemberId, setSelectedMemberId]);

  return (
    <div style={{ position: "relative", width: "100%", height: "100%", borderBottom: "1px solid #243248" }}>
      <div
        style={{
          position: "absolute",
          top: 8,
          left: 10,
          zIndex: 10,
          display: "flex",
          gap: 10,
          alignItems: "center",
          background: "rgba(17, 24, 36, 0.86)",
          border: "1px solid #243248",
          borderRadius: 6,
          padding: "4px 9px",
          fontSize: 11,
        }}
      >
        <span style={{ fontWeight: 700 }}>3D Truss View</span>
        <label style={{ display: "inline-flex", alignItems: "center", gap: 4, cursor: "pointer" }}>
          <input
            type="checkbox"
            checked={showDeformed}
            onChange={(e) => setShowDeformed(e.target.checked)}
          />
          Deformed ({deformScale}×)
        </label>
        <input
          type="range"
          min={10}
          max={400}
          step={10}
          value={deformScale}
          onChange={(e) => setDeformScale(Number(e.target.value))}
          style={{ width: 70 }}
        />
      </div>
      <div
        style={{
          position: "absolute",
          bottom: 8,
          left: 10,
          zIndex: 10,
          display: "flex",
          gap: 10,
          fontSize: 10,
          color: "#cbd5e1",
          background: "rgba(17, 24, 36, 0.8)",
          padding: "3px 8px",
          borderRadius: 4,
        }}
      >
        <span style={{ color: "#38bdf8" }}>■ Tension</span>
        <span style={{ color: "#fb7185" }}>■ Compression</span>
        <span style={{ color: "#facc15" }}>— Deformed</span>
        <span>Click member to inspect</span>
      </div>
      <div ref={mountRef} style={{ width: "100%", height: "100%" }} />
    </div>
  );
}
