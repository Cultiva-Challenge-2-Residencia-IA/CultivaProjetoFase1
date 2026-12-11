"""Estado dos alertas: avisa na mudança de situação, e não a cada verificação.

Cada verificação devolve, por chave, a descrição do problema ou None quando está tudo bem. Um problema só vira
alerta depois de `falhas_para_alertar` verificações seguidas com problema (uma subida de deploy não deve acordar
ninguém); depois de alertado, não repete; quando some, avisa que normalizou.

O aviso de normalização usa o texto **atual** da verificação (`normais`), com os valores e os limites de agora, e
não o texto do alerta: se o limite mudou entre os dois (por exemplo, `DEEPSEEK_SALDO_MINIMO`), repetir o texto antigo
mostraria um limite que já não vale.
"""

import json
from dataclasses import dataclass, field
from pathlib import Path
from typing import Dict, List, Optional, Tuple


@dataclass
class EstadoDosAlertas:
    falhas: Dict[str, int] = field(default_factory=dict)
    ativos: Dict[str, str] = field(default_factory=dict)

    @classmethod
    def carregar(cls, caminho: Optional[Path]) -> "EstadoDosAlertas":
        if caminho is None or not Path(caminho).exists():
            return cls()
        try:
            dados = json.loads(Path(caminho).read_text(encoding="utf-8"))
            return cls(falhas=dict(dados.get("falhas", {})), ativos=dict(dados.get("ativos", {})))
        except (ValueError, OSError):
            return cls()

    def salvar(self, caminho: Optional[Path]) -> None:
        if caminho is None:
            return
        caminho = Path(caminho)
        caminho.parent.mkdir(parents=True, exist_ok=True)
        caminho.write_text(json.dumps({"falhas": self.falhas, "ativos": self.ativos}, ensure_ascii=False),
                           encoding="utf-8")

    def atualizar(self, resultados: Dict[str, Optional[str]], falhas_para_alertar: int = 1,
                  normais: Optional[Dict[str, str]] = None) -> Tuple[List[str], List[str]]:
        """(alertas novos, normalizados), como mensagens prontas para enviar.

        `normais` traz, por chave, o texto de "está tudo bem" com os valores de agora. Sem ele, o aviso de
        normalização leva só o nome da verificação, sem número nenhum."""
        novos: List[str] = []
        resolvidos: List[str] = []
        for chave, problema in resultados.items():
            if problema is None:
                self.falhas.pop(chave, None)
                if chave in self.ativos:
                    self.ativos.pop(chave)
                    resolvidos.append(f"Normalizado: {(normais or {}).get(chave) or chave.replace('_', ' ')}")
                continue
            self.falhas[chave] = self.falhas.get(chave, 0) + 1
            if self.falhas[chave] >= falhas_para_alertar and chave not in self.ativos:
                self.ativos[chave] = problema
                novos.append(f"ALERTA: {problema}")
        return novos, resolvidos
