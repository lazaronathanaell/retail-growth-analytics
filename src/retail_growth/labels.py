"""Vocabulário de apresentação (pt-BR) e playbook de negócio.

Separar rótulos de lógica evita que a regra de negócio fique espalhada em
templates e permite trocar o idioma sem tocar no cálculo.
"""

from __future__ import annotations

#: Drivers de variação de vendas (decomposição multiplicativa exata).
DRIVER_KEYS: tuple[str, ...] = ("footfall", "conversion", "avg_ticket", "growth", "undefined")

DRIVER_LABELS: dict[str, str] = {
    "footfall": "Fluxo",
    "conversion": "Conversão",
    "avg_ticket": "Ticket médio",
    "growth": "Crescimento",
    "undefined": "Indefinido",
}

#: Playbook por driver — o que fazer quando a queda vem de cada alavanca.
DRIVER_ACTIONS: dict[str, str] = {
    "footfall": (
        "Ativar demanda local (mídia regional, CRM, parcerias de bairro, vitrine) "
        "e checar sortimento/ruptura antes de investir em tráfego"
    ),
    "conversion": (
        "Atacar conversão: escala de atendimento, treinamento, visual merchandising, "
        "disponibilidade de tamanhos e fila/checkout"
    ),
    "avg_ticket": (
        "Atacar ticket médio: mix, upsell/cross-sell, bundles, categorias âncora e revisão de preço/promoção"
    ),
    "growth": "Sustentar o crescimento, proteger conversão e replicar a prática nas lojas similares",
    "undefined": "Revisar caso a caso — base insuficiente para atribuir um driver",
}

#: Quadrantes da matriz momento x folga de produtividade.
QUADRANTS: dict[str, dict[str, str]] = {
    "accelerate": {
        "label": "Acelerar",
        "short": "Momento alto + folga alta",
        "action": "Mercado puxando e espaço para ganhar produtividade: abrir investimento e replicar o que funciona.",
    },
    "recover": {
        "label": "Recuperar",
        "short": "Momento baixo + folga alta",
        "action": "Prioridade de curto prazo: a loja tem espaço para crescer antes de nova expansão.",
    },
    "sustain": {
        "label": "Sustentar",
        "short": "Momento alto + folga baixa",
        "action": "Proteger o resultado: ganho incremental vem de mix e ticket, não de área.",
    },
    "restructure": {
        "label": "Reestruturar",
        "short": "Momento baixo + folga baixa",
        "action": "Sem espaço para crescer no formato atual: revisar ponto, formato e portfólio.",
    },
}

#: Classificação ternária usada nas três lentes da triangulação.
RATING_LABELS: dict[str, str] = {
    "high": "Alto",
    "mid": "Médio",
    "low": "Baixo",
    "na": "Sem dado",
}

SEVERITY_ORDER: dict[str, int] = {"ok": 0, "warn": 1, "error": 2}
SEVERITY_LABELS: dict[str, str] = {"ok": "OK", "warn": "Atenção", "error": "Erro"}
