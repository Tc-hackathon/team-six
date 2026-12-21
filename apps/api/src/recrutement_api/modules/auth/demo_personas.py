"""Référentiel des 6 personas de l'Annexe autorisés en mode démo (`DEMO_MODE=true`)."""

from dataclasses import dataclass
from typing import Literal

from recrutement_api.modules.auth.models import UserRole

DemoPersonaKey = Literal[
    "nassim",
    "samira",
    "ines",
    "evaluateur_interne",
    "mehdi",
    "sarah",
]


@dataclass(frozen=True, slots=True)
class DemoPersonaSpec:
    key: DemoPersonaKey
    email: str
    nom: str
    prenom: str
    role: UserRole
    label: str


DEMO_PERSONAS: dict[DemoPersonaKey, DemoPersonaSpec] = {
    "nassim": DemoPersonaSpec(
        key="nassim",
        email="nassim@doxa.dz",
        nom="Manager",
        prenom="Nassim",
        role=UserRole.MANAGER,
        label="Nassim — Responsable Commercial",
    ),
    "samira": DemoPersonaSpec(
        key="samira",
        email="samira@doxa.dz",
        nom="DRH",
        prenom="Samira",
        role=UserRole.DRH,
        label="Samira — Directrice RH",
    ),
    "ines": DemoPersonaSpec(
        key="ines",
        email="ines@doxa.dz",
        nom="Recruteuse",
        prenom="Inès",
        role=UserRole.RECRUTEUR,
        label="Inès — Recruteuse interne",
    ),
    "evaluateur_interne": DemoPersonaSpec(
        key="evaluateur_interne",
        email="eval.interne@doxa.dz",
        nom="Interne",
        prenom="Évaluateur",
        role=UserRole.EVALUATEUR_INTERNE,
        label="Évaluateur interne — Coordinateur",
    ),
    "mehdi": DemoPersonaSpec(
        key="mehdi",
        email="mehdi@doxa.dz",
        nom="Évaluateur",
        prenom="Mehdi",
        role=UserRole.EVALUATEUR,
        label="Mehdi — Évaluateur opérationnel",
    ),
    "sarah": DemoPersonaSpec(
        key="sarah",
        email="sarah@example.com",
        nom="Candidate",
        prenom="Sarah",
        role=UserRole.CANDIDAT,
        label="Sarah — Candidate",
    ),
}

DEMO_PERSONAS_BY_EMAIL: dict[str, DemoPersonaSpec] = {
    spec.email: spec for spec in DEMO_PERSONAS.values()
}
