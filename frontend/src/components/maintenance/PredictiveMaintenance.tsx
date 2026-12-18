import { useEffect, useState } from "react"
import {
  Activity,
  AlertTriangle,
  CheckCircle2,
  Clock,
  Gauge,
  RefreshCw,
  ShieldAlert,
  Thermometer,
  TrendingDown,
  TrendingUp,
  Minus,
  Zap,
} from "lucide-react"
import {
  getMachineMaintenance,
  getMachineTelemetry,
  type Machine,
  type MaintenanceAssessment,
  type TelemetryReading,
} from "../../services/api"
import {
  CartesianGrid,
  Line,
  LineChart,
  ReferenceLine,
  ResponsiveContainer,
  Tooltip,
  XAxis,
  YAxis,
} from "recharts"

interface Props {
  machine: Machine | null
}

type ChartKey =
  | "temperature"
  | "vibration"
  | "power_consumption"
  | "rpm"

interface ChartConfig {
  label: string
  key: ChartKey
  unit: string
  warning: number
  critical?: number
  lower?: number
  upper?: number
}

const CHARTS: ChartConfig[] = [
  {
    label: "Temperature",
    key: "temperature",
    unit: "°C",
    warning: 80,
    critical: 90,
  },
  {
    label: "Vibration",
    key: "vibration",
    unit: "mm/s",
    warning: 5,
    critical: 7,
  },
  {
    label: "Power consumption",
    key: "power_consumption",
    unit: "kW",
    warning: 17,
    critical: 20,
  },
  {
    label: "RPM",
    key: "rpm",
    unit: "RPM",
    warning: 2000,
    lower: 1500,
    upper: 2000,
  },
]

function formatLabel(value: string) {
  return value.replaceAll("_", " ")
}

function riskStyle(value: string) {
  const normalized = value.toLowerCase()

  if (normalized === "critical") {
    return "border-red-500/30 bg-red-500/10 text-red-300"
  }

  if (normalized === "warning" || normalized === "high") {
    return "border-amber-500/30 bg-amber-500/10 text-amber-300"
  }

  if (normalized === "medium") {
    return "border-yellow-500/30 bg-yellow-500/10 text-yellow-200"
  }

  if (normalized === "insufficient_data") {
    return "border-gray-500/30 bg-gray-500/10 text-gray-300"
  }

  return "border-emerald-500/30 bg-emerald-500/10 text-emerald-300"
}

function Trend({
  value,
  warning,
}: {
  value: string
  warning: boolean
}) {
  const normalized = value.toLowerCase()

  const Icon =
    normalized === "increasing"
      ? TrendingUp
      : normalized === "decreasing"
        ? TrendingDown
        : normalized === "stable"
          ? Minus
          : Clock

  const color = warning
    ? "text-red-300"
    : normalized === "increasing"
      ? "text-amber-300"
      : normalized === "decreasing"
        ? "text-cyan-300"
        : "text-gray-400"

  return (
    <div className="space-y-2">
      <span
        className={`inline-flex items-center gap-1 text-sm capitalize ${color}`}
      >
        <Icon className="h-4 w-4" />
        {formatLabel(value)}
      </span>

      {warning && (
        <p className="text-xs leading-5 text-red-300">
          Current reading is outside the normal operating range.
        </p>
      )}

      {!warning && normalized === "stable" && (
        <p className="text-xs text-gray-500">
          Historical readings are stable; this does not indicate machine
          health.
        </p>
      )}

      {normalized === "insufficient_data" && (
        <p className="text-xs text-gray-500">
          More telemetry history is needed to calculate a trend.
        </p>
      )}
    </div>
  )
}

function Metric({
  label,
  value,
  unit,
  icon: Icon,
}: {
  label: string
  value: string | number
  unit?: string
  icon: typeof Activity
}) {
  return (
    <div className="rounded-xl border border-white/10 bg-[#0d1422] p-4">
      <div className="flex items-center justify-between text-gray-400">
        <span className="text-sm">{label}</span>
        <Icon className="h-4 w-4 text-cyan-400" />
      </div>

      <div className="mt-3 text-2xl font-semibold text-gray-100">
        {value}
        {unit && (
          <span className="ml-1 text-sm font-normal text-gray-400">
            {unit}
          </span>
        )}
      </div>
    </div>
  )
}

export default function PredictiveMaintenance({
  machine,
}: Props) {
  const [assessment, setAssessment] =
    useState<MaintenanceAssessment | null>(null)

  const [loading, setLoading] = useState(false)
  const [error, setError] = useState<string | null>(null)
  const [updatedAt, setUpdatedAt] = useState<string | null>(null)

  const [history, setHistory] = useState<TelemetryReading[]>([])
  const [historyError, setHistoryError] = useState<string | null>(null)

  useEffect(() => {
    let cancelled = false

    // Clear data from the previously selected machine immediately.
    // This runs only when the selected machine ID changes, not on each refresh.
    setAssessment(null)
    setHistory([])
    setError(null)
    setHistoryError(null)
    setUpdatedAt(null)
    setLoading(Boolean(machine))

    async function load() {
      if (!machine) {
        setAssessment(null)
        setHistory([])
        setError("No machine is available to assess.")
        setHistoryError(null)
        setLoading(false)
        return
      }

      setLoading(true)

      try {
        const [result, readings] = await Promise.all([
          getMachineMaintenance(machine.id),

          getMachineTelemetry(machine.id).catch(
            (historyErr: unknown) => {
              if (!cancelled) {
                setHistoryError(
                  historyErr instanceof Error
                    ? historyErr.message
                    : "Unable to load telemetry history.",
                )
              }

              return null
            },
          ),
        ])

        if (!cancelled) {
          setAssessment(result)
          setError(null)
          setUpdatedAt(new Date().toLocaleTimeString())

          if (readings !== null) {
            const ordered = [...readings].sort(
              (a, b) =>
                new Date(a.recorded_at).getTime() -
                new Date(b.recorded_at).getTime(),
            )

            setHistory(ordered.slice(-100))
            setHistoryError(null)
          }
        }
      } catch (err) {
        if (!cancelled) {
          setError(
            err instanceof Error
              ? err.message
              : "Unable to load maintenance assessment.",
          )
        }
      } finally {
        if (!cancelled) {
          setLoading(false)
        }
      }
    }

    load()

    const interval = window.setInterval(load, 15000)

    return () => {
      cancelled = true
      window.clearInterval(interval)
    }
  }, [machine?.id])

  const chartData = history.map((reading) => ({
    ...reading,
    time: new Date(reading.recorded_at).toLocaleTimeString(),
  }))

  if (!machine) {
    return (
      <div className="rounded-xl border border-white/10 p-6 text-gray-400">
        Select a machine to view its maintenance assessment.
      </div>
    )
  }

  return (
    <section className="space-y-6">
      <div className="flex flex-col justify-between gap-3 sm:flex-row sm:items-center">
        <div>
          <p className="text-sm text-cyan-400">ASSET RELIABILITY</p>

          <h2 className="mt-1 text-2xl font-semibold">
            Predictive Maintenance
          </h2>

          <p className="mt-1 text-sm text-gray-400">
            {machine.machine_code} · {machine.name}
          </p>
        </div>

        <div className="flex items-center gap-2 text-xs text-gray-400">
          <RefreshCw
            className={`h-4 w-4 ${loading ? "animate-spin" : ""}`}
          />

          {loading
            ? "Updating assessment…"
            : updatedAt
              ? `Updated ${updatedAt}`
              : "Waiting for assessment"}
        </div>
      </div>

      {error && (
        <div
          role="alert"
          className="flex items-start gap-3 rounded-xl border border-red-500/30 bg-red-500/10 p-4 text-sm text-red-200"
        >
          <AlertTriangle className="mt-0.5 h-5 w-5 shrink-0" />

          <div>
            <p className="font-medium">Assessment unavailable</p>

            <p className="mt-1 text-red-200/80">{error}</p>

            <p className="mt-1 text-xs text-red-200/70">
              Check backend connectivity and confirm that telemetry is
              available for the selected machine.
            </p>
          </div>
        </div>
      )}

      {assessment && (
        <>
          <div className="grid gap-4 sm:grid-cols-2 xl:grid-cols-4">
            <Metric
              label="Machine health"
              value={assessment.health_score}
              unit="/ 100"
              icon={Activity}
            />

            <Metric
              label="Anomaly score"
              value={
                assessment.risk_level === "insufficient_data"
                  ? "Insufficient data"
                  : assessment.anomaly_score.toFixed(2)
              }
              unit={
                assessment.risk_level === "insufficient_data"
                  ? ""
                  : "/ 100"
              }
              icon={ShieldAlert}
            />

            <Metric
              label="Temperature"
              value={assessment.temperature.toFixed(1)}
              unit="°C"
              icon={Thermometer}
            />

            <Metric
              label="Vibration"
              value={assessment.vibration.toFixed(2)}
              unit="mm/s"
              icon={Gauge}
            />
          </div>

          <div className="grid gap-4 lg:grid-cols-3">
            <div className="rounded-xl border border-white/10 bg-[#0d1422] p-5">
              <p className="text-sm text-gray-400">
                Risk classification
              </p>

              <span
                className={`mt-3 inline-flex rounded-full border px-3 py-1 text-sm font-medium capitalize ${riskStyle(assessment.risk_level)}`}
              >
                {formatLabel(assessment.risk_level)}
              </span>

              <p className="mt-4 text-sm text-gray-400">
                Machine status:{" "}
                <span className="capitalize text-gray-200">
                  {formatLabel(assessment.status)}
                </span>
              </p>
            </div>

            <div className="rounded-xl border border-white/10 bg-[#0d1422] p-5">
              <p className="text-sm text-gray-400">
                Maintenance priority
              </p>

              <span
                className={`mt-3 inline-flex rounded-full border px-3 py-1 text-sm font-medium capitalize ${riskStyle(assessment.maintenance_priority)}`}
              >
                {formatLabel(assessment.maintenance_priority)}
              </span>

              <p className="mt-4 text-sm text-gray-400">
                RPM:{" "}
                <span className="text-gray-200">
                  {assessment.rpm.toLocaleString()}
                </span>
                <span className="ml-1">RPM</span>
              </p>
            </div>

            <div className="rounded-xl border border-cyan-500/20 bg-cyan-500/5 p-5">
              <div className="flex items-center gap-2 text-cyan-300">
                <Zap className="h-4 w-4" />

                <p className="text-sm font-medium">
                  Recommended action
                </p>
              </div>

              <p className="mt-3 text-sm leading-6 text-gray-200">
                {assessment.recommended_action}
              </p>
            </div>
          </div>

          {/* Historical telemetry charts */}
          <div className="rounded-xl border border-white/10 bg-[#0d1422] p-5">
            <div className="flex flex-wrap items-start justify-between gap-2">
              <div>
                <h3 className="font-semibold">
                  Historical Telemetry Analysis
                </h3>

                <p className="mt-1 text-xs text-gray-500">
                  Latest {history.length} stored readings, refreshed every
                  15 seconds.
                </p>
              </div>

              <span className="text-xs text-gray-400">
                {machine.machine_code}
              </span>
            </div>

            {historyError && (
              <p
                role="alert"
                className="mt-3 text-sm text-amber-300"
              >
                History unavailable: {historyError}
              </p>
            )}

            {!historyError && history.length === 0 && (
              <p className="mt-4 text-sm text-gray-400">
                No telemetry history returned yet. Keep the simulator
                running and verify the telemetry API.
              </p>
            )}

            {history.length > 0 && (
              <div className="mt-5 grid gap-6 xl:grid-cols-2">
                {CHARTS.map((chart) => {
                  const abnormalCount = history.filter((reading) => {
                    const value = reading[chart.key]

                    return chart.key === "rpm"
                      ? value < 1500 || value > 2000
                      : value > chart.warning
                  }).length

                  return (
                    <div
                      key={chart.key}
                      className="min-w-0 rounded-lg border border-white/10 p-3"
                    >
                      <div className="mb-3 flex flex-wrap items-start justify-between gap-2">
                        <div>
                          <h4 className="text-sm font-medium text-gray-200">
                            {chart.label}
                          </h4>

                          <p className="text-xs text-gray-500">
                            Unit: {chart.unit}
                          </p>
                        </div>

                        <span
                          className={`text-xs ${abnormalCount > 0 ? "text-red-300" : "text-emerald-300"}`}
                        >
                          {abnormalCount} out-of-range readings
                        </span>
                      </div>

                      <div className="h-64 w-full">
                        <ResponsiveContainer
                          width="100%"
                          height="100%"
                        >
                          <LineChart
                            data={chartData}
                            margin={{
                              top: 10,
                              right: 12,
                              bottom: 8,
                              left: 0,
                            }}
                          >
                            <CartesianGrid
                              stroke="#263244"
                              strokeDasharray="3 3"
                            />

                            <XAxis
                              dataKey="time"
                              tick={{
                                fill: "#9ca3af",
                                fontSize: 10,
                              }}
                              minTickGap={30}
                            />

                            <YAxis
                              width={48}
                              tick={{
                                fill: "#9ca3af",
                                fontSize: 10,
                              }}
                              domain={["auto", "auto"]}
                            />

                            <Tooltip
                              contentStyle={{
                                backgroundColor: "#0d1422",
                                border: "1px solid #374151",
                                borderRadius: 8,
                              }}
                              labelStyle={{ color: "#e5e7eb" }}
                              formatter={(value) => [
                                `${Number(value).toFixed(2)} ${chart.unit}`,
                                chart.label,
                              ]}
                            />

                            {chart.key === "rpm" ? (
                              <>
                                <ReferenceLine
                                  y={chart.lower}
                                  stroke="#f59e0b"
                                  strokeDasharray="5 5"
                                />

                                <ReferenceLine
                                  y={chart.upper}
                                  stroke="#f59e0b"
                                  strokeDasharray="5 5"
                                />
                              </>
                            ) : (
                              <>
                                <ReferenceLine
                                  y={chart.warning}
                                  stroke="#f59e0b"
                                  strokeDasharray="5 5"
                                />

                                {chart.critical !== undefined && (
                                  <ReferenceLine
                                    y={chart.critical}
                                    stroke="#ef4444"
                                    strokeDasharray="5 5"
                                  />
                                )}
                              </>
                            )}

                            <Line
                              dataKey={chart.key}
                              name={chart.label}
                              type="monotone"
                              stroke="#22d3ee"
                              strokeWidth={2}
                              dot={false}
                              activeDot={{ r: 4 }}
                              isAnimationActive={false}
                            />
                          </LineChart>
                        </ResponsiveContainer>
                      </div>

                      <p className="mt-2 text-xs text-gray-500">
                        {chart.key === "rpm"
                          ? "Configured operating range: 1500–2000 RPM."
                          : `Warning reference: ${chart.warning} ${chart.unit}${chart.critical !== undefined ? ` · Critical reference: ${chart.critical} ${chart.unit}` : ""}.`}
                        {" "}
                        Counts show readings above the warning threshold,
                        or outside the configured RPM range.
                      </p>
                    </div>
                  )
                })}
              </div>
            )}
          </div>

          {/* Existing telemetry trends */}
          <div className="rounded-xl border border-white/10 bg-[#0d1422] p-5">
            <h3 className="font-semibold">Telemetry trends</h3>

            <p className="mt-1 text-xs text-gray-500">
              Direction inferred from the available historical readings;
              not a time-to-failure forecast.
            </p>

            <div className="mt-5 grid gap-4 sm:grid-cols-2 xl:grid-cols-4">
              {[
                {
                  label: "Temperature",
                  trend: assessment.temperature_trend,
                  warning: assessment.temperature > 80,
                },
                {
                  label: "Vibration",
                  trend: assessment.vibration_trend,
                  warning: assessment.vibration > 5,
                },
                {
                  label: "Power",
                  trend: assessment.power_trend,
                  warning: assessment.power_consumption > 17,
                },
                {
                  label: "RPM",
                  trend: assessment.rpm_trend,
                  warning:
                    assessment.rpm < 1500 ||
                    assessment.rpm > 2000,
                },
              ].map((item) => (
                <div
                  key={item.label}
                  className="rounded-lg border border-white/10 p-3"
                >
                  <p className="text-sm text-gray-400">
                    {item.label}
                  </p>

                  <div className="mt-2">
                    <Trend
                      value={item.trend}
                      warning={item.warning}
                    />
                  </div>
                </div>
              ))}
            </div>
          </div>

          {/* Existing assessment evidence */}
          <div className="rounded-xl border border-white/10 bg-[#0d1422] p-5">
            <div className="flex items-center gap-2">
              <CheckCircle2 className="h-5 w-5 text-cyan-400" />

              <h3 className="font-semibold">
                Assessment evidence
              </h3>
            </div>

            {assessment.evidence.length > 0 ? (
              <ul className="mt-4 space-y-3">
                {assessment.evidence.map((item, index) => (
                  <li
                    key={`${index}-${item}`}
                    className="flex gap-3 text-sm leading-6 text-gray-300"
                  >
                    <span className="mt-2 h-1.5 w-1.5 shrink-0 rounded-full bg-cyan-400" />
                    {item}
                  </li>
                ))}
              </ul>
            ) : (
              <p className="mt-3 text-sm text-gray-400">
                No abnormal conditions or directional trend evidence was
                reported in this assessment.
              </p>
            )}

            <p className="mt-5 border-t border-white/10 pt-3 text-xs text-gray-500">
              Assessment timestamp:{" "}
              {new Date(assessment.assessed_at).toLocaleString()}
            </p>
          </div>
        </>
      )}
    </section>
  )
}
