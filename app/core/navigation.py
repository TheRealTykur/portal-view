# Add, remove, or disable modules here. Disabling a module only hides its
# navigation entry; it does not delete code, tables, or stored data.
NAVIGATION = [
    {
        "name": "Reports",
        "items": [
            {"label": "Account Summary", "endpoint": "reports.summary", "enabled": True},
            {"label": "Net Worth", "endpoint": "reports.net_worth", "enabled": True},
            {"label": "Utilities Report", "endpoint": "reports.utilities", "enabled": True},
            {"label": "Budget", "endpoint": "budget.index", "enabled": True},
        ],
    },
    {
        "name": "Entries",
        "items": [
            {"label": "Brokerage Accounts", "endpoint": "accounts.index", "enabled": False},
            {"label": "Bank Accounts", "endpoint": "accounts.bank_accounts", "enabled": True},
            {"label": "401(k) Holdings", "endpoint": "accounts.retirement_accounts", "enabled": True},
            {"label": "Transactions", "endpoint": "transactions.index", "enabled": True},
            {"label": "Debts", "endpoint": "debts.index", "enabled": True},
            {"label": "Debt Payments", "endpoint": "debt_payments.index", "enabled": True},
            {"label": "Utilities", "endpoint": "utilities.index", "enabled": True},
        ],
    },
]
