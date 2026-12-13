"""View functions for Medigurdian, grouped by feature area."""

from .assistant import ask, assistant, new_conversation
from .care import (
    accept_invitation,
    care_circle,
    care_hub,
    cancel_invitation,
    invite_member,
    revoke_access,
    update_link_permissions,
)
from .core import (
    dashboard,
    export_data,
    health_check,
    home,
    login_view,
    logout_view,
    onboarding,
    signup_view,
    smart_dashboard,
)
from .emergency import (
    delete_emergency_contact,
    emergency,
    make_primary,
    quick_call,
    save_emergency_contact,
    sos_start,
)
from .health import (
    add_health_record,
    delete_document,
    delete_health_record,
    health_overview,
    health_series_api,
    save_medical_profile,
    upload_document,
)
from .medicines import (
    add_medicine,
    add_medicine_submit,
    adherence_api,
    complete_medicine,
    delete_medicine,
    edit_medicine,
    edit_medicine_submit,
    manage_medicine,
    mark_dose,
    medicine_detail,
    pause_medicine,
    reminder_view,
    resume_medicine,
    toggle_medicine_status,
    toggle_reminder_setting,
)
from .notifications import (
    mark_all_read,
    mark_read,
    notification_feed,
    notification_list,
)
from .prescription import (
    nearby_pharmacy_view,
    prescription_add_medicines,
    prescription_process,
    prescription_reader_view,
)
from .profile import (
    change_password,
    profile_edit_submit,
    profile_edit_view,
    profile_photo_upload_view,
    profile_view,
)

__all__ = [name for name in dir() if not name.startswith("_")]
