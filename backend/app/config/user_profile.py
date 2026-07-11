DEFAULT_USER_ID = "default_user"

DEFAULT_USER_PROFILE = {
    "user_id": DEFAULT_USER_ID,
    "name": "Satyam Mishra",
    "role": "Engineering student at IIIT Bhubaneswar",
    "workspace": "ProjectX AI Studio",
    "context_note": "This is the local single-user profile for the current ProjectX workspace.",
}


def format_user_profile_context() -> str:
    return (
        "Current local user profile:\n"
        f"- Name: {DEFAULT_USER_PROFILE['name']}\n"
        f"- Role: {DEFAULT_USER_PROFILE['role']}\n"
        f"- Workspace: {DEFAULT_USER_PROFILE['workspace']}\n\n"
        "Instruction: Use this profile only for local workspace personalization. "
        "Do not claim it is public web knowledge. If the user asks who this person is, "
        "answer that in this workspace this name refers to the current user."
    )
