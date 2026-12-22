import type { ComponentType } from 'react';

import type { UserRole } from '@/modules/auth';
import type { PanelKind } from '@/shared/panelStore';
import {
  BriefcaseIcon,
  CalendarIcon,
  CheckSquareIcon,
  ClipboardCheckIcon,
  ClockIcon,
  CompassIcon,
  FilePlusIcon,
  FileTextIcon,
  ShieldIcon,
  TableIcon,
  UserCheckIcon,
  UsersIcon,
} from '@/shared/ui/Icons';

export interface SidebarPanelItem {
  id: string;
  kind: PanelKind;
  label: string;
  subtitle: string;
  description: string;
  icon: ComponentType<{ size?: number; className?: string }>;
  ownerTag: string;
}

export interface RoleWorkspaceConfig {
  tagline: string;
  composerPlaceholder: string;
  panels: readonly SidebarPanelItem[];
  samplePrompts: readonly string[];
}

const PANELS: Readonly<Record<string, SidebarPanelItem>> = {
  managerDemandes: {
    id: 'manager-demandes',
    kind: 'manager-demandes',
    label: 'Mes demandes',
    subtitle: 'Suivi de vos besoins en recrutement',
    description:
      'Consultez l’avancement de vos demandes sur les 9 étapes, les versions figées et les demandes de précision DRH.',
    icon: FileTextIcon,
    ownerTag: 'FE-02',
  },
  managerNouvelleDemande: {
    id: 'manager-nouvelle-demande',
    kind: 'manager-nouvelle-demande',
    label: 'Nouvelle demande',
    subtitle: 'Formulaire structuré et critères pondérés',
    description:
      'Décrivez un besoin avec lieu(x), cause et critères classés Indispensable / Formable (somme = 100).',
    icon: FilePlusIcon,
    ownerTag: 'FE-02',
  },
  managerDecisions: {
    id: 'manager-decisions',
    kind: 'manager-decisions',
    label: 'Décisions',
    subtitle: 'Avis manager et co-validation finale',
    description:
      'Donnez votre avis sur les profils transmis et co-validez ou contestez la proposition de décision finale.',
    icon: CheckSquareIcon,
    ownerTag: 'FE-02',
  },
  drhDemandes: {
    id: 'drh-demandes',
    kind: 'drh-demandes',
    label: 'Demandes à examiner',
    subtitle: 'Examen, validation ou précision demandée',
    description:
      'Examinez les demandes reçues, validez, refusez avec motif ou renvoyez avec questions (« À préciser »).',
    icon: ClipboardCheckIcon,
    ownerTag: 'FE-03',
  },
  drhStrategies: {
    id: 'drh-strategies',
    kind: 'drh-strategies',
    label: 'Stratégies',
    subtitle: 'Validation profil d’offre et canaux',
    description:
      'Contrôlez l’alignement offre/demande et approuvez la stratégie de diffusion proposée par le recruteur.',
    icon: CompassIcon,
    ownerTag: 'FE-03',
  },
  drhDecisions: {
    id: 'drh-decisions',
    kind: 'drh-decisions',
    label: 'Décisions',
    subtitle: 'Double validation & arbitrage DRH',
    description:
      'Suivez la double validation DRH/Manager et arbitrez les désaccords avant clôture définitive de l’offre.',
    icon: CheckSquareIcon,
    ownerTag: 'FE-03',
  },
  drhAudit: {
    id: 'drh-audit',
    kind: 'drh-audit',
    label: 'Journal d’audit',
    subtitle: 'Traçabilité immuable append-only',
    description:
      'Reconstituez l’historique complet d’un recrutement : acteur, rôle, date, avant/après, motif et origine.',
    icon: ShieldIcon,
    ownerTag: 'FE-03',
  },
  recruteurOffres: {
    id: 'recruteur-offres',
    kind: 'recruteur-offres',
    label: 'Mes offres',
    subtitle: 'Pipelines actifs et versions',
    description:
      'Rédigez, versionnez et pilotez vos offres validées ainsi que leurs stratégies de diffusion multi-canaux.',
    icon: BriefcaseIcon,
    ownerTag: 'FE-05',
  },
  recruteurCandidatures: {
    id: 'recruteur-candidatures',
    kind: 'recruteur-candidatures',
    label: 'Candidatures',
    subtitle: 'Kanban, pièces et présélection',
    description:
      'Classez les dossiers par statut, vérifiez les pièces requises et consultez les scores étayés par preuves.',
    icon: UsersIcon,
    ownerTag: 'FE-05',
  },
  recruteurSynthese: {
    id: 'recruteur-synthese',
    kind: 'recruteur-synthese',
    label: 'Synthèse',
    subtitle: 'Comparaison candidats × critères',
    description:
      'Préparez et transmettez le tableau de synthèse dès que toutes les grilles d’entretien sont soumises.',
    icon: TableIcon,
    ownerTag: 'FE-06',
  },
  evalInternePlanning: {
    id: 'eval-interne-planning',
    kind: 'eval-interne-planning',
    label: 'Planning',
    subtitle: 'Créneaux, conflits et replanifications',
    description:
      'Visualisez les entretiens planifiés, traitez les reports et reprogrammez après désistement.',
    icon: CalendarIcon,
    ownerTag: 'FE-07',
  },
  evalInterneAffectations: {
    id: 'eval-interne-affectations',
    kind: 'eval-interne-affectations',
    label: 'Affectations',
    subtitle: 'Compétences et couverture des critères',
    description:
      'Affectez des évaluateurs compétents (niveau ≥ 4) sur chaque critère évaluable en entretien.',
    icon: UserCheckIcon,
    ownerTag: 'FE-07',
  },
  evalOpeEntretiens: {
    id: 'eval-ope-entretiens',
    kind: 'eval-ope-entretiens',
    label: 'Mes entretiens',
    subtitle: 'Dossiers assignés et grilles',
    description:
      'Consultez uniquement les candidats qui vous sont assignés et soumettez vos grilles d’évaluation.',
    icon: ClipboardCheckIcon,
    ownerTag: 'FE-07',
  },
  evalOpeDisponibilites: {
    id: 'eval-ope-disponibilites',
    kind: 'eval-ope-disponibilites',
    label: 'Disponibilités',
    subtitle: 'Déclaration de vos créneaux libres',
    description:
      'Renseignez vos disponibilités et signalez tout empêchement pour déclencher une replanification.',
    icon: ClockIcon,
    ownerTag: 'FE-07',
  },
  adminUsers: {
    id: 'admin-users',
    kind: 'admin-users',
    label: 'Comptes & Organisation',
    subtitle: 'Utilisateurs, rôles, départements et compétences',
    description:
      'Créez et gérez les comptes collaborateurs, départements et compétences évaluateurs.',
    icon: UsersIcon,
    ownerTag: 'ADMIN',
  },
  accountSecurity: {
    id: 'account-security',
    kind: 'account-security',
    label: 'Sécurité du compte',
    subtitle: 'Mot de passe et sessions actives',
    description: 'Modifiez votre mot de passe et sécurisez votre compte.',
    icon: ShieldIcon,
    ownerTag: 'AUTH',
  },
  analyticsDashboard: {
    id: 'analytics-dashboard',
    kind: 'analytics-dashboard',
    label: 'Pilotage & KPI',
    subtitle: 'Indicateurs recrutement et exports CSV',
    description: 'Suivez vos délais de recrutement, conversions par canal et exportez vos données.',
    icon: TableIcon,
    ownerTag: 'KPI',
  },
  suiviDemandes: {
    id: 'suivi-demandes',
    kind: 'suivi-demandes',
    label: 'Suivi des demandes',
    subtitle: 'Avancement sur les 9 étapes selon votre rôle',
    description:
      'Suivez en temps réel l’avancement des demandes et recrutements accessibles à votre rôle.',
    icon: ClipboardCheckIcon,
    ownerTag: 'SUIVI',
  },
};

function requirePanels(...keys: string[]): readonly SidebarPanelItem[] {
  const result: SidebarPanelItem[] = [];
  for (const key of keys) {
    const item = PANELS[key];
    if (item) {
      result.push(item);
    }
  }
  return result;
}

const ROLE_WORKSPACES: Readonly<Record<Exclude<UserRole, 'candidat'>, RoleWorkspaceConfig>> = {
  manager: {
    tagline: 'Exprimez vos besoins, suivez l’avancement et co-validez les décisions.',
    composerPlaceholder:
      'Décrivez un besoin de recrutement ou posez une question sur vos demandes…',
    panels: requirePanels(
      'suiviDemandes',
      'managerDemandes',
      'managerNouvelleDemande',
      'managerDecisions',
    ),
    samplePrompts: [
      'J’ai besoin d’un développeur polyvalent',
      'Quelles demandes attendent une précision de ma part ?',
      'Résumer les décisions finales à co-valider',
    ],
  },
  drh: {
    tagline: 'Examinez les besoins, validez les stratégies et garantissez la traçabilité.',
    composerPlaceholder: 'Interrogez l’état des demandes, des stratégies ou du journal d’audit…',
    panels: requirePanels(
      'suiviDemandes',
      'drhDemandes',
      'drhStrategies',
      'drhDecisions',
      'drhAudit',
      'analyticsDashboard',
      'adminUsers',
    ),
    samplePrompts: [
      'Résumer les divergences entre évaluateurs sur les dossiers actifs',
      'Lister les demandes en attente d’examen DRH',
      'Ouvrir le journal d’audit complet',
    ],
  },
  recruteur: {
    tagline: 'Pilotez vos offres, vos candidatures et votre assistant RAG documentaire.',
    composerPlaceholder: 'Interrogez les CV de vos offres ou demandez une action de présélection…',
    panels: requirePanels(
      'suiviDemandes',
      'recruteurOffres',
      'recruteurCandidatures',
      'recruteurSynthese',
      'analyticsDashboard',
    ),
    samplePrompts: [
      'Quels candidats maîtrisent Power BI en contexte bancaire ?',
      'Proposer une stratégie de canaux pour cette offre',
      'Préparer la synthèse comparative des candidatures',
    ],
  },
  evaluateur_interne: {
    tagline: 'Orchestrez les entretiens sans conflit et affectez les bons évaluateurs.',
    composerPlaceholder: 'Demandez un planning d’entretiens ou signalez un désistement…',
    panels: requirePanels('suiviDemandes', 'evalInternePlanning', 'evalInterneAffectations'),
    samplePrompts: [
      'Organiser les entretiens pour l’offre Data Analyst',
      'Replanifier les entretiens en conflit cette semaine',
      'Vérifier les évaluateurs compétents (niveau ≥ 4)',
    ],
  },
  evaluateur: {
    tagline: 'Préparez vos entretiens assignés, déclarez vos créneaux et soumettez vos grilles.',
    composerPlaceholder: 'Préparez un entretien assigné ou consultez vos grilles à soumettre…',
    panels: requirePanels('suiviDemandes', 'evalOpeEntretiens', 'evalOpeDisponibilites'),
    samplePrompts: [
      'Je me désiste mardi après-midi pour cause d’imprévu',
      'Préparer les questions ciblées de mon prochain entretien',
      'Interroger le CV du candidat assigné',
    ],
  },
  admin: {
    tagline: 'Administration complète des comptes, de l’organisation et des recrutements.',
    composerPlaceholder: 'Posez une question ou ouvrez un espace d’administration…',
    panels: requirePanels(
      'adminUsers',
      'suiviDemandes',
      'analyticsDashboard',
      'drhDemandes',
      'recruteurOffres',
      'evalInternePlanning',
      'drhDecisions',
      'drhAudit',
    ),
    samplePrompts: [
      'Ouvrir le journal d’audit global',
      'Consulter les offres en cours',
      'Vérifier les décisions en attente',
    ],
  },
};

export function getRoleWorkspaceConfig(role: UserRole): RoleWorkspaceConfig {
  if (role === 'candidat') {
    return ROLE_WORKSPACES.manager;
  }
  return ROLE_WORKSPACES[role];
}

export function getPanelMetaByKind(kind: PanelKind): SidebarPanelItem | undefined {
  return Object.values(PANELS).find((item) => item.kind === kind);
}
