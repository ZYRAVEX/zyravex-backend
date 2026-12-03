"""Permission checks for features an administrator can hand over to a role.

    @router.put("/admin/plans/{id}", dependencies=[requires("plans.edit")])

Superadmins always pass. Everyone else needs the permission through one of their roles.
"""

from fastapi import Depends, HTTPException

from backend.api.device_workflow import SignedIn, connection, permissions_for


def requires(permission: str):
    def check(user: SignedIn) -> dict:
        if user["role"] == "superadmin":
            return user
        with connection() as db:
            if permission in permissions_for(db, user["id"]):
                return user
        raise HTTPException(403, "Permission required: " + permission)

    return Depends(check)
