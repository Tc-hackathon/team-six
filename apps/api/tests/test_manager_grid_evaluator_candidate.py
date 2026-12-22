"""Tests unitaires et d'intégration :
- Création/mise à jour de la grille d'évaluation unique par le Manager depuis le chat
- Réception automatique de la grille unique par l'Évaluateur opérationnel (sans 404)
- Résolution par nom de candidat (ex. « lets evaluate the candidate sami youcef »)
- Exposition des demandes validées dans le tableau de bord Candidat & candidature directe.
"""

from __future__ import annotations

import uuid

from fastapi.testclient import TestClient
from sqlmodel import Session

from recrutement_api.core.db import get_engine
from recrutement_api.core.security import hash_password
from recrutement_api.modules.assistant.dispatcher import _candidate_name_match_score
from recrutement_api.modules.assistant.graphs.router_graph import (
    ROLE_ALLOWED_PANELS,
    classify_intent_deterministic,
    detect_cross_role_forbidden_intent,
)
from recrutement_api.modules.auth.models import User, UserRole
from recrutement_api.modules.demandes.models import (
    Demande,
    DemandeCause,
    DemandeStatus,
    FicheVersion,
)
from recrutement_api.modules.organisation.models import Department


def _minimal_pdf() -> bytes:
    return b"%PDF-1.4\n1 0 obj << /Type /Catalog >> endobj\n%%EOF\n"


def _minimal_png() -> bytes:
    return (
        b"\x89PNG\r\n\x1a\n\x00\x00\x00\rIHDR\x00\x00\x00\x01\x00\x00\x00\x01\x08\x02\x00\x00\x00"
    )


def test_manager_can_access_evaluation_grid_from_chat() -> None:
    msg = "la grille d'evaluation for the backend position which was already validated"
    assert detect_cross_role_forbidden_intent(msg, role="manager") is None
    assert "evaluation_grille" in ROLE_ALLOWED_PANELS["manager"]

    classified = classify_intent_deterministic(msg, role="manager")
    assert classified.intention == "ouvrir_panneau"
    assert classified.panel_id == "evaluation_grille"
    assert classified.confiance >= 0.9


def test_evaluator_english_evaluate_candidate_routes_to_aide_grille() -> None:
    msg = "lets evaluate the candidate sami youcef"
    assert detect_cross_role_forbidden_intent(msg, role="evaluateur") is None

    classified = classify_intent_deterministic(msg, role="evaluateur")
    assert classified.intention == "aide_grille"
    assert classified.panel_id == "evaluation_grille"
    assert classified.confiance >= 0.9

    assert _candidate_name_match_score(
        "lets evaluate the candidate sami youcef", "Sami Youcef"
    ) == (100)
    assert _candidate_name_match_score("lets evaluate youcef sami", "Sami Youcef") >= 90


def test_validated_demande_appears_in_public_offres_and_accepts_grille_and_application(
    client: TestClient,
) -> None:
    suffix = uuid.uuid4().hex[:8]
    manager_email = f"mgr.{suffix}@doxa-test.dz"
    cand_email = f"sarah.{suffix}@doxa-test.dz"
    job_title = f"Ingénieur Backend {suffix}"

    with Session(get_engine()) as session:
        dept = Department(nom=f"Tech-{suffix}", langues_defaut=["Français"], criteres_defaut=[])
        session.add(dept)
        session.flush()
        dept_id = int(dept.id or 0)

        manager = User(
            email=manager_email,
            password_hash=hash_password("ManagerPass2026"),
            nom="Ben",
            prenom="Nassim",
            role=UserRole.MANAGER.value,
            department_id=dept_id,
            actif=True,
        )
        session.add(manager)
        session.flush()
        manager_id = int(manager.id or 0)

        demande = Demande(
            department_id=dept_id,
            manager_id=manager_id,
            statut=DemandeStatus.OFFRE_EN_PREPARATION.value,
            version_courante=1,
        )
        session.add(demande)
        session.flush()
        demande_id = int(demande.id or 0)

        fv = FicheVersion(
            demande_id=demande_id,
            numero=1,
            cause=DemandeCause.CREATION_POSTE.value,
            justification="Renfort équipe API Backend",
            intitule=job_title,
            missions="Concevoir et maintenir des API FastAPI et PostgreSQL.",
            responsabilites="Architecture microservices et qualité logicielle.",
            nb_postes=2,
            lieux_json=[{"wilaya": "Alger", "nb_postes": 2}],
            experience_min_mois=24,
            langues_json=[{"langue": "Français", "niveau": "C1", "categorie": "INDISPENSABLE"}],
            type_contrat="CDI",
            author_id=manager_id,
        )
        session.add(fv)
        session.commit()

    # 1. Login Manager & mise à jour de la grille d'évaluation unique du poste
    login_resp = client.post(
        "/api/auth/login",
        json={"email": manager_email, "password": "ManagerPass2026"},
    )
    assert login_resp.status_code == 200, login_resp.text
    mgr_token = login_resp.json()["access_token"]

    grille_resp = client.put(
        f"/api/demandes/{demande_id}/grille-evaluation",
        headers={"Authorization": f"Bearer {mgr_token}"},
        json={
            "criteres": [
                {
                    "libelle": "Architecture Python / FastAPI",
                    "categorie": "INDISPENSABLE",
                    "rang": 1,
                    "poids": 60,
                    "mode_verification": "entretien",
                },
                {
                    "libelle": "SQL & PostgreSQL avancé",
                    "categorie": "FORMABLE",
                    "rang": 2,
                    "poids": 40,
                    "mode_verification": "entretien",
                },
            ],
            "motif_modification": "Grille d'évaluation unique Backend validée",
        },
    )
    assert grille_resp.status_code == 200, grille_resp.text
    grille_data = grille_resp.json()
    assert grille_data["version_courante"] == 2
    latest_v = next(v for v in grille_data["versions"] if v["numero"] == 2)
    assert [c["libelle"] for c in latest_v["criteres"]] == [
        "Architecture Python / FastAPI",
        "SQL & PostgreSQL avancé",
    ]

    # 2. La demande validée apparaît immédiatement dans GET /api/public/offres (dashboard candidat)
    pub_resp = client.get("/api/public/offres", params={"q": suffix})
    assert pub_resp.status_code == 200, pub_resp.text
    items = pub_resp.json()["items"]
    assert any(item["demande_id"] == demande_id and item["intitule"] == job_title for item in items)

    # 3. Une candidate peut postuler directement à cette demande validée (CV PDF + photo PNG)
    apply_resp = client.post(
        f"/api/public/demandes/{demande_id}/postuler",
        data={"nom": "Benali", "prenom": "Sarah", "email": cand_email},
        files={
            "cv": ("cv_sarah.pdf", _minimal_pdf(), "application/pdf"),
            "photo": ("avatar.png", _minimal_png(), "image/png"),
        },
    )
    assert apply_resp.status_code == 201, apply_resp.text
    created = apply_resp.json()
    assert created["candidature_id"] > 0
    assert created["offre_id"] > 0
