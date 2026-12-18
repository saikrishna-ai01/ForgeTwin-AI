import { lazy, Suspense, useEffect, useState } from "react"

const DigitalTwinScene = lazy(() => import("./DigitalTwinScene"))

import {
  getDashboard,
  getMachineOperationsSummary,
  getActiveIncidents,
} from "../../services/api"

import type {
  AnomalyAnalysis,
  MaintenanceAssessment,
  OperationsSummary,
  Machine,
  Incident,
} from "../../services/api"

// Snapshot metadata returned by the updated maintenance endpoint.
type MaintenanceAssessmentWithSnapshot = MaintenanceAssessment & {
  telemetry_id?: number
  telemetry_recorded_at?: string
}

// =========================================================

// STATUS COLORS

// =========================================================



function getStatusColor(status: string) {

  switch (status) {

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





// =========================================================

// RISK COLORS

// =========================================================



function getRiskColor(riskLevel: string) {

  switch (riskLevel.toLowerCase()) {

    case "normal":

      return "#10b981"



    case "warning":

      return "#f59e0b"



    case "critical":

      return "#ef4444"



    default:

      return "#64748b"

  }

}





// =========================================================

function formatTelemetryTimestamp(value: string | null | undefined) {
  if (!value) return "Timestamp unavailable"
  const date = new Date(value)
  if (Number.isNaN(date.getTime())) return "Timestamp unavailable"
  return date.toLocaleString()
}

function getLastKnownHealthStatus(score: number) {
  if (score < 50) return "critical"
  if (score < 80) return "warning"
  return "healthy"
}

// SELECTED MACHINE PANEL

// =========================================================



function SelectedMachinePanel({
  machine,
  anomaly,
  anomalyLoading,
  anomalyError,
  maintenance,
  maintenanceLoading,
  maintenanceError,
  incidents,
  incidentError,
  onClose,
}: {
  machine: Machine
  anomaly: AnomalyAnalysis | null
  anomalyLoading: boolean
  anomalyError: string | null
  maintenance: MaintenanceAssessmentWithSnapshot | null
  maintenanceLoading: boolean
  maintenanceError: string | null
  incidents: Incident[]
  incidentError: string | null
  onClose: () => void

}) {
  const statusColor = getStatusColor(machine.status)
  const hasRecordedTelemetry = [
    machine.temperature,
    machine.vibration,
    machine.power_consumption,
    machine.rpm,
  ].some((value) => value !== null && value !== undefined)
  const isOffline = machine.status === "offline"
  const riskColor = anomaly
    ? getRiskColor(anomaly.risk_level)
    : "#64748b"

  const machineIncidents = incidents.filter(
    (incident) => incident.machine_id === machine.id
  )




  return (

    <div className="absolute left-4 top-4 z-20 w-[310px] max-h-[calc(100%-32px)] overflow-y-auto rounded-xl border border-white/10 bg-[#0b1220]/95 p-4 shadow-2xl backdrop-blur-md">

      {/* =================================================

          HEADER

      ================================================= */}

      <div className="flex items-start justify-between">

        <div>

          <p className="text-[10px] uppercase tracking-widest text-cyan-400">

            Selected Machine

          </p>

          <h4 className="mt-1 text-base font-semibold text-white">

            {machine.machine_code}

          </h4>

          <p className="mt-1 text-xs text-gray-500">

            {machine.name}

          </p>

        </div>

        <button

          type="button"

          onClick={onClose}

          className="rounded-md px-2 py-1 text-xs text-gray-500 transition hover:bg-white/10 hover:text-white"

        >

          âœ•

        </button>



      </div>

      {/* =================================================

          OPERATIONAL STATUS

      ================================================= */}


      <div className="mt-4 flex items-center justify-between border-b border-white/10 pb-3">

        <span className="text-xs text-gray-500">

          Operational Status

        </span>

        <span

          className="text-xs font-semibold uppercase"

          style={{

            color: statusColor,

          }}

        >

          {machine.status}

        </span>



      </div>

      <div className="mt-2 flex flex-wrap items-center justify-between gap-2 text-[10px]">
        {isOffline && (
          <span className="text-gray-500">
            Last-known condition:{" "}
            {hasRecordedTelemetry ? (
              <span
                className="font-semibold uppercase"
                style={{
                  color: getStatusColor(
                    getLastKnownHealthStatus(machine.health_score),
                  ),
                }}
              >
                {getLastKnownHealthStatus(machine.health_score)}
              </span>
            ) : (
              <span className="font-semibold uppercase text-slate-500">
                Unavailable
              </span>
            )}
          </span>
        )}
        {hasRecordedTelemetry && (
          <span className="text-gray-500">
            Last telemetry: {formatTelemetryTimestamp(machine.updated_at)}
          </span>
        )}
      </div>

      {/* =================================================

          MACHINE METRICS

      ================================================= */}

      <div className="mt-4 grid grid-cols-2 gap-3">

        <Metric

          label={isOffline ? "Last-known health" : "Health"}

          value={isOffline && !hasRecordedTelemetry ? "â€”" : machine.health_score.toFixed(0)}

          unit="%"

        />

        <Metric

          label={isOffline ? "Last-known temp." : "Temperature"}

          value={

            machine.temperature !== null

              ? machine.temperature.toFixed(1)

              : "â€”"

          }

          unit="Â°C"

        />

        <Metric

          label={isOffline ? "Last-known vibration" : "Vibration"}

          value={

            machine.vibration !== null

              ? machine.vibration.toFixed(2)

              : "â€”"

          }

          unit="mm/s"

        />



        <Metric

          label={isOffline ? "Last-known power" : "Power"}

          value={

            machine.power_consumption !== null

              ? machine.power_consumption.toFixed(1)

              : "â€”"

          }

          unit="kW"

        />



        <Metric

          label={isOffline ? "Last-known speed" : "Speed"}

          value={

            machine.rpm !== null

              ? machine.rpm.toFixed(0)

              : "â€”"

          }

          unit="RPM"

        />



        <Metric

          label="Location"

          value={machine.location}

          unit=""

        />



      </div>





      {/* =================================================

          AI ANOMALY INTELLIGENCE

      ================================================= */}



      <div className="mt-4 rounded-lg border border-cyan-400/10 bg-cyan-950/10 p-3">



        <div className="flex items-center justify-between">



          <div>

            <p className="text-[9px] uppercase tracking-widest text-cyan-400">

              AI Intelligence

            </p>



            <p className="mt-1 text-xs font-medium text-gray-300">

              Anomaly Detection

            </p>

          </div>



          <div className="rounded-md border border-cyan-400/10 bg-cyan-400/5 px-2 py-1">

            <span className="text-[9px] text-cyan-400">

              ML

            </span>

          </div>



        </div>





        {/* -------------------------------------------------

            LOADING

        ------------------------------------------------- */}



        {anomalyLoading && (

          <div className="mt-3 flex items-center gap-2">



            <div className="h-3 w-3 animate-spin rounded-full border border-cyan-400/20 border-t-cyan-400" />



            <span className="text-[10px] text-gray-500">

              Analyzing machine telemetry...

            </span>



          </div>

        )}





        {/* -------------------------------------------------

            ERROR

        ------------------------------------------------- */}



        {!anomalyLoading && anomalyError && (

          <div className="mt-3 rounded-md border border-white/5 bg-white/[0.02] p-2">



            <p className="text-[10px] text-gray-500">

              {anomalyError}

            </p>



          </div>

        )}





        {/* -------------------------------------------------

            ANOMALY RESULT

        ------------------------------------------------- */}



        {!anomalyLoading && anomaly && (

          <>



            <div className="mt-3 flex items-center justify-between">



              <span className="text-[10px] text-gray-500">

                Risk Level

              </span>



              <span

                className="text-[10px] font-bold uppercase"

                style={{

                  color: riskColor,

                }}

              >

                {anomaly.risk_level}

              </span>



            </div>





            <div className="mt-3 grid grid-cols-2 gap-2">



              <Metric

                label="Anomaly Score"

                value={anomaly.anomaly_score.toFixed(1)}

                unit="/100"

              />



              <Metric

                label="Detection"

                value={

                  anomaly.is_anomaly

                    ? "Detected"

                    : "Normal"

                }

                unit=""

              />



            </div>





            {/* -------------------------------------------------

                ANOMALY SCORE BAR

            ------------------------------------------------- */}



            <div className="mt-3">



              <div className="mb-1 flex items-center justify-between">



                <span className="text-[9px] uppercase tracking-wide text-gray-600">

                  Anomaly Score

                </span>



                <span className="text-[9px] text-gray-500">

                  {anomaly.anomaly_score.toFixed(1)}

                </span>



              </div>



              <div className="h-1.5 overflow-hidden rounded-full bg-white/5">



                <div

                  className="h-full rounded-full transition-all duration-500"

                  style={{

                    width: `${Math.min(

                      Math.max(

                        anomaly.anomaly_score,

                        0,

                      ),

                      100,

                    )}%`,

                    backgroundColor: riskColor,

                  }}

                />



              </div>



            </div>





            {/* -------------------------------------------------

                MODEL EVIDENCE

            ------------------------------------------------- */}



            <div className="mt-3 border-t border-white/5 pt-3">



              <p className="text-[9px] uppercase tracking-wide text-gray-600">

                Model Evidence

              </p>



              <div className="mt-2 grid grid-cols-2 gap-2">



                <Metric

                  label="Training Records"

                  value={String(

                    anomaly.training_records,

                  )}

                  unit=""

                />



                <Metric

                  label="Telemetry ID"

                  value={String(

                    anomaly.telemetry_id,

                  )}

                  unit=""

                />



              </div>

            </div>





            {/* -------------------------------------------------

                ANALYSIS MESSAGE

            ------------------------------------------------- */}



            <div className="mt-3 rounded-md border border-white/5 bg-white/[0.02] p-2">



              {anomaly.is_anomaly ? (

                <p className="text-[10px] leading-4 text-red-300">

                  Machine telemetry shows an anomalous

                  operating pattern. Further inspection

                  is recommended.

                </p>

              ) : anomaly.risk_level === "warning" ? (

                <p className="text-[10px] leading-4 text-amber-300">

                  No confirmed anomaly was detected,

                  but the telemetry shows moderate

                  deviation from the learned baseline.

                </p>

              ) : (

                <p className="text-[10px] leading-4 text-emerald-300">

                  Machine telemetry is currently

                  consistent with the learned operating

                  pattern.

                </p>

              )}



            </div>



          </>

        )}



      </div>


      {/* =================================================
          ACTIVE INCIDENTS
      ================================================= */}

      <div className="mt-4 rounded-lg border border-red-400/10 bg-red-950/10 p-3">
        <div className="flex items-center justify-between">
          <div>
            <p className="text-[9px] uppercase tracking-widest text-red-400">
              Incident Center
            </p>
            <p className="mt-1 text-xs font-medium text-gray-300">
              Active Incidents
            </p>
          </div>

          <span className="rounded-md border border-white/10 px-2 py-1 text-[10px] text-gray-300">
            {machineIncidents.length}
          </span>
        </div>

        {machineIncidents.length === 0 ? (
          <p className="mt-3 text-[10px] text-emerald-300">
            No active incidents for this machine.
          </p>
        ) : (
          <div className="mt-3 space-y-2">
            {machineIncidents.map((incident) => {
              const critical =
                incident.severity.toLowerCase() === "critical"

              const incidentColor = critical
                ? "#ef4444"
                : "#f59e0b"

              return (
                <div
                  key={incident.id}
                  className="rounded-md border border-white/10 bg-white/[0.03] p-3"
                >
                  <div className="flex items-center justify-between gap-2">
                    <span
                      className="text-[10px] font-bold uppercase"
                      style={{ color: incidentColor }}
                    >
                      {incident.severity}
                    </span>

                    <span className="text-[9px] uppercase text-gray-500">
                      {incident.status.replace("_", " ")}
                    </span>
                  </div>

                  <p className="mt-2 text-xs font-semibold text-gray-200">
                    {incident.title}
                  </p>

                  <p className="mt-1 text-[10px] leading-4 text-gray-400">
                    {incident.description}
                  </p>

                  <p className="mt-2 text-[9px] text-gray-600">
                    Incident #{incident.id}
                  </p>
                </div>
              )
            })}
          </div>
        )}

        {incidentError && (
          <p className="mt-2 text-[10px] text-amber-400">
            {incidentError}
          </p>
        )}
      </div>

      {/* =================================================
          PREDICTIVE MAINTENANCE
      ================================================= */}

      <div className="mt-4 rounded-lg border border-amber-400/10 bg-amber-950/10 p-3">
        <div className="flex items-center justify-between">
          <div>
            <p className="text-[9px] uppercase tracking-widest text-amber-400">
              Predictive Maintenance
            </p>
            <p className="mt-1 text-xs font-medium text-gray-300">
              Maintenance Assessment
            </p>
          </div>
          <div className="rounded-md border border-amber-400/10 bg-amber-400/5 px-2 py-1">
            <span className="text-[9px] text-amber-400">AI</span>
          </div>
        </div>

        {maintenanceLoading && (
          <div className="mt-3 flex items-center gap-2">
            <div className="h-3 w-3 animate-spin rounded-full border border-amber-400/20 border-t-amber-400" />
            <span className="text-[10px] text-gray-500">
              Assessing maintenance risk...
            </span>
          </div>
        )}

        {!maintenanceLoading && maintenanceError && (
          <div className="mt-3 rounded-md border border-white/5 bg-white/[0.02] p-2">
            <p className="text-[10px] text-gray-500">{maintenanceError}</p>
          </div>
        )}

        {!maintenanceLoading && maintenance && (
          <>
            <div className="mt-3 flex items-center justify-between">
              <span className="text-[10px] text-gray-500">
                Maintenance Priority
              </span>
              <span
                className="text-[10px] font-bold uppercase"
                style={{
                  color:
                    maintenance.maintenance_priority === "critical"
                      ? "#ef4444"
                      : maintenance.maintenance_priority === "high"
                        ? "#f59e0b"
                        : maintenance.maintenance_priority === "medium"
                          ? "#38bdf8"
                          : "#10b981",
                }}
              >
                {maintenance.maintenance_priority}
              </span>
            </div>

            <div className="mt-3 grid grid-cols-2 gap-2">
              <Metric
                label="Health"
                value={maintenance.health_score.toFixed(0)}
                unit="%"
              />
              <Metric
                label="Risk"
                value={maintenance.risk_level}
                unit=""
              />
            </div>

            {maintenance.telemetry_id !== undefined && (
              <div className="mt-2 rounded-md border border-white/5 bg-white/[0.02] p-2">
                <p className="text-[9px] uppercase tracking-wide text-gray-600">
                  Assessment Snapshot
                </p>
                <p className="mt-1 text-[10px] text-gray-400">
                  Telemetry #{maintenance.telemetry_id}
                </p>
                {maintenance.telemetry_recorded_at && (
                  <p className="mt-1 text-[9px] text-gray-500">
                    Recorded: {formatTelemetryTimestamp(maintenance.telemetry_recorded_at)}
                  </p>
                )}
              </div>
            )}

            <div className="mt-3 border-t border-white/5 pt-3">
              <p className="text-[9px] uppercase tracking-wide text-gray-600">
                Telemetry Trends
              </p>
              <div className="mt-2 grid grid-cols-2 gap-2">
                <TrendMetric label="Temperature" value={maintenance.temperature_trend} />
                <TrendMetric label="Vibration" value={maintenance.vibration_trend} />
                <TrendMetric label="Power" value={maintenance.power_trend} />
                <TrendMetric label="RPM" value={maintenance.rpm_trend} />
              </div>
            </div>

            <div className="mt-3 border-t border-white/5 pt-3">
              <p className="text-[9px] uppercase tracking-wide text-gray-600">
                Evidence
              </p>

              {maintenance.evidence.length > 0 ? (
                <div className="mt-2 space-y-2">
                  {maintenance.evidence.map((item, index) => (
                    <div
                      key={`${item}-${index}`}
                      className="rounded-md border border-white/5 bg-white/[0.02] p-2"
                    >
                      <p className="text-[10px] leading-4 text-gray-400">
                        {item}
                      </p>
                    </div>
                  ))}
                </div>
              ) : (
                <p className="mt-2 text-[10px] text-emerald-300">
                  No significant maintenance indicators detected.
                </p>
              )}
            </div>

            <div className="mt-3 rounded-md border border-amber-400/10 bg-amber-400/[0.03] p-2">
              <p className="text-[9px] uppercase tracking-wide text-amber-400">
                Recommended Action
              </p>
              <p className="mt-1 text-[10px] leading-4 text-gray-300">
                {maintenance.recommended_action}
              </p>
            </div>
          </>
        )}
      </div>







      {/* =================================================

          OFFLINE MESSAGE

      ================================================= */}



      {machine.status === "offline" && (

        <div className="mt-4 rounded-lg border border-white/10 bg-white/[0.02] p-3">



          <p className="text-xs font-medium text-gray-400">
            {hasRecordedTelemetry ? "Telemetry is stale" : "No telemetry recorded"}
          </p>
          <p className="mt-1 text-[10px] leading-4 text-gray-600">
            {hasRecordedTelemetry
              ? "No recent telemetry has been received. Sensor values shown above are last-known readings, not live measurements. Verify the last-reported timestamp before making operational decisions."
              : "No sensor readings have been recorded for this machine. Metrics and health condition are unavailable until the first telemetry reading is received."}
          </p>



        </div>

      )}



    </div>

  )

}





// =========================================================

// METRIC

// =========================================================



function Metric({

  label,

  value,

  unit,

}: {

  label: string

  value: string

  unit: string

}) {

  return (

    <div className="rounded-lg border border-white/5 bg-white/[0.02] p-2.5">



      <p className="text-[9px] uppercase tracking-wide text-gray-600">

        {label}

      </p>



      <p className="mt-1 text-sm font-medium text-gray-200">



        {value}



        {unit && (

          <span className="ml-1 text-[9px] text-gray-600">

            {unit}

          </span>

        )}



      </p>



    </div>

  )

}






// =========================================================
// TREND METRIC
// =========================================================

function TrendMetric({
  label,
  value,
}: {
  label: string
  value: string
}) {
  const trendColor =
    value === "increasing"
      ? "#f59e0b"
      : value === "decreasing"
        ? "#38bdf8"
        : value === "stable"
          ? "#10b981"
          : "#64748b"

  const trendSymbol =
    value === "increasing"
      ? "â†‘"
      : value === "decreasing"
        ? "â†“"
        : value === "stable"
          ? "â†’"
          : "â€”"

  return (
    <div className="rounded-lg border border-white/5 bg-white/[0.02] p-2.5">
      <p className="text-[9px] uppercase tracking-wide text-gray-600">
        {label}
      </p>

      <div className="mt-1 flex items-center justify-between gap-2">
        <span
          className="text-sm font-semibold"
          style={{ color: trendColor }}
        >
          {trendSymbol}
        </span>

        <span
          className="text-[9px] font-medium uppercase"
          style={{ color: trendColor }}
        >
          {value.replace("_", " ")}
        </span>
      </div>
    </div>
  )
}

// =========================================================

// DIGITAL TWIN

// =========================================================



export default function DigitalTwin() {

  const [machines, setMachines] =
    useState<Machine[]>([])

  const [backendConnected, setBackendConnected] = useState(false)

  const [incidents, setIncidents] = useState<Incident[]>([])
  const [incidentError, setIncidentError] = useState<string | null>(null)

  const [selectedMachineId, setSelectedMachineId] =
    useState<number | null>(null)

  const [anomaly, setAnomaly] =
    useState<AnomalyAnalysis | null>(null)

  const [maintenance, setMaintenance] =
    useState<MaintenanceAssessmentWithSnapshot | null>(null)

  const [anomalyLoading, setAnomalyLoading] =
    useState(false)

  const [anomalyError, setAnomalyError] =
    useState<string | null>(null)

  const [maintenanceLoading, setMaintenanceLoading] =
    useState(false)

  const [maintenanceError, setMaintenanceError] =
    useState<string | null>(null)

const [loading, setLoading] =

    useState(true)

  const [error, setError] =

    useState<string | null>(null)



  // =======================================================

  // SELECTED MACHINE

  // =======================================================

  const selectedMachine =

    machines.find(

      (machine) =>

        machine.id === selectedMachineId,

    ) ?? null



  // =======================================================

  // LOAD MACHINE DATA

  // =======================================================



  const loadMachines = async () => {



    try {



      const dashboard =

        await getDashboard()



      setMachines(

        dashboard.machines,

      )



      setError(null)
      setBackendConnected(true)

    } catch (err) {



      console.error(

        "Digital Twin failed to load:",

        err,

      )



      setError(

        "Unable to load machine data.",

      )
      setBackendConnected(false)



    } finally {



      setLoading(false)



    }



  }

  const loadIncidents = async () => {
    try {
      const result = await getActiveIncidents()

      setIncidents(result)
      setIncidentError(null)

    } catch (err) {
      console.error("Failed to load active incidents:", err)

      setIncidentError(
        "Active incidents are currently unavailable."
      )
    }
  }




  // =======================================================
  // LOAD ONE CONSOLIDATED OPERATIONS SNAPSHOT
  // =======================================================

  useEffect(() => {
    let cancelled = false
    const loadOperationsSummary = async () => {
      if (selectedMachineId === null || !selectedMachine) {
        setAnomaly(null); setMaintenance(null)
        setAnomalyError(null); setMaintenanceError(null)
        setAnomalyLoading(false); setMaintenanceLoading(false)
        return
      }
      if (selectedMachine.status === "offline") {
        setAnomaly(null); setMaintenance(null)
        setAnomalyLoading(false); setMaintenanceLoading(false)
        setAnomalyError("Machine is offline. New AI assessments are paused until fresh telemetry resumes.")
        setMaintenanceError("Machine is offline. A new maintenance assessment is paused until fresh telemetry resumes.")
        return
      }

      setAnomaly(null); setMaintenance(null)
      setAnomalyLoading(true); setMaintenanceLoading(true)
      setAnomalyError(null); setMaintenanceError(null)

      try {
        const result: OperationsSummary = await getMachineOperationsSummary(selectedMachineId)
        if (cancelled) return

        const snapshotAnomaly: AnomalyAnalysis = {
          machine_id: result.machine.id,
          telemetry_id: result.snapshot.telemetry_id,
          recorded_at: result.snapshot.recorded_at,
          temperature: result.telemetry.temperature,
          vibration: result.telemetry.vibration,
          power_consumption: result.telemetry.power_consumption,
          rpm: result.telemetry.rpm,
          is_anomaly: result.anomaly.is_anomaly,
          anomaly_score: result.anomaly.anomaly_score,
          risk_level: result.anomaly.risk_level,
          training_records: result.anomaly.training_records,
        }
        const snapshotMaintenance: MaintenanceAssessmentWithSnapshot = {
          machine_id: result.machine.id,
          machine_code: result.machine.machine_code,
          machine_name: result.machine.name,
          status: result.health.status,
          health_score: result.health.health_score,
          anomaly_score: result.anomaly.anomaly_score,
          risk_level: result.anomaly.risk_level,
          temperature: result.telemetry.temperature,
          vibration: result.telemetry.vibration,
          power_consumption: result.telemetry.power_consumption,
          rpm: result.telemetry.rpm,
          temperature_trend: result.maintenance.temperature_trend,
          vibration_trend: result.maintenance.vibration_trend,
          power_trend: result.maintenance.power_trend,
          rpm_trend: result.maintenance.rpm_trend,
          maintenance_priority: result.maintenance.maintenance_priority,
          recommended_action: result.maintenance.recommended_action,
          evidence: result.maintenance.evidence,
          assessed_at: result.maintenance.assessed_at,
          telemetry_id: result.snapshot.telemetry_id,
          telemetry_recorded_at: result.snapshot.recorded_at,
        }
        setAnomaly(snapshotAnomaly)
        setMaintenance(snapshotMaintenance)
      } catch (err) {
        console.error("Machine operations summary failed:", err)
        if (!cancelled) {
          setAnomaly(null); setMaintenance(null)
          setAnomalyError("Machine AI intelligence is currently unavailable.")
          setMaintenanceError("Predictive maintenance assessment is currently unavailable.")
        }
      } finally {
        if (!cancelled) {
          setAnomalyLoading(false); setMaintenanceLoading(false)
        }
      }
    }
    loadOperationsSummary()
    return () => { cancelled = true }
  }, [
    selectedMachineId,
    selectedMachine?.status,
    selectedMachine?.updated_at,
  ])

    // INITIAL LOAD + LIVE REFRESH

  // =======================================================



  useEffect(() => {
    loadMachines()
    const interval =
      window.setInterval(
        loadMachines,
        5000,
      )

    return () => {
      window.clearInterval(interval)
    }

  }, [])

  useEffect(() => {
    loadIncidents()

    const interval = window.setInterval(
      loadIncidents,
      5000,
    )

    return () => {
      window.clearInterval(interval)
    }
  }, [])

  // =======================================================

  // RENDER

  // =======================================================



  return (

    <div className="relative overflow-hidden rounded-xl border border-white/10 bg-[#020617]">

      {/* ===================================================

          LOADING OVERLAY

      =================================================== */}

      {loading && (

        <div className="absolute inset-0 z-30 grid place-items-center bg-[#020617]/90">
          <div className="text-center">
            <div className="mx-auto h-7 w-7 animate-spin rounded-full border-2 border-cyan-400/20 border-t-cyan-400" />
            <p className="mt-3 text-xs text-gray-500">

              Loading Digital Twin...

            </p>

          </div>
        </div>
      )}

      {/* ===================================================

          ERROR OVERLAY

      =================================================== */}

      {error && !loading && (

        <div className="absolute inset-0 z-30 grid place-items-center bg-[#020617]/90">
          <div className="text-center">
            <p className="text-sm text-red-400">

              {error}

            </p>

            <button

              type="button"

              onClick={loadMachines}

              className="mt-3 rounded-lg bg-cyan-500 px-4 py-2 text-xs font-medium text-black hover:bg-cyan-400"

            >

              Retry

            </button>

          </div>

        </div>
      )}

      {/* ===================================================

          SELECTED MACHINE PANEL

      =================================================== */}


      {selectedMachine && (
        <SelectedMachinePanel
          machine={selectedMachine}
          anomaly={anomaly}
          anomalyLoading={anomalyLoading}
          anomalyError={anomalyError}
          maintenance={maintenance}
          maintenanceLoading={maintenanceLoading}
          maintenanceError={maintenanceError}
          incidents={incidents}
          incidentError={incidentError}
          onClose={() =>
            setSelectedMachineId(null)
          }
        />
      )}

      {/* ===================================================

          3D CANVAS

      =================================================== */}

      <div className="h-[480px] w-full">

                <Suspense fallback={
          <div className="grid h-[480px] w-full place-items-center text-xs text-gray-500" role="status">
            Loading 3D factory scene...
          </div>
        }>
          <DigitalTwinScene
            machines={machines}
            incidents={incidents}
            selectedMachineId={selectedMachineId}
            onSelectMachine={setSelectedMachineId}
            onClearSelection={() => setSelectedMachineId(null)}
          />
        </Suspense>

      </div>


      {/* ===================================================

          DIGITAL TWIN STATUS BAR

      =================================================== */}


      <div className="flex items-center justify-between border-t border-white/10 bg-[#0b1220] px-4 py-3">

        <div className="flex items-center gap-2">

          <span
            className={`h-2 w-2 rounded-full ${
              backendConnected ? "bg-emerald-400" : "bg-rose-500"
            }`}
          />

          <span className="text-[10px] uppercase tracking-widest text-gray-500">

            {backendConnected ? "Backend Connected" : "Backend Disconnected"}

          </span>

        </div>

        <div className="text-[10px] text-gray-600">
          <span className="mr-2 uppercase tracking-wider text-gray-500">
            Asset connectivity
          </span>
          {machines.filter((machine) => machine.status !== "offline").length} Online
          {" Â· "}
          {machines.filter((machine) => machine.status === "offline").length} Offline
        </div>
      </div>
    </div>
  )
}