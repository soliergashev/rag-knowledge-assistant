"""Make someone an admin, for a workspace whose only admin account was deleted.

Previews by default; pass --apply to write. Without an email, lists workspaces that
have no admin.

    python -m scripts.set_admin
    python -m scripts.set_admin person@example.com --apply
    python -m scripts.set_admin person@example.com --workspace WORKSPACE_ID --apply
"""

import argparse
import sys

from app.db.supabase_client import get_service_supabase


def find_account(sb, email: str):
    page = 1
    while accounts := sb.auth.admin.list_users(page=page, per_page=200):
        for account in accounts:
            if (account.email or "").lower() == email.lower():
                return account
        page += 1
    return None


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("email", nargs="?")
    parser.add_argument("--workspace", help="needed if the account is in no workspace")
    parser.add_argument("--apply", action="store_true", help="write the change")
    args = parser.parse_args(argv)
    sb = get_service_supabase()

    if not args.email:
        workspaces = sb.table("workspaces").select("id, name, workspace_members(role)").execute().data
        for w in workspaces:
            if not any(m["role"] == "admin" for m in w["workspace_members"]):
                print(f"{w['id']}  {w['name']}  {len(w['workspace_members'])} member(s), no admin")
        return 0

    account = find_account(sb, args.email)
    if account is None:
        print("No account has this email.")
        return 1
    members = sb.table("workspace_members")
    current = members.select("workspace_id, role").eq("user_id", account.id).execute().data
    if current and args.workspace not in (None, current[0]["workspace_id"]):
        print(f"This account is already in another workspace: {current[0]['workspace_id']}")
        return 1
    workspace = current[0]["workspace_id"] if current else args.workspace
    if workspace is None:
        print("This account is in no workspace. Choose one with --workspace.")
        return 1

    print(f"{args.email} becomes an admin of {workspace}")
    if not args.apply:
        print("Preview only. Add --apply to write.")
        return 0
    if current:
        sb.table("workspace_members").update({"role": "admin"}).eq("user_id", account.id).execute()
    else:
        sb.table("workspace_members").insert(
            {"workspace_id": workspace, "user_id": account.id, "role": "admin"}
        ).execute()
    print("Done.")
    return 0


if __name__ == "__main__":
    sys.exit(main())
