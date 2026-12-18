import json, secrets
identities = {
    "alder_feed": ("alder_feed", "alder", "feed"),
    "birch_feed": ("birch_feed", "birch", "feed"),
    "alder_ops": ("alder_ops", "alder", "operations"),
    "alder_finance": ("alder_finance", "alder", "finance"),
    "birch_ops": ("birch_ops", "birch", "operations"),
    "birch_finance": ("birch_finance", "birch", "finance"),
}
credentials = {secrets.token_urlsafe(32): {"identity": identity, "company": company, "role": role}
               for identity, company, role in identities.values()}
print("APP_CREDENTIALS='" + json.dumps(credentials, separators=(",", ":")) + "'")
print("# Save this output in your private .env file. Do not commit or share it.")
