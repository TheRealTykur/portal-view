# Add, remove, or disable modules here. Disabling a module only hides its
# navigation entry; it does not delete code, tables, or stored data.
NAVIGATION = [
    {
        "name": "Reports",
        "items": [
            {"label": "Account Summary", "endpoint": "reports.summary", "enabled": True},
            {"label": "Holdings", "endpoint": "reports.holdings", "enabled": True},
        ],
    },
    {
        "name": "Entries",
        "items": [
            {"label": "Accounts", "endpoint": "accounts.index", "enabled": True},
            {"label": "Transactions", "endpoint": "transactions.index", "enabled": True},
        ],
    },
]
