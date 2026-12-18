import { Canvas } from "@react-three/fiber"
import type { ThreeEvent } from "@react-three/fiber"
import {
  Environment,
  Grid,
  Html,
  OrbitControls,
} from "@react-three/drei"
import type { Incident, Machine } from "../../services/api"

type DigitalTwinSceneProps = {
  machines: Machine[]
  incidents: Incident[]
  selectedMachineId: number | null
  onSelectMachine: (machineId: number) => void
  onClearSelection: () => void
}

function getStatusColor(status: string): string {
  switch (status.toLowerCase()) {
    case "healthy":
      return "#10b981"
    case "warning":
      return "#f59e0b"
    case "critical":
      return "#ef4444"
    case "offline":
      return "#64748b"
    default:
      return "#64748b"
  }
}

function getMachinePosition(index: number): [number, number, number] {
  const columns = 4
  const spacingX = 5
  const spacingZ = 5
  const column = index % columns
  const row = Math.floor(index / columns)

  return [
    (column - (columns - 1) / 2) * spacingX,
    0,
    row * spacingZ - 2.5,
  ]
}

function MachineObject({
  machine,
  position,
  selected,
  incidents,
  onSelect,
}: {
  machine: Machine
  position: [number, number, number]
  selected: boolean
  incidents: Incident[]
  onSelect: () => void
}) {
  const statusColor = getStatusColor(machine.status)
  const hasCriticalIncident = incidents.some(
    (incident) => incident.severity.toLowerCase() === "critical"
  )

  const hasWarningIncident = incidents.some(
    (incident) => incident.severity.toLowerCase() !== "critical"
  )

  const incidentColor = hasCriticalIncident
    ? "#ef4444"
    : hasWarningIncident
      ? "#f59e0b"
      : null

  const handleClick = (event: ThreeEvent<MouseEvent>) => {
    event.stopPropagation()
    onSelect()
  }

  return (
    <group position={position} onClick={handleClick}>
      {/* Machine foundation */}
      <mesh
        position={[0, 0.12, 0]}
        receiveShadow
      >
        <boxGeometry args={[3.2, 0.24, 3]} />
        <meshStandardMaterial
          color={selected ? "#164e63" : "#1e293b"}
          metalness={0.35}
          roughness={0.7}
        />
      </mesh>

      {/* Main machine body */}
      <mesh
        position={[0, 1.35, 0]}
        castShadow
        receiveShadow
      >
        <boxGeometry args={[2.5, 2.2, 2.1]} />
        <meshStandardMaterial
          color={selected ? "#155e75" : "#334155"}
          metalness={0.7}
          roughness={0.3}
          emissive={selected ? "#083344" : "#000000"}
          emissiveIntensity={selected ? 0.35 : 0}
        />
      </mesh>

      {/* Front access panel */}
      <mesh position={[0, 1.35, 1.07]}>
        <boxGeometry args={[1.75, 1.55, 0.06]} />
        <meshStandardMaterial
          color="#0f172a"
          metalness={0.5}
          roughness={0.35}
        />
      </mesh>

      {/* Control screen */}
      <mesh position={[0.65, 1.65, 1.12]}>
        <boxGeometry args={[0.48, 0.35, 0.035]} />
        <meshStandardMaterial
          color="#082f49"
          emissive="#0891b2"
          emissiveIntensity={0.65}
        />
      </mesh>

      {/* Top assembly */}
      <mesh position={[0, 2.55, 0]} castShadow>
        <boxGeometry args={[2.1, 0.25, 1.8]} />
        <meshStandardMaterial
          color="#64748b"
          metalness={0.8}
          roughness={0.25}
        />
      </mesh>

      {/* Status indicator */}
      <mesh position={[0, 2.9, 0]}>
        <sphereGeometry args={[0.17, 24, 24]} />
        <meshStandardMaterial
          color={statusColor}
          emissive={statusColor}
          emissiveIntensity={1.5}
        />
      </mesh>

      {/* Incident warning indicator */}
      {incidentColor && (
        <mesh position={[0.9, 2.9, 0.75]}>
          <sphereGeometry args={[0.13, 24, 24]} />
          <meshStandardMaterial
            color={incidentColor}
            emissive={incidentColor}
            emissiveIntensity={2}
          />
        </mesh>
      )}

      {/* Side ventilation */}
      {[-0.5, -0.2, 0.1, 0.4].map((offset) => (
        <mesh
          key={offset}
          position={[1.27, 1.3 + offset, 0]}
        >
          <boxGeometry args={[0.025, 0.07, 1.1]} />
          <meshStandardMaterial color="#94a3b8" />
        </mesh>
      ))}

      {/* Machine label */}
      <Html
        position={[0, 3.55, 0]}
        center
        distanceFactor={10}
        style={{ pointerEvents: "none" }}
      >
        <div
          className={`min-w-[145px] rounded-lg border px-3 py-2 text-center backdrop-blur-md ${
            selected
              ? "border-cyan-400 bg-cyan-950/95"
              : "border-white/15 bg-slate-950/95"
          }`}
        >
          <div className="text-xs font-bold text-white">
            {machine.machine_code}
          </div>
          <div className="mt-1 text-[10px] text-slate-400">
            {machine.name}
          </div>
          <div
            className="mt-1 text-[10px] font-semibold uppercase"
            style={{ color: statusColor }}
          >
            {machine.status}
          </div>
        </div>
      </Html>

      {/* Selection outline */}
      {selected && (
        <mesh position={[0, 0.03, 0]}>
          <boxGeometry args={[3.4, 0.04, 3.2]} />
          <meshBasicMaterial
            color="#22d3ee"
            wireframe
          />
        </mesh>
      )}
    </group>
  )
}

function FactoryStructure() {
  return (
    <group>
      {/* Factory floor */}
      <mesh
        rotation={[-Math.PI / 2, 0, 0]}
        position={[0, -0.04, 0]}
        receiveShadow
      >
        <planeGeometry args={[28, 22]} />
        <meshStandardMaterial
          color="#111827"
          metalness={0.2}
          roughness={0.85}
        />
      </mesh>

      {/* Production zone boundaries */}
      {[-7, 0, 7].map((x) => (
        <mesh key={x} position={[x, 0.025, 0]}>
          <boxGeometry args={[0.045, 0.025, 19]} />
          <meshBasicMaterial color="#0e7490" />
        </mesh>
      ))}

      {/* Factory support columns */}
      {[
        [-12, -9],
        [12, -9],
        [-12, 9],
        [12, 9],
      ].map(([x, z]) => (
        <mesh
          key={`${x}-${z}`}
          position={[x, 2, z]}
          castShadow
        >
          <boxGeometry args={[0.3, 4, 0.3]} />
          <meshStandardMaterial
            color="#475569"
            metalness={0.7}
          />
        </mesh>
      ))}

      {/* Ceiling support beams */}
      {[-9, 9].map((z) => (
        <mesh key={z} position={[0, 4, z]}>
          <boxGeometry args={[24, 0.2, 0.2]} />
          <meshStandardMaterial color="#475569" />
        </mesh>
      ))}

      {/* Production zone labels */}
      <Html
        position={[-9, 0.15, -9]}
        center
        distanceFactor={18}
        style={{ pointerEvents: "none" }}
      >
        <div className="whitespace-nowrap text-[10px] font-bold uppercase tracking-widest text-cyan-400">
          Production Zone A
        </div>
      </Html>

      <Html
        position={[9, 0.15, -9]}
        center
        distanceFactor={18}
        style={{ pointerEvents: "none" }}
      >
        <div className="whitespace-nowrap text-[10px] font-bold uppercase tracking-widest text-cyan-400">
          Production Zone B
        </div>
      </Html>
    </group>
  )
}

export default function DigitalTwinScene({
  machines,
  incidents,
  selectedMachineId,
  onSelectMachine,
  onClearSelection,
}: DigitalTwinSceneProps) {
  return (
    <Canvas
      shadows
      camera={{
        position: [15, 13, 19],
        fov: 42,
      }}
      onPointerMissed={onClearSelection}
      gl={{ antialias: true }}
    >
      <color attach="background" args={["#020617"]} />

      {/* Lighting */}
      <ambientLight intensity={0.65} />

      <directionalLight
        position={[8, 14, 8]}
        intensity={2}
        castShadow
        shadow-mapSize-width={2048}
        shadow-mapSize-height={2048}
      />

      <Environment preset="city" />

      {/* Factory environment */}
      <FactoryStructure />

      <Grid
        args={[28, 22]}
        position={[0, 0.015, 0]}
        cellSize={1}
        cellThickness={0.5}
        cellColor="#334155"
        sectionSize={5}
        sectionThickness={1}
        sectionColor="#0e7490"
        fadeDistance={30}
        fadeStrength={1}
        infiniteGrid={false}
      />

      {/* Machines */}
      {machines.map((machine, index) => (
        <MachineObject
          key={machine.id}
          machine={machine}
          position={getMachinePosition(index)}
          selected={machine.id === selectedMachineId}
          incidents={incidents.filter(
            (incident) => incident.machine_id === machine.id
          )}
          onSelect={() => onSelectMachine(machine.id)}
        />
      ))}

      {/* Camera controls */}
      <OrbitControls
        makeDefault
        enableDamping
        dampingFactor={0.08}
        minDistance={7}
        maxDistance={32}
        maxPolarAngle={Math.PI / 2.05}
        target={[0, 0, 0]}
      />
    </Canvas>
  )
}
