"""Operação em produção: alertas, métricas do Langfuse, vigia da VPS e detecção de drift (ADR 0007).

Os módulos daqui usam só a biblioteca padrão e o httpx, e não importam `src.config` nem o restante do
produto: os workflows agendados instalam só o httpx para rodá-los, e o vigia não carrega os modelos.
"""
