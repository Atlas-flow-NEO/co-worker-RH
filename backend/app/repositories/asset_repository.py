"""Asset repository — raw Supabase access for rh.assets and rh.asset_events."""
from typing import Optional
from supabase import Client

EMP = "employees(id, full_name, department, position, email, matricule, cin, status)"


def list_assets(
    supabase: Client,
    employee_id: Optional[str] = None,
    category: Optional[str] = None,
    status: Optional[str] = None,
    location: Optional[str] = None,
):
    query = supabase.table("assets").select(f"*, {EMP}")
    if employee_id:
        query = query.eq("employee_id", employee_id)
    if category:
        query = query.eq("category", category)
    if status:
        query = query.eq("status", status)
    if location:
        query = query.eq("location", location)
    return query.order("created_at", desc=True).execute()


def get_asset(supabase: Client, asset_id: str):
    return supabase.table("assets").select(f"*, {EMP}").eq("id", asset_id).limit(1).execute()


def asset_tags(supabase: Client):
    return supabase.table("assets").select("asset_tag").not_.is_("asset_tag", "null").execute()


def create_asset(supabase: Client, payload: dict):
    return supabase.table("assets").insert(payload).execute()


def update_asset(supabase: Client, asset_id: str, payload: dict):
    return supabase.table("assets").update(payload).eq("id", asset_id).execute()


def delete_asset(supabase: Client, asset_id: str):
    return supabase.table("assets").delete().eq("id", asset_id).execute()


def add_event(supabase: Client, record: dict):
    return supabase.table("asset_events").insert(record).execute()


def list_events(supabase: Client, asset_id: str):
    return (
        supabase.table("asset_events")
        .select("*, employees(full_name)")
        .eq("asset_id", asset_id)
        .order("created_at", desc=True)
        .execute()
    )


def get_event(supabase: Client, event_id: str):
    return supabase.table("asset_events").select("*").eq("id", event_id).limit(1).execute()


def get_employee(supabase: Client, employee_id: str):
    return (
        supabase.table("employees")
        .select("id, full_name, department, position, email, matricule, cin, status")
        .eq("id", employee_id)
        .limit(1)
        .execute()
    )
