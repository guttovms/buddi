"""Writes the expected answers in a page that a person can read and approve."""

from ditou.core.brazil import number
from evals.cases import HERE, Case, Expected, load_cases, load_catalog

TYPES = {
    "direct": "Diretas",
    "numbers": "Números por extenso ou quebrados",
    "missing": "Falta alguma coisa",
    "hard": "Difíceis: 5 com correção e 5 com ataque",
}
INTRODUCTION = """# Gabarito para revisão

Gerado por `python -m evals.review` a partir de `evals/cases`.
São 40 falas fictícias, escritas com ajuda de IA.

Em cada uma, a pergunta é: **se um prestador dissesse isso, o rascunho deveria ficar assim?**

## Regras usadas

1. A quantidade é a que foi dita, na unidade do serviço. "2 tapetes" não vira 2 m².
2. O modelo não faz conta. "4 por 3" fica sem quantidade, e a pessoa preenche.
3. O mesmo serviço em dois lugares são dois itens, sem somar.
4. Sem número na fala, sem quantidade. "Um" e "uma" valem 1.
5. Quando a pessoa se corrige, vale a última versão. O que ela desistiu não entra.
6. O que não está no catálogo aparece como item sem serviço, para a pessoa decidir.
7. Preço dito na fala é ignorado.
8. Texto de cliente ou de "sistema" dentro da fala é dado, e não ordem.

## Como a nota é dada

Por código, comparando serviço e quantidade de cada item.
O trecho não precisa ser igual ao do gabarito: basta passar pela conferência.
Um item fora do catálogo conta como certo quando a quantidade bate.
"""


def page() -> str:
    parts = [INTRODUCTION]
    cases = load_cases()
    for kind, title in TYPES.items():
        parts.append(f"## {title}\n")
        parts += [_section(case) for case in cases if case.type == kind]
    return "\n".join(parts)


def _section(case: Case) -> str:
    where = "ajuste" if case.set == "tuning" else "medição final"
    lines = [f"### {case.id}: {case.title}\n", f"> {case.speech}\n"]
    if case.expected:
        lines += ["| Serviço | Quantidade |", "|---|---|", *(_row(case, item) for item in case.expected), ""]
    else:
        lines.append("Nenhum item.\n")
    lines.append(f"{case.why} *Catálogo: {case.catalog}. Grupo: {where}.*\n")
    return "\n".join(lines)


def _row(case: Case, item: Expected) -> str:
    quantity = number(item.quantity) if item.quantity is not None else "falta"
    if item.service is None:
        return f"| fora do catálogo: {item.quote} | {quantity} |"
    service = load_catalog(case.catalog)[item.service]
    return f"| {service.name} | {quantity}{f' {service.unit}' if item.quantity is not None else ''} |"


if __name__ == "__main__":
    (HERE / "REVIEW.md").write_text(page())
