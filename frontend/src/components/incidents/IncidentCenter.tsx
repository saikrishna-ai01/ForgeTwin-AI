import {
  useCallback,
  useEffect,
  useMemo,
  useRef,
  useState,
} from "react"
import type { ReactNode } from "react"

import {
  Activity,
  AlertCircle,
  AlertTriangle,
  Check,
  CheckCircle2,
  ClipboardCheck,
  Clock3,
  Gauge,
  Play,
  RefreshCw,
  ShieldAlert,
  Thermometer,
  X,
  Zap,
} from "lucide-react"

const API_BASE_URL = "http://127.0.0.1:8001"
const REFRESH_INTERVAL = 5000

type IncidentStatus =
  | "open"
  | "acknowledged"
  | "in_progress"
  | "resolved"

type SeverityFilter = "all" | "critical" | "warning"

interface Incident {
  id: number
  machine_id: number
  severity: string
  title: string
  description: string
  temperature: number | null
  vibration: number | null
  power_consumption: number | null
  rpm: number | null
  health_score: number
  status: IncidentStatus
  created_at: string
  resolved_at: string | null
  operator_note?: string | null
  acknowledged_at?: string | null
  recovery_confirmed_at?: string | null
}

interface StatusUpdate {
  status: IncidentStatus
  operator_note?: string
}

interface PendingAction {
  incidentId: number
  status: IncidentStatus
}

async function getActiveIncidents(): Promise<Incident[]> {
  const response = await fetch(`${API_BASE_URL}/incidents/active`)

  if (!response.ok) {
    throw new Error(`Incidents API failed: ${response.status}`)
  }

  return response.json()
}

async function patchIncidentStatus(
  incidentId: number,
  payload: StatusUpdate,
): Promise<void> {
  const response = await fetch(
    `${API_BASE_URL}/incidents/${incidentId}/status`,
    {
      method: "PATCH",
      headers: {
        "Content-Type": "application/json",
      },
      body: JSON.stringify(payload),
    },
  )

  if (!response.ok) {
    let message = `Status update failed: ${response.status}`

    try {
      const data = await response.json()
      if (typeof data.detail === "string") {
        message = data.detail
      }
    } catch {
      // Keep the original HTTP error.
    }

    throw new Error(message)
  }
}

function formatTimestamp(timestamp: string): string {
  const date = new Date(timestamp)

  if (Number.isNaN(date.getTime())) {
    return timestamp
  }

  return date.toLocaleString()
}

function getSeverityStyles(severity: string) {
  switch (severity.toLowerCase()) {
    case "critical":
      return {
        badge: "border-red-500/30 bg-red-500/10 text-red-400",
        border: "border-red-500/20",
      }

    case "warning":
      return {
        badge: "border-amber-500/30 bg-amber-500/10 text-amber-400",
        border: "border-amber-500/20",
      }

    default:
      return {
        badge: "border-slate-500/30 bg-slate-500/10 text-slate-400",
        border: "border-slate-500/20",
      }
  }
}

function getStatusLabel(status: IncidentStatus): string {
  switch (status) {
    case "open":
      return "Open"
    case "acknowledged":
      return "Acknowledged"
    case "in_progress":
      return "In Progress"
    case "resolved":
      return "Resolved"
    default:
      return status
  }
}

function getStatusStyles(status: IncidentStatus): string {
  switch (status) {
    case "open":
      return "border-blue-500/20 bg-blue-500/10 text-blue-400"
    case "acknowledged":
      return "border-amber-500/20 bg-amber-500/10 text-amber-400"
    case "in_progress":
      return "border-purple-500/20 bg-purple-500/10 text-purple-400"
    case "resolved":
      return "border-emerald-500/20 bg-emerald-500/10 text-emerald-400"
    default:
      return "border-slate-500/20 bg-slate-500/10 text-slate-400"
  }
}

function SeverityIcon({
  severity,
  size = 18,
}: {
  severity: string
  size?: number
}) {
  if (severity.toLowerCase() === "critical") {
    return <ShieldAlert size={size} />
  }

  if (severity.toLowerCase() === "warning") {
    return <AlertTriangle size={size} />
  }

  return <AlertCircle size={size} />
}

function MetricCard({
  icon,
  label,
  value,
  unit,
}: {
  icon: ReactNode
  label: string
  value: string | number
  unit?: string
}) {
  return (
    <div className="rounded-xl border border-white/10 bg-white/[0.03] p-4">
      <div className="mb-3 flex items-center gap-2 text-xs font-medium uppercase tracking-wider text-slate-500">
        {icon}
        <span>{label}</span>
      </div>

      <div className="flex items-baseline gap-1">
        <span className="text-lg font-semibold text-slate-100">
          {value}
        </span>

        {unit && (
          <span className="text-xs text-slate-500">{unit}</span>
        )}
      </div>
    </div>
  )
}

function IncidentCard({
  incident,
  operatorNote,
  onNoteChange,
  onRequestAction,
  actionLoading,
  actionsDisabled,
  actionError,
}: {
  incident: Incident
  operatorNote: string
  onNoteChange: (value: string) => void
  onRequestAction: (status: IncidentStatus) => void
  actionLoading: boolean
  actionsDisabled: boolean
  actionError: string | null
}) {
  const severity = getSeverityStyles(incident.severity)

  const healthColor =
    incident.health_score < 50
      ? "text-red-400"
      : incident.health_score < 80
        ? "text-amber-400"
        : "text-emerald-400"

  const healthBarColor =
    incident.health_score < 50
      ? "rgb(248 113 113)"
      : incident.health_score < 80
        ? "rgb(251 191 36)"
        : "rgb(52 211 153)"

  return (
    <article
      className={`rounded-2xl border bg-slate-950/60 p-5 transition hover:bg-white/[0.035] ${severity.border}`}
    >
      {/* Incident header */}
      <div className="flex flex-col gap-4 xl:flex-row xl:items-start xl:justify-between">
        <div className="flex gap-3">
          <div
            className={`mt-0.5 flex h-10 w-10 shrink-0 items-center justify-center rounded-xl border ${severity.badge}`}
          >
            <SeverityIcon severity={incident.severity} size={19} />
          </div>

          <div>
            <div className="flex flex-wrap items-center gap-2">
              <h3 className="text-sm font-semibold text-slate-100">
                {incident.title}
              </h3>

              <span
                className={`rounded-full border px-2.5 py-1 text-[10px] font-semibold uppercase tracking-wider ${severity.badge}`}
              >
                {incident.severity}
              </span>

              <span
                className={`rounded-full border px-2.5 py-1 text-[10px] font-semibold uppercase tracking-wider ${getStatusStyles(incident.status)}`}
              >
                {getStatusLabel(incident.status)}
              </span>
            </div>

            <div className="mt-2 flex flex-wrap items-center gap-3 text-xs text-slate-400">
              <span className="font-semibold text-slate-300">
                Incident ID: #{incident.id}
              </span>

              <span>Machine ID: #{incident.machine_id}</span>

              <span className="flex items-center gap-1">
                <Clock3 size={13} />
                {formatTimestamp(incident.created_at)}
              </span>
            </div>
          </div>
        </div>

        <div className="flex items-center gap-2 text-xs text-slate-500">
          <span
            className={`h-2 w-2 rounded-full ${
              incident.status === "in_progress"
                ? "bg-purple-400"
                : incident.status === "acknowledged"
                  ? "bg-amber-400"
                  : "animate-pulse bg-red-400"
            }`}
          />
          {getStatusLabel(incident.status)}
        </div>
      </div>

      {/* Description */}
      <div className="mt-5 rounded-xl border border-white/5 bg-black/20 p-4">
        <div className="mb-2 text-[10px] font-semibold uppercase tracking-[0.18em] text-slate-500">
          Incident Description
        </div>

        <p className="text-sm leading-6 text-slate-300">
          {incident.description}
        </p>
      </div>

      {/* Telemetry evidence */}
      <div className="mt-4">
        <div className="mb-3 text-[10px] font-semibold uppercase tracking-[0.18em] text-slate-500">
          Telemetry Evidence
        </div>

        <div className="grid grid-cols-2 gap-3 lg:grid-cols-4">
          <MetricCard
            icon={<Thermometer size={14} />}
            label="Temperature"
            value={
              incident.temperature !== null
                ? incident.temperature.toFixed(2)
                : "—"
            }
            unit="°C"
          />

          <MetricCard
            icon={<Activity size={14} />}
            label="Vibration"
            value={
              incident.vibration !== null
                ? incident.vibration.toFixed(2)
                : "—"
            }
            unit="mm/s"
          />

          <MetricCard
            icon={<Zap size={14} />}
            label="Power"
            value={
              incident.power_consumption !== null
                ? incident.power_consumption.toFixed(2)
                : "—"
            }
            unit="kW"
          />

          <MetricCard
            icon={<Gauge size={14} />}
            label="RPM"
            value={
              incident.rpm !== null
                ? incident.rpm.toFixed(0)
                : "—"
            }
            unit="RPM"
          />
        </div>
      </div>

      {/* Machine health */}
      <div className="mt-4 rounded-xl border border-white/5 bg-black/20 p-4">
        <div className="flex items-center justify-between">
          <div>
            <div className="text-[10px] font-semibold uppercase tracking-[0.18em] text-slate-500">
              Machine Health
            </div>

            <div className="mt-1 text-xs text-slate-500">
              Health score recorded when incident was created
            </div>
          </div>

          <span className={`text-xl font-bold ${healthColor}`}>
            {incident.health_score.toFixed(0)}%
          </span>
        </div>

        <div className="mt-3 h-2 overflow-hidden rounded-full bg-slate-800">
          <div
            className="h-full rounded-full transition-all"
            style={{
              width: `${Math.max(0, Math.min(100, incident.health_score))}%`,
              background: healthBarColor,
            }}
          />
        </div>
      </div>

      {/* Operator workflow */}
      <div className="mt-4 grid gap-3 rounded-xl border border-white/5 bg-black/20 p-4">
        {incident.acknowledged_at && (
          <div className="text-xs text-slate-400">
            <strong className="text-slate-300">Acknowledged:</strong>{" "}
            {formatTimestamp(incident.acknowledged_at)}
          </div>
        )}

        {incident.recovery_confirmed_at && (
          <div className="text-xs text-emerald-400">
            <strong>Recovery confirmed:</strong>{" "}
            {formatTimestamp(incident.recovery_confirmed_at)}
          </div>
        )}

        {incident.operator_note && (
          <div>
            <div className="mb-1 text-[10px] font-semibold uppercase tracking-wider text-slate-500">
              Previous Operator Note
            </div>

            <p className="whitespace-pre-wrap text-sm text-slate-300">
              {incident.operator_note}
            </p>
          </div>
        )}

        <div>
          <label
            htmlFor={`operator-note-${incident.id}`}
            className="mb-2 flex items-center gap-2 text-[10px] font-semibold uppercase tracking-[0.18em] text-slate-500"
          >
            <ClipboardCheck size={14} />
            Operator Note
          </label>

          <textarea
            id={`operator-note-${incident.id}`}
            value={operatorNote}
            onChange={(event) => onNoteChange(event.target.value)}
            maxLength={5000}
            rows={3}
            placeholder="Record inspection findings, actions taken, or resolution details..."
            disabled={actionsDisabled}
            className="w-full resize-y rounded-lg border border-white/10 bg-slate-950 px-3 py-2 text-sm text-slate-200 outline-none placeholder:text-slate-600 focus:border-blue-500/50 disabled:opacity-50"
          />

          <div className="mt-1 text-right text-[10px] text-slate-600">
            {operatorNote.length}/5000
          </div>
        </div>

        {actionError && (
          <div className="rounded-lg border border-red-500/20 bg-red-500/[0.06] p-3 text-xs text-red-400">
            {actionError}
          </div>
        )}

        <div className="flex flex-wrap gap-2 border-t border-white/5 pt-3">
          {incident.status === "open" && (
            <button
              type="button"
              disabled={actionsDisabled}
              onClick={() => onRequestAction("acknowledged")}
              className="inline-flex items-center gap-2 rounded-lg border border-amber-500/30 bg-amber-500/10 px-3 py-2 text-xs font-semibold text-amber-300 transition hover:bg-amber-500/20 disabled:cursor-not-allowed disabled:opacity-40"
            >
              <ClipboardCheck size={14} />
              Acknowledge
            </button>
          )}

          {incident.status === "acknowledged" && (
            <button
              type="button"
              disabled={actionsDisabled}
              onClick={() => onRequestAction("in_progress")}
              className="inline-flex items-center gap-2 rounded-lg border border-purple-500/30 bg-purple-500/10 px-3 py-2 text-xs font-semibold text-purple-300 transition hover:bg-purple-500/20 disabled:cursor-not-allowed disabled:opacity-40"
            >
              <Play size={14} />
              Mark In Progress
            </button>
          )}

          {incident.status !== "resolved" && (
            <button
              type="button"
              disabled={actionsDisabled}
              onClick={() => onRequestAction("resolved")}
              className="inline-flex items-center gap-2 rounded-lg border border-emerald-500/30 bg-emerald-500/10 px-3 py-2 text-xs font-semibold text-emerald-300 transition hover:bg-emerald-500/20 disabled:cursor-not-allowed disabled:opacity-40"
            >
              {actionLoading ? (
                <RefreshCw size={14} className="animate-spin" />
              ) : (
                <Check size={14} />
              )}
              Resolve Incident
            </button>
          )}

          {actionLoading && (
            <span className="self-center text-xs text-slate-500">
              Updating incident...
            </span>
          )}

          {actionsDisabled && !actionLoading && (
            <span className="self-center text-xs text-slate-600">
              Another incident action is being processed.
            </span>
          )}
        </div>
      </div>
    </article>
  )
}

export default function IncidentCenter() {
  const [incidents, setIncidents] = useState<Incident[]>([])
  const [loading, setLoading] = useState(true)
  const [refreshing, setRefreshing] = useState(false)
  const [error, setError] = useState<string | null>(null)
  const [filter, setFilter] = useState<SeverityFilter>("all")

  const [operatorNotes, setOperatorNotes] = useState<
    Record<number, string>
  >({})

  const [actionLoading, setActionLoading] = useState<number | null>(null)
  const [actionErrors, setActionErrors] = useState<
    Record<number, string>
  >({})
  const [actionSuccess, setActionSuccess] = useState<string | null>(null)
  const [pendingAction, setPendingAction] =
    useState<PendingAction | null>(null)

  const requestInProgress = useRef(false)
  const actionInProgress = useRef(false)
  const mounted = useRef(false)

  const loadIncidents = useCallback(
    async (manual = false, afterAction = false) => {
      if (requestInProgress.current) return
      if (actionInProgress.current && !afterAction) return

      requestInProgress.current = true

      if (manual && mounted.current) {
        setRefreshing(true)
      }

      try {
        const data = await getActiveIncidents()

        if (mounted.current) {
          setIncidents(data)
          setError(null)
        }
      } catch (err) {
        console.error("Failed to load incidents:", err)

        if (mounted.current) {
          setError(
            err instanceof Error
              ? err.message
              : "Failed to load active incidents.",
          )
        }
      } finally {
        requestInProgress.current = false

        if (mounted.current) {
          setLoading(false)
          setRefreshing(false)
        }
      }
    },
    [],
  )

  useEffect(() => {
    mounted.current = true
    void loadIncidents()

    const interval = window.setInterval(() => {
      if (!actionInProgress.current) {
        void loadIncidents()
      }
    }, REFRESH_INTERVAL)

    return () => {
      mounted.current = false
      window.clearInterval(interval)
    }
  }, [loadIncidents])

  const requestStatusChange = (
    incidentId: number,
    status: IncidentStatus,
  ) => {
    if (actionInProgress.current) return

    const incident = incidents.find(
      (item) => item.id === incidentId,
    )

    if (!incident) {
      setActionErrors((current) => ({
        ...current,
        [incidentId]: "Incident not found. Refresh and try again.",
      }))
      return
    }

    setActionErrors((current) => ({
      ...current,
      [incidentId]: "",
    }))

    setActionSuccess(null)
    setPendingAction({ incidentId: incident.id, status })
  }

  const confirmStatusChange = async () => {
    if (!pendingAction || actionInProgress.current) return

    const { incidentId, status } = pendingAction

    const incident = incidents.find(
      (item) => item.id === incidentId,
    )

    if (!incident) {
      setPendingAction(null)
      setActionErrors((current) => ({
        ...current,
        [incidentId]: "Incident no longer exists. Refresh the list.",
      }))
      return
    }

    const validNextStatuses: Record<
      IncidentStatus,
      IncidentStatus[]
    > = {
      open: ["acknowledged", "resolved"],
      acknowledged: ["in_progress", "resolved"],
      in_progress: ["resolved"],
      resolved: [],
    }

    if (!validNextStatuses[incident.status].includes(status)) {
      setPendingAction(null)
      setActionErrors((current) => ({
        ...current,
        [incidentId]:
          "This status transition is no longer valid. Refresh the incident.",
      }))
      return
    }

    actionInProgress.current = true
    setActionLoading(incidentId)
    setPendingAction(null)

    setActionErrors((current) => ({
      ...current,
      [incidentId]: "",
    }))

    setActionSuccess(null)

    const note = operatorNotes[incidentId]?.trim() ?? ""

    try {
      await patchIncidentStatus(incidentId, {
        status,
        ...(note ? { operator_note: note } : {}),
      })

      if (mounted.current) {
        setActionSuccess(
          `Incident #${incidentId} successfully updated to ${getStatusLabel(status)}.`,
        )
      }
    } catch (err) {
      console.error("Incident status update failed:", err)

      if (mounted.current) {
        setActionErrors((current) => ({
          ...current,
          [incidentId]:
            err instanceof Error
              ? err.message
              : "Unable to update incident status.",
        }))
      }
    } finally {
      actionInProgress.current = false

      if (mounted.current) {
        setActionLoading(null)
      }

      await loadIncidents(false, true)
    }
  }

  const filteredIncidents = useMemo(() => {
    if (filter === "all") return incidents

    return incidents.filter(
      (incident) => incident.severity.toLowerCase() === filter,
    )
  }, [incidents, filter])

  const criticalCount = incidents.filter(
    (incident) => incident.severity.toLowerCase() === "critical",
  ).length

  const warningCount = incidents.filter(
    (incident) => incident.severity.toLowerCase() === "warning",
  ).length

  const averageHealth = incidents.length
    ? Math.round(
        incidents.reduce(
          (sum, incident) => sum + incident.health_score,
          0,
        ) / incidents.length,
      )
    : 100

  const selectedIncident = pendingAction
    ? incidents.find(
        (incident) => incident.id === pendingAction.incidentId,
      )
    : undefined

  const anyActionRunning = actionLoading !== null

  return (
    <section className="min-h-full bg-slate-950 p-6 text-slate-100">
      <div className="mx-auto max-w-[1600px]">
        {/* Page header */}
        <div className="mb-6 flex flex-col gap-4 lg:flex-row lg:items-center lg:justify-between">
          <div>
            <div className="mb-2 flex items-center gap-2">
              <div className="flex h-9 w-9 items-center justify-center rounded-xl border border-red-500/20 bg-red-500/10 text-red-400">
                <ShieldAlert size={19} />
              </div>

              <span className="text-xs font-semibold uppercase tracking-[0.2em] text-red-400">
                Operations Control
              </span>
            </div>

            <h1 className="text-2xl font-bold tracking-tight">
              Incident Center
            </h1>

            <p className="mt-1 max-w-2xl text-sm text-slate-500">
              Monitor active machine incidents, telemetry evidence,
              operator actions, and recovery conditions.
            </p>
          </div>

          <button
            type="button"
            onClick={() => void loadIncidents(true)}
            disabled={refreshing || anyActionRunning}
            className="inline-flex items-center justify-center gap-2 rounded-xl border border-white/10 bg-white/[0.04] px-4 py-2.5 text-sm font-medium text-slate-300 transition hover:bg-white/[0.08] disabled:cursor-not-allowed disabled:opacity-50"
          >
            <RefreshCw
              size={16}
              className={refreshing ? "animate-spin" : undefined}
            />
            Refresh
          </button>
        </div>

        {/* Summary cards */}
        <div className="mb-6 grid grid-cols-2 gap-3 lg:grid-cols-4">
          <div className="rounded-2xl border border-white/10 bg-white/[0.03] p-5">
            <div className="flex items-center justify-between">
              <span className="text-xs uppercase tracking-wider text-slate-500">
                Active Incidents
              </span>
              <AlertCircle size={17} className="text-blue-400" />
            </div>

            <div className="mt-3 text-3xl font-bold">
              {incidents.length}
            </div>

            <div className="mt-1 text-xs text-slate-500">
              Open, acknowledged, or in progress
            </div>
          </div>

          <div className="rounded-2xl border border-red-500/20 bg-red-500/[0.04] p-5">
            <div className="flex items-center justify-between">
              <span className="text-xs uppercase tracking-wider text-slate-500">
                Critical
              </span>
              <ShieldAlert size={17} className="text-red-400" />
            </div>

            <div className="mt-3 text-3xl font-bold text-red-400">
              {criticalCount}
            </div>

            <div className="mt-1 text-xs text-slate-500">
              Immediate attention
            </div>
          </div>

          <div className="rounded-2xl border border-amber-500/20 bg-amber-500/[0.04] p-5">
            <div className="flex items-center justify-between">
              <span className="text-xs uppercase tracking-wider text-slate-500">
                Warning
              </span>
              <AlertTriangle size={17} className="text-amber-400" />
            </div>

            <div className="mt-3 text-3xl font-bold text-amber-400">
              {warningCount}
            </div>

            <div className="mt-1 text-xs text-slate-500">
              Requires investigation
            </div>
          </div>

          <div className="rounded-2xl border border-white/10 bg-white/[0.03] p-5">
            <div className="flex items-center justify-between">
              <span className="text-xs uppercase tracking-wider text-slate-500">
                Avg. Health
              </span>
              <CheckCircle2 size={17} className="text-emerald-400" />
            </div>

            <div className="mt-3 text-3xl font-bold">
              {averageHealth}%
            </div>

            <div className="mt-1 text-xs text-slate-500">
              Across active incidents
            </div>
          </div>
        </div>

        {/* Severity filters */}
        <div className="mb-5 flex flex-wrap items-center justify-between gap-3">
          <div className="flex items-center gap-2 rounded-xl border border-white/10 bg-white/[0.03] p-1">
            {(
              [
                ["all", "All"],
                ["critical", "Critical"],
                ["warning", "Warning"],
              ] as const
            ).map(([value, label]) => (
              <button
                key={value}
                type="button"
                onClick={() => setFilter(value)}
                className={`rounded-lg px-3 py-2 text-xs font-medium transition ${
                  filter === value
                    ? "bg-white/10 text-white"
                    : "text-slate-500 hover:text-slate-300"
                }`}
              >
                {label}
              </button>
            ))}
          </div>

          <div className="flex items-center gap-2 text-xs text-slate-500">
            <span className="h-2 w-2 animate-pulse rounded-full bg-emerald-400" />
            Live monitoring · 5s refresh
          </div>
        </div>

        {/* API load error */}
        {error && (
          <div className="mb-5 flex items-start gap-3 rounded-2xl border border-red-500/20 bg-red-500/[0.06] p-4">
            <AlertCircle
              size={18}
              className="mt-0.5 shrink-0 text-red-400"
            />

            <div>
              <div className="text-sm font-semibold text-red-300">
                Unable to load incidents
              </div>

              <div className="mt-1 text-xs leading-5 text-red-400/80">
                {error}
              </div>
            </div>
          </div>
        )}

        {/* Action success */}
        {actionSuccess && (
          <div className="mb-5 rounded-xl border border-emerald-500/20 bg-emerald-500/[0.06] p-3 text-sm text-emerald-400">
            {actionSuccess}
          </div>
        )}

        {/* Incident list */}
        <div className="grid gap-4">
          {loading ? (
            [1, 2].map((item) => (
              <div
                key={item}
                className="h-80 animate-pulse rounded-2xl border border-white/10 bg-white/[0.03]"
              />
            ))
          ) : filteredIncidents.length === 0 ? (
            <div className="flex min-h-[420px] flex-col items-center justify-center rounded-2xl border border-white/10 bg-white/[0.02] text-center">
              <div className="flex h-16 w-16 items-center justify-center rounded-2xl border border-emerald-500/20 bg-emerald-500/10 text-emerald-400">
                <CheckCircle2 size={30} />
              </div>

              <h2 className="mt-5 text-lg font-semibold text-slate-200">
                No active incidents
              </h2>

              <p className="mt-2 max-w-md text-sm leading-6 text-slate-500">
                There are no active incidents for the selected severity filter.
              </p>
            </div>
          ) : (
            filteredIncidents.map((incident) => (
              <IncidentCard
                key={incident.id}
                incident={incident}
                operatorNote={
                  operatorNotes[incident.id] ??
                  incident.operator_note ??
                  ""
                }
                onNoteChange={(value) =>
                  setOperatorNotes((current) => ({
                    ...current,
                    [incident.id]: value,
                  }))
                }
                onRequestAction={(status) =>
                  requestStatusChange(incident.id, status)
                }
                actionLoading={actionLoading === incident.id}
                actionsDisabled={anyActionRunning}
                actionError={actionErrors[incident.id] || null}
              />
            ))
          )}
        </div>

        {/* Confirmation dialog */}
        {pendingAction && selectedIncident && (
          <div
            className="fixed inset-0 z-50 flex items-center justify-center bg-black/75 p-4 backdrop-blur-sm"
            role="presentation"
            onMouseDown={(event) => {
              if (event.target === event.currentTarget) {
                setPendingAction(null)
              }
            }}
          >
            <div
              role="dialog"
              aria-modal="true"
              aria-labelledby="incident-confirm-title"
              className="w-full max-w-md rounded-2xl border border-white/10 bg-slate-900 p-6 shadow-2xl"
            >
              <div className="flex items-start justify-between">
                <div>
                  <div className="text-xs font-semibold uppercase tracking-wider text-amber-400">
                    Operator Confirmation
                  </div>

                  <h2
                    id="incident-confirm-title"
                    className="mt-2 text-lg font-semibold text-white"
                  >
                    Confirm incident action
                  </h2>
                </div>

                <button
                  type="button"
                  onClick={() => setPendingAction(null)}
                  className="rounded-lg p-2 text-slate-500 hover:bg-white/10 hover:text-white"
                  aria-label="Cancel confirmation"
                >
                  <X size={18} />
                </button>
              </div>

              <div className="mt-5 rounded-xl border border-white/10 bg-black/20 p-4">
                <div className="text-[10px] font-semibold uppercase tracking-wider text-slate-500">
                  Incident ID
                </div>

                <div className="mt-1 text-lg font-bold text-white">
                  #{selectedIncident.id}
                </div>

                <div className="mt-3 text-[10px] font-semibold uppercase tracking-wider text-slate-500">
                  Incident
                </div>

                <div className="mt-1 text-sm font-medium text-slate-200">
                  {selectedIncident.title}
                </div>

                <div className="mt-3 grid grid-cols-2 gap-3">
                  <div>
                    <div className="text-[10px] uppercase tracking-wider text-slate-500">
                      Current status
                    </div>

                    <div className="mt-1 text-sm text-slate-300">
                      {getStatusLabel(selectedIncident.status)}
                    </div>
                  </div>

                  <div>
                    <div className="text-[10px] uppercase tracking-wider text-slate-500">
                      Requested status
                    </div>

                    <div className="mt-1 text-sm font-semibold text-amber-300">
                      {getStatusLabel(pendingAction.status)}
                    </div>
                  </div>
                </div>
              </div>

              <p className="mt-4 text-sm leading-6 text-slate-400">
                Confirm that this is the correct incident before updating
                its status. This action will be recorded in the database.
              </p>

              <div className="mt-6 flex justify-end gap-3">
                <button
                  type="button"
                  onClick={() => setPendingAction(null)}
                  className="rounded-lg border border-white/10 px-4 py-2.5 text-sm font-medium text-slate-300 hover:bg-white/5"
                >
                  Cancel
                </button>

                <button
                  type="button"
                  onClick={() => void confirmStatusChange()}
                  disabled={anyActionRunning}
                  className="rounded-lg border border-amber-500/30 bg-amber-500/10 px-4 py-2.5 text-sm font-semibold text-amber-300 hover:bg-amber-500/20 disabled:opacity-50"
                >
                  Confirm Update
                </button>
              </div>
            </div>
          </div>
        )}
      </div>
    </section>
  )
}
