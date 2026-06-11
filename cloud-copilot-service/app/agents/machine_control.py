"""Agente de controle de máquinas (ligar/desligar/reiniciar/SSH)."""

from typing import Any

from app.agents.base import AgentContext, BaseAgent


class MachineControlAgent(BaseAgent):
    def __init__(self) -> None:
        super().__init__("machine_control")

    async def run(self, task: str, ctx: AgentContext) -> dict[str, Any]:
        cliente_id = ctx.metadata.get("cliente_id")
        if not cliente_id:
            return {
                "agent": self.name,
                "ok": False,
                "message": "cliente_id ausente no contexto do agente.",
            }

        from app.services.marketplace_machine import try_machine_interact

        hit = await try_machine_interact(
            message=task,
            cliente_id=int(cliente_id),
            external_session_id=str(ctx.session_id),
            module=str(ctx.metadata.get("module") or "") or None,
        )
        if not hit:
            return {
                "agent": self.name,
                "ok": False,
                "message": "Pedido nao reconhecido como operacao de maquina.",
            }
        return {
            "agent": self.name,
            "ok": True,
            "reply": hit.get("reply"),
            "machine": hit.get("machine"),
        }
