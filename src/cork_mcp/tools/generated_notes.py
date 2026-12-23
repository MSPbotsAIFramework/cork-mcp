"""Cork specifics for the common generated.py registrar (see its hook list)."""

UNTESTED = True  # no live account has called any generated tool

DROP_FIELDS = ("api_key", "apikey", "token", "secret", "password", "credential_fields", "credentials",
               "presigned_url", "signed_url", "download_url", "install_key", "authorization")
DROP_PATTERN = r"password|passwd|secret|token|api_?key|credential|presign|signed_?url|private_?key"

PAGING_PARAMS = (("page_size", "page"),)

# Tools whose own answer is a bearer link or a script that may embed a key; returned whole, never cut.
SECRET_TOOLS = {
    "cork_get_integration_raw_data": "Returns a presigned download URL for the integration's raw synced data (valid 10 minutes); "
                                     "anyone holding the URL can download the data.",
    "cork_get_installer_setup": "Returns the RMM setup script in full; the script may embed keys or other secrets.",
}

EFFECTS = {
    "cork_resync_integration": "Changes: queues a data refresh of one integration; nothing is deleted. Safe to repeat later.",
    "cork_provision_partner": "Changes: creates a new Partner account (distributor only) and, if asked, sends a welcome email to its contact. "
                              "Not undone by this server; removal is done in Cork.",
    "cork_connect_integration": "Changes: creates an integration that immediately starts syncing data, using the credentials in the body. "
                                "It can be removed with cork_delete_integration (API-created integrations only).",
    "cork_update_integration": "Changes: overwrites the display name and/or credentials of an API-created integration; the old values are not kept. "
                               "When credentials are sent, all credential fields must be sent. The body must include integration_uuid.",
    "cork_delete_integration": "Deletes the integration and stops its data collection. Cannot be undone here; it must be connected again "
                               "with credentials (API-created integrations only).",
    "cork_install_software": "Changes: dispatches a software install on one device through its RMM. Cannot be recalled once queued; "
                             "check cork_get_installer_history for the result.",
}
ADDITIVE = ("cork_resync_integration",)
WRITE_KWARGS = {}
EMPTY_WRITE_UNKNOWN = True


def reject(op, args):
    body = args.get("body")
    if op.get("body") and not body:
        return "body is required: " + (op["body"].get("desc") or "JSON object")
    return None
