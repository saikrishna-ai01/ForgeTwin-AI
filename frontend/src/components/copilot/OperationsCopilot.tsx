import { useEffect, useMemo, useRef, useState } from "react"
import {
  Activity,
  AlertTriangle,
  Bot,
  CheckCircle2,
  Clock3,
  Loader2,
  Send,
  Sparkles,
  User,
} from "lucide-react"

import ReactMarkdown from "react-markdown";
import remarkGfm from "remark-gfm";

type Machine = {
  id: number
  machine_code: string
  name: string
  machine_type: string
  location: string
  status: string
  temperature?: number | null
  vibration?: number | null
  power_consumption?: number | null
  rpm?: number | null
  health_score: number
}


type EvidenceSnapshot = {
  telemetry_id: number
  recorded_at: string
}


type EvidenceTelemetry = {
  id: number
  machine_id: number
  temperature: number
  vibration: number
  power_consumption: number
  rpm: number
  recorded_at: string
}


type EvidenceHealth = {
  health_score: number
  status: string
  temperature_status: string
  vibration_status: string
  power_status: string
  rpm_status: string
}


type EvidenceAnomaly = {
  machine_id: number
  telemetry_id: number
  recorded_at: string
  is_anomaly: boolean
  anomaly_score: number | null
  risk_level: string
  training_records: number
  analysis_status?: string
  message?: string
}


type EvidenceMaintenance = {
  maintenance_priority: string
  recommended_action: string

  temperature_trend?: string
  vibration_trend?: string
  power_trend?: string
  rpm_trend?: string

  evidence?: string[]

  assessed_at?: string
}


type EvidenceIncident = {
  id: number
  severity: string
  title: string
  description: string
  temperature?: number | null
  vibration?: number | null
  power_consumption?: number | null
  rpm?: number | null
  health_score?: number | null
  status: string
  created_at: string
  resolved_at?: string | null
}


type PlantRiskEntry = {
  rank: number
  machine_id: number
  machine_code: string
  name: string
  health_status: string
  health_score: number | null
  anomaly_risk_level: string
  anomaly_score: number | null
  connectivity_status: string
  active_incident_count: number
  ranking_basis: string
}

type PlantOperationsEvidence = {
  snapshot_at: string
  machine_count: number
  active_incident_count: number
  ranking_method: string
  risk_ranking: PlantRiskEntry[]
}

type CopilotEvidence = {
  machine: Machine
  telemetry: EvidenceTelemetry
  health: EvidenceHealth
  anomaly: EvidenceAnomaly
  maintenance: EvidenceMaintenance
  active_incidents: EvidenceIncident[]
  plant_operations?: PlantOperationsEvidence
}


type CopilotResponse = {
  machine_id: number
  question: string
  answer: string
  evidence_snapshot: EvidenceSnapshot
  evidence: CopilotEvidence
}


type Message = {
  id: string
  role: "user" | "assistant"
  content: string
  timestamp: Date
  evidence?: CopilotEvidence
  snapshot?: EvidenceSnapshot
}


interface OperationsCopilotProps {
  machine: Machine | null
}


const API_BASE_URL = "http://127.0.0.1:8001"


function getSuggestedQuestions(status: string): string[] {
  switch (status) {
    case "offline":
      return [
        "Why is this machine offline?",
        "What was the last recorded telemetry and when was it received?",
        "What should the operator check to restore connectivity?",
        "Were any critical incidents active before the machine went offline?",
      ]

    case "critical":
      return [
        "Why is this machine in critical condition?",
        "What evidence indicates immediate maintenance is required?",
        "What should the operator inspect first?",
        "Explain the current anomaly and its operational risk.",
      ]

    case "warning":
      return [
        "Why is this machine in warning condition?",
        "Which sensor readings are outside normal limits?",
        "What should the operator inspect first?",
        "What maintenance action is recommended?",
      ]

    case "healthy":
      return [
        "Summarize this machine's current health.",
        "Are there any early signs of abnormal behaviour?",
        "What maintenance should be planned next?",
        "Explain the recent sensor trends.",
      ]

    default:
      return [
        "Summarize this machine's latest operational evidence.",
        "What evidence indicates maintenance may be required?",
        "What should the operator inspect first?",
        "Explain the latest anomaly assessment.",
      ]
  }
}


export default function OperationsCopilot({
  machine,
}: OperationsCopilotProps) {
  const [question, setQuestion] = useState("")
  const [messages, setMessages] = useState<Message[]>([])
  const [loading, setLoading] = useState(false)
  const [error, setError] = useState("")
  const [liveStatus, setLiveStatus] = useState<string | null>(null)
  const [liveHealthStatus, setLiveHealthStatus] = useState<string | null>(null)
  const [liveMachine, setLiveMachine] = useState<LiveMachineRecord | null>(null)
  const currentMachineIdRef = useRef<number | undefined>(machine?.id)
  currentMachineIdRef.current = machine?.id

  const machineId = machine?.id

  // Connectivity and machine health are separate dimensions.
  // /operations/live returns status/health_status for condition and
  // connectivity_status/is_online for connectivity.
  const normalizedMachineStatus = useMemo(() => {
    return normalizeStatus(liveStatus ?? "unknown")
  }, [liveStatus])

  const normalizedMachineHealthStatus = useMemo(() => {
    return normalizeStatus(liveHealthStatus ?? machine?.status ?? "unknown")
  }, [liveHealthStatus, machine?.status])

  const machineStatus = useMemo(() => {
    if (!machine) return "No machine selected"
    return formatStatus(normalizedMachineStatus)
  }, [machine, normalizedMachineStatus])

  const suggestedStatus =
    normalizedMachineStatus === "offline"
      ? "offline"
      : normalizedMachineHealthStatus

  const currentSuggestedQuestions = useMemo(
    () => getSuggestedQuestions(suggestedStatus),
    [suggestedStatus],
  )

  useEffect(() => {
    setMessages([])
    setQuestion("")
    setError("")
    setLiveStatus(null)
    setLiveHealthStatus(null)
    setLiveMachine(null)
  }, [machineId])

  useEffect(() => {
    if (machineId == null) {
      setLiveStatus(null)
      setLiveHealthStatus(null)
      setLiveMachine(null)
      return
    }

    let active = true

    const fetchLiveStatus = async () => {
      try {
        const response = await fetch(`${API_BASE_URL}/operations/live`, {
          headers: { Accept: "application/json" },
          cache: "no-store",
        })
        if (!response.ok) return

        const payload: unknown = await response.json()
        const machines = extractLiveMachines(payload)
        const selectedId = String(machineId)
        const selectedCode = normalizeMachineCode(machine?.machine_code)

        // Match by machine code first, then ID (accepting numeric or string IDs).
        const currentMachine =
          (selectedCode
            ? machines.find((item) => normalizeMachineCode(item.machine_code) === selectedCode)
            : undefined) ??
          machines.find((item) => {
            const candidateId = item.id ?? item.machine_id
            return candidateId != null && String(candidateId) === selectedId
          })

        if (active && currentMachine) {
          setLiveMachine(currentMachine)
          const connectivityValue =
            currentMachine.connectivity_status ??
            (typeof currentMachine.is_online === "boolean"
              ? (currentMachine.is_online ? "online" : "offline")
              : undefined)

          const healthValue =
            currentMachine.health_status ??
            currentMachine.status ??
            currentMachine.operational_status

          if (typeof connectivityValue === "string" && connectivityValue.trim()) {
            setLiveStatus(normalizeStatus(connectivityValue))
          }

          if (typeof healthValue === "string" && healthValue.trim()) {
            setLiveHealthStatus(normalizeStatus(healthValue))
          }
        }
      } catch {
        // Keep the last known status if a refresh fails.
      }
    }

    void fetchLiveStatus()
    const intervalId = window.setInterval(() => {
      void fetchLiveStatus()
    }, 5000)

    return () => {
      active = false
      window.clearInterval(intervalId)
    }
  }, [machineId, machine?.machine_code])


  const sendQuestion = async (text?: string) => {
    const finalQuestion = (
      text ?? question
    ).trim()

    if (
      !finalQuestion ||
      !machine ||
      loading
    ) {
      return
    }


    const userMessage: Message = {
      id: crypto.randomUUID(),
      role: "user",
      content: finalQuestion,
      timestamp: new Date(),
    }


    setMessages((previous) => [
      ...previous,
      userMessage,
    ])

    setQuestion("")
    setError("")
    setLoading(true)


    try {
      const response = await fetch(
        `${API_BASE_URL}/copilot/chat`,
        {
          method: "POST",
          headers: {
            "Content-Type": "application/json",
          },
          body: JSON.stringify({
            machine_id: machine.id,
            question: finalQuestion,
          }),
        },
      )


      if (!response.ok) {
        let errorMessage =
          "Copilot request failed."

        try {
          const errorData =
            await response.json()

          if (
            typeof errorData?.detail ===
            "string"
          ) {
            errorMessage =
              errorData.detail
          }
        } catch {
          // Keep default error message.
        }

        throw new Error(errorMessage)
      }


      const data: CopilotResponse =
        await response.json()

      // Ignore a response if the operator switched machines while it was running.
      if (currentMachineIdRef.current !== machine.id || data.machine_id !== machine.id) {
        return
      }

      const assistantMessage: Message = {
        id: crypto.randomUUID(),
        role: "assistant",
        content: data.answer,
        timestamp: new Date(),
        evidence: data.evidence,
        snapshot:
          data.evidence_snapshot,
      }


      setMessages((previous) => [
        ...previous,
        assistantMessage,
      ])
    } catch (err) {
      const message =
        err instanceof Error
          ? err.message
          : "Unable to reach the AI Operations Copilot."

      setError(message)
    } finally {
      setLoading(false)
    }
  }


  if (!machine) {
    return (
      <section className="rounded-2xl border border-slate-800 bg-slate-950 p-6">
        <div className="flex items-center gap-3">

          <div className="rounded-xl bg-slate-900 p-3">
            <Bot className="h-5 w-5 text-slate-400" />
          </div>

          <div>
            <h2 className="text-lg font-semibold text-white">
              AI Operations Copilot
            </h2>

            <p className="text-sm text-slate-500">
              Select a machine to start an
              evidence-grounded operational analysis.
            </p>
          </div>

        </div>
      </section>
    )
  }


  return (
    <section className="flex min-h-[720px] flex-col overflow-hidden rounded-2xl border border-slate-800 bg-slate-950 shadow-xl">

      {/* HEADER */}

      <div className="border-b border-slate-800 px-5 py-4">

        <div className="flex items-center justify-between gap-4">

          <div className="flex items-center gap-3">

            <div className="relative rounded-xl bg-slate-900 p-3">

              <Bot className="h-5 w-5 text-cyan-400" />

              <span className="absolute -right-1 -top-1 h-3 w-3 rounded-full border-2 border-slate-950 bg-emerald-400" />

            </div>

            <div>

              <div className="flex items-center gap-2">

                <h2 className="text-lg font-semibold text-white">
                  AI Operations Copilot
                </h2>

                <Sparkles className="h-4 w-4 text-cyan-400" />

              </div>

              <p className="text-xs text-slate-500">
                Evidence-grounded manufacturing intelligence
              </p>

            </div>

          </div>


          <div className="rounded-lg border border-slate-800 bg-slate-900/70 px-3 py-2">

            <div className="flex items-center gap-2">

              <Activity className="h-4 w-4 text-cyan-400" />

              <div>

                <p className="text-[10px] uppercase tracking-wider text-slate-500">
                  Active machine
                </p>

                <p className="text-sm font-medium text-white">
                  {machine.machine_code}
                </p>

              </div>

            </div>

          </div>

        </div>


        {/* MACHINE CONTEXT */}

        <div className="mt-4 grid grid-cols-2 gap-2 md:grid-cols-4">

          <ContextCard
            label="Status"
            value={machineStatus}
            warning={normalizedMachineStatus === "warning" || normalizedMachineStatus === "offline"}
            status={normalizedMachineStatus}
          />

          <ContextCard
            label="Health"
            value={`${liveMachine?.health_score ?? machine.health_score}%`}
            warning={
              (liveMachine?.health_score ?? machine.health_score) < 80 ||
              normalizedMachineHealthStatus !== "healthy"
            }
            status={normalizedMachineHealthStatus}
          />

          <ContextCard
            label="Temperature"
            value={
              (liveMachine?.temperature ?? machine.temperature) != null
                ? `${(liveMachine?.temperature ?? machine.temperature)!.toFixed(1)}°C`
                : "—"
            }
          />

          <ContextCard
            label="Vibration"
            value={
              (liveMachine?.vibration ?? machine.vibration) != null
                ? `${(liveMachine?.vibration ?? machine.vibration)!.toFixed(2)} mm/s`
                : "—"
            }
          />

        </div>

      </div>


      {/* CHAT AREA */}

      <div className="min-h-0 flex-1 overflow-y-auto px-5 py-5">

        {messages.length === 0 ? (

          <div className="flex h-full min-h-[450px] flex-col items-center justify-center">

            <div className="mb-5 rounded-2xl border border-slate-800 bg-slate-900/60 p-4">
              <Bot className="h-8 w-8 text-cyan-400" />
            </div>

            <h3 className="text-base font-semibold text-white">
              How can I help with {machine.machine_code}?
            </h3>

            <p className="mt-2 max-w-md text-center text-sm text-slate-500">
              Ask about machine health, abnormal telemetry,
              anomaly evidence, or maintenance recommendations.
            </p>


            <div className="mt-6 grid w-full max-w-2xl gap-2 md:grid-cols-2">

              {currentSuggestedQuestions.map(
                (item) => (
                  <button
                    key={item}
                    type="button"
                    onClick={() =>
                      sendQuestion(item)
                    }
                    className="rounded-xl border border-slate-800 bg-slate-900/50 px-4 py-3 text-left text-sm text-slate-300 transition hover:border-cyan-500/40 hover:bg-slate-900 hover:text-white"
                  >
                    {item}
                  </button>
                ),
              )}

            </div>

          </div>

        ) : (

          <div className="space-y-6">

            {messages.map((message) => (

              <div
                key={message.id}
                className={
                  message.role === "user"
                    ? "flex justify-end"
                    : "flex justify-start"
                }
              >

                <div
                  className={
                    message.role === "user"
                      ? "max-w-[85%]"
                      : "w-full max-w-[95%]"
                  }
                >

                  {/* MESSAGE LABEL */}

                  <div className="mb-1 flex items-center gap-2">

                    {message.role ===
                    "assistant" ? (
                      <Bot className="h-3.5 w-3.5 text-cyan-400" />
                    ) : (
                      <User className="h-3.5 w-3.5 text-slate-500" />
                    )}

                    <span className="text-[11px] text-slate-500">
                      {message.role ===
                      "assistant"
                        ? "ForgeTwin Copilot"
                        : "Operator"}
                    </span>

                  </div>


                  {/* MESSAGE */}

                  <div
                    className={
                      message.role ===
                      "user"
                        ? "rounded-2xl rounded-tr-md bg-cyan-500 px-4 py-3 text-sm leading-6 text-slate-950"
                        : "rounded-2xl rounded-tl-md border border-slate-800 bg-slate-900 px-4 py-4 text-sm leading-6 text-slate-200"
                    }
                  >

                    {message.role === "assistant" ? (
                      <div className="text-sm leading-7 text-slate-200">
                        <ReactMarkdown
                          remarkPlugins={[remarkGfm]}
                          components={{
                            h1: ({ children }) => (
                              <h1 className="mb-3 mt-5 text-xl font-bold text-white first:mt-0">
                                {children}
                              </h1>
                            ),
                            h2: ({ children }) => (
                              <h2 className="mb-3 mt-5 text-lg font-semibold text-cyan-300 first:mt-0">
                                {children}
                              </h2>
                            ),
                            h3: ({ children }) => (
                              <h3 className="mb-2 mt-4 text-base font-semibold text-white first:mt-0">
                                {children}
                              </h3>
                            ),
                            p: ({ children }) => (
                              <p className="mb-3 whitespace-pre-wrap leading-7 last:mb-0">
                                {children}
                              </p>
                            ),
                            ul: ({ children }) => (
                              <ul className="mb-4 list-disc space-y-2 pl-6 last:mb-0">
                                {children}
                              </ul>
                            ),
                            ol: ({ children }) => (
                              <ol className="mb-4 list-decimal space-y-2 pl-6 last:mb-0">
                                {children}
                              </ol>
                            ),
                            li: ({ children }) => (
                              <li className="pl-1 leading-7">{children}</li>
                            ),
                            strong: ({ children }) => (
                              <strong className="font-bold text-white">
                                {children}
                              </strong>
                            ),
                            blockquote: ({ children }) => (
                              <blockquote className="my-4 border-l-4 border-cyan-500 pl-4 text-slate-300">
                                {children}
                              </blockquote>
                            ),
                            table: ({ children }) => (
                              <div className="my-4 overflow-x-auto">
                                <table className="w-full border-collapse text-left text-sm">
                                  {children}
                                </table>
                              </div>
                            ),
                            thead: ({ children }) => (
                              <thead className="bg-slate-800">{children}</thead>
                            ),
                            th: ({ children }) => (
                              <th className="border border-slate-700 px-3 py-2 font-semibold text-cyan-300">
                                {children}
                              </th>
                            ),
                            td: ({ children }) => (
                              <td className="border border-slate-700 px-3 py-2 align-top">
                                {children}
                              </td>
                            ),
                            pre: ({ children }) => (
                              <pre className="my-4 overflow-x-auto rounded-lg border border-slate-700 bg-slate-950 p-4 text-xs leading-6">
                                {children}
                              </pre>
                            ),
                            code: ({ children, className }) => (
                              <code
                                className={`${className ?? ""} rounded bg-slate-800 px-1 py-0.5 font-mono text-cyan-300`}
                              >
                                {children}
                              </code>
                            ),
                            hr: () => <hr className="my-4 border-slate-700" />,
                          }}
                        >
                          {message.content}
                        </ReactMarkdown>
                      </div>
                    ) : (
                      <div className="whitespace-pre-wrap">
                        {message.content}
                      </div>
                    )}

                  </div>


                  {/* EVIDENCE */}

                  {message.role ===
                    "assistant" &&
                    message.evidence &&
                    message.snapshot && (

                      <EvidencePanel
                        evidence={
                          message.evidence
                        }
                        snapshot={
                          message.snapshot
                        }
                      />

                    )}


                  <div className="mt-1 text-[10px] text-slate-600">
                    {formatTime(
                      message.timestamp,
                    )}
                  </div>

                </div>

              </div>

            ))}


            {/* LOADING */}

            {loading && (

              <div className="flex justify-start">

                <div className="rounded-2xl rounded-tl-md border border-slate-800 bg-slate-900 px-4 py-3">

                  <div className="flex items-center gap-2 text-sm text-slate-400">

                    <Loader2 className="h-4 w-4 animate-spin text-cyan-400" />

                    Analyzing current plant evidence...

                  </div>

                </div>

              </div>

            )}

          </div>

        )}

      </div>


      {/* ERROR */}

      {error && (

        <div className="mx-5 mb-3 rounded-xl border border-red-900/50 bg-red-950/30 px-4 py-3">

          <div className="flex items-start gap-2">

            <AlertTriangle className="mt-0.5 h-4 w-4 shrink-0 text-red-400" />

            <div>

              <p className="text-xs font-medium text-red-300">
                Copilot request failed
              </p>

              <p className="mt-1 text-xs text-red-400/80">
                {error}
              </p>

            </div>

          </div>

        </div>

      )}


      {/* INPUT */}

      <div className="border-t border-slate-800 p-4">

        <div className="flex items-end gap-2 rounded-xl border border-slate-700 bg-slate-900 p-2 focus-within:border-cyan-500/50">

          <textarea
            value={question}
            onChange={(event) =>
              setQuestion(
                event.target.value,
              )
            }
            onKeyDown={(event) => {

              if (
                event.key === "Enter" &&
                !event.shiftKey
              ) {
                event.preventDefault()
                sendQuestion()
              }

            }}
            placeholder={`Ask about ${machine.machine_code}...`}
            rows={2}
            disabled={loading}
            className="min-h-[44px] flex-1 resize-none bg-transparent px-2 py-2 text-sm text-white outline-none placeholder:text-slate-600 disabled:cursor-not-allowed disabled:opacity-50"
          />


          <button
            type="button"
            onClick={() =>
              sendQuestion()
            }
            disabled={
              !question.trim() ||
              loading
            }
            className="flex h-10 w-10 shrink-0 items-center justify-center rounded-lg bg-cyan-500 text-slate-950 transition hover:bg-cyan-400 disabled:cursor-not-allowed disabled:opacity-40"
          >

            {loading ? (
              <Loader2 className="h-4 w-4 animate-spin" />
            ) : (
              <Send className="h-4 w-4" />
            )}

          </button>

        </div>


        <div className="mt-2 flex items-center justify-between px-1">

          <p className="text-[10px] text-slate-600">
            Enter to send · Shift + Enter for a new line
          </p>

          <p className="text-[10px] text-slate-600">
            AI-assisted · Operator decides
          </p>

        </div>

      </div>

    </section>
  )
}


/* =========================================================
   EVIDENCE PANEL
========================================================= */

function EvidencePanel({
  evidence,
  snapshot,
}: {
  evidence: CopilotEvidence
  snapshot: EvidenceSnapshot
}) {
  const telemetry = evidence.telemetry
  const health = evidence.health
  const anomaly = evidence.anomaly
  const maintenance = evidence.maintenance

  const telemetryAgeSeconds = getTelemetryAgeSeconds(snapshot.recorded_at)
  const telemetryIsFresh =
    telemetryAgeSeconds !== null && telemetryAgeSeconds <= 120
  const telemetryFreshnessLabel =
    telemetryAgeSeconds === null
      ? "Timestamp unavailable"
      : telemetryIsFresh
        ? "Live snapshot"
        : "Last recorded snapshot"

  const criticalIncidentCount =
    evidence.active_incidents.filter(
      (incident) =>
        incident.severity ===
        "critical",
    ).length


  return (
    <div className="mt-3 overflow-hidden rounded-xl border border-cyan-500/10 bg-slate-950">

      {/* EVIDENCE HEADER */}

      <div className="flex items-center justify-between border-b border-slate-800 bg-slate-900/70 px-4 py-3">

        <div className="flex items-center gap-2">

          <CheckCircle2 className="h-4 w-4 text-emerald-400" />

          <div>

            <p className="text-xs font-semibold text-slate-200">
              Operational Evidence
            </p>

            <p className="text-[10px] text-slate-600">
              Selected-machine snapshot
            </p>

          </div>

        </div>


        <div className="flex items-center gap-1 text-[10px] text-slate-500">

          <Clock3 className="h-3 w-3" />

          {formatTimestamp(
            snapshot.recorded_at,
          )}

        </div>

      </div>


      <div className="p-4">

        {evidence.plant_operations && (
          <section className="mb-5 rounded-xl border border-cyan-500/20 bg-slate-900/50 p-3">
            <div className="mb-3 flex flex-wrap items-center justify-between gap-2">
              <div>
                <p className="text-[10px] uppercase tracking-wider text-cyan-300">
                  Plant-wide operational evidence
                </p>
                <p className="mt-1 text-xs text-slate-400">
                  {evidence.plant_operations.machine_count} machines ·{" "}
                  {evidence.plant_operations.active_incident_count} active incidents
                </p>
              </div>
              <span className="text-[10px] text-slate-500">
                Fleet snapshot · {formatTimestamp(evidence.plant_operations.snapshot_at)}
              </span>
            </div>

            <p className="mb-3 text-[11px] leading-5 text-slate-400">
              {evidence.plant_operations.ranking_method}
            </p>

            <div className="overflow-x-auto">
              <table className="w-full min-w-[760px] border-collapse text-left text-xs">
                <thead>
                  <tr className="bg-slate-800/80 text-cyan-300">
                    <th className="border border-slate-700 px-2 py-2">Rank</th>
                    <th className="border border-slate-700 px-2 py-2">Machine</th>
                    <th className="border border-slate-700 px-2 py-2">Health</th>
                    <th className="border border-slate-700 px-2 py-2">Score</th>
                    <th className="border border-slate-700 px-2 py-2">Anomaly risk</th>
                    <th className="border border-slate-700 px-2 py-2">Connectivity</th>
                    <th className="border border-slate-700 px-2 py-2">Incidents</th>
                  </tr>
                </thead>
                <tbody>
                  {evidence.plant_operations.risk_ranking.map((item) => (
                    <tr key={item.machine_id} className="text-slate-300">
                      <td className="border border-slate-800 px-2 py-2 font-semibold">
                        {item.rank}
                      </td>
                      <td className="border border-slate-800 px-2 py-2">
                        <span className="font-semibold text-slate-100">
                          {item.machine_code}
                        </span>
                        <span className="ml-1 text-slate-500">{item.name}</span>
                      </td>
                      <td className="border border-slate-800 px-2 py-2">
                        {item.health_status}
                      </td>
                      <td className="border border-slate-800 px-2 py-2">
                        {item.health_score ?? "N/A"}
                      </td>
                      <td className="border border-slate-800 px-2 py-2">
                        {item.anomaly_risk_level}
                        {item.anomaly_score !== null && ` (${item.anomaly_score.toFixed(1)})`}
                      </td>
                      <td className="border border-slate-800 px-2 py-2">
                        {item.connectivity_status}
                      </td>
                      <td className="border border-slate-800 px-2 py-2">
                        {item.active_incident_count}
                      </td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
          </section>
        )}

        <div className="mb-3">
          <p className="text-[10px] uppercase tracking-wider text-slate-500">
            Selected machine evidence · {evidence.machine.machine_code}
          </p>
        </div>

        {/* TELEMETRY */}

        <div>

          <div className="mb-3 flex items-center justify-between">

            <div>

              <p className="text-[10px] uppercase tracking-wider text-slate-600">
                Sensor telemetry
              </p>

              <p className="mt-0.5 text-xs text-slate-500">
                Telemetry #{telemetry.id}
              </p>

            </div>

            <span
              title={
                telemetryAgeSeconds === null
                  ? "Could not determine telemetry age"
                  : `Telemetry age: ${formatAge(telemetryAgeSeconds)}`
              }
              className={
                telemetryIsFresh
                  ? "rounded-full bg-emerald-500/10 px-2 py-1 text-[9px] font-medium text-emerald-400"
                  : "rounded-full bg-amber-500/10 px-2 py-1 text-[9px] font-medium text-amber-400"
              }
            >
              {telemetryFreshnessLabel}
              {telemetryAgeSeconds !== null && ` · ${formatAge(telemetryAgeSeconds)}`}
            </span>

          </div>


          <div className="grid grid-cols-2 gap-2 md:grid-cols-4">

            <EvidenceMetric
              label="Temperature"
              value={`${telemetry.temperature.toFixed(1)} °C`}
              warning={
                health.temperature_status !==
                "normal"
              }
            />

            <EvidenceMetric
              label="Vibration"
              value={`${telemetry.vibration.toFixed(2)} mm/s`}
              warning={
                health.vibration_status !==
                "normal"
              }
            />

            <EvidenceMetric
              label="Power"
              value={`${telemetry.power_consumption.toFixed(2)} kW`}
              warning={
                health.power_status !==
                "normal"
              }
            />

            <EvidenceMetric
              label="RPM"
              value={`${telemetry.rpm.toFixed(0)} RPM`}
              warning={
                health.rpm_status !==
                "normal"
              }
            />

          </div>

        </div>


        {/* HEALTH / ANOMALY / MAINTENANCE */}

        <div className="mt-4 grid grid-cols-1 gap-2 md:grid-cols-3">

          {/* HEALTH */}

          <EvidenceStatusCard
            label="Machine Health"
            value={`${health.health_score} / 100`}
            status={health.status}
            warning={
              health.status !==
              "healthy"
            }
          />


          {/* ANOMALY */}

          <EvidenceStatusCard
            label="Anomaly Detection"
            value={
              anomaly.anomaly_score !==
              null
                ? `${anomaly.anomaly_score.toFixed(1)}`
                : "N/A"
            }
            status={
              anomaly.is_anomaly
                ? anomaly.risk_level
                : "normal"
            }
            warning={
              anomaly.is_anomaly
            }
          />


          {/* MAINTENANCE */}

          <EvidenceStatusCard
            label="Maintenance Priority"
            value={
              maintenance.maintenance_priority
            }
            status={
              maintenance.maintenance_priority
            }
            warning={
              maintenance.maintenance_priority !==
              "low"
            }
          />

        </div>


        {/* MAINTENANCE RECOMMENDATION */}

        <div className="mt-4 rounded-xl border border-slate-800 bg-slate-900/40 p-3">

          <p className="text-[10px] uppercase tracking-wider text-slate-600">
            Maintenance assessment
          </p>

          <p className="mt-2 text-xs leading-5 text-slate-300">
            {maintenance.recommended_action}
          </p>

        </div>


        {/* MODEL EVIDENCE */}

        {maintenance.evidence &&
          maintenance.evidence.length >
            0 && (

            <div className="mt-3 rounded-xl border border-slate-800 bg-slate-900/40 p-3">

              <p className="text-[10px] uppercase tracking-wider text-slate-600">
                Evidence indicators
              </p>

              <div className="mt-2 space-y-2">

                {maintenance.evidence.map(
                  (item, index) => (

                    <div
                      key={`${item}-${index}`}
                      className="flex items-start gap-2"
                    >

                      <span className="mt-1 h-1.5 w-1.5 shrink-0 rounded-full bg-cyan-400" />

                      <p className="text-xs leading-5 text-slate-400">
                        {item}
                      </p>

                    </div>

                  ),
                )}

              </div>

            </div>

          )}


        {/* TRENDS */}

        <div className="mt-3 grid grid-cols-2 gap-2 md:grid-cols-4">

          <TrendBadge
            label="Temperature trend"
            value={
              maintenance.temperature_trend ??
              "N/A"
            }
          />

          <TrendBadge
            label="Vibration trend"
            value={
              maintenance.vibration_trend ??
              "N/A"
            }
          />

          <TrendBadge
            label="Power trend"
            value={
              maintenance.power_trend ??
              "N/A"
            }
          />

          <TrendBadge
            label="RPM trend"
            value={
              maintenance.rpm_trend ??
              "N/A"
            }
          />

        </div>


        {/* INCIDENTS */}

        <div className="mt-4 flex items-center justify-between border-t border-slate-800 pt-3">

          <div>

            <p className="text-[10px] uppercase tracking-wider text-slate-600">
              Active incidents
            </p>

            <p className="mt-1 text-xs text-slate-400">
              {evidence.active_incidents.length}{" "}
              open incident
              {evidence.active_incidents.length ===
              1
                ? ""
                : "s"}
            </p>

          </div>


          {criticalIncidentCount >
            0 && (

            <span className="rounded-full bg-red-500/10 px-2 py-1 text-[9px] font-medium text-red-400">
              {criticalIncidentCount} critical
            </span>

          )}

        </div>


        {/* DATA SOURCE */}

        <div className="mt-3 flex items-center justify-between border-t border-slate-800 pt-3">

          <span className="text-[9px] text-slate-600">
            ForgeTwin operational data
          </span>

          <span className="text-[9px] text-slate-600">
            Telemetry #{snapshot.telemetry_id}
          </span>

        </div>

      </div>

    </div>
  )
}


/* =========================================================
   CONTEXT CARD
========================================================= */

function ContextCard({
  label,
  value,
  warning = false,
  status,
}: {
  label: string
  value: string
  warning?: boolean
  status?: string
}) {
  const valueClass = status === "critical"
    ? "mt-1 text-sm font-semibold text-red-400"
    : status === "warning" || status === "offline" || warning
      ? "mt-1 text-sm font-semibold text-amber-400"
      : "mt-1 text-sm font-semibold text-slate-200"

  return (
    <div className="rounded-xl border border-slate-800 bg-slate-900/50 px-3 py-2">
      <p className="text-[10px] uppercase tracking-wider text-slate-600">{label}</p>
      <p className={valueClass}>{value}</p>
    </div>
  )
}

/* =========================================================
   EVIDENCE METRIC
========================================================= */

function EvidenceMetric({
  label,
  value,
  warning = false,
}: {
  label: string
  value: string
  warning?: boolean
}) {
  return (
    <div className="rounded-lg border border-slate-800 bg-slate-900/50 p-3">

      <p className="text-[9px] uppercase tracking-wider text-slate-600">
        {label}
      </p>

      <p
        className={
          warning
            ? "mt-1 text-sm font-semibold text-amber-400"
            : "mt-1 text-sm font-semibold text-slate-200"
        }
      >
        {value}
      </p>

    </div>
  )
}


/* =========================================================
   EVIDENCE STATUS CARD
========================================================= */

function EvidenceStatusCard({
  label,
  value,
  status,
  warning = false,
}: {
  label: string
  value: string
  status: string
  warning?: boolean
}) {
  return (
    <div className="rounded-xl border border-slate-800 bg-slate-900/40 p-3">

      <p className="text-[9px] uppercase tracking-wider text-slate-600">
        {label}
      </p>

      <div className="mt-2 flex items-center justify-between gap-2">

        <span className="text-sm font-semibold text-slate-200">
          {value}
        </span>

        <span
          className={
            warning
              ? "rounded-full bg-amber-500/10 px-2 py-1 text-[9px] font-medium uppercase text-amber-400"
              : "rounded-full bg-emerald-500/10 px-2 py-1 text-[9px] font-medium uppercase text-emerald-400"
          }
        >
          {status}
        </span>

      </div>

    </div>
  )
}


/* =========================================================
   TREND BADGE
========================================================= */

function TrendBadge({
  label,
  value,
}: {
  label: string
  value: string
}) {
  const normalized =
    value.toLowerCase()

  const warning =
    normalized.includes("increas") ||
    normalized.includes("rising") ||
    normalized.includes("degrad")

  return (
    <div className="rounded-lg border border-slate-800 bg-slate-900/30 px-3 py-2">

      <p className="text-[9px] text-slate-600">
        {label}
      </p>

      <p
        className={
          warning
            ? "mt-1 text-[10px] font-medium capitalize text-amber-400"
            : "mt-1 text-[10px] font-medium capitalize text-slate-400"
        }
      >
        {value}
      </p>

    </div>
  )
}


/* =========================================================
   HELPERS
========================================================= */

type LiveMachineRecord = {
  id?: number | string
  machine_id?: number | string
  machine_code?: string
  status?: string
  operational_status?: string
  connectivity_status?: string
  health_status?: string
  is_online?: boolean
  telemetry_is_stale?: boolean
  telemetry_last_received_at?: string | null
  telemetry_age_seconds?: number | null
  health_score?: number | null
  temperature?: number | null
  vibration?: number | null
  power_consumption?: number | null
  rpm?: number | null
  last_updated?: string | null
  updated_at?: string | null
}

function extractLiveMachines(payload: unknown): LiveMachineRecord[] {
  if (!payload || typeof payload !== "object") return []
  const root = payload as Record<string, unknown>
  const nestedData = root.data && typeof root.data === "object"
    ? root.data as Record<string, unknown>
    : undefined
  const nestedOperations = root.operations && typeof root.operations === "object"
    ? root.operations as Record<string, unknown>
    : undefined
  const candidates = [root.machines, nestedData?.machines, nestedOperations?.machines]
  const found = candidates.find(Array.isArray)
  return Array.isArray(found) ? found as LiveMachineRecord[] : []
}

function normalizeMachineCode(value?: string | null): string {
  return typeof value === "string" ? value.trim().toUpperCase() : ""
}

function normalizeStatus(value: string): string {
  const status = value.trim().toLowerCase().replace(/[\s-]+/g, "_")
  if (["critical", "critical_condition", "danger"].includes(status)) return "critical"
  if (["warning", "degraded", "attention_required"].includes(status)) return "warning"
  if (["healthy", "normal", "operational", "online", "running"].includes(status)) return "healthy"
  if (["offline", "disconnected", "not_reporting"].includes(status)) return "offline"
  return status || "unknown"
}

function formatStatus(status: string): string {
  if (status === "healthy") return "Online"
  if (status === "critical") return "Critical"
  if (status === "warning") return "Warning"
  if (status === "offline") return "Offline"
  if (status === "unknown") return "Unknown"
  return status.replace(/_/g, " ").replace(/\b\w/g, (character) => character.toUpperCase())
}

// Backend timestamps are UTC. Treat timezone-naive ISO timestamps as UTC
// instead of allowing the browser to interpret them as local time.
function parseBackendTimestamp(timestamp: string): number | null {
  if (!timestamp || typeof timestamp !== "string") return null

  const hasTimezone = /(?:Z|[+-]\d{2}:?\d{2})$/i.test(timestamp)
  const normalized = hasTimezone ? timestamp : `${timestamp}Z`
  const parsed = Date.parse(normalized)

  return Number.isFinite(parsed) ? parsed : null
}

function getTelemetryAgeSeconds(timestamp: string): number | null {
  const recordedAt = parseBackendTimestamp(timestamp)
  if (recordedAt === null) return null

  const ageSeconds = Math.floor((Date.now() - recordedAt) / 1000)
  return ageSeconds >= 0 ? ageSeconds : null
}

function formatAge(seconds: number): string {
  if (seconds < 60) return `${seconds}s old`
  if (seconds < 3600) return `${Math.floor(seconds / 60)}m old`
  return `${Math.floor(seconds / 3600)}h ${Math.floor((seconds % 3600) / 60)}m old`
}

function formatTime(timestamp: Date) {
  return timestamp.toLocaleTimeString(
    [],
    {
      hour: "2-digit",
      minute: "2-digit",
    },
  )
}


function formatTimestamp(
  timestamp: string,
) {
  return new Date(
    timestamp,
  ).toLocaleString([], {
    dateStyle: "short",
    timeStyle: "short",
  })
}