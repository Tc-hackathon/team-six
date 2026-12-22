"""Tests d'intégration des fonctionnalités de production (Lots 1 à 4).

Couvre :
- Absence totale des endpoints démo (404)
- Bootstrap administrateur production idempotent
- Réinitialisation de mot de passe par jeton usage unique (SHA-256)
- Portail Carrières public (`GET /api/public/offres`, `POST /api/public/offres/{id}/postuler`)
- Import manuel de candidature + CV côté recruteur
- Historique persisté des conversations (`GET/DELETE /api/assistant/conversations`)
- Tableau de bord Analytics KPI & exports CSV sécurisés
"""

from __future__ import annotations

import io
import secrets
from collections.abc import Iterator
from pathlib import Path

import pytest
from fastapi.testclient import TestClient
from pypdf import PdfWriter
from sqlalchemy import text
from sqlmodel import Session

from recrutement_api.bootstrap_admin import bootstrap_production_admin
from recrutement_api.core.config import Settings, get_settings
from recrutement_api.core.db import get_engine
from recrutement_api.main import create_app
from recrutement_api.modules.assistant.models import Conversation, Message
from recrutement_api.modules.auth.models import User, UserRole
from recrutement_api.modules.auth.service import hash_password
from recrutement_api.modules.demandes.models import Demande, DemandeStatus, FicheVersion
from recrutement_api.modules.notifications import transport as notif_transport
from recrutement_api.modules.offres.models import Offre, OffreStatus, OffreVersion
from recrutement_api.modules.organisation.models import Department

TABLES_TO_CLEAN: tuple[str, ...] = (
    "password_reset_tokens",
    "refresh_tokens",
    "ai_run_logs",
    "ia_feedback",
    "action_en_attente",
    "messages",
    "conversations",
    "document_chunks",
    "experience_extraite",
    "documents",
    "candidature_transitions",
    "avis_manager",
    "candidatures",
    "candidats",
    "offre_versions",
    "diffusion_strategies",
    "offres",
    "fiche_versions",
    "demandes",
    "motifs",
    "user_competences",
    "competences",
    "criteria_catalog",
    "users",
    "departments",
)


def _make_pdf_bytes() -> bytes:
    writer = PdfWriter()
    writer.add_blank_page(width=200, height=200)
    buf = io.BytesIO()
    writer.write(buf)
    return buf.getvalue()


class _CaptureEmailTransport:
    def __init__(self) -> None:
        self.sent: list[dict[str, str]] = []

    def send_email(
        self,
        *,
        recipient_email: str,
        subject: str,
        body_text: str,
        body_html: str,
    ) -> None:
        self.sent.append(
            {
                "to": recipient_email,
                "subject": subject,
                "text": body_text,
                "html": body_html,
            }
        )


def _truncate_tables() -> None:
    engine = get_engine()
    sql = ", ".join(TABLES_TO_CLEAN)
    with engine.begin() as conn:
        conn.execute(text(f"TRUNCATE TABLE {sql} RESTART IDENTITY CASCADE"))


@pytest.fixture
def prod_env(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> Iterator[tuple[TestClient, _CaptureEmailTransport]]:
    _truncate_tables()
    storage = tmp_path / "docs"
    storage.mkdir(parents=True, exist_ok=True)
    test_settings = Settings(
        app_env="test",
        database_url=get_settings().database_url,
        jwt_secret="production-test-secret-minimum-32-characters-long",  # noqa: S106
        cookie_secure=False,
        document_storage_dir=str(storage),
        rate_limit_enabled=False,
    )
    mailer = _CaptureEmailTransport()
    monkeypatch.setattr(notif_transport, "_DEFAULT_EMAIL_TRANSPORT", mailer)

    app = create_app(test_settings)
    app.dependency_overrides[get_settings] = lambda: test_settings
    try:
        with TestClient(app) as client:
            yield client, mailer
    finally:
        _truncate_tables()


def _login(client: TestClient, email: str, password: str) -> dict[str, str]:
    resp = client.post("/api/auth/login", json={"email": email, "password": password})
    assert resp.status_code == 200, resp.text
    return {"Authorization": f"Bearer {resp.json()['access_token']}"}


def test_bootstrap_admin_and_password_reset_flow(
    prod_env: tuple[TestClient, _CaptureEmailTransport],
) -> None:
    client, mailer = prod_env
    initial_pwd = f"Admin-{secrets.token_urlsafe(8)}1!"
    updated_pwd = f"Reset-{secrets.token_urlsafe(8)}2!"
    with Session(get_engine()) as session:
        user, created, motifs = bootstrap_production_admin(
            session,
            email="admin@entreprise.com",
            password=initial_pwd,
            nom="Admin",
            prenom="Doxa",
        )
        assert created is True
        assert motifs >= 5
        _, created_again, motifs_again = bootstrap_production_admin(
            session,
            email="admin@entreprise.com",
            password=initial_pwd,
            nom="Admin",
            prenom="Doxa",
        )
        assert created_again is False
        assert motifs_again == 0
        assert user.id is not None

    # Aucun endpoint démo
    assert client.get("/api/auth/demo-personas").status_code == 404
    assert client.post("/api/auth/demo-login", json={"persona": "nassim"}).status_code == 404

    # Forgot password -> extrait le token de l'email -> reset-password -> connexion nouveau MDP
    forgot_resp = client.post(
        "/api/auth/forgot-password",
        json={"email": "admin@entreprise.com"},
    )
    assert forgot_resp.status_code == 200
    assert len(mailer.sent) == 1
    body_text = mailer.sent[0]["text"]
    marker = "/reset-password/"
    idx = body_text.index(marker)
    raw_token = body_text[idx + len(marker) :].split()[0].strip()

    reset_resp = client.post(
        "/api/auth/reset-password",
        json={"token": raw_token, "new_password": updated_pwd},
    )
    assert reset_resp.status_code == 200

    # Rejeu interdit
    replay_resp = client.post(
        "/api/auth/reset-password",
        json={"token": raw_token, "new_password": f"Other-{secrets.token_urlsafe(8)}3!"},
    )
    assert replay_resp.status_code == 400

    # Connexion avec le nouveau mot de passe uniquement
    assert (
        client.post(
            "/api/auth/login",
            json={"email": "admin@entreprise.com", "password": initial_pwd},
        ).status_code
        == 401
    )
    headers = _login(client, "admin@entreprise.com", updated_pwd)
    assert client.get("/api/auth/me", headers=headers).json()["role"] == "admin"


def test_public_careers_manual_import_conversations_and_analytics(
    prod_env: tuple[TestClient, _CaptureEmailTransport],
) -> None:
    client, _ = prod_env
    with Session(get_engine()) as session:
        dept = Department(nom="Tech & Data", langues_defaut=["Français"])
        session.add(dept)
        session.flush()
        assert dept.id is not None

        recruteur = User(
            email="recruteur@entreprise.com",
            nom="Benali",
            prenom="Ines",
            role=UserRole.RECRUTEUR.value,
            department_id=dept.id,
            password_hash=hash_password("RecruteurPass2026!"),
            actif=True,
        )
        drh = User(
            email="drh@entreprise.com",
            nom="Khelifi",
            prenom="Samira",
            role=UserRole.DRH.value,
            department_id=None,
            password_hash=hash_password("DrhPassword2026!"),
            actif=True,
        )
        session.add(recruteur)
        session.add(drh)
        session.flush()
        assert recruteur.id is not None
        assert drh.id is not None

        demande = Demande(
            manager_id=recruteur.id,
            department_id=dept.id,
            statut=DemandeStatus.OFFRE_EN_PREPARATION.value,
            version_courante=1,
        )
        session.add(demande)
        session.flush()
        assert demande.id is not None

        fv = FicheVersion(
            demande_id=demande.id,
            numero=1,
            intitule="Ingénieur Backend Python",
            cause="creation_poste",
            justification="Renforcement de l'équipe plateforme.",
            missions="Concevoir et maintenir des APIs FastAPI.",
            responsabilites="Architecture backend, tests et déploiement.",
            nb_postes=1,
            lieux_json=[{"ville": "Alger", "nb_postes": 1}],
            langues_json=["Français"],
            type_contrat="CDI",
            author_id=recruteur.id,
        )
        session.add(fv)
        session.flush()
        assert fv.id is not None

        offre = Offre(
            demande_id=demande.id,
            recruteur_id=recruteur.id,
            fiche_version_id=fv.id,
            statut=OffreStatus.OUVERTE_PRESELECTION.value,
            version_courante=1,
        )
        session.add(offre)
        session.flush()
        assert offre.id is not None
        offre_id = offre.id

        ov = OffreVersion(
            offre_id=offre.id,
            numero=1,
            fiche_version_id=fv.id,
            intitule="Ingénieur Backend Python",
            missions="APIs FastAPI, PostgreSQL et architecture agentique.",
            lieu="Alger",
            qualifications="3+ ans Python, SQL, Docker.",
            conditions="CDI, hybride.",
            pieces_requises=["cv"],
            author_id=recruteur.id,
        )
        session.add(ov)

        # Crée aussi une conversation persistée pour le recruteur
        conv = Conversation(
            thread_id="thread-prod-1",
            user_id=recruteur.id,
            user_role=UserRole.RECRUTEUR.value,
            title="Recherche profils Python",
        )
        session.add(conv)
        session.flush()
        assert conv.id is not None
        conv_id = conv.id
        session.add(
            Message(
                conversation_id=conv.id,
                role_message="user",
                content_text="Qui maîtrise FastAPI ?",
            )
        )
        session.commit()

    # 1. Portail Carrières public (sans auth)
    pub_list = client.get("/api/public/offres")
    assert pub_list.status_code == 200
    assert pub_list.json()["total"] == 1
    assert pub_list.json()["items"][0]["intitule"] == "Ingénieur Backend Python"

    pdf_bytes = _make_pdf_bytes()
    apply_resp = client.post(
        f"/api/public/offres/{offre_id}/postuler",
        data={
            "nom": "Mansouri",
            "prenom": "Karim",
            "email": "karim.mansouri@example.com",
            "telephone": "0550123456",
        },
        files={"cv": ("cv_karim.pdf", pdf_bytes, "application/pdf")},
    )
    assert apply_resp.status_code == 201, apply_resp.text
    assert apply_resp.json()["document_id"] is not None

    # Doublon sur la même offre -> 409
    dup_resp = client.post(
        f"/api/public/offres/{offre_id}/postuler",
        data={
            "nom": "Mansouri",
            "prenom": "Karim",
            "email": "karim.mansouri@example.com",
        },
        files={"cv": ("cv_karim.pdf", pdf_bytes, "application/pdf")},
    )
    assert dup_resp.status_code == 409

    # 2. Import manuel recruteur (canal CABINET)
    rec_headers = _login(client, "recruteur@entreprise.com", "RecruteurPass2026!")
    manual_resp = client.post(
        f"/api/offres/{offre_id}/candidatures",
        headers=rec_headers,
        data={
            "nom": "Boudiaf",
            "prenom": "Amina",
            "email": "amina.boudiaf@example.com",
            "canal_source": "CABINET",
        },
        files={"cv": ("cv_amina.pdf", pdf_bytes, "application/pdf")},
    )
    assert manual_resp.status_code == 201, manual_resp.text

    # 3. Historique persisté des conversations & isolation par user_id
    convs_resp = client.get("/api/assistant/conversations", headers=rec_headers)
    assert convs_resp.status_code == 200
    assert convs_resp.json()["total"] == 1
    detail_resp = client.get(f"/api/assistant/conversations/{conv_id}", headers=rec_headers)
    assert detail_resp.status_code == 200
    assert len(detail_resp.json()["messages"]) == 1

    drh_headers = _login(client, "drh@entreprise.com", "DrhPassword2026!")
    assert (
        client.get(f"/api/assistant/conversations/{conv_id}", headers=drh_headers).status_code
        == 403
    )
    assert (
        client.delete(f"/api/assistant/conversations/{conv_id}", headers=rec_headers).status_code
        == 204
    )

    # 4. Analytics KPIs & Exports CSV
    kpi_resp = client.get("/api/analytics/overview", headers=drh_headers)
    assert kpi_resp.status_code == 200
    kpi = kpi_resp.json()
    assert kpi["total_offres"] == 1
    assert kpi["total_candidatures"] == 2
    assert len(kpi["par_canal"]) == 2

    csv_cand = client.get("/api/analytics/export/candidatures.csv", headers=rec_headers)
    assert csv_cand.status_code == 200
    assert "text/csv" in csv_cand.headers["content-type"]
    assert "karim.mansouri@example.com" in csv_cand.text

    # Audit CSV réservé DRH/Admin (403 pour recruteur)
    assert client.get("/api/analytics/export/audit.csv", headers=rec_headers).status_code == 403
    assert client.get("/api/analytics/export/audit.csv", headers=drh_headers).status_code == 200
