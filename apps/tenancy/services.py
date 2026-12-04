"""Tenancy write services. Each write is audited in the same transaction."""

from apps.audit.services import record

from .models import Campus, School


def create_school(name: str, school_type: str) -> School:
    school = School.objects.create(name=name, school_type=school_type)
    record(
        "tenancy.school.created",
        resource_type="school",
        resource_id=school.id,
        after={"name": name, "school_type": school_type},
    )
    return school


def create_campus(school_id, name: str) -> Campus:
    campus = Campus.objects.create(school_id=school_id, name=name)
    record(
        "tenancy.campus.created",
        resource_type="campus",
        resource_id=campus.id,
        after={"school_id": str(school_id), "name": name},
    )
    return campus
