"""VayuShield AI Repositories for Database Operations."""

from typing import Any

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.db.models import (
    CommunityActionModel,
    CommunityGroupModel,
    HouseholdProfileModel,
    SavedActionBriefModel,
    SavedImpactScenarioModel,
    utc_now,
)


class HouseholdRepository:
    """Repository for Household Profile persistence."""

    def __init__(self, db: Session) -> None:
        self.db = db

    def get_by_session(self, session_id: str) -> HouseholdProfileModel | None:
        stmt = select(HouseholdProfileModel).where(HouseholdProfileModel.session_id == session_id)
        return self.db.scalars(stmt).first()

    def upsert_profile(
        self, session_id: str, profile_data: dict[str, Any]
    ) -> HouseholdProfileModel:
        existing = self.get_by_session(session_id)
        if existing:
            for key, val in profile_data.items():
                if hasattr(existing, key):
                    setattr(existing, key, val)
            existing.updated_at = utc_now()
            self.db.commit()
            self.db.refresh(existing)
            return existing

        profile = HouseholdProfileModel(session_id=session_id, **profile_data)
        self.db.add(profile)
        self.db.commit()
        self.db.refresh(profile)
        return profile


class ImpactScenarioRepository:
    """Repository for Saved Impact Scenarios."""

    def __init__(self, db: Session) -> None:
        self.db = db

    def list_by_session(self, session_id: str) -> list[SavedImpactScenarioModel]:
        stmt = (
            select(SavedImpactScenarioModel)
            .where(SavedImpactScenarioModel.session_id == session_id)
            .order_by(SavedImpactScenarioModel.created_at.desc())
        )
        return list(self.db.scalars(stmt).all())

    def save_scenario(
        self, session_id: str, scenario_data: dict[str, Any]
    ) -> SavedImpactScenarioModel:
        scenario = SavedImpactScenarioModel(session_id=session_id, **scenario_data)
        self.db.add(scenario)
        self.db.commit()
        self.db.refresh(scenario)
        return scenario

    def delete_scenario(self, scenario_id: int, session_id: str) -> bool:
        stmt = select(SavedImpactScenarioModel).where(
            SavedImpactScenarioModel.id == scenario_id,
            SavedImpactScenarioModel.session_id == session_id,
        )
        item = self.db.scalars(stmt).first()
        if not item:
            return False
        self.db.delete(item)
        self.db.commit()
        return True


class CommunityRepository:
    """Repository for Community Groups, Actions, and Briefs."""

    def __init__(self, db: Session) -> None:
        self.db = db

    def list_groups(self, city: str | None = None) -> list[CommunityGroupModel]:
        stmt = select(CommunityGroupModel)
        if city:
            stmt = stmt.where(CommunityGroupModel.city.ilike(f"%{city}%"))
        stmt = stmt.order_by(CommunityGroupModel.created_at.desc())
        return list(self.db.scalars(stmt).all())

    def get_group(self, group_id: int) -> CommunityGroupModel | None:
        return self.db.get(CommunityGroupModel, group_id)

    def create_group(self, group_data: dict[str, Any]) -> CommunityGroupModel:
        group = CommunityGroupModel(**group_data)
        self.db.add(group)
        self.db.commit()
        self.db.refresh(group)
        return group

    def list_actions(self, group_id: int, status: str | None = None) -> list[CommunityActionModel]:
        stmt = select(CommunityActionModel).where(CommunityActionModel.group_id == group_id)
        if status:
            stmt = stmt.where(CommunityActionModel.status == status)
        stmt = stmt.order_by(CommunityActionModel.created_at.desc())
        return list(self.db.scalars(stmt).all())

    def add_action(self, group_id: int, action_data: dict[str, Any]) -> CommunityActionModel:
        action = CommunityActionModel(group_id=group_id, **action_data)
        self.db.add(action)
        self.db.commit()
        self.db.refresh(action)
        return action

    def update_action_status(
        self,
        action_id: int,
        status: str,
        evidence_notes: str | None = None,
        quantity: float | None = None,
        quantity_unit: str | None = None,
        verification_status: str | None = None,
        verified_by_reviewer_id: str | None = None,
        verified_at: Any = None,
        reviewer_notes: str | None = None,
    ) -> CommunityActionModel | None:
        action = self.db.get(CommunityActionModel, action_id)
        if not action:
            return None
        action.status = status
        if evidence_notes is not None:
            action.evidence_notes = evidence_notes
        if quantity is not None:
            action.quantity = quantity
        if quantity_unit is not None:
            action.quantity_unit = quantity_unit
        if verification_status is not None:
            action.verification_status = verification_status
        if verified_by_reviewer_id is not None:
            action.verified_by_reviewer_id = verified_by_reviewer_id
        if verified_at is not None:
            action.verified_at = verified_at
        if reviewer_notes is not None:
            action.reviewer_notes = reviewer_notes
        if status == "completed":
            if not action.completed_at:
                action.completed_at = utc_now()
        else:
            action.completed_at = None
        self.db.commit()
        self.db.refresh(action)
        return action

    def save_brief(self, group_id: int, brief_data: dict[str, Any]) -> SavedActionBriefModel:
        brief = SavedActionBriefModel(group_id=group_id, **brief_data)
        self.db.add(brief)
        self.db.commit()
        self.db.refresh(brief)
        return brief

    def list_briefs(self, group_id: int) -> list[SavedActionBriefModel]:
        stmt = (
            select(SavedActionBriefModel)
            .where(SavedActionBriefModel.group_id == group_id)
            .order_by(SavedActionBriefModel.created_at.desc())
        )
        return list(self.db.scalars(stmt).all())
