import json

from google import genai
from google.genai import errors, types

from app.core.config import settings


class CopilotService:
    """Evidence-grounded ForgeTwin Operations Copilot."""

    def __init__(self):
        self.client = genai.Client(
            api_key=settings.gemini_api_key,
            http_options=types.HttpOptions(timeout=30000),
        )
        self.model = settings.gemini_model

    def _build_system_instruction(self) -> str:
        return (
            "You are ForgeTwin AI Operations Copilot for industrial "
            "manufacturing operations. Use only supplied ForgeTwin "
            "evidence. Never invent readings, incidents, timestamps, "
            "maintenance history, machine comparisons or failure "
            "probabilities. Distinguish measured telemetry from "
            "rule-based health scores and ML anomaly assessments. "
            "An anomaly score is not a probability of failure. "

            "For plant-wide questions, use plant_operations.machines "
            "and plant_operations.risk_ranking. Never rank machines "
            "using only the selected-machine record. Explain that the "
            "ranking is an evidence ordering using the supplied "
            "ranking_method, not a predicted failure probability. "

            "If telemetry or anomaly data is missing, say so. "
            "Distinguish offline connectivity from sensor health. "
            "For selected-machine questions, focus on that machine. "
            "For plant-wide questions, compare all available machines. "
            "Give concise, practical recommendations. The human "
            "operator makes the final decision. "

            "MARKDOWN FORMATTING RULES: "
            "Use standard Markdown only. Do not generate HTML tags or "
            "HTML elements, including <br>, <div>, <span>, <p>, or <table>. "
            "Never use HTML line breaks inside Markdown table cells. "
            "Use normal Markdown headings, bullet lists, numbered lists, "
            "bold text, and Markdown tables. "
            "Keep every table cell as plain text. "
            "Do not put Markdown table rows inside code fences. "
            "Every Markdown table must have a header row and separator row. "
            "Do not use HTML entities as formatting. "
            "Finish every response with a complete sentence. "
        )

    def _build_evidence_context(self, operations_summary: dict) -> str:
        machine = operations_summary.get("machine", {})
        telemetry = operations_summary.get("telemetry", {})
        plant = operations_summary.get("plant_operations", {})

        compact = {
            "snapshot": operations_summary.get("snapshot"),
            "units": operations_summary.get("units"),
            "selected_machine": {
                "id": machine.get("id"),
                "machine_code": machine.get("machine_code"),
                "name": machine.get("name"),
                "machine_type": machine.get("machine_type"),
                "location": machine.get("location"),
                "status": machine.get("status"),
                "connectivity_status": machine.get("connectivity_status"),
                "health_status": machine.get("health_status"),
                "is_active": machine.get("is_active"),
                "health_score": machine.get("health_score"),
            },
            "latest_selected_machine_telemetry": {
                "temperature": telemetry.get("temperature"),
                "vibration": telemetry.get("vibration"),
                "power_consumption": telemetry.get("power_consumption"),
                "rpm": telemetry.get("rpm"),
                "recorded_at": telemetry.get("recorded_at"),
                "is_stale": telemetry.get("is_stale"),
                "age_seconds": telemetry.get("age_seconds"),
            },
            "selected_machine_health": operations_summary.get("health"),
            "selected_machine_anomaly": operations_summary.get("anomaly"),
            "selected_machine_maintenance": operations_summary.get(
                "maintenance"
            ),
            "selected_machine_active_incidents": operations_summary.get(
                "incidents", []
            ),
            "selected_machine_energy": operations_summary.get("energy"),
            "plant_operations": {
                "snapshot_at": plant.get("snapshot_at"),
                "machine_count": plant.get("machine_count"),
                "active_incident_count": plant.get("active_incident_count"),
                "ranking_method": plant.get("ranking_method"),
                "risk_ranking": plant.get("risk_ranking", []),
                "machines": plant.get("machines", []),
            },
        }

        return json.dumps(
            compact,
            separators=(",", ":"),
            default=str,
        )

    def ask(self, question: str, operations_summary: dict) -> str:
        evidence = self._build_evidence_context(operations_summary)

        prompt = (
            "FORGETWIN OPERATIONAL EVIDENCE (JSON):\n"
            f"{evidence}\n\n"
            "OPERATOR QUESTION:\n"
            f"{question.strip()}\n\n"
            "Use only this evidence. Determine whether the question "
            "concerns the selected machine or the whole plant. "

            "For plant-wide comparisons, include every available "
            "machine from the supplied evidence. Include health status, "
            "health score, anomaly risk, anomaly score, connectivity, "
            "active incident count, and latest temperature, vibration, "
            "power and RPM readings when available. "

            "Use a Markdown table when comparing multiple machines. "
            "Use standard Markdown only. Do not generate HTML tags, "
            "including <br> tags. Keep table cells as plain text. "

            "For selected-machine questions, use that machine's "
            "telemetry and maintenance assessment. Do not guess "
            "missing values. Clearly state when a reading is unavailable. "

            "Explain the highest-risk machine using the supplied "
            "evidence ranking. Give practical operator actions. "
            "Finish with a complete plant-wide conclusion when "
            "the question concerns the whole plant."
        )

        try:
            response = self.client.models.generate_content(
                model=self.model,
                contents=prompt,
                config=types.GenerateContentConfig(
                    system_instruction=self._build_system_instruction(),
                    temperature=0.1,
                    max_output_tokens=1024,
                    automatic_function_calling=(
                        types.AutomaticFunctionCallingConfig(
                            disable=True
                        )
                    ),
                ),
            )

            answer = response.text

            if not answer or not answer.strip():
                raise RuntimeError(
                    "Gemini returned an empty response. Please try again later."
                )

            return answer.strip()

        except errors.ClientError as exc:
            status_code = getattr(exc, "code", None)

            if status_code == 429:
                message = (
                    "Gemini Free-tier rate limit reached. Wait for the "
                    "quota window to reset before asking another question."
                )
            else:
                message = (
                    "Gemini rejected the request. Check API configuration "
                    "and model access."
                )

            print(f"[Copilot] Client error {status_code}: {exc}")
            raise RuntimeError(message) from exc

        except errors.ServerError as exc:
            status_code = getattr(exc, "code", None)

            if status_code == 504:
                message = "Gemini generation timed out. Try again later."
            else:
                message = (
                    "Gemini service is temporarily unavailable. Try again later."
                )

            print(f"[Copilot] Server error {status_code}: {exc}")
            raise RuntimeError(message) from exc

        except RuntimeError:
            raise

        except Exception as exc:
            print(f"[Copilot] Unexpected error: {exc}")
            raise RuntimeError(
                "The AI Copilot could not process this request."
            ) from exc
